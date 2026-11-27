# Copyright (c) 2026 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

"""Metrics of resources usage by individual jobs, exported by CEEMS exporter and
queried in Prometheus (or compatible) database."""

import typing as t
import asyncio
import logging
import math

from rfl.core.asyncio import asyncio_run

from ..errors import SlurmwebMetricsDBError

if t.TYPE_CHECKING:
    from .db import SlurmwebMetricsDB

logger = logging.getLogger(__name__)

# Ordered list of supported job metrics:
# - cpu: CPU usage in percent of allocated CPUs
# - memory: memory usage in bytes
# - memory_allocated: memory allocated to the job in bytes
# - gpu: GPU usage in percent, averaged over allocated GPUs
# - gpu_memory: GPU memory usage in percent, averaged over allocated GPUs
JOB_METRICS = ("cpu", "memory", "memory_allocated", "gpu", "gpu_memory")

# Maximum number of points per series in job metrics.
JOB_METRICS_MAX_POINTS = 300
# Minimal step between points in seconds, about the scrape interval of exporters.
JOB_METRICS_MIN_STEP = 15
# Minimal range window in seconds for rate() function, so it covers at least a
# few samples with common scrape intervals.
JOB_METRICS_MIN_WINDOW = 60


def _escape(value: str) -> str:
    """Escape label value in PromQL selector."""
    return str(value).replace("\\", "\\\\").replace('"', '\\"')


class SlurmwebJobMetrics:
    """Query metrics of resources usage by individual jobs exported by CEEMS exporter
    (https://ceems-dev.github.io/ceems/) in metrics database.

    CPU and memory metrics are computed with the metrics of compute units provided by
    CEEMS exporter. GPU metrics are provided by CEEMS recording rules, they are
    available for all GPU vendors supported by CEEMS, provided these rules are loaded
    in Prometheus."""

    # Names of CEEMS recording rules for GPU metrics per compute unit
    GPU_USAGE_RULE = "uuid:ceems_gpu_usage:ratio"
    GPU_MEMORY_USAGE_RULE = "uuid:ceems_gpu_memory_usage:ratio"

    def __init__(self, db: "SlurmwebMetricsDB", prometheus_job: t.Optional[str] = None):
        self.db = db
        self.prometheus_job = prometheus_job

    def _selector(self, job: int, scrape_job: bool = True) -> str:
        labels = [f'uuid="{_escape(job)}"', 'manager="slurm"']
        if scrape_job and self.prometheus_job:
            labels.append(f'job="{_escape(self.prometheus_job)}"')
        return "{" + ",".join(labels) + "}"

    def promql(self, metric: str, job: int, window: int) -> str:
        """Return PromQL expression which evaluates to a single series of the given
        metric for the given job. Window is the duration in seconds of range vectors
        for functions over time."""
        if metric not in JOB_METRICS:
            raise SlurmwebMetricsDBError(f"Unsupported job metric {metric}")
        selector = self._selector(job)
        if metric == "cpu":
            return (
                f"sum(rate(ceems_compute_unit_cpu_user_seconds_total{selector}"
                f"[{window}s]) + rate(ceems_compute_unit_cpu_system_seconds_total"
                f"{selector}[{window}s])) / sum(ceems_compute_unit_cpus{selector}) "
                "* 100"
            )
        if metric == "memory":
            return f"sum(ceems_compute_unit_memory_used_bytes{selector})"
        if metric == "memory_allocated":
            return f"sum(ceems_compute_unit_memory_total_bytes{selector})"
        # Labels of series produced by recording rules depend on the rules, only
        # filter on compute unit identifier.
        selector = "{" + f'uuid="{_escape(job)}"' + "}"
        rule = self.GPU_USAGE_RULE if metric == "gpu" else self.GPU_MEMORY_USAGE_RULE
        return f"avg({rule}{selector})"

    @staticmethod
    def resolution(start: int, end: int) -> t.Tuple[int, int]:
        """Return step and window in seconds for a range query between start and end
        timestamps."""
        step = max(
            JOB_METRICS_MIN_STEP, math.ceil((end - start) / JOB_METRICS_MAX_POINTS)
        )
        window = max(JOB_METRICS_MIN_WINDOW, step)
        return step, window

    def request(self, job: int, start: int, end: int) -> t.Dict[str, t.List]:
        """Return dict of metrics for the given job between start and end
        timestamps in seconds. Values are lists of [timestamp in ms, value] pairs,
        possibly empty when no data is available for the job."""
        metrics = JOB_METRICS
        step, window = self.resolution(start, end)
        # Round boundaries on step so successive requests select the same points.
        start = start - start % step
        results = asyncio_run(self._requests(metrics, job, start, end, step, window))
        return dict(zip(metrics, results))

    async def _requests(self, metrics, job, start, end, step, window):
        return await asyncio.gather(
            *[
                self._request(metric, job, start, end, step, window)
                for metric in metrics
            ]
        )

    async def _request(self, metric, job, start, end, step, window):
        promql = self.promql(metric, job, window)
        series = await self.db.query_range(promql, start, end, step)
        if not series:
            return []
        if len(series) > 1:
            logger.warning(
                "Unexpected %d series for job %s metric %s, keeping the first one",
                len(series),
                job,
                metric,
            )
        try:
            return [
                # Convert timestamps from seconds to milliseconds and values from
                # strings to floats.
                [int(timestamp * 1000), float(value)]
                for timestamp, value in series[0]["values"]
                if not math.isnan(float(value))
            ]
        except (KeyError, TypeError, ValueError) as err:
            raise SlurmwebMetricsDBError(
                f"Unexpected result on job {job} metric {metric} query"
            ) from err

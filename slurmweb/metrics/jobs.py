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

# Ordered list of values in summary of job resources usage, all in percent of
# resources allocated to the job over its lifetime:
# - cpu: average CPU usage
# - memory_peak: highest memory usage
# - memory_average: average memory usage
# - gpu: average GPU usage, averaged over allocated GPUs
# - gpu_memory_peak: highest GPU memory usage, averaged over allocated GPUs
# - gpu_memory_average: average GPU memory usage, averaged over allocated GPUs
JOB_METRICS_SUMMARY = (
    "cpu",
    "memory_peak",
    "memory_average",
    "gpu",
    "gpu_memory_peak",
    "gpu_memory_average",
)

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
    # Labels of detailed series for every metric, with "node" key for the label of
    # node name and optional "gpu" key for the label of GPU index.
    DETAIL_LABELS = {
        "cpu": {"node": "hostname"},
        "memory": {"node": "hostname"},
        "memory_allocated": {"node": "hostname"},
        "gpu": {"node": "hostname", "gpu": "index"},
        "gpu_memory": {"node": "hostname", "gpu": "index"},
    }

    def __init__(self, db: "SlurmwebMetricsDB", prometheus_job: t.Optional[str] = None):
        self.db = db
        self.prometheus_job = prometheus_job

    def _selector(self, job: int, scrape_job: bool = True) -> str:
        labels = [f'uuid="{_escape(job)}"', 'manager="slurm"']
        if scrape_job and self.prometheus_job:
            labels.append(f'job="{_escape(self.prometheus_job)}"')
        return "{" + ",".join(labels) + "}"

    def _aggregation(self, operator: str, metric: str, detail: bool) -> str:
        """Return aggregation operator, grouped by labels of metric detailed series
        when detail is True."""
        if not detail:
            return operator
        return f"{operator} by ({', '.join(self.DETAIL_LABELS[metric].values())}) "

    def promql(self, metric: str, job: int, window: int, detail: bool = False) -> str:
        """Return PromQL expression which evaluates to a single series of the given
        metric for the given job, or to one series per node or GPU, with labels
        defined in DETAIL_LABELS, when detail is True. Window is the duration in
        seconds of range vectors for functions over time."""
        if metric not in JOB_METRICS:
            raise SlurmwebMetricsDBError(f"Unsupported job metric {metric}")
        selector = self._selector(job)
        if metric == "cpu":
            return (
                f"{self._aggregation('sum', metric, detail)}"
                f"(rate(ceems_compute_unit_cpu_user_seconds_total{selector}"
                f"[{window}s]) + rate(ceems_compute_unit_cpu_system_seconds_total"
                f"{selector}[{window}s])) / {self._aggregation('sum', metric, detail)}"
                f"(ceems_compute_unit_cpus{selector}) * 100"
            )
        if metric == "memory":
            return (
                f"{self._aggregation('sum', metric, detail)}"
                f"(ceems_compute_unit_memory_used_bytes{selector})"
            )
        if metric == "memory_allocated":
            return (
                f"{self._aggregation('sum', metric, detail)}"
                f"(ceems_compute_unit_memory_total_bytes{selector})"
            )
        # Labels of series produced by recording rules depend on the rules, only
        # filter on compute unit identifier.
        selector = "{" + f'uuid="{_escape(job)}"' + "}"
        rule = self.GPU_USAGE_RULE if metric == "gpu" else self.GPU_MEMORY_USAGE_RULE
        return f"{self._aggregation('avg', metric, detail)}({rule}{selector})"

    @staticmethod
    def resolution(start: int, end: int) -> t.Tuple[int, int]:
        """Return step and window in seconds for a range query between start and end
        timestamps."""
        step = max(
            JOB_METRICS_MIN_STEP, math.ceil((end - start) / JOB_METRICS_MAX_POINTS)
        )
        window = max(JOB_METRICS_MIN_WINDOW, step)
        return step, window

    @classmethod
    def summary_resolution(cls, start: int, end: int) -> t.Tuple[int, int]:
        """Return duration and step in seconds of subqueries over the whole time
        range between start and end timestamps. The step is the same as in range
        queries of charts, so peak values match the charts, but it is restricted to
        the duration so very short jobs still get at least one point."""
        duration = max(1, end - start)
        step, _ = cls.resolution(start, end)
        return duration, min(step, duration)

    def summary_promql(self, key: str, job: int, start: int, end: int) -> str:
        """Return PromQL expression of instant query, evaluated at end timestamp,
        which evaluates to a single series with the value of the given key of the
        summary of resources usage by the job between start and end timestamps."""
        if key not in JOB_METRICS_SUMMARY:
            raise SlurmwebMetricsDBError(f"Unsupported job metrics summary {key}")
        duration, step = self.summary_resolution(start, end)
        if key == "cpu":
            # CPU time counters of compute units start at zero with the job cgroup,
            # then the average CPU usage is the CPU time consumed divided by the
            # allocated CPUs and the time elapsed between the job start and the
            # latest sample. Contrary to rate(), this does not depend on a range
            # window and it works for jobs shorter than the scrape interval with a
            # single sample. Elapsed time is filtered to positive values, in case
            # the latest sample in lookback period precedes the job start.
            selector = self._selector(job)
            user = f"ceems_compute_unit_cpu_user_seconds_total{selector}"
            system = f"ceems_compute_unit_cpu_system_seconds_total{selector}"
            return (
                f"sum(max_over_time({user}[{duration}s]) + "
                f"max_over_time({system}[{duration}s])) / "
                f"sum(max_over_time(ceems_compute_unit_cpus{selector}[{duration}s])) "
                f"/ (max(timestamp({user})) - {start} > 0) * 100"
            )
        if key.startswith("memory_"):
            # Ratio of the whole job memory used and allocated, as in memory chart
            expression = (
                f"{self.promql('memory', job, step)} / "
                f"{self.promql('memory_allocated', job, step)} * 100"
            )
        elif key == "gpu":
            expression = self.promql("gpu", job, step)
        else:
            expression = self.promql("gpu_memory", job, step)
        function = "max_over_time" if key.endswith("_peak") else "avg_over_time"
        return f"{function}(({expression})[{duration}s:{step}s])"

    def summary(self, job: int, start: int, end: int) -> t.Dict[str, t.Optional[float]]:
        """Return dict of resources usage summary values of the given job between
        start and end timestamps in seconds, with keys of JOB_METRICS_SUMMARY.
        Values are percentages of resources allocated to the job, or None when no
        data is available for the job."""
        results = asyncio_run(self._summary_requests(job, start, end))
        return dict(zip(JOB_METRICS_SUMMARY, results))

    async def _summary_requests(self, job, start, end):
        return await asyncio.gather(
            *[
                self._summary_request(key, job, start, end)
                for key in JOB_METRICS_SUMMARY
            ]
        )

    async def _summary_request(self, key, job, start, end):
        series = await self.db.query(self.summary_promql(key, job, start, end), end)
        if not series:
            return None
        if len(series) > 1:
            logger.warning(
                "Unexpected %d series for job %s metrics summary %s, keeping the "
                "first one",
                len(series),
                job,
                key,
            )
        try:
            value = float(series[0]["value"][1])
        except (KeyError, IndexError, TypeError, ValueError) as err:
            raise SlurmwebMetricsDBError(
                f"Unexpected result on job {job} metrics summary {key} query"
            ) from err
        # Division by zero or missing values result in infinite or NaN values
        if not math.isfinite(value):
            return None
        return value

    def request(
        self,
        job: int,
        start: int,
        end: int,
        detail: bool = False,
        nodes: t.Optional[t.Set[str]] = None,
    ) -> t.Dict[str, t.List]:
        """Return dict of metrics for the given job between start and end
        timestamps in seconds. Values are lists of [timestamp in ms, value] pairs,
        possibly empty when no data is available for the job.

        When detail is True, values are lists of series per node or per GPU, as
        dicts with node name in node key, GPU index in gpu key for GPU metrics, and
        list of [timestamp in ms, value] pairs in values key. Node names reported by
        CEEMS are translated to the matching Slurm node names in the given set of
        job nodes, see _node_name()."""
        metrics = JOB_METRICS
        step, window = self.resolution(start, end)
        # Round boundaries on step so successive requests select the same points.
        start = start - start % step
        results = asyncio_run(
            self._requests(metrics, job, start, end, step, window, detail, nodes)
        )
        return dict(zip(metrics, results))

    async def _requests(self, metrics, job, start, end, step, window, detail, nodes):
        return await asyncio.gather(
            *[
                self._request(metric, job, start, end, step, window, detail, nodes)
                for metric in metrics
            ]
        )

    @staticmethod
    def _values(job, metric, series):
        try:
            return [
                # Convert timestamps from seconds to milliseconds and values from
                # strings to floats.
                [int(timestamp * 1000), float(value)]
                for timestamp, value in series["values"]
                if not math.isnan(float(value))
            ]
        except (KeyError, TypeError, ValueError) as err:
            raise SlurmwebMetricsDBError(
                f"Unexpected result on job {job} metric {metric} query"
            ) from err

    @staticmethod
    def _node_name(hostname: str, nodes: t.Optional[t.Set[str]]) -> str:
        """Return the Slurm node name among the given set of job nodes which matches
        the node name reported by CEEMS, typically the hostname of the node,
        either exactly or by its short hostname. The reported name is returned
        unmodified when no job node matches."""
        if not nodes or hostname in nodes:
            return hostname
        short = hostname.split(".", 1)[0]
        if short in nodes:
            return short
        return hostname

    def _detail(self, job, metric, results, nodes=None):
        """Return list of detailed series sorted by node name and GPU index, with
        Slurm node names of the job nodes."""
        labels = self.DETAIL_LABELS[metric]
        detail = []
        for series in results:
            item = {}
            for key, label in labels.items():
                value = (series.get("metric") or {}).get(label)
                if value is None:
                    raise SlurmwebMetricsDBError(
                        f"Missing label {label} in job {job} metric {metric} series"
                    )
                item[key] = value
            item["node"] = self._node_name(item["node"], nodes)
            item["values"] = self._values(job, metric, series)
            detail.append(item)

        def sort_key(item):
            gpu = item.get("gpu", "")
            return (item["node"], int(gpu) if gpu.isdigit() else 0, gpu)

        return sorted(detail, key=sort_key)

    async def _request(self, metric, job, start, end, step, window, detail, nodes):
        promql = self.promql(metric, job, window, detail)
        series = await self.db.query_range(promql, start, end, step)
        if detail:
            return self._detail(job, metric, series, nodes)
        if not series:
            return []
        if len(series) > 1:
            logger.warning(
                "Unexpected %d series for job %s metric %s, keeping the first one",
                len(series),
                job,
                metric,
            )
        return self._values(job, metric, series[0])

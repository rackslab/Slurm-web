# Copyright (c) 2026 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

"""Patches of backend responses served to the browser.

A patch changes a response body while it is served to the page, in both record
and render modes. It never modifies dataset files, frontend code or clusters:
the page receives patched data as if the gateway had sent it. Patches can also
provide responses that are not recorded at all (ex: logos of branding themes).
"""

from __future__ import annotations

import datetime
import json
import math
import random
import re
from dataclasses import dataclass
from typing import Any, Callable, ClassVar

import jinja2
import markdown
from rfl.build.projectversion import project_version

from devenv.branding import BRANDING_THEMES, branding_dir
from paths import REPO_ROOT

from .dataset import SCOPE_GATEWAY, SCOPE_UI, RequestKey

# A response body with its HTTP status and content type
Response = tuple[int, str, bytes]


@dataclass
class Patch:
    """Base patch matching requests by scope, method and path regular
    expression. Subclasses can define a query attribute, a regular expression
    searched in the normalized query string."""

    scope: str
    method: str
    path: str
    # True when the patch provides the whole response, recorded or not
    provides: ClassVar[bool] = False

    def bind(self, dataset) -> None:
        """Give the patch access to the dataset, to read other responses."""
        self.dataset = dataset

    def matches(self, key: RequestKey) -> bool:
        query = getattr(self, "query", None)
        return (
            key.scope == self.scope
            and key.method == self.method
            and re.fullmatch(self.path, key.path) is not None
            and (query is None or re.search(query, key.query) is not None)
        )

    def apply(self, key: RequestKey, response: Response | None) -> Response | None:
        """Return the patched response. The recorded response is None when the
        request is not in dataset, the patch can then provide a response or
        return None."""
        return response


@dataclass
class JsonPatch(Patch):
    fn: Callable[[Any], Any] = None
    query: str | None = None

    def apply(self, key: RequestKey, response: Response | None) -> Response | None:
        if response is None:
            return None
        status, content_type, body = response
        data = json.loads(body)
        result = self.fn(data)
        if result is not None:
            data = result
        return status, content_type, json.dumps(data).encode()


@dataclass
class StaticPatch(Patch):
    """Serve a fixed response, recorded or not."""

    content_type: str = "application/octet-stream"
    content: bytes = b""
    status: int = 200
    provides = True

    def apply(self, key: RequestKey, response: Response | None) -> Response | None:
        return self.status, self.content_type, self.content


@dataclass
class Trim(Patch):
    """Reduce a JSON response when it is stored in the dataset, to keep only
    data useful to scenes. Unlike patches, trims change the recorded data. They
    are registered for all scenes, as scenes share recorded responses."""

    fn: Callable[[Any], Any] = None
    query: str | None = None

    def reduce(self, body: bytes) -> bytes:
        data = json.loads(body)
        result = self.fn(data)
        if result is not None:
            data = result
        return json.dumps(data).encode()


TRIMS: list[Trim] = []


def trim(
    path: str,
    fn: Callable[[Any], Any],
    method: str = "GET",
    scope: str = SCOPE_GATEWAY,
    query: str | None = None,
) -> Trim:
    """Register a trim of JSON responses of matching requests when they are
    recorded. The function receives the decoded body and either modifies it in
    place or returns the new value."""
    result = Trim(scope, method, path, fn, query)
    TRIMS.append(result)
    return result


def trimmed(key: RequestKey, body: bytes) -> bytes:
    """Return the body reduced by registered trims matching the request."""
    for item in TRIMS:
        if item.matches(key):
            body = item.reduce(body)
    return body


def json_patch(
    path: str,
    fn: Callable[[Any], Any],
    method: str = "GET",
    scope: str = SCOPE_GATEWAY,
    query: str | None = None,
) -> JsonPatch:
    """Modify a JSON response. The function receives the decoded body and either
    modifies it in place or returns the new value. With query, only requests
    whose query string matches this regular expression are patched."""
    return JsonPatch(scope, method, path, fn, query)


def config(**keys) -> JsonPatch:
    """Set keys in the frontend runtime configuration (/config.json)."""
    return json_patch(r"/config\.json", lambda data: data.update(keys), scope=SCOPE_UI)


def version(value: str | None = None) -> JsonPatch:
    """Display the given version, current Slurm-web project version by
    default."""
    return config(VERSION=value or project_version())


def node_state(
    cluster: str, node: str, states: list[str], reason: str = ""
) -> list[Patch]:
    """Set state and reason of a node in nodes list and node details. Without
    ALLOCATED or MIXED state, the CPUs of the node are released, so cores
    allocation is consistent with the state."""
    allocated = "ALLOCATED" in states or "MIXED" in states

    def update(item: dict) -> None:
        if item.get("name") == node:
            item["state"] = states
            item["reason"] = reason
            if not allocated and "alloc_cpus" in item:
                item["alloc_cpus"] = 0
                if "alloc_idle_cpus" in item:
                    item["alloc_idle_cpus"] = item.get("cpus", 0)

    def update_list(data: list) -> None:
        for item in data:
            update(item)

    return [
        json_patch(rf"/api/agents/{cluster}/nodes", update_list),
        json_patch(rf"/api/agents/{cluster}/node/{node}", update),
    ]


def branding(theme: str) -> list[Patch]:
    """Apply a development branding theme (dev/branding/<theme>), as the gateway
    does with [ui] color_* and logo_* settings (see slurmweb/ui.py)."""
    settings = BRANDING_THEMES[theme]
    keys = {name.upper(): value for name, value in settings["colors"].items()}
    keys["LOGO_ALT"] = settings["logo_alt"]
    patches: list[Patch] = []
    for logo in ("login", "login_dark", "horizontal", "horizontal_dark"):
        keys[f"LOGO_{logo.upper()}"] = f"/logo/brand_{logo}.png"
        patches.append(
            StaticPatch(
                SCOPE_UI,
                "GET",
                rf"/logo/brand_{logo}\.png",
                "image/png",
                (branding_dir(theme) / f"logo_{logo}.png").read_bytes(),
            )
        )
    patches.append(
        StaticPatch(
            SCOPE_UI,
            "GET",
            r"/favicon\.ico",
            "image/vnd.microsoft.icon",
            (branding_dir(theme) / "favicon.ico").read_bytes(),
        )
    )
    patches.append(config(**keys))
    return patches


def login_message(text: str) -> StaticPatch:
    """Serve the given markdown text as login service message, rendered with the
    gateway template like /api/messages/login."""
    templates = REPO_ROOT / "conf" / "vendor" / "templates"
    environment = jinja2.Environment(loader=jinja2.FileSystemLoader(templates))
    html = environment.get_template("message.html.j2").render(
        message=markdown.markdown(text)
    )
    return StaticPatch(
        SCOPE_GATEWAY,
        "GET",
        r"/api/messages/login",
        "text/html; charset=utf-8",
        html.encode(),
    )


# Series of metrics which follow the load of the cluster, and the series which
# takes the remaining resources (if any).
LOAD_SERIES = {
    "nodes": (["allocated", "mixed"], "idle"),
    "cores": (["allocated"], "idle"),
    "jobs": (["running", "pending", "completed", "failed", "timeout"], None),
}


def _load_profile(timestamp_ms: int, noise: float) -> float:
    """Synthetic load ratio of a HPC cluster at the given time: busier during
    working days and hours, never empty, with the given variations."""
    # UTC so the profile does not depend on the timezone of the host.
    moment = datetime.datetime.fromtimestamp(timestamp_ms / 1000, datetime.timezone.utc)
    hour = moment.hour + moment.minute / 60
    weekend = moment.weekday() >= 5
    # Smooth daily wave peaking in european afternoon
    daily = 0.5 + 0.5 * math.sin((hour - 8) / 24 * 2 * math.pi)
    base = 0.45 if weekend else 0.6
    amplitude = 0.15 if weekend else 0.35
    return min(0.98, max(0.15, base + amplitude * daily + noise))


def _variations(count: int, seed: int) -> list[float]:
    """Return variations of load ratio added to the daily profile, to mimic
    actual clusters: a slow drift of the jobs mix, sudden steps when large jobs
    or batches of jobs start or end and last for a few hours, and some jitter
    between points."""
    generator = random.Random(seed)
    drift = 0.0
    events: list[list[float]] = []  # [remaining points, ratio]
    result = []
    for _ in range(count):
        # Mean-reverting random walk
        drift = 0.85 * drift + generator.gauss(0, 0.035)
        # New event in about 6% of points: start (positive) or end (negative)
        # of large jobs during 6 to 18 points.
        if generator.random() < 0.06:
            magnitude = generator.uniform(0.1, 0.35)
            events.append(
                [generator.randint(6, 18), magnitude * generator.choice((1, -1))]
            )
        steps = sum(event[1] for event in events)
        for event in events:
            event[0] -= 1
        events = [event for event in events if event[0] > 0]
        result.append(drift + steps + generator.uniform(-0.03, 0.03))
    return result


def _share_factors(count: int, seed: int) -> list[float]:
    """Return multiplicative factors of a series share in the load, slowly
    wandering between about 0.3 and 3.3 times the reference share."""
    generator = random.Random(seed)
    walk = 0.0
    result = []
    for _ in range(count):
        walk = max(-1.2, min(1.2, 0.8 * walk + generator.gauss(0, 0.3)))
        result.append(math.exp(walk))
    return result


# Duration of metrics ranges in seconds
PERIOD_SECONDS = {"hour": 3600, "day": 86400, "week": 7 * 86400}


def fake_history(
    cluster: str,
    metric: str,
    period: str = "week",
    seed: int = 1,
    keep: int | None = None,
):
    """Fill the history of a metric with a plausible synthetic load, except the
    recent actual load of the development cluster. The recent actual load is the
    contiguous sequence of latest points with at least half the load of the
    latest point, or the given number of latest points (keep). Points missing in
    the history (ex: metrics database younger than the period) are added.
    Synthetic values are scaled on the latest point, so they join the actual
    data seamlessly."""
    busy_series, free_series = LOAD_SERIES[metric]

    def busy(data: dict, index: int) -> float:
        return sum(data[name][index][1] for name in busy_series if name in data)

    def complete(data: dict) -> None:
        """Add missing points at the beginning of all series to cover the
        whole period."""
        timestamps = [point[0] for point in data[busy_series[0]]]
        if len(timestamps) < 2:
            return
        step = timestamps[-1] - timestamps[-2]
        missing = PERIOD_SECONDS[period] * 1000 // step - len(timestamps)
        for series in data.values():
            series[:0] = [
                [timestamps[0] - step * offset, 0.0] for offset in range(missing, 0, -1)
            ]

    def fill(data: dict) -> None:
        complete(data)
        last = len(data[busy_series[0]]) - 1
        reference = busy(data, last)
        if not reference:
            return
        if keep is not None:
            first = max(0, last + 1 - keep)
        else:
            first = last
            while first > 0 and busy(data, first - 1) >= reference / 2:
                first -= 1
        # Distribution of the load between busy series, and total of busy and
        # free series, from the latest point.
        shares = {
            name: data[name][last][1] / reference
            for name in busy_series
            if name in data
        }
        capacity = reference + (data[free_series][last][1] if free_series else 0)
        reference_ratio = _load_profile(data[busy_series[0]][last][0], 0)
        noise = _variations(first, seed)
        main, *secondaries = list(shares)
        factors = {
            name: _share_factors(first, seed + position)
            for position, name in enumerate(secondaries, start=1)
        }
        for index in range(first):
            timestamp = data[busy_series[0]][index][0]
            ratio = _load_profile(timestamp, noise[index])
            if free_series:
                total = capacity * ratio
            else:
                total = reference * ratio / reference_ratio
            # Secondary series vary around their reference share, the main
            # series takes the remainder.
            split = {name: shares[name] * factors[name][index] for name in secondaries}
            split[main] = max(0.05, 1 - sum(split.values()))
            normalization = sum(split.values())
            for name, share in split.items():
                data[name][index][1] = round(total * share / normalization, 2)
            if free_series:
                data[free_series][index][1] = round(capacity - total, 2)

    return json_patch(
        rf"/api/agents/{cluster}/metrics/{metric}", fill, query=rf"range={period}"
    )


# Ranges of synthetic job metrics values: CPU usage, GPU usage and GPU memory in
# percent, memory used as ratio of memory allocated.
JOB_METRICS_RANGES = {
    "cpu": (30, 95),
    "gpu": (35, 100),
    "gpu_memory": (20, 90),
    "memory": (0.15, 0.85),
}


def _series(count: int, seed: str, low: float, high: float) -> list[float]:
    """Return count values between low and high, varying like the usage of
    resources by a computation: phases with different levels, drift and
    jitter. The seed is a string so values do not depend on Python hash
    randomization."""
    generator = random.Random(seed)
    level = generator.uniform(0.4, 0.9)
    drift = 0.0
    values = []
    for _ in range(count):
        # Change of computation phase
        if generator.random() < 0.12:
            level = generator.uniform(0.3, 1.0)
        drift = 0.7 * drift + generator.gauss(0, 0.03)
        ratio = min(1.0, max(0.0, level + drift + generator.uniform(-0.02, 0.02)))
        values.append(low + (high - low) * ratio)
    return values


def _fill_job_metric(points: list, metric: str, seed: str, allocated: list | None):
    low, high = JOB_METRICS_RANGES[metric]
    values = _series(len(points), f"{metric} {seed}", low, high)
    for index, point in enumerate(points):
        value = values[index]
        if metric == "memory" and allocated:
            value *= allocated[min(index, len(allocated) - 1)][1]
        point[1] = round(value, 4)


def _extend_points(points: list, start: int, end: int | None) -> None:
    """Add points at the same step before the first point down to start
    timestamp, and after the last point up to end timestamp (if defined), with
    the values of the first and last points."""
    if len(points) < 2:
        return
    step = points[1][0] - points[0][0]
    if step <= 0:
        return
    while points[0][0] - step >= start:
        points.insert(0, [points[0][0] - step, points[0][1]])
    while end is not None and points[-1][0] + step <= end:
        points.append([points[-1][0] + step, points[-1][1]])


def _all_points(data: dict):
    """Yield lists of points of all series, for the job or per node or GPU."""
    for series_list in data.values():
        if series_list and isinstance(series_list[0], dict):
            for series in series_list:
                yield series["values"]
        elif series_list:
            yield series_list


@dataclass
class JobMetricsPatch(Patch):
    """Replace values of jobs metrics with a plausible synthetic usage of
    resources, over the whole job time range."""

    cluster: str = ""

    def _job_times(self, key: RequestKey) -> tuple[int | None, int | None]:
        """Return start and end timestamps (ms) of the job in dataset, end being
        None for running jobs."""
        job_id = key.path.rstrip("/").split("/")[-2]
        found = self.dataset.lookup(
            RequestKey(
                key.identity,
                SCOPE_GATEWAY,
                "GET",
                f"/api/agents/{self.cluster}/job/{job_id}",
            )
        )
        if found is None:
            return None, None
        times = json.loads(found[1]).get("time", {})
        start, end = times.get("start") or 0, times.get("end") or 0
        return (start * 1000 or None), (end * 1000 or None)

    def apply(self, key: RequestKey, response: Response | None) -> Response | None:
        if response is None:
            return None
        status, content_type, body = response
        data = json.loads(body)
        # Metrics are collected some time after the job start, the chart spans
        # the whole job time range: series are extended to the job bounds.
        start, end = self._job_times(key)
        if start is not None:
            for points in _all_points(data):
                _extend_points(points, start, end)
        for metric in JOB_METRICS_RANGES:
            for series in data.get(metric, []):
                if isinstance(series, dict):
                    # Detailed series, per node or per GPU
                    allocated = None
                    if metric == "memory":
                        allocated = next(
                            (
                                item["values"]
                                for item in data.get("memory_allocated", [])
                                if item.get("node") == series.get("node")
                            ),
                            None,
                        )
                    _fill_job_metric(
                        series["values"],
                        metric,
                        f"{series.get('node')} {series.get('gpu')}",
                        allocated,
                    )
            if data.get(metric) and not isinstance(data[metric][0], dict):
                # Series of the whole job
                _fill_job_metric(
                    data[metric], metric, "job", data.get("memory_allocated")
                )
        return status, content_type, json.dumps(data).encode()


def _average(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


@dataclass
class JobMetricsSummaryPatch(Patch):
    """Respond to jobs metrics summary requests with values computed from the
    synthetic jobs metrics of the job, so the summary is consistent with the
    charts. The summary is not recorded in dataset."""

    cluster: str = ""
    provides = True

    def apply(self, key: RequestKey, response: Response | None) -> Response | None:
        # Synthetic metrics of the whole job, as displayed in charts
        metrics_key = RequestKey(
            key.identity,
            SCOPE_GATEWAY,
            "GET",
            key.path.removesuffix("/summary"),
            key.query,
        )
        found = self.dataset.lookup(metrics_key)
        if found is None:
            return None
        metrics = JobMetricsPatch(SCOPE_GATEWAY, "GET", metrics_key.path, self.cluster)
        metrics.bind(self.dataset)
        _, content_type, body = metrics.apply(
            metrics_key, (200, "application/json", found[1])
        )
        data = json.loads(body)

        def values(metric: str) -> list[float]:
            return [value for _, value in data.get(metric) or []]

        allocated = dict(data.get("memory_allocated") or [])
        memory = [
            value / allocated[timestamp] * 100
            for timestamp, value in data.get("memory") or []
            if allocated.get(timestamp)
        ]
        gpu_memory = values("gpu_memory")
        summary = {
            "cpu": _average(values("cpu")),
            "memory_peak": max(memory, default=None),
            "memory_average": _average(memory),
            "gpu": _average(values("gpu")),
            "gpu_memory_peak": max(gpu_memory, default=None),
            "gpu_memory_average": _average(gpu_memory),
        }
        return 200, content_type, json.dumps(summary).encode()


def fake_job_metrics(cluster: str) -> JobMetricsPatch:
    """Replace values of jobs metrics with a plausible synthetic usage of
    resources over the whole job time range. Jobs of development clusters load
    just sleep, without actual usage of CPU or memory, and their metrics are
    collected some time after their start."""
    return JobMetricsPatch(
        SCOPE_GATEWAY, "GET", rf"/api/agents/{cluster}/job/\d+/metrics", cluster
    )


def fake_job_metrics_summary(cluster: str) -> JobMetricsSummaryPatch:
    """Respond to jobs metrics summary requests with values computed from the
    synthetic jobs metrics of the job (see fake_job_metrics()), without
    recording."""
    return JobMetricsSummaryPatch(
        SCOPE_GATEWAY,
        "GET",
        rf"/api/agents/{cluster}/job/\d+/metrics/summary",
        cluster,
    )


def no_login_message() -> StaticPatch:
    """Respond as if no login service message is defined."""
    return StaticPatch(
        SCOPE_GATEWAY,
        "GET",
        r"/api/messages/login",
        "application/json",
        json.dumps(
            {"code": 404, "description": "login service message not found"}
        ).encode(),
        404,
    )


def provided(patches: list[Patch], key: RequestKey) -> bool:
    """Return True if a patch provides the whole response of the request, which
    then does not need to be recorded."""
    return any(patch.provides and patch.matches(key) for patch in patches)


def flatten(patches: list) -> list[Patch]:
    """Flatten nested lists of patches returned by helpers."""
    result: list[Patch] = []
    for patch in patches:
        if isinstance(patch, list):
            result.extend(flatten(patch))
        else:
            result.append(patch)
    return result


def apply(
    patches: list[Patch], key: RequestKey, response: Response | None
) -> Response | None:
    for patch in patches:
        if patch.matches(key):
            response = patch.apply(key, response)
    return response

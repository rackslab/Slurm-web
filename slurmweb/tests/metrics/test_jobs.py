# Copyright (c) 2026 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

import unittest
from unittest import mock
import urllib.parse

from slurmweb.metrics.db import SlurmwebMetricsDB
from slurmweb.metrics.jobs import (
    JOB_METRICS,
    JOB_METRICS_SUMMARY,
    SlurmwebJobMetrics,
)
from slurmweb.errors import SlurmwebMetricsDBError

from ..lib.utils import mock_prometheus_response


def series(values):
    return [{"metric": {}, "values": values}]


class TestJobMetricsPromQL(unittest.TestCase):
    def setUp(self):
        self.db = SlurmwebMetricsDB(
            urllib.parse.urlparse("http://localhost:9090"), "slurm"
        )
        self.job_metrics = SlurmwebJobMetrics(self.db, "ceems")

    def test_promql_cpu(self):
        self.assertEqual(
            self.job_metrics.promql("cpu", 42, 60),
            'sum(rate(ceems_compute_unit_cpu_user_seconds_total{uuid="42",'
            'manager="slurm",job="ceems"}[60s]) + '
            'rate(ceems_compute_unit_cpu_system_seconds_total{uuid="42",'
            'manager="slurm",job="ceems"}[60s])) / '
            'sum(ceems_compute_unit_cpus{uuid="42",manager="slurm",job="ceems"}) '
            "* 100",
        )

    def test_promql_memory(self):
        self.assertEqual(
            self.job_metrics.promql("memory", 42, 60),
            'sum(ceems_compute_unit_memory_used_bytes{uuid="42",manager="slurm",'
            'job="ceems"})',
        )
        self.assertEqual(
            self.job_metrics.promql("memory_allocated", 42, 60),
            'sum(ceems_compute_unit_memory_total_bytes{uuid="42",manager="slurm",'
            'job="ceems"})',
        )

    def test_promql_gpu(self):
        # GPU metrics are provided by CEEMS recording rules, only filtered by job ID.
        self.assertEqual(
            self.job_metrics.promql("gpu", 42, 60),
            'avg(uuid:ceems_gpu_usage:ratio{uuid="42"})',
        )
        self.assertEqual(
            self.job_metrics.promql("gpu_memory", 42, 60),
            'avg(uuid:ceems_gpu_memory_usage:ratio{uuid="42"})',
        )

    def test_promql_without_prometheus_job(self):
        job_metrics = SlurmwebJobMetrics(self.db, None)
        self.assertEqual(
            job_metrics.promql("memory", 42, 60),
            'sum(ceems_compute_unit_memory_used_bytes{uuid="42",manager="slurm"})',
        )

    def test_promql_escape(self):
        job_metrics = SlurmwebJobMetrics(self.db, 'ce"ems')
        self.assertIn('job="ce\\"ems"', job_metrics.promql("memory", 42, 60))

    def test_promql_detail(self):
        selector = '{uuid="42",manager="slurm",job="ceems"}'
        self.assertEqual(
            self.job_metrics.promql("cpu", 42, 60, detail=True),
            "sum by (hostname) (rate(ceems_compute_unit_cpu_user_seconds_total"
            f"{selector}[60s]) + rate(ceems_compute_unit_cpu_system_seconds_total"
            f"{selector}[60s])) / sum by (hostname) (ceems_compute_unit_cpus"
            f"{selector}) * 100",
        )
        self.assertEqual(
            self.job_metrics.promql("memory", 42, 60, detail=True),
            f"sum by (hostname) (ceems_compute_unit_memory_used_bytes{selector})",
        )
        self.assertEqual(
            self.job_metrics.promql("memory_allocated", 42, 60, detail=True),
            f"sum by (hostname) (ceems_compute_unit_memory_total_bytes{selector})",
        )
        self.assertEqual(
            self.job_metrics.promql("gpu", 42, 60, detail=True),
            'avg by (hostname, index) (uuid:ceems_gpu_usage:ratio{uuid="42"})',
        )
        self.assertEqual(
            self.job_metrics.promql("gpu_memory", 42, 60, detail=True),
            'avg by (hostname, index) (uuid:ceems_gpu_memory_usage:ratio{uuid="42"})',
        )

    def test_detail_labels(self):
        for metric in JOB_METRICS:
            self.assertEqual(
                SlurmwebJobMetrics.DETAIL_LABELS[metric]["node"], "hostname"
            )
        self.assertEqual(SlurmwebJobMetrics.DETAIL_LABELS["gpu"]["gpu"], "index")
        self.assertNotIn("gpu", SlurmwebJobMetrics.DETAIL_LABELS["cpu"])

    def test_promql_unsupported(self):
        with self.assertRaisesRegex(
            SlurmwebMetricsDBError, "^Unsupported job metric fail$"
        ):
            self.job_metrics.promql("fail", 42, 60)


class TestJobMetrics(unittest.TestCase):
    def setUp(self):
        self.db = SlurmwebMetricsDB(
            urllib.parse.urlparse("http://localhost:9090"), "slurm"
        )
        self.job_metrics = SlurmwebJobMetrics(self.db, "ceems")

    def test_resolution(self):
        # Short job: minimal step and window
        self.assertEqual(SlurmwebJobMetrics.resolution(0, 60), (15, 60))
        # 1 hour: 300 points max, minimal window
        self.assertEqual(SlurmwebJobMetrics.resolution(0, 3600), (15, 60))
        # 1 day: step 288s, window equals step
        self.assertEqual(SlurmwebJobMetrics.resolution(0, 86400), (288, 288))
        # Step is rounded up
        self.assertEqual(SlurmwebJobMetrics.resolution(0, 86401), (289, 289))

    def test_request(self):
        responses = {
            "cpu": series([[1000, "50.5"], [1015, "75"]]),
            "memory": series([[1000, "1024"], [1015, "2048"]]),
            "memory_allocated": series([[1000, "4096"], [1015, "4096"]]),
            "gpu": [],
            "gpu_memory": [],
        }

        async def query_range(promql, start, end, step):
            self.assertEqual(start, 990)
            self.assertEqual(end, 1020)
            self.assertEqual(step, 15)
            for metric in ["memory_allocated", "gpu_memory", "cpu", "memory", "gpu"]:
                if promql == self.job_metrics.promql(metric, 42, 60):
                    return responses[metric]
            self.fail(f"Unexpected query {promql}")

        with mock.patch.object(self.db, "query_range", side_effect=query_range):
            result = self.job_metrics.request(42, 1000, 1020)
        self.assertEqual(
            result,
            {
                "cpu": [[1000000, 50.5], [1015000, 75.0]],
                "memory": [[1000000, 1024.0], [1015000, 2048.0]],
                "memory_allocated": [[1000000, 4096.0], [1015000, 4096.0]],
                "gpu": [],
                "gpu_memory": [],
            },
        )

    def test_request_detail(self):
        def labelled(labels, values):
            return {"metric": labels, "values": values}

        responses = {
            "cpu": [
                labelled({"hostname": "cn2"}, [[1000, "20"]]),
                labelled({"hostname": "cn1"}, [[1000, "10"], [1015, "NaN"]]),
            ],
            "memory": [labelled({"hostname": "cn1"}, [[1000, "1024"]])],
            "memory_allocated": [labelled({"hostname": "cn1"}, [[1000, "4096"]])],
            "gpu": [
                labelled({"hostname": "gpu1", "index": "10"}, [[1000, "3"]]),
                labelled({"hostname": "gpu1", "index": "2"}, [[1000, "2"]]),
                labelled({"hostname": "gpu0", "index": "1"}, [[1000, "1"]]),
            ],
            "gpu_memory": [],
        }

        async def query_range(promql, start, end, step):
            for metric in JOB_METRICS:
                if promql == self.job_metrics.promql(metric, 42, 60, True):
                    return responses[metric]
            self.fail(f"Unexpected query {promql}")

        with mock.patch.object(self.db, "query_range", side_effect=query_range):
            result = self.job_metrics.request(42, 1000, 1020, detail=True)
        self.assertEqual(
            result,
            {
                # Series are sorted by node, NaN values are discarded.
                "cpu": [
                    {"node": "cn1", "values": [[1000000, 10.0]]},
                    {"node": "cn2", "values": [[1000000, 20.0]]},
                ],
                "memory": [{"node": "cn1", "values": [[1000000, 1024.0]]}],
                "memory_allocated": [{"node": "cn1", "values": [[1000000, 4096.0]]}],
                # GPU series are sorted by node and numeric GPU index.
                "gpu": [
                    {"node": "gpu0", "gpu": "1", "values": [[1000000, 1.0]]},
                    {"node": "gpu1", "gpu": "2", "values": [[1000000, 2.0]]},
                    {"node": "gpu1", "gpu": "10", "values": [[1000000, 3.0]]},
                ],
                "gpu_memory": [],
            },
        )

    def test_node_name(self):
        nodes = {"cn1", "cn2.cluster"}
        # Exact match
        self.assertEqual(SlurmwebJobMetrics._node_name("cn1", nodes), "cn1")
        self.assertEqual(
            SlurmwebJobMetrics._node_name("cn2.cluster", nodes), "cn2.cluster"
        )
        # Match by short hostname
        self.assertEqual(SlurmwebJobMetrics._node_name("cn1.cluster", nodes), "cn1")
        # No match
        self.assertEqual(
            SlurmwebJobMetrics._node_name("cn3.cluster", nodes), "cn3.cluster"
        )
        # No job nodes
        self.assertEqual(
            SlurmwebJobMetrics._node_name("cn1.cluster", set()), "cn1.cluster"
        )
        self.assertEqual(
            SlurmwebJobMetrics._node_name("cn1.cluster", None), "cn1.cluster"
        )

    def test_request_detail_nodes(self):
        # Hostnames reported by CEEMS are translated to Slurm node names of the
        # job, then series are sorted by Slurm node names.
        async def query_range(promql, start, end, step):
            if "index" in promql:
                return [
                    {
                        "metric": {"hostname": "gpu1.cluster", "index": "0"},
                        "values": [[1000, "1"]],
                    }
                ]
            return [
                {"metric": {"hostname": "cn2.cluster"}, "values": [[1000, "2"]]},
                {"metric": {"hostname": "admin.cluster"}, "values": [[1000, "3"]]},
                {"metric": {"hostname": "cn1.cluster"}, "values": [[1000, "1"]]},
            ]

        with mock.patch.object(self.db, "query_range", side_effect=query_range):
            result = self.job_metrics.request(
                42, 1000, 1020, detail=True, nodes={"cn1", "cn2", "gpu1"}
            )
        self.assertEqual(
            result["cpu"],
            [
                {"node": "admin.cluster", "values": [[1000000, 3.0]]},
                {"node": "cn1", "values": [[1000000, 1.0]]},
                {"node": "cn2", "values": [[1000000, 2.0]]},
            ],
        )
        self.assertEqual(
            result["gpu"], [{"node": "gpu1", "gpu": "0", "values": [[1000000, 1.0]]}]
        )

    def test_request_detail_missing_label(self):
        async def query_range(promql, start, end, step):
            return [{"metric": {}, "values": [[1000, "1"]]}]

        with mock.patch.object(self.db, "query_range", side_effect=query_range):
            with self.assertRaisesRegex(
                SlurmwebMetricsDBError, "^Missing label hostname in job 42 metric"
            ):
                self.job_metrics.request(42, 1000, 1020, detail=True)

    def test_request_nan(self):
        # NaN values, eg. division by zero, are discarded.
        async def query_range(promql, start, end, step):
            return series([[1000, "NaN"], [1015, "12"]])

        with mock.patch.object(self.db, "query_range", side_effect=query_range):
            result = self.job_metrics.request(42, 1000, 1020)
        self.assertEqual(result["cpu"], [[1015000, 12.0]])

    def test_request_multiple_series(self):
        async def query_range(promql, start, end, step):
            return series([[1000, "1"]]) + series([[1000, "2"]])

        with mock.patch.object(self.db, "query_range", side_effect=query_range):
            with self.assertLogs("slurmweb", level="WARNING") as cm:
                result = self.job_metrics.request(42, 1000, 1020)
        self.assertEqual(result["cpu"], [[1000000, 1.0]])
        self.assertIn(
            "WARNING:slurmweb.metrics.jobs:Unexpected 2 series for job 42 metric "
            "cpu, keeping the first one",
            cm.output,
        )

    def test_request_unexpected_result(self):
        async def query_range(promql, start, end, step):
            return [{"metric": {}}]

        with mock.patch.object(self.db, "query_range", side_effect=query_range):
            with self.assertRaisesRegex(
                SlurmwebMetricsDBError, "^Unexpected result on job 42 metric"
            ):
                self.job_metrics.request(42, 1000, 1020)

    @mock.patch("slurmweb.metrics.db.aiohttp.ClientSession.get")
    def test_request_db_empty(self, mock_get):
        # Request through metrics database with Prometheus response mock
        _, mock_get.return_value = mock_prometheus_response("unknown-metric")
        result = self.job_metrics.request(42, 1000, 1020)
        self.assertEqual(result, {metric: [] for metric in JOB_METRICS})
        # Check query_range request is sent with URL encoded PromQL query.
        url = mock_get.call_args_list[0][0][0]
        self.assertTrue(url.startswith("http://localhost:9090/api/v1/query_range?"))
        query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        self.assertEqual(query["start"], ["990"])
        self.assertEqual(query["end"], ["1020"])
        self.assertEqual(query["step"], ["15"])
        self.assertIn(
            query["query"][0],
            [self.job_metrics.promql(metric, 42, 60) for metric in JOB_METRICS],
        )

    @mock.patch("slurmweb.metrics.db.aiohttp.ClientSession.get")
    def test_request_db_error(self, mock_get):
        _, mock_get.return_value = mock_prometheus_response("unknown-path")
        with self.assertRaisesRegex(
            SlurmwebMetricsDBError,
            "^Unexpected response status 400 for metrics database request",
        ):
            self.job_metrics.request(42, 1000, 1020)


def vector(value, labels=None):
    return [{"metric": labels or {}, "value": [2000, value]}]


class TestJobMetricsSummary(unittest.TestCase):
    def setUp(self):
        self.db = SlurmwebMetricsDB(
            urllib.parse.urlparse("http://localhost:9090"), "slurm"
        )
        self.job_metrics = SlurmwebJobMetrics(self.db, "ceems")

    def test_summary_resolution(self):
        # Step of chart range queries over the whole job duration
        self.assertEqual(SlurmwebJobMetrics.summary_resolution(0, 3600), (3600, 15))
        self.assertEqual(SlurmwebJobMetrics.summary_resolution(0, 86400), (86400, 288))
        # Step restricted to duration of very short jobs
        self.assertEqual(SlurmwebJobMetrics.summary_resolution(1000, 1010), (10, 10))
        # Minimal duration of 1 second
        self.assertEqual(SlurmwebJobMetrics.summary_resolution(1000, 1000), (1, 1))

    def test_summary_promql_cpu(self):
        selector = '{uuid="42",manager="slurm",job="ceems"}'
        self.assertEqual(
            self.job_metrics.summary_promql("cpu", 42, 1000, 4600),
            f"sum(max_over_time(ceems_compute_unit_cpu_user_seconds_total{selector}"
            f"[3600s]) + max_over_time(ceems_compute_unit_cpu_system_seconds_total"
            f"{selector}[3600s])) / sum(max_over_time(ceems_compute_unit_cpus"
            f"{selector}[3600s])) / (max(timestamp("
            f"ceems_compute_unit_cpu_user_seconds_total{selector})) - 1000 > 0) * 100",
        )

    def test_summary_promql_memory(self):
        selector = '{uuid="42",manager="slurm",job="ceems"}'
        ratio = (
            f"sum(ceems_compute_unit_memory_used_bytes{selector}) / "
            f"sum(ceems_compute_unit_memory_total_bytes{selector}) * 100"
        )
        self.assertEqual(
            self.job_metrics.summary_promql("memory_peak", 42, 1000, 4600),
            f"max_over_time(({ratio})[3600s:15s])",
        )
        self.assertEqual(
            self.job_metrics.summary_promql("memory_average", 42, 1000, 4600),
            f"avg_over_time(({ratio})[3600s:15s])",
        )

    def test_summary_promql_gpu(self):
        self.assertEqual(
            self.job_metrics.summary_promql("gpu", 42, 1000, 4600),
            'avg_over_time((avg(uuid:ceems_gpu_usage:ratio{uuid="42"}))[3600s:15s])',
        )
        self.assertEqual(
            self.job_metrics.summary_promql("gpu_memory_peak", 42, 1000, 4600),
            "max_over_time((avg(uuid:ceems_gpu_memory_usage:ratio"
            '{uuid="42"}))[3600s:15s])',
        )
        self.assertEqual(
            self.job_metrics.summary_promql("gpu_memory_average", 42, 1000, 4600),
            "avg_over_time((avg(uuid:ceems_gpu_memory_usage:ratio"
            '{uuid="42"}))[3600s:15s])',
        )

    def test_summary_promql_short_job(self):
        # Subquery step is restricted to the duration of very short jobs.
        self.assertTrue(
            self.job_metrics.summary_promql("memory_peak", 42, 1000, 1005).endswith(
                ")[5s:5s])"
            )
        )

    def test_summary_promql_without_prometheus_job(self):
        job_metrics = SlurmwebJobMetrics(self.db, None)
        self.assertNotIn("job=", job_metrics.summary_promql("cpu", 42, 1000, 4600))

    def test_summary_promql_unsupported(self):
        with self.assertRaisesRegex(
            SlurmwebMetricsDBError, "^Unsupported job metrics summary fail$"
        ):
            self.job_metrics.summary_promql("fail", 42, 1000, 2000)

    def test_summary(self):
        values = {
            key: str(index * 10.5) for index, key in enumerate(JOB_METRICS_SUMMARY)
        }
        promqls = {
            self.job_metrics.summary_promql(key, 42, 1000, 2000): key
            for key in JOB_METRICS_SUMMARY
        }

        async def query(promql, time):
            self.assertEqual(time, 2000)
            return vector(values[promqls[promql]])

        with mock.patch.object(self.db, "query", side_effect=query) as mock_query:
            result = self.job_metrics.summary(42, 1000, 2000)
        self.assertEqual(result, {key: float(value) for key, value in values.items()})
        self.assertEqual(mock_query.call_count, len(JOB_METRICS_SUMMARY))

    def test_summary_no_data(self):
        # Empty results, eg. job without GPU or too old for Prometheus retention.
        async def query(promql, time):
            return []

        with mock.patch.object(self.db, "query", side_effect=query):
            result = self.job_metrics.summary(42, 1000, 2000)
        self.assertEqual(result, {key: None for key in JOB_METRICS_SUMMARY})

    def test_summary_not_finite(self):
        # Division by zero results in infinite or NaN values, reported as None.
        values = dict(
            zip(JOB_METRICS_SUMMARY, ["NaN", "+Inf", "-Inf", "1.5", "NaN", "2"])
        )
        promqls = {
            self.job_metrics.summary_promql(key, 42, 1000, 2000): key
            for key in JOB_METRICS_SUMMARY
        }

        # Queries are not necessarily sent in order, values are selected by PromQL.
        async def query(promql, time):
            return vector(values[promqls[promql]])

        with mock.patch.object(self.db, "query", side_effect=query):
            result = self.job_metrics.summary(42, 1000, 2000)
        self.assertEqual(list(result.values()), [None, None, None, 1.5, None, 2.0])

    def test_summary_multiple_series(self):
        async def query(promql, time):
            return vector("1", {"hostname": "cn1"}) + vector("2", {"hostname": "cn2"})

        with self.assertLogs("slurmweb", level="WARNING") as cm:
            with mock.patch.object(self.db, "query", side_effect=query):
                result = self.job_metrics.summary(42, 1000, 2000)
        self.assertEqual(result, {key: 1.0 for key in JOB_METRICS_SUMMARY})
        self.assertIn(
            "WARNING:slurmweb.metrics.jobs:Unexpected 2 series for job 42 metrics "
            "summary cpu, keeping the first one",
            cm.output,
        )

    def test_summary_unexpected_result(self):
        async def query(promql, time):
            return [{"metric": {}, "values": [[2000, "1"]]}]

        with mock.patch.object(self.db, "query", side_effect=query):
            with self.assertRaisesRegex(
                SlurmwebMetricsDBError,
                "^Unexpected result on job 42 metrics summary .* query$",
            ):
                self.job_metrics.summary(42, 1000, 2000)

    @mock.patch("slurmweb.metrics.db.aiohttp.ClientSession.get")
    def test_summary_db_empty(self, mock_get):
        # Request through metrics database with Prometheus response mock
        _, mock_get.return_value = mock_prometheus_response("unknown-metric")
        result = self.job_metrics.summary(42, 1000, 2000)
        self.assertEqual(result, {key: None for key in JOB_METRICS_SUMMARY})
        # Check instant queries are sent at job end time.
        urls = [call[0][0] for call in mock_get.call_args_list]
        self.assertEqual(len(urls), len(JOB_METRICS_SUMMARY))
        for url in urls:
            self.assertTrue(url.startswith("http://localhost:9090/api/v1/query?"))
            query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            self.assertEqual(query["time"], ["2000"])

    @mock.patch("slurmweb.metrics.db.aiohttp.ClientSession.get")
    def test_summary_db_error(self, mock_get):
        _, mock_get.return_value = mock_prometheus_response("unknown-path")
        with self.assertRaisesRegex(
            SlurmwebMetricsDBError,
            "^Unexpected response status 400 for metrics database request",
        ):
            self.job_metrics.summary(42, 1000, 2000)

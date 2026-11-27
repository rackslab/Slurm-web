# Copyright (c) 2026 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

import unittest
from unittest import mock
import urllib.parse

from slurmweb.metrics.db import SlurmwebMetricsDB
from slurmweb.metrics.jobs import JOB_METRICS, SlurmwebJobMetrics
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

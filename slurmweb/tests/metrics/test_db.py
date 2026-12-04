# Copyright (c) 2024 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

import unittest
from unittest import mock
import urllib

import aiohttp
from rfl.core.asyncio import asyncio_run

from slurmweb.metrics.db import SlurmwebMetricsDB
from slurmweb.errors import SlurmwebMetricsDBError

from ..lib.utils import mock_prometheus_response


class TestSlurmwebMetricsDB(unittest.TestCase):
    def setUp(self):
        self.db = SlurmwebMetricsDB(
            urllib.parse.urlparse("http://localhost:9090"), "slurm"
        )

    @mock.patch("slurmweb.metrics.db.aiohttp.ClientSession.get")
    def test_request(self, mock_get):
        _, mock_get.return_value = mock_prometheus_response("nodes-hour")
        self.db.request("nodes", "hour")

    @mock.patch("slurmweb.metrics.db.aiohttp.ClientSession.get")
    def test_request_empty_result(self, mock_get):
        _, mock_get.return_value = mock_prometheus_response("unknown-metric")
        with self.assertRaisesRegex(
            SlurmwebMetricsDBError, "^Empty result for query .*$"
        ):
            self.db.request("nodes", "hour")

    @mock.patch("slurmweb.metrics.db.aiohttp.ClientSession.get")
    def test_request_unknown_path(self, mock_get):
        _, mock_get.return_value = mock_prometheus_response("unknown-path")
        with self.assertRaisesRegex(
            SlurmwebMetricsDBError,
            "^Unexpected response status 400 for metrics database request .*$",
        ):
            self.db.request("nodes", "hour")

    def test_request_unsupported_range(self):
        with self.assertRaisesRegex(
            SlurmwebMetricsDBError, "^Unsupported metric range fail$"
        ):
            self.db.request("nodes", "fail")

    @mock.patch("slurmweb.metrics.db.aiohttp.ClientSession.get")
    def test_request_connection_error(self, mock_get):
        mock_get.side_effect = aiohttp.client_exceptions.ClientConnectionError(
            "fake connection error"
        )
        with self.assertRaisesRegex(
            SlurmwebMetricsDBError,
            "^Metrics database connection error: fake connection error$",
        ):
            self.db.request("nodes", "hour")

    @mock.patch("slurmweb.metrics.db.aiohttp.ClientSession.get")
    def test_query(self, mock_get):
        _, mock_get.return_value = mock_prometheus_response("unknown-metric")
        result = asyncio_run(self.db.query('sum(foo{uuid="42"}) / 2', 1000))
        self.assertEqual(result, [])
        # Check instant query is sent with URL encoded PromQL query and time.
        url = mock_get.call_args[0][0]
        self.assertTrue(url.startswith("http://localhost:9090/api/v1/query?"))
        query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        self.assertEqual(query["query"], ['sum(foo{uuid="42"}) / 2'])
        self.assertEqual(query["time"], ["1000"])

    def test_query_path(self):
        self.assertEqual(
            SlurmwebMetricsDB.query_path('foo{uuid="42"}[60s] + 1', 1000),
            "query?query=foo%7Buuid%3D%2242%22%7D%5B60s%5D%20%2B%201&time=1000",
        )

    @mock.patch("slurmweb.metrics.db.aiohttp.ClientSession.get")
    def test_query_unknown_path(self, mock_get):
        _, mock_get.return_value = mock_prometheus_response("unknown-path")
        with self.assertRaisesRegex(
            SlurmwebMetricsDBError,
            "^Unexpected response status 400 for metrics database request .*$",
        ):
            asyncio_run(self.db.query("foo", 1000))

    def test_query_unexpected_result(self):
        async def get(query):
            return {"status": "success"}

        with mock.patch.object(self.db, "_get", side_effect=get):
            with self.assertRaisesRegex(
                SlurmwebMetricsDBError,
                "^Unexpected result on metrics query query\\?.*$",
            ):
                asyncio_run(self.db.query("foo", 1000))

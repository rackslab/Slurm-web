# Copyright (c) 2024 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

from unittest import mock
import random
import urllib

import requests
from ClusterShell.NodeSet import NodeSet

from slurmweb.slurmrestd import TERMINAL_JOB_STATES, Slurmrestd
from slurmweb.slurmrestd.errors import (
    SlurmrestConnectionError,
    SlurmrestdAuthenticationError,
    SlurmrestdInternalError,
    SlurmrestdInvalidResponseError,
    SlurmrestdNotFoundError,
)
from ..lib.utils import all_slurm_api_versions
from ..lib.slurmrestd import (
    TestSlurmrestdBase,
    basic_authentifier,
    LATEST_SUPPORTED_SLURM_VERSION,
    LATEST_SUPPORTED_SLURMRESTD_API_VERSION,
)


class TestSlurmrestd(TestSlurmrestdBase):
    def setUp(self):
        self.slurmrestd = Slurmrestd(
            urllib.parse.urlparse("unix:///dev/null"),
            basic_authentifier(),
            [LATEST_SUPPORTED_SLURMRESTD_API_VERSION],
        )

    @all_slurm_api_versions
    def test_request(self, slurm_version, api_version):
        self.setup_slurmrestd(slurm_version, api_version)
        # We can use basically any successful asset such as slurm-jobs for this test.
        [asset] = self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurm-jobs", "jobs")],
        )

        response = self.slurmrestd._request("slurm", "whatever", key="jobs")
        self.assertEqual(response, asset)

    def test_request_connection_error(self):
        self.slurmrestd.session.get = mock.Mock(
            side_effect=requests.exceptions.ConnectionError("test connection error")
        )
        with self.assertRaisesRegex(
            SlurmrestConnectionError,
            "^test connection error$",
        ):
            self.slurmrestd._request("slurm", "whatever", key="whatever")

    @all_slurm_api_versions
    def test_request_slurm_internal_error(self, slurm_version, api_version):
        self.setup_slurmrestd(slurm_version, api_version)
        # We can use slurm-node-unfound asset for this test.
        self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurm-node-unfound", None)],
        )

        with self.assertRaisesRegex(
            SlurmrestdInternalError,
            r"^SlurwebRestdError\(No error, 0, Failure to query node unexisting-node, "
            r"_dump_nodes\)$",
        ):
            self.slurmrestd._request("slurm", "whatever", key="whatever")

    def test_request_slurm_invalid_content_type(self):
        self.setup_slurmrestd(
            LATEST_SUPPORTED_SLURM_VERSION, LATEST_SUPPORTED_SLURMRESTD_API_VERSION
        )
        fake_response = requests.Response()
        fake_response.headers = {"content-type": "text/plain"}
        fake_response.json = lambda: "whatever"
        self.slurmrestd.session.get = mock.Mock(return_value=fake_response)

        with self.assertRaisesRegex(
            SlurmrestdInvalidResponseError,
            "^Unsupported Content-Type for slurmrestd response None: text/plain$",
        ):
            self.slurmrestd._request("slurm", "whatever", key="whatever")

    @all_slurm_api_versions
    def test_request_slurm_not_found(self, slurm_version, api_version):
        self.setup_slurmrestd(slurm_version, api_version)
        # We can use slurm-not-found asset for this test.
        [asset] = self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurm-not-found", None)],
        )

        with self.assertRaisesRegex(SlurmrestdNotFoundError, "^/mocked/query$"):
            self.slurmrestd._request("slurm", "whatever", key="whatever")

    @all_slurm_api_versions
    def test_request_slurm_jwt_missing_headers(self, slurm_version, api_version):
        self.setup_slurmrestd(slurm_version, api_version)
        [asset] = self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurm-jwt-missing-headers", None)],
        )

        with self.assertRaisesRegex(SlurmrestdAuthenticationError, "^/mocked/query$"):
            self.slurmrestd._request("slurm", "whatever", key="whatever")

    @all_slurm_api_versions
    def test_request_slurm_jwt_invalid_headers(self, slurm_version, api_version):
        self.setup_slurmrestd(slurm_version, api_version)
        [asset] = self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurm-jwt-invalid-headers", None)],
        )

        with self.assertRaisesRegex(SlurmrestdAuthenticationError, "^/mocked/query$"):
            self.slurmrestd._request("slurm", "whatever", key="whatever")

    @all_slurm_api_versions
    def test_request_slurm_jwt_invalid_token(self, slurm_version, api_version):
        self.setup_slurmrestd(slurm_version, api_version)
        [asset] = self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurm-jwt-invalid-token", None)],
        )

        with self.assertRaisesRegex(
            SlurmrestdInternalError, r"^SlurwebRestdError\(.*\)$"
        ):
            self.slurmrestd._request("slurm", "whatever", key="whatever")

    @all_slurm_api_versions
    def test_request_slurm_jwt_expired_token(self, slurm_version, api_version):
        self.setup_slurmrestd(slurm_version, api_version)
        [asset] = self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurm-jwt-expired-token", None)],
        )

        with self.assertRaisesRegex(
            SlurmrestdInternalError, r"^SlurwebRestdError\(.*\)$"
        ):
            self.slurmrestd._request("slurm", "whatever", key="whatever")

    @all_slurm_api_versions
    def test_jobs(self, slurm_version, api_version):
        self.setup_slurmrestd(slurm_version, api_version)
        [asset] = self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurm-jobs", "jobs")],
        )

        jobs = self.slurmrestd.jobs()
        self.assertCountEqual(jobs, asset)

    @all_slurm_api_versions
    def test_jobs_current(self, slurm_version, api_version):
        self.setup_slurmrestd(slurm_version, api_version)
        [asset] = self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurm-jobs", "jobs")],
        )

        jobs = self.slurmrestd.jobs_current()
        expected = [
            job
            for job in asset
            if not any(
                state in TERMINAL_JOB_STATES for state in job.get("job_state", [])
            )
        ]
        self.assertCountEqual(jobs, expected)
        self.assertLess(len(jobs), len(asset))

    @all_slurm_api_versions
    def test_jobs_by_node(self, slurm_version, api_version):
        self.setup_slurmrestd(slurm_version, api_version)
        [asset] = self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurm-jobs", "jobs")],
        )

        # Select random busy node on cluster
        busy_nodes = NodeSet()
        for job in self.slurmrestd.jobs_current():
            if job["nodes"]:
                busy_nodes.update(job["nodes"])
        if not len(busy_nodes):
            self.skipTest("No current jobs with allocated nodes in test asset")
        random_busy_node = random.choice(busy_nodes)

        jobs = self.slurmrestd.jobs_by_node(random_busy_node)

        # Check we have results in list but less that full list of jobs.
        self.assertIsInstance(jobs, list)
        self.assertNotEqual(len(jobs), 0)
        self.assertLess(len(jobs), len(asset))

        # Check all jobs are active and have the random busy node allocated.
        for job in jobs:
            self.assertFalse(
                any(state in TERMINAL_JOB_STATES for state in job.get("job_state", []))
            )
            self.assertIn(
                random_busy_node,
                NodeSet(job["nodes"]),
            )

        # Test get jobs on nonexistent node.
        jobs = self.slurmrestd.jobs_by_node("fail")
        self.assertEqual(jobs, [])

    @mock.patch("slurmweb.slurmrestd.time.time", return_value=1_700_000_000)
    def test_past_jobs_query_params(self, mock_time):
        params = Slurmrestd._past_jobs_query_params(6)
        self.assertEqual(
            params[:2],
            [
                ("start_time", "uts1699978400"),
                ("end_time", "uts1700000000"),
            ],
        )
        state_params = [(k, v) for k, v in params if k == "state"]
        self.assertEqual(len(state_params), len(TERMINAL_JOB_STATES))
        self.assertEqual([v for k, v in state_params], list(TERMINAL_JOB_STATES))

    @mock.patch("slurmweb.slurmrestd.time.time", return_value=1_700_000_000)
    def test_jobs_past_slurmdb_request(self, mock_time):
        self.slurmrestd.api_version = LATEST_SUPPORTED_SLURMRESTD_API_VERSION
        expected_params = Slurmrestd._past_jobs_query_params(3)
        with mock.patch.object(
            self.slurmrestd, "_request", return_value=[{"job_id": 1}]
        ) as request:
            result = self.slurmrestd.jobs_past(3)
        self.assertEqual(result, [{"job_id": 1}])
        request.assert_called_once_with(
            "slurmdb", "jobs", "jobs", params=expected_params
        )

    @all_slurm_api_versions
    def test_jobs_states(self, slurm_version, api_version):
        self.setup_slurmrestd(slurm_version, api_version)
        [asset] = self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurm-jobs", "jobs")],
        )

        jobs, total = self.slurmrestd.jobs_states()
        # Check total value matches the number of jobs in asset
        self.assertEqual(total, len(asset))

        # Check sum of jobs states matches the total number of jobs
        jobs_sum = 0
        for value in jobs.values():
            jobs_sum += value
        self.assertEqual(total, jobs_sum)
        self.assertEqual(jobs["unknown"], 0)

    @all_slurm_api_versions
    def test_nodes(self, slurm_version, api_version):
        self.setup_slurmrestd(slurm_version, api_version)
        [asset] = self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurm-nodes", "nodes")],
        )

        nodes = self.slurmrestd.nodes()
        self.assertCountEqual(nodes, asset)

    @all_slurm_api_versions
    def test_resources_states(self, slurm_version, api_version):
        self.setup_slurmrestd(slurm_version, api_version)
        [asset] = self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurm-nodes", "nodes")],
        )

        (
            nodes_states,
            cores_states,
            gpus_states,
            nodes_total,
            cores_total,
            gpus_total,
        ) = self.slurmrestd.resources_states()
        # Check total number of nodes matches the number of nodes in asset
        self.assertEqual(nodes_total, len(asset))
        self.assertEqual(nodes_states["unknown"], 0)

        # Check sum of nodes states matches the total number of nodes
        nodes_sum = 0
        for value in nodes_states.values():
            nodes_sum += value
        self.assertEqual(nodes_total, nodes_sum)

        # Check sum of cores states matches the total number of cores
        cores_sum = 0
        for value in cores_states.values():
            cores_sum += value
        self.assertEqual(cores_total, cores_sum)
        self.assertEqual(cores_states["unknown"], 0)

        # Check sum of gpus states matches the total number of gpus
        gpus_sum = 0
        for value in gpus_states.values():
            gpus_sum += value
        self.assertEqual(gpus_total, gpus_sum)
        self.assertEqual(gpus_states["unknown"], 0)

    @all_slurm_api_versions
    def test_node(self, slurm_version, api_version):
        # We can use slurm-node-allocated asset for this test.
        self.setup_slurmrestd(slurm_version, api_version)
        [asset] = self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurm-node-allocated", "nodes")],
        )

        node = self.slurmrestd.node("node1")
        self.assertCountEqual(node, asset[0])

    @all_slurm_api_versions
    def test_node_not_found(self, slurm_version, api_version):
        # We can use slurm-node-unfound asset for this test.
        self.setup_slurmrestd(slurm_version, api_version)
        [asset] = self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurm-node-unfound", None)],
        )

        with self.assertRaisesRegex(
            SlurmrestdNotFoundError, "^Node unknown not found$"
        ):
            self.slurmrestd.node("unknown")

    @all_slurm_api_versions
    def test_partitions(self, slurm_version, api_version):
        self.setup_slurmrestd(slurm_version, api_version)
        [asset] = self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurm-partitions", "partitions")],
        )

        partitions = self.slurmrestd.partitions()
        self.assertCountEqual(partitions, asset)

    @all_slurm_api_versions
    def test_accounts(self, slurm_version, api_version):
        self.setup_slurmrestd(slurm_version, api_version)
        [asset] = self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurm-accounts", "accounts")],
        )

        accounts = self.slurmrestd.accounts()
        self.assertCountEqual(accounts, asset)

    @all_slurm_api_versions
    def test_diag(self, slurm_version, api_version):
        self.setup_slurmrestd(slurm_version, api_version)
        [asset] = self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurm-diag", "statistics")],
        )

        diag = self.slurmrestd.diag()
        self.assertEqual(diag, asset)
        self.assertIn("schedule_cycle_last", diag)
        self.assertIn("bf_cycle_last", diag)

    @all_slurm_api_versions
    def test_accounts_coordinators(self, slurm_version, api_version):
        self.setup_slurmrestd(slurm_version, api_version)
        [accounts_asset] = self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurmdb-accounts-coordinators", "accounts")],
        )
        coordinators = self.slurmrestd.accounts_coordinators()
        # Coordinators must be explicitly requested to slurmrestd with one request.
        self.slurmrestd.session.get.assert_called_once()
        self.assertEqual(
            self.slurmrestd.session.get.call_args[1]["params"],
            {"WithCoordinators": "true"},
        )
        # Expected coordinators are computed from the asset, with both direct and
        # inherited coordinators reported by Slurm on accounts.
        expected = {
            account["name"].lower(): sorted(
                {
                    coordinator["name"].lower()
                    for coordinator in account.get("coordinators", [])
                }
            )
            for account in accounts_asset
        }
        self.assertEqual(coordinators, expected)
        for login in {login for logins in expected.values() for login in logins}:
            self.assertEqual(
                self.slurmrestd.coordinated_accounts(login),
                {account for account, logins in expected.items() if login in logins},
            )

    def test_accounts_coordinators_inherited(self):
        # Accounts as reported by slurmrestd with coordinators requested, including
        # coordinators inherited from parent accounts (direct flag false).
        accounts = [
            {"name": "root", "coordinators": []},
            {"name": "physic", "coordinators": [{"name": "Alice", "direct": True}]},
            {"name": "acoustic", "coordinators": [{"name": "alice", "direct": False}]},
            {
                "name": "optic",
                "coordinators": [
                    {"name": "bob", "direct": True},
                    {"name": "alice", "direct": False},
                ],
            },
            {"name": "biology", "coordinators": ["carol"]},
            {"name": "orphan"},
        ]
        with mock.patch.object(
            Slurmrestd, "accounts", return_value=accounts
        ) as accounts_mock, mock.patch.object(
            Slurmrestd, "associations"
        ) as associations_mock:
            coordinators = self.slurmrestd.accounts_coordinators()
            # Coordinators must be explicitly requested to slurmrestd, associations
            # are not required.
            accounts_mock.assert_called_once_with(
                self.slurmrestd, params={"WithCoordinators": "true"}
            )
            associations_mock.assert_not_called()
            self.assertEqual(
                coordinators,
                {
                    "root": [],
                    "physic": ["alice"],
                    "acoustic": ["alice"],
                    "optic": ["alice", "bob"],
                    "biology": ["carol"],
                    "orphan": [],
                },
            )
            self.assertEqual(
                self.slurmrestd.coordinated_accounts("ALICE"),
                {"physic", "acoustic", "optic"},
            )
            self.assertEqual(self.slurmrestd.coordinated_accounts("bob"), {"optic"})
            self.assertEqual(self.slurmrestd.coordinated_accounts("dave"), set())

    @all_slurm_api_versions
    def test_reservations(self, slurm_version, api_version):
        self.setup_slurmrestd(slurm_version, api_version)
        [asset] = self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurm-reservations", "reservations")],
        )

        reservations = self.slurmrestd.reservations()
        self.assertCountEqual(reservations, asset)

    @all_slurm_api_versions
    def test_qos(self, slurm_version, api_version):
        self.setup_slurmrestd(slurm_version, api_version)
        [asset] = self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurm-qos", "qos")],
        )

        qos = self.slurmrestd.qos()
        self.assertCountEqual(qos, asset)

    def _mock_write_response(self, errors=None, status_code=200):
        fake_response = mock.create_autospec(requests.Response)
        fake_response.url = "/mocked/query"
        fake_response.status_code = status_code
        fake_response.headers = {"content-type": "application/json"}
        fake_response.json = mock.Mock(
            return_value={"errors": errors or [], "warnings": [], "meta": {}}
        )
        self.slurmrestd.session.request = mock.Mock(return_value=fake_response)
        self.slurmrestd.session.get = mock.Mock()

    def test_job_cancel(self):
        self.setup_slurmrestd(
            LATEST_SUPPORTED_SLURM_VERSION, LATEST_SUPPORTED_SLURMRESTD_API_VERSION
        )
        self._mock_write_response()
        self.slurmrestd.job_cancel(42)
        self.slurmrestd.session.get.assert_not_called()
        self.slurmrestd.session.request.assert_called_once_with(
            "DELETE",
            f"http+unix://slurmrestd/slurm/v{LATEST_SUPPORTED_SLURMRESTD_API_VERSION}"
            "/job/42",
            headers=self.slurmrestd.auth.headers(),
            params=None,
            json=None,
        )

    def test_job_hold_release(self):
        self.setup_slurmrestd(
            LATEST_SUPPORTED_SLURM_VERSION, LATEST_SUPPORTED_SLURMRESTD_API_VERSION
        )
        for operation, hold in (("hold", True), ("release", False)):
            with self.subTest(operation=operation):
                self._mock_write_response()
                getattr(self.slurmrestd, f"job_{operation}")(42)
                self.slurmrestd.session.request.assert_called_once_with(
                    "POST",
                    "http+unix://slurmrestd/slurm/"
                    f"v{LATEST_SUPPORTED_SLURMRESTD_API_VERSION}/job/42",
                    headers=self.slurmrestd.auth.headers(),
                    params=None,
                    json={"hold": hold},
                )

    def test_job_control_discover(self):
        # API version is discovered before first modifying request.
        self._mock_write_response()
        with mock.patch.object(self.slurmrestd, "discover") as discover_mock:

            def discover():
                self.slurmrestd.api_version = LATEST_SUPPORTED_SLURMRESTD_API_VERSION

            discover_mock.side_effect = discover
            self.slurmrestd.job_cancel(42)
        discover_mock.assert_called_once()
        self.slurmrestd.session.request.assert_called_once()

    def test_job_control_slurm_error(self):
        self.setup_slurmrestd(
            LATEST_SUPPORTED_SLURM_VERSION, LATEST_SUPPORTED_SLURMRESTD_API_VERSION
        )
        self._mock_write_response(
            errors=[
                {
                    "error": "Job is no longer pending execution",
                    "error_number": 2021,
                    "description": "Job is no longer pending execution",
                    "source": "_update_job()",
                }
            ],
            status_code=500,
        )
        with self.assertRaisesRegex(
            SlurmrestdInternalError,
            r"^SlurwebRestdError\(Job is no longer pending execution, 2021, Job is "
            r"no longer pending execution, _update_job\(\)\)$",
        ):
            self.slurmrestd.job_hold(42)

    def test_job_control_not_found(self):
        self.setup_slurmrestd(
            LATEST_SUPPORTED_SLURM_VERSION, LATEST_SUPPORTED_SLURMRESTD_API_VERSION
        )
        self._mock_write_response(status_code=404)
        with self.assertRaises(SlurmrestdNotFoundError):
            self.slurmrestd.job_cancel(42)

    def test_job_control_connection_error(self):
        self.setup_slurmrestd(
            LATEST_SUPPORTED_SLURM_VERSION, LATEST_SUPPORTED_SLURMRESTD_API_VERSION
        )
        self.slurmrestd.session.request = mock.Mock(
            side_effect=requests.exceptions.ConnectionError("test connection error")
        )
        with self.assertRaisesRegex(
            SlurmrestConnectionError, "^test connection error$"
        ):
            self.slurmrestd.job_cancel(42)

    def test_node_gres_extract_gpus(self):
        self.assertEqual(self.slurmrestd.node_gres_extract_gpus(""), 0)
        self.assertEqual(self.slurmrestd.node_gres_extract_gpus("gpu:2"), 2)
        self.assertEqual(self.slurmrestd.node_gres_extract_gpus("gpu:0"), 0)
        self.assertEqual(self.slurmrestd.node_gres_extract_gpus("gpu:tesla:1"), 1)
        self.assertEqual(self.slurmrestd.node_gres_extract_gpus("gpu:nvidia:4"), 4)
        self.assertEqual(
            self.slurmrestd.node_gres_extract_gpus("lustre:whamcloud:10"), 0
        )
        self.assertEqual(
            self.slurmrestd.node_gres_extract_gpus("gpu:tesla:3,gpu:nvidia:1"), 4
        )
        self.assertEqual(
            self.slurmrestd.node_gres_extract_gpus("lustre:ddn:4,gpu:nvidia:2"), 2
        )
        self.assertEqual(
            self.slurmrestd.node_gres_extract_gpus("gpu:h100:0(IDX:N/A)"), 0
        )
        # typed GPU and contiguous index list.
        self.assertEqual(
            self.slurmrestd.node_gres_extract_gpus("gpu:h100:4(IDX:0-3)"), 4
        )
        # typed GPU and non-contiguous index list.
        self.assertEqual(
            self.slurmrestd.node_gres_extract_gpus("gpu:h100:4(IDX:0,2,5,7)"), 4
        )
        self.assertEqual(
            self.slurmrestd.node_gres_extract_gpus(
                "gpu:h100:1(IDX:0),gpu:h200:0(IDX:N/A)"
            ),
            1,
        )
        self.assertEqual(
            self.slurmrestd.node_gres_extract_gpus(
                "gpu:h100:2(IDX:0-1),gpu:h200:4(IDX:2-5)"
            ),
            6,
        )
        # Slurm <= 25.11, untyped GPU with topology, none allocated.
        self.assertEqual(
            self.slurmrestd.node_gres_extract_gpus("gpu:(null):0(IDX:N/A)"), 0
        )
        # Slurm <= 25.11, untyped GPU with topology, one GPU allocated.
        self.assertEqual(
            self.slurmrestd.node_gres_extract_gpus("gpu:(null):1(IDX:0)"), 1
        )
        # Slurm <= 25.11, untyped GPU and shard with topology, shards in use.
        self.assertEqual(
            self.slurmrestd.node_gres_extract_gpus(
                "gpu:(null):0(IDX:N/A),shard:(null):2(2/4)"
            ),
            0,
        )
        # Slurm <= 25.11, untyped GPU and shard with topology, GPUs allocated.
        self.assertEqual(
            self.slurmrestd.node_gres_extract_gpus(
                "gpu:(null):2(IDX:0-1),shard:(null):0(0/4)"
            ),
            2,
        )

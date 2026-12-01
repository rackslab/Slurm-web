# Copyright (c) 2024 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

from unittest import mock
import urllib

from slurmweb.slurmrestd import SlurmrestdFilteredCached
from slurmweb.cache import CachingService, CacheKey
from slurmweb.errors import SlurmwebCacheError

from ..lib.utils import all_slurm_api_versions
from ..lib.slurmrestd import (
    TestSlurmrestdBase,
    basic_authentifier,
    LATEST_SUPPORTED_SLURMRESTD_API_VERSION,
)


class TestSlurmrestdFilteredCached(TestSlurmrestdBase):
    def setUp(self):
        self.settings = self.load_agent_settings_definition()
        self.settings.cache.enabled = True
        self.cache = CachingService(
            self.settings.cache.host,
            self.settings.cache.port,
            self.settings.cache.password,
        )
        self.slurmrestd = SlurmrestdFilteredCached(
            urllib.parse.urlparse("unix:///dev/null"),
            basic_authentifier(),
            [LATEST_SUPPORTED_SLURMRESTD_API_VERSION],
            self.settings.filters,
            self.settings.cache,
            self.cache,
        )

    @all_slurm_api_versions
    def test_not_in_cache(self, slurm_version, api_version):
        self.setup_slurmrestd(slurm_version, api_version)
        [asset] = self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurm-jobs", "jobs")],
        )
        self.slurmrestd.service.get = mock.Mock(return_value=None)
        self.slurmrestd.service.put = mock.Mock()
        self.slurmrestd.service.count_hit = mock.Mock()
        self.slurmrestd.service.count_miss = mock.Mock()
        jobs = self.slurmrestd.jobs()
        for idx in range(len(jobs)):
            self.assertEqual(jobs[idx]["job_id"], asset[idx]["job_id"])
        # Check SlurmrestdFilteredCached has tried to get jobs from cache
        self.slurmrestd.service.get.assert_called_once_with(CacheKey("jobs"))
        # Check SlurmrestdFilteredCached has up jobs in cache with corresponding
        # expiration timeout.
        self.slurmrestd.service.put.assert_called_once_with(
            CacheKey("jobs"), jobs, self.settings.cache.jobs
        )
        self.slurmrestd.service.count_hit.assert_not_called()
        self.slurmrestd.service.count_miss.assert_called_once_with(CacheKey("jobs"))

    @all_slurm_api_versions
    def test_in_cache(self, slurm_version, api_version):
        self.setup_slurmrestd(slurm_version, api_version)
        [asset] = self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurm-jobs", "jobs")],
        )
        self.slurmrestd.service.get = mock.Mock(return_value=asset)
        self.slurmrestd.service.put = mock.Mock()
        self.slurmrestd.service.count_hit = mock.Mock()
        self.slurmrestd.service.count_miss = mock.Mock()
        jobs = self.slurmrestd.jobs()
        for idx in range(len(jobs)):
            self.assertEqual(jobs[idx]["job_id"], asset[idx]["job_id"])
        # Check SlurmrestdFilteredCached has tried to get jobs from cache.
        self.slurmrestd.service.get.assert_called_once_with(CacheKey("jobs"))
        # Check SlurmrestdFilteredCached has not put jobs again in cache.
        self.slurmrestd.service.put.assert_not_called()
        self.slurmrestd.service.count_hit.assert_called_once_with(CacheKey("jobs"))
        self.slurmrestd.service.count_miss.assert_not_called()

    @all_slurm_api_versions
    def test_cache_get_error(self, slurm_version, api_version):
        self.setup_slurmrestd(slurm_version, api_version)
        [asset] = self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurm-jobs", "jobs")],
        )
        # Check behaviour when SlurmwebCacheError in raised at get()
        self.slurmrestd.service.get = mock.Mock(
            side_effect=SlurmwebCacheError("fake cache error")
        )
        self.slurmrestd.service.put = mock.Mock()
        with self.assertRaisesRegex(SlurmwebCacheError, "^fake cache error$"):
            self.slurmrestd.jobs()
        self.slurmrestd.service.get.assert_called_once_with(CacheKey("jobs"))
        self.slurmrestd.service.put.assert_not_called()

    @all_slurm_api_versions
    def test_cache_put_error(self, slurm_version, api_version):
        self.setup_slurmrestd(slurm_version, api_version)
        [asset] = self.mock_slurmrestd_responses(
            slurm_version,
            api_version,
            [("slurm-jobs", "jobs")],
        )
        # Check behaviour when SlurmwebCacheError in raised at put()
        self.slurmrestd.service.get = mock.Mock(return_value=None)
        self.slurmrestd.service.put = mock.Mock(
            side_effect=SlurmwebCacheError("fake cache error")
        )
        with self.assertRaisesRegex(SlurmwebCacheError, "^fake cache error$"):
            self.slurmrestd.jobs()
        self.slurmrestd.service.get.assert_called_once_with(CacheKey("jobs"))
        self.slurmrestd.service.put.assert_called_once()

    def test_job_control_invalidate_cache(self):
        self.slurmrestd.service.delete = mock.Mock()
        for operation in ("cancel", "hold", "release"):
            with self.subTest(operation=operation):
                self.slurmrestd.service.delete.reset_mock()
                with mock.patch(
                    f"slurmweb.slurmrestd.Slurmrestd.job_{operation}",
                    return_value={"errors": []},
                ) as operation_mock:
                    getattr(self.slurmrestd, f"job_{operation}")(42)
                operation_mock.assert_called_once_with(42)
                self.slurmrestd.service.delete.assert_has_calls(
                    [
                        mock.call(CacheKey("job-42", "individual-job")),
                        mock.call(CacheKey("jobs")),
                    ]
                )

    def test_job_control_cache_disabled(self):
        self.settings.cache.enabled = False
        self.slurmrestd.service.delete = mock.Mock()
        with mock.patch(
            "slurmweb.slurmrestd.Slurmrestd.job_cancel", return_value={"errors": []}
        ):
            self.slurmrestd.job_cancel(42)
        self.slurmrestd.service.delete.assert_not_called()

    def test_job_control_error_no_invalidation(self):
        self.slurmrestd.service.delete = mock.Mock()
        with mock.patch(
            "slurmweb.slurmrestd.Slurmrestd.job_hold",
            side_effect=SlurmwebCacheError("fake error"),
        ):
            with self.assertRaises(SlurmwebCacheError):
                self.slurmrestd.job_hold(42)
        self.slurmrestd.service.delete.assert_not_called()

# Copyright (c) 2024 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

import builtins
import unittest
from unittest import mock
import tempfile
import os
import sys
from importlib.util import find_spec

import werkzeug
from flask import Blueprint, jsonify
import jinja2

from rfl.authentication.user import AuthenticatedUser, AnonymousUser
from rfl.permissions.rbac import ANONYMOUS_ROLE
from slurmweb.apps import SlurmwebAppSeed
from slurmweb.apps.agent import SlurmwebAppAgent

from .utils import (
    mock_slurmrestd_responses,
    SlurmwebAssetUnavailable,
    SlurmwebCustomTestResponse,
)


def is_racksdb_available():
    """Check if RacksDB is available for testing."""
    return find_spec("racksdb") is not None


def _racksdb_import_blocker():
    real_import = builtins.__import__

    def import_mock(name, globals=None, locals=None, fromlist=(), level=0):
        if level == 0 and (name == "racksdb" or name.startswith("racksdb.")):
            raise ModuleNotFoundError("No module named 'racksdb'")
        return real_import(name, globals, locals, fromlist, level)

    return import_mock


CONF_TPL = """
[service]
cluster=test

[jwt]
key={{ key }}

[policy]
definition={{ policy_defs }}
vendor_roles={{ policy }}

{% if racksdb is not none %}
[racksdb]
enabled={{ 'yes' if racksdb else 'no' }}
{% endif %}

[slurmrestd]
jwt_key={{ slurmrestd_key }}
{% if slurmrestd_parameters %}
{% for slurmrestd_parameter in slurmrestd_parameters %}
{{ slurmrestd_parameter }}
{% endfor %}
{% endif %}

{% if metrics %}
[metrics]
enabled=yes
{% if jobs_metrics %}
jobs=yes
{% endif %}
{% endif %}

{% if cache %}
[cache]
enabled=yes
{% endif %}
"""


class FakeRacksDBWebBlueprint(Blueprint):
    """Fake RacksDB web blueprint to avoid testing RacksDB in the scope of
    Slurm-web test cases."""

    def __init__(self, **kwargs):
        super().__init__("Fake RacksDB web blueprint", __name__)
        self.add_url_rule("/fake", view_func=self.basic)

    def basic(self):
        return jsonify({"test": "ok"})


class TestAgentConfBase(unittest.TestCase):
    def setup_agent_conf(
        self,
        slurmrestd_parameters=None,
        racksdb=None,
        metrics=False,
        cache=False,
        policy_ini=None,
        jobs_metrics=False,
    ):
        # Generate JWT signing key
        self.key = tempfile.NamedTemporaryFile(mode="w+")
        self.key.write("hey")
        self.key.seek(0)

        # Generate slurmrestd_key
        self.slurmrestd_key = tempfile.NamedTemporaryFile(mode="w+")
        self.slurmrestd_key.write("hey")
        self.slurmrestd_key.seek(0)

        vendor_path = os.path.join(
            os.path.dirname(__file__), "..", "..", "..", "conf", "vendor"
        )

        # Policy definition path
        policy_defs = os.path.join(vendor_path, "policy.yml")

        # Policy roles path (vendor default or custom content for tests)
        self.policy = None
        if policy_ini is not None:
            self.policy = tempfile.NamedTemporaryFile(mode="w+", suffix=".ini")
            self.policy.write(policy_ini)
            self.policy.flush()
            policy = self.policy.name
        else:
            policy = os.path.join(vendor_path, "policy.ini")

        # Generate configuration file
        self.conf = tempfile.NamedTemporaryFile(mode="w+")
        conf_template = jinja2.Template(CONF_TPL)
        self.conf.write(
            conf_template.render(
                key=self.key.name,
                policy_defs=policy_defs,
                policy=policy,
                slurmrestd_key=self.slurmrestd_key.name,
                slurmrestd_parameters=slurmrestd_parameters,
                racksdb=racksdb,
                metrics=metrics,
                cache=cache,
                jobs_metrics=jobs_metrics,
            )
        )
        self.conf.seek(0)

        self.conf_defs = os.path.join(vendor_path, "agent.yml")


class TestSlurmrestdClient(TestAgentConfBase):
    def mock_slurmrestd_responses(
        self, slurm_version, api_version, assets, method="GET"
    ):
        try:
            return mock_slurmrestd_responses(
                self.app.slurmrestd, slurm_version, api_version, assets, method=method
            )
        except SlurmwebAssetUnavailable as err:
            self.skipTest(str(err))

    def setup_slurmrestd(self, slurm_version: str, api_version: str):
        self.app.slurmrestd.cluster_name = "foo"
        self.app.slurmrestd.slurm_version = slurm_version
        self.app.slurmrestd.api_version = api_version


class TestAgentBase(TestSlurmrestdClient):
    def setup_client(
        self,
        slurmrestd_parameters=None,
        racksdb=None,
        metrics=False,
        cache=False,
        policy_ini=None,
        jobs_metrics=False,
        racksdb_format_error=False,
        racksdb_schema_error=False,
        racksdb_import_error=False,
        anonymous_user=False,
        anonymous_enabled=True,
        use_token=True,
    ):
        # Check if RacksDB is available for mocking
        if not racksdb_import_error:
            try:
                from racksdb.errors import RacksDBFormatError, RacksDBSchemaError
            except ModuleNotFoundError:
                # RacksDB not available, disable it in config
                racksdb = False

        self.setup_agent_conf(
            slurmrestd_parameters=slurmrestd_parameters,
            racksdb=racksdb,
            metrics=metrics,
            cache=cache,
            policy_ini=policy_ini,
            jobs_metrics=jobs_metrics,
        )

        if racksdb is not False:
            app_seed = SlurmwebAppSeed.with_parameters(
                debug=False,
                log_flags=["ALL"],
                log_component=None,
                debug_flags=[],
                conf_defs=self.conf_defs,
                conf=self.conf.name,
            )
            if racksdb_import_error:
                # RacksDB is installed in the test environment but we must simulate a
                # missing library.
                #
                # A simple mock.patch side_effect on RacksDBWebBlueprint is not enough:
                # the agent catches ModuleNotFoundError on the import statements in
                # _init_racksdb(), before the blueprint class is used.
                #
                # Earlier imports in this test helper also cache racksdb in
                # sys.modules, so the agent would reuse cached modules and never raise.
                # Drop cached modules so lazy-import goes through builtins.__import__,
                # then block that path to reproduce a missing optional dependency.
                stashed_racksdb_modules = {}
                for key in list(sys.modules):
                    if key == "racksdb" or key.startswith("racksdb."):
                        stashed_racksdb_modules[key] = sys.modules.pop(key)
                try:
                    with mock.patch("builtins.__import__", _racksdb_import_blocker()):
                        self.app = SlurmwebAppAgent(app_seed)
                finally:
                    # Restore modules for other tests in the same process.
                    sys.modules.update(stashed_racksdb_modules)
            else:
                # RacksDB is available, start app with mocked RacksDB web blueprint
                with mock.patch("racksdb.web.app.RacksDBWebBlueprint") as m:
                    if racksdb_format_error:
                        m.side_effect = RacksDBFormatError("fake db format error")
                    elif racksdb_schema_error:
                        m.side_effect = RacksDBSchemaError("fake db schema error")
                    else:
                        m.return_value = FakeRacksDBWebBlueprint()
                    self.app = SlurmwebAppAgent(app_seed)
        else:
            # RacksDB disabled in config or not available
            self.app = SlurmwebAppAgent(
                SlurmwebAppSeed.with_parameters(
                    debug=False,
                    log_flags=["ALL"],
                    log_component=None,
                    debug_flags=[],
                    conf_defs=self.conf_defs,
                    conf=self.conf.name,
                )
            )

        if not anonymous_enabled:
            self.app.policy.disable_anonymous()

        # Close conf and keys file handlers to remove temporary files
        self.conf.close()
        self.key.close()
        self.slurmrestd_key.close()
        if self.policy is not None:
            self.policy.close()

        self.app.config.update(
            {
                "TESTING": True,
            }
        )

        # Get token valid to get user role with all permissions as defined in
        # default policy.
        if anonymous_user:
            self.user = AnonymousUser()
        else:
            self.user = AuthenticatedUser(
                login="test", fullname="Testing User", groups=["group"]
            )

        # werkzeug.test.TestResponse class does not have text and json
        # properties in werkzeug <= 0.15. When such version is installed, use
        # custom test response class to backport these text and json properties.
        try:
            getattr(werkzeug.test.TestResponse, "text")
            getattr(werkzeug.test.TestResponse, "json")
        except AttributeError:
            self.app.response_class = SlurmwebCustomTestResponse
        self.client = self.app.test_client()
        if use_token:
            token = self.app.jwt.generate(
                user=self.user,
                duration=3600,
            )
            self.client.environ_base["HTTP_AUTHORIZATION"] = "Bearer " + token


class ModifyActionsInPolicy:
    """Context manager to temporarily add or remove actions from a role in policy.

    The same changes are applied to the anonymous role when the actions are
    defined there.
    """

    @staticmethod
    def _policy_actions(actions):
        if not actions:
            return ()
        if isinstance(actions, str):
            return (actions,)
        return tuple(actions)

    def __init__(self, policy, role, *, remove=(), add=()):
        self.policy = policy
        self.role = role
        self.remove = self._policy_actions(remove)
        self.add = self._policy_actions(add)
        self._removed = {}
        self._added = {}

    def _apply(self, role_name, role_actions):
        removed = set()
        added = set()
        for action in self.remove:
            if action in role_actions:
                role_actions.remove(action)
                removed.add(action)
        for action in self.add:
            if action not in role_actions:
                role_actions.add(action)
                added.add(action)
        if removed:
            self._removed[role_name] = removed
        if added:
            self._added[role_name] = added

    def _restore(self, role_name, role_actions):
        for action in self._removed.get(role_name, ()):
            role_actions.add(action)
        for action in self._added.get(role_name, ()):
            role_actions.discard(action)

    def __enter__(self):
        self._removed = {}
        self._added = {}
        for _role in self.policy.loader.roles:
            if _role.name in (self.role, ANONYMOUS_ROLE):
                self._apply(_role.name, _role.actions)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        for _role in self.policy.loader.roles:
            if _role.name in self._removed or _role.name in self._added:
                self._restore(_role.name, _role.actions)

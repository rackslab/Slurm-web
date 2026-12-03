# Copyright (c) 2026 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

"""Logical identities used to record scenes, and their login on the gateway.

Identities are resolved from FireHPC groups of the nova cluster, consistently
with the policy rendered by setup-dev-environment (dev/conf/policy.ini.j2,
where groups[1] are admins, groups[2] users and groups[3] limited users on
clusters with extra user group policy, ie. nova and zenith).
"""

from __future__ import annotations

import getpass
import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path

import requests

from fhpc import cluster_status

logger = logging.getLogger(__name__)

REFERENCE_CLUSTER = "nova"
PASSWORD_ENV_VAR = "SLURMWEB_DEV_{}_PASSWORD"

# Identity without session, for logged out scenes
LOGGED_OUT = "logged-out"


def _admin(groups: list[dict]) -> str:
    """First admin, allowed everywhere."""
    return groups[1]["members"][0]


def _restricted(groups: list[dict]) -> str:
    """User with limited permissions on nova and zenith, denied on other
    clusters."""
    excluded = set(groups[1]["members"]) | set(groups[2]["members"])
    return next(login for login in groups[3]["members"] if login not in excluded)


RESOLVERS = {"admin": _admin, "restricted": _restricted}


@dataclass
class Identity:
    name: str
    login: str
    fullname: str
    groups: list[str]
    token: str | None = None

    def to_meta(self) -> dict:
        return {"login": self.login, "fullname": self.fullname, "groups": self.groups}

    @classmethod
    def from_meta(cls, name: str, value: dict) -> Identity:
        return cls(name, value["login"], value["fullname"], value["groups"])


def _sessions_file() -> Path:
    """File of sessions cached on host, outside of the repository."""
    cache = Path(os.environ.get("XDG_CACHE_HOME", "~/.cache")).expanduser()
    return cache / "slurm-web-docs-screenshots" / "sessions.json"


def _load_sessions() -> dict:
    try:
        return json.loads(_sessions_file().read_text())
    except (FileNotFoundError, ValueError):
        return {}


def _save_session(api_server: str, identity: Identity) -> None:
    path = _sessions_file()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    sessions = _load_sessions()
    sessions[f"{api_server} {identity.name}"] = {
        **identity.to_meta(),
        "token": identity.token,
    }
    path.touch(mode=0o600)
    path.chmod(0o600)
    path.write_text(json.dumps(sessions, indent=2))


def _cached(name: str, api_server: str, user: str) -> Identity | None:
    """Return cached session of the identity if its token is still accepted by
    the gateway."""
    session = _load_sessions().get(f"{api_server} {name}")
    if session is None or session["login"] != user:
        return None
    response = requests.get(
        f"{api_server}/api/clusters",
        headers={"Authorization": f"Bearer {session['token']}"},
    )
    if response.status_code != 200:
        return None
    logger.info("Reusing cached session of %s for %s identity", user, name)
    return Identity(
        name, session["login"], session["fullname"], session["groups"], session["token"]
    )


def login(name: str, api_server: str) -> Identity:
    """Resolve the identity login and return its session on the gateway. The
    session is reused from the cache of previous recordings while its token is
    valid, otherwise the password is asked to authenticate."""
    try:
        resolver = RESOLVERS[name]
    except KeyError:
        raise ValueError(f"Unknown identity {name}") from None
    user = resolver(cluster_status(REFERENCE_CLUSTER)["groups"])
    cached = _cached(name, api_server, user)
    if cached is not None:
        return cached
    variable = PASSWORD_ENV_VAR.format(name.upper().replace("-", "_"))
    password = os.environ.get(variable) or getpass.getpass(
        prompt=f"Password of {user} ({name} identity, or set {variable}): "
    )
    response = requests.post(
        f"{api_server}/api/login", json={"user": user, "password": password}
    )
    if response.status_code != 200:
        raise RuntimeError(f"Authentication of {user} failed: {response.text}")
    result = response.json()
    logger.info("Authenticated as %s for %s identity", user, name)
    identity = Identity(
        name, result["login"], result["fullname"], result["groups"], result["token"]
    )
    _save_session(api_server, identity)
    return identity

# Copyright (c) 2023 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

import logging
from functools import wraps
import asyncio

import jinja2
from flask import Response, current_app, jsonify, request, abort, render_template
import aiohttp
from rfl.authentication.errors import LDAPAuthenticationError
from rfl.web.tokens import check_jwt
from rfl.core.asyncio import asyncio_run

from ..markdown import render_html
from ..version import get_version


logger = logging.getLogger(__name__)


def validate_cluster(view):
    """Decorator for Flask views functions check for valid cluster path parameter."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        cluster = kwargs["cluster"]
        if cluster not in current_app.agents.keys():
            abort(
                404,
                f"Unable to retrieve {view.__name__} from cluster {cluster}, cluster "
                "not found",
            )
        return view(*args, **kwargs)

    return wrapped


def version():
    return Response(f"Slurm-web gateway v{get_version()}\n", mimetype="text/plain")


def message_login():
    """Return markdown login service message rendered as HTML page. Return HTTP/404 if
    markdown file is not found, and HTTP/500 if template is not found."""
    try:
        message = render_html(current_app.settings.ui.message_login)
    except FileNotFoundError:
        logger.debug(
            "Login service markdown file %s not found",
            current_app.settings.ui.message_login,
        )
        abort(404, "login service message not found")
    except PermissionError:
        msg = (
            "Permission error on login service markdown file "
            f"{current_app.settings.ui.message_login}"
        )
        logger.error(msg)
        abort(500, msg)
    try:
        return render_template(
            str(current_app.settings.ui.message_template), message=message
        )
    except jinja2.exceptions.TemplateNotFound:
        msg = f"message template {current_app.settings.ui.message_template} not found"
        logger.error(msg)
        abort(500, msg)


async def get_cluster(agent):
    """Return dict with cluster information, for the cluster managed by the given agent.
    The dict contains permissions on the cluster for the request token. Return None if
    request to get permissions failed."""
    async with aiohttp.ClientSession(
        connector=current_app.get_agent_connector()
    ) as session:
        async with request_agent(
            session, agent.cluster, "permissions", request.token
        ) as response:
            if response.status != 200:
                logger.error(
                    "Unable to retrieve permissions from cluster %s: %d",
                    agent.cluster,
                    response.status,
                )
                return None

            permissions = await response.json()

        # Hide the cluster if the actions list is empty and ui.hide_denied is enabled.
        if not len(permissions["actions"]) and current_app.settings.ui.hide_denied:
            return None

        cluster = {
            "name": agent.cluster,
            "racksdb": agent.racksdb.enabled,
            "infrastructure": agent.racksdb.infrastructure,
            "metrics": {
                "builtin": agent.metrics.builtin,
                "jobs": agent.metrics.jobs,
            },
            "cache": agent.cache,
            "slurmdbd": {
                "jobs_max_hours": agent.slurmdbd.jobs_max_hours,
            },
            "permissions": permissions,
        }

    return cluster


async def get_clusters(agents):
    """Return the list of available clusters with permissions. Clusters on which
    request to get permissions failed are filtered out."""
    return [
        cluster
        for cluster in await asyncio.gather(*[get_cluster(agent) for agent in agents])
        if cluster is not None
    ]


@check_jwt
def clusters():
    return jsonify(asyncio_run(get_clusters(current_app.agents.values())))


@check_jwt
def users():
    # If authentication is disabled, the list of users cannot be retrieved. Respond with
    # HTTP/501 (not implemented) with a descriptive JSON error.
    if current_app.authentifier is None:
        err = "Unable to retrieve users when authentication is disabled"
        logger.warning(err)
        abort(501, err)
    # Report LDAP errors (eg. server unreachable, size limit exceeded) with a
    # descriptive JSON error instead of a generic internal server error.
    try:
        entries = current_app.authentifier.users()
    except LDAPAuthenticationError as err:
        msg = f"Unable to retrieve users: {err}"
        logger.warning(msg)
        abort(500, msg)
    return jsonify(
        [{"login": user.login, "fullname": user.fullname} for user in entries]
    )


def request_agent(
    session: aiohttp.ClientSession,
    cluster: str,
    query: str,
    token: str = None,
    with_version: bool = True,
):
    """Return the aiohttp request context manager on the given session for the given
    query."""
    headers = {}
    if token is not None:
        headers = {"Authorization": f"Bearer {token}"}
    try:
        if with_version:
            url = (
                f"{current_app.agents[cluster].url}/"
                f"v{current_app.agents[cluster].version}/{query}"
            )
        else:
            url = f"{current_app.agents[cluster].url}/{query}"
        if len(request.query_string):
            url += f"?{request.query_string.decode()}"
        if request.method == "GET":
            return session.get(url, headers=headers)
        elif request.method == "POST":
            return session.post(
                url,
                headers=headers,
                json=request.json,
            )
        else:
            abort(500, f"Unsupported request method {request.method}")
    except aiohttp.ClientConnectionError as err:
        logger.error("Connection error with agent %s: %s", cluster, str(err))
        abort(500, f"Connection error: {str(err)}")


async def async_proxy_agent(
    cluster: str,
    query: str,
    token: str = None,
    json: bool = True,
    with_version: bool = True,
):
    """Initialize an asynchronous client session, send the request to the agent and
    return Flask response."""
    async with aiohttp.ClientSession(
        connector=current_app.get_agent_connector()
    ) as session:
        async with request_agent(
            session, cluster, query, token, with_version
        ) as response:
            if json:
                try:
                    return jsonify(await response.json()), response.status
                except aiohttp.client_exceptions.ContentTypeError as err:
                    msg = (
                        f"Unsupported Content-Type for agent {cluster} URL "
                        f"{err.request_info.url}: {err}"
                    )
                    logger.error(msg)
                    abort(500, msg)
            else:
                return Response(
                    await response.read(),
                    status=response.status,
                    mimetype=response.headers.get("content-type"),
                )


def proxy_agent(*args, **kwargs):
    """Launch asynchronous coroutine to request the agent."""
    return asyncio_run(async_proxy_agent(*args, **kwargs))


@check_jwt
@validate_cluster
def ping(cluster: str):
    return proxy_agent(cluster, "ping", request.token)


@check_jwt
@validate_cluster
def stats(cluster: str):
    return proxy_agent(cluster, "stats", request.token)


@check_jwt
@validate_cluster
def cache_stats(cluster: str):
    return proxy_agent(cluster, "cache/stats", request.token)


@check_jwt
@validate_cluster
def cache_reset(cluster: str):
    return proxy_agent(cluster, "cache/reset", request.token)


@check_jwt
@validate_cluster
def jobs(cluster: str):
    return proxy_agent(cluster, "jobs", request.token)


@check_jwt
@validate_cluster
def jobs_past(cluster: str):
    return proxy_agent(cluster, "jobs/past", request.token)


@check_jwt
@validate_cluster
def job(cluster: str, job: int):
    return proxy_agent(cluster, f"job/{job}", request.token)


@check_jwt
@validate_cluster
def job_cancel(cluster: str, job: int):
    return proxy_agent(cluster, f"job/{job}/cancel", request.token)


@check_jwt
@validate_cluster
def job_hold(cluster: str, job: int):
    return proxy_agent(cluster, f"job/{job}/hold", request.token)


@check_jwt
@validate_cluster
def job_release(cluster: str, job: int):
    return proxy_agent(cluster, f"job/{job}/release", request.token)


@check_jwt
@validate_cluster
def job_metrics(cluster: str, job: int):
    return proxy_agent(cluster, f"job/{job}/metrics", request.token)


@check_jwt
@validate_cluster
def job_metrics_summary(cluster: str, job: int):
    return proxy_agent(cluster, f"job/{job}/metrics/summary", request.token)


@check_jwt
@validate_cluster
def nodes(cluster: str):
    return proxy_agent(cluster, "nodes", request.token)


@check_jwt
@validate_cluster
def node(cluster: str, name: str):
    return proxy_agent(cluster, f"node/{name}", request.token)


@check_jwt
@validate_cluster
def partitions(cluster: str):
    return proxy_agent(cluster, "partitions", request.token)


@check_jwt
@validate_cluster
def qos(cluster: str):
    return proxy_agent(cluster, "qos", request.token)


@check_jwt
@validate_cluster
def reservations(cluster: str):
    return proxy_agent(cluster, "reservations", request.token)


@check_jwt
@validate_cluster
def accounts(cluster: str):
    return proxy_agent(cluster, "accounts", request.token)


@check_jwt
@validate_cluster
def diag(cluster: str):
    return proxy_agent(cluster, "diag", request.token)


@check_jwt
@validate_cluster
def associations(cluster: str):
    return proxy_agent(cluster, "associations", request.token)


@check_jwt
@validate_cluster
def metrics(cluster: str, metric: str):
    return proxy_agent(cluster, f"metrics/{metric}", request.token)


@check_jwt
@validate_cluster
def racksdb(cluster: str, query: str):
    return proxy_agent(
        cluster,
        f"racksdb/v{current_app.agents[cluster].racksdb.version}/{query}",
        request.token,
        json=False,
        with_version=False,
    )


def ui_config():
    config = {
        "API_SERVER": (
            current_app.settings.ui.host.geturl()
            if current_app.settings.ui.host is not None
            else f"http://localhost:{current_app.settings.service.port}"
        ),
        "AUTHENTICATION": current_app.settings.authentication.enabled,
        "RACKSDB_ROWS_LABELS": current_app.settings.ui.racksdb_rows_labels,
        "RACKSDB_RACKS_LABELS": current_app.settings.ui.racksdb_racks_labels,
        "VERSION": get_version(),
    }
    if current_app.settings.authentication.enabled:
        config["AUTHENTICATION_METHOD"] = current_app.settings.authentication.method
    # If UI is enabled, add branding configuration to the response.
    if current_app.frontend is not None:
        config.update(current_app.frontend.runtime_config(current_app.prefix))
    return jsonify(config)


def ui_files(name="index.html"):
    if (
        name in ["favicon.ico", "config.json"]
        or name.startswith("assets/")
        or name.startswith("logo/")
    ):
        return current_app.send_static_file(name)
    return current_app.send_static_file("index.html")

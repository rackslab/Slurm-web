# Copyright (c) 2023 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

from typing import Any, Callable, Dict, Optional, Tuple
import logging
import time

from ClusterShell.NodeSet import NodeSet, NodeSetParseError
from flask import Response, current_app, jsonify, abort, request
from rfl.web.tokens import rbac_action, check_jwt

from ..version import get_version
from ..errors import SlurmwebCacheError, SlurmwebMetricsDBError

from ..slurmrestd.errors import (
    SlurmrestdNotFoundError,
    SlurmrestdInvalidResponseError,
    SlurmrestConnectionError,
    SlurmrestdAuthenticationError,
    SlurmrestdInternalError,
)


logger = logging.getLogger(__name__)


def racksdb_get_version():
    """Get RacksDB version if available, or return 'N/A' if not installed."""
    try:
        from racksdb.version import get_version

        return get_version()
    except ModuleNotFoundError:
        return "N/A (not installed)"


def version():
    return Response(f"Slurm-web agent v{get_version()}\n", mimetype="text/plain")


def info():
    data = {
        "cluster": current_app.settings.service.cluster,
        "metrics": {
            "builtin": current_app.settings.metrics.enabled,
            "jobs": current_app.job_metrics is not None,
        },
        "cache": current_app.settings.cache.enabled,
        "racksdb": {
            "enabled": current_app.racksdb_active,
            "infrastructure": current_app.settings.racksdb.infrastructure,
            "version": racksdb_get_version(),
        },
        "slurmdbd": {
            "jobs_max_hours": current_app.settings.slurmdbd.jobs_max_hours,
        },
        "version": get_version(),
    }
    return jsonify(data)


@check_jwt
def permissions():
    roles, actions = current_app.policy.roles_actions(request.user)
    return jsonify(
        {
            "roles": list(roles),
            "actions": list(actions),
        }
    )


def handle_slurmrestd_errors(func):
    """Wrapper function to handle slurmrestd-related exceptions consistently.

    Handles all slurmrestd exceptions and converts them to appropriate HTTP
    error responses. Also handles SlurmwebCacheError for cache-related issues.
    """

    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except SlurmrestdNotFoundError as err:
            msg = f"URL not found on slurmrestd: {err}"
            logger.error(msg)
            abort(404, msg)
        except SlurmrestdInvalidResponseError as err:
            msg = f"Invalid response from slurmrestd: {err}"
            logger.error(msg)
            abort(500, msg)
        except SlurmrestConnectionError as err:
            msg = f"Unable to connect to slurmrestd: {err}"
            logger.error(msg)
            abort(500, msg)
        except SlurmrestdAuthenticationError as err:
            msg = f"Authentication error on slurmrestd: {err}"
            logger.error(msg)
            abort(401, msg)
        except SlurmrestdInternalError as err:
            msg = f"slurmrestd error: {err.description} ({err.source})"
            if err.error != -1:
                msg += f" [{err.message}/{err.error}]"
            logger.error(msg)
            abort(500, msg)
        except SlurmwebCacheError as err:
            msg = f"Cache error: {str(err)}"
            logger.error(msg)
            abort(500, msg)

    return wrapper


@handle_slurmrestd_errors
def ping():
    """Ping endpoint that discovers slurmrestd API version and returns it along with
    Slurm version information."""
    # Discover and save both API version and Slurm version
    _, slurm_version, api_version = current_app.slurmrestd.discover()

    return jsonify(
        {
            "versions": {
                "slurm": slurm_version,
                "api": api_version,
            },
        }
    )


@handle_slurmrestd_errors
def slurmrest(method: str, *args: Tuple[Any, ...]):
    return getattr(current_app.slurmrestd, method)(*args)


@rbac_action("stats-view")
def stats():
    total = 0
    running = 0

    for job in current_app.slurmrestd.jobs():
        total += 1
        if "RUNNING" in job["job_state"]:
            running += 1

    nodes = 0
    cores = 0
    memory = 0
    gpus = 0
    for node in slurmrest("nodes"):
        nodes += 1
        cores += node["cpus"]
        memory += node["real_memory"]
        gpus += current_app.slurmrestd.node_gres_extract_gpus(node["gres"])
    return jsonify(
        {
            "resources": {
                "nodes": nodes,
                "cores": cores,
                "memory": memory,
                "gpus": gpus,
            },
            "jobs": {"running": running, "total": total},
        }
    )


def jobs_actions_scope(
    user_key: str, resource: str, verb: str
) -> Optional[Callable[[Dict[str, Any]], bool]]:
    """Return a predicate function to select the jobs on which the user is allowed
    to perform the given verb on the given resource: all jobs with broad action
    {resource}-{verb}, own jobs with action {resource}-own-{verb} and jobs of
    coordinated accounts with action {resource}-coord-{verb}. Return None if the
    user is not allowed to perform the action on any job.
    """
    broad, own, coord = (
        f"{resource}-{verb}",
        f"{resource}-own-{verb}",
        f"{resource}-coord-{verb}",
    )
    user = request.user
    policy = current_app.policy
    if policy.allowed_user_action(user, broad):
        # Broad action gives access to all jobs: return a predicate that accepts any
        # job, so that views select jobs the same way whatever the user permissions.
        return lambda job: True
    allow_own = policy.allowed_user_action(user, own)
    allow_coord = policy.allowed_user_action(user, coord)
    if not allow_own and not allow_coord:
        # Without broad, own nor coord action, the user is not allowed to view any
        # job: return None so that views respond with HTTP/403 error.
        return None
    login = user.login.lower()
    accounts = slurmrest("coordinated_accounts", login) if allow_coord else set()

    def allowed(job: Dict[str, Any]) -> bool:
        # With own action, the user can view its own jobs, ie. when the user login
        # is found in the job field named user_key, compared case-insensitively.
        if allow_own and (job.get(user_key) or "").lower() == login:
            return True
        # With coord action, the user can view the jobs submitted under the
        # accounts it coordinates, including their sub-accounts. The account is
        # taken from the job account field, or from its association as a fallback.
        # Without coord action, the set of accounts is empty and the job is not
        # selected.
        account = job.get("account") or (job.get("association") or {}).get("account")
        return (account or "").lower() in accounts

    return allowed


def jobs_scope(
    user_key: str, past: bool = False
) -> Optional[Callable[[Dict[str, Any]], bool]]:
    """Return a predicate function to select the jobs the user is allowed to view:
    all jobs with broad action, own jobs with own action and jobs of coordinated
    accounts with coord action. Actions on past jobs are checked when past is True,
    actions on active jobs otherwise. Return None if the user is not allowed to view
    any job.
    """
    if past:
        return jobs_actions_scope(user_key, "jobs-past", "view")
    return jobs_actions_scope(user_key, "jobs", "view")


@check_jwt
def jobs():
    allowed = jobs_scope("user_name")
    if allowed is None:
        abort(403, "User is not allowed to view jobs")
    node = request.args.get("node")
    if node:
        jobs_list = slurmrest("jobs_by_node", node)
    else:
        jobs_list = slurmrest("jobs_current")
    jobs_list = [job for job in jobs_list if allowed(job)]
    return jsonify(jobs_list)


@check_jwt
def job(job: int):
    allowed = jobs_scope("user")
    if allowed is None:
        abort(403, "User is not allowed to view jobs")
    job_data = slurmrest("job", job)
    if not allowed(job_data):
        abort(404, "Job not found")
    return jsonify(job_data)


# Map job control operations to the verb of the policy actions required to perform
# them and the participle reported in logs.
JOB_CONTROL_OPERATIONS = {
    "cancel": ("cancel", "cancelled"),
    "hold": ("hold", "held"),
    "release": ("hold", "released"),
}


@handle_slurmrestd_errors
def job_control(job: int, operation: str):
    """Perform control operation on job, after checking the user is allowed to
    perform the operation on this job."""
    verb, participle = JOB_CONTROL_OPERATIONS[operation]
    control_allowed = jobs_actions_scope("user", "jobs", verb)
    if control_allowed is None:
        abort(403, f"User is not allowed to {operation} jobs")
    job_data = slurmrest("job", job)
    if not control_allowed(job_data):
        abort(403, f"User is not allowed to {operation} job {job}")
    try:
        # Call slurmrestd directly instead of slurmrest(), which responds with
        # HTTP/500 to SlurmrestdInternalError before it can be handled here. Other
        # slurmrestd errors are handled by the decorator of this function.
        getattr(current_app.slurmrestd, f"job_{operation}")(job)
    except SlurmrestdInternalError as err:
        # Errors reported by Slurm on job modifications are generally due to the
        # current state of the job (eg. already terminated, not pending), report
        # them as client errors with Slurm error description.
        logger.warning(
            "User %s unable to %s job %d: %s",
            request.user.login,
            operation,
            job,
            err.description,
        )
        abort(400, f"Unable to {operation} job {job}: {err.description}")
    logger.info("Job %d %s by user %s", job, participle, request.user.login)
    return jsonify({"job_id": job, "operation": operation})


@check_jwt
def job_cancel(job: int):
    return job_control(job, "cancel")


@check_jwt
def job_hold(job: int):
    return job_control(job, "hold")


@check_jwt
def job_release(job: int):
    return job_control(job, "release")


def job_metrics_check(job: int) -> Optional[int]:
    """Check jobs metrics are enabled and the user is permitted to view jobs
    metrics. Return the run of requeued job given in optional run query
    parameter."""
    if current_app.job_metrics is None:
        error = "Jobs metrics are disabled, unable to query values"
        logger.warning(error)
        abort(501, error)

    # Jobs metrics require a dedicated permission, in addition to the permission to
    # view the job checked below.
    if not current_app.policy.allowed_user_action(request.user, "jobs-metrics-view"):
        logger.warning(
            "Unauthorized access from user %s to job %s metrics (missing permission "
            "on jobs-metrics-view)",
            request.user,
            job,
        )
        abort(403, "Access to jobs metrics not permitted")

    # Parse optional run of requeued job query parameter.
    run = request.args.get("run")
    if run is not None:
        try:
            run = int(run)
        except ValueError:
            abort(400, f"Invalid run parameter {run}")
    return run


def job_metrics_run(
    job: int, run: Optional[int]
) -> Optional[Tuple[Dict[str, Any], int, int]]:
    """Check the user is permitted to view the given job and select the given run
    of requeued job (latest run when None). Return the job data of the selected
    run with its start and end timestamps (seconds), up to now for running jobs,
    or None when the run is not started yet."""
    allowed = jobs_scope("user")
    if allowed is None:
        abort(403, "User is not allowed to view jobs")
    job_data = slurmrest("job", job)
    if not allowed(job_data):
        abort(404, "Job not found")

    # Select the run of requeued job given in run parameter, as the 1-based index of
    # all runs sorted by submission time. The latest run is selected by default.
    if run is not None:
        runs = job_data.get("previous_runs", []) + [job_data]
        if run < 1 or run > len(runs):
            abort(404, f"Run {run} of job {job} not found")
        job_data = runs[run - 1]

    # Select time range of the job. Return None if the job is not started yet. For
    # running jobs, the end time is either 0 or the expected end time in the
    # future, then the range ends now.
    times = job_data.get("time") or {}
    start = times.get("start") or 0
    end = times.get("end") or 0
    now = int(time.time())
    if not start or start > now:
        return None
    if not end or end > now:
        end = now
    return job_data, start, end


@check_jwt
def job_metrics(job: int):
    run = job_metrics_check(job)

    # Parse optional query parameters: detail per node and per GPU, and requested
    # time range in timestamps (seconds).
    detail = request.args.get("detail", "false").lower()
    if detail not in ("true", "false"):
        abort(400, f"Invalid detail parameter {detail}")
    detail = detail == "true"
    requested = {}
    for parameter in ("start", "end"):
        value = request.args.get(parameter)
        if value is None:
            continue
        try:
            requested[parameter] = int(value)
        except ValueError:
            abort(400, f"Invalid {parameter} parameter {value}")

    # Return an empty set of metrics if the job is not started yet.
    selected = job_metrics_run(job, run)
    if selected is None:
        return jsonify({})
    job_data, start, end = selected

    # Restrict the time range to the requested range, within the job time range.
    start = max(start, requested.get("start", start))
    end = min(end, requested.get("end", end))
    if start >= end:
        return jsonify({})

    # Expand the nodes allocated to the job run, to report detailed metrics with
    # Slurm node names. Unparsable nodesets are ignored.
    try:
        nodes = set(NodeSet(job_data.get("nodes") or ""))
    except NodeSetParseError:
        nodes = set()

    try:
        return jsonify(current_app.job_metrics.request(job, start, end, detail, nodes))
    except SlurmwebMetricsDBError as err:
        logger.warning(str(err))
        abort(500, str(err))


@check_jwt
def job_metrics_summary(job: int):
    """Return summary of resources usage by the job, or by the run of requeued job
    selected with run query parameter, over its whole lifetime (up to now for
    running jobs). Response is an object with cpu, memory_peak, memory_average,
    gpu, gpu_memory_peak and gpu_memory_average keys, whose values are percentages
    of resources allocated to the job, or null when no data is available. Response
    is an empty object when the job is not started yet."""
    run = job_metrics_check(job)
    selected = job_metrics_run(job, run)
    if selected is None:
        return jsonify({})
    _, start, end = selected
    if start >= end:
        return jsonify({})
    try:
        return jsonify(current_app.job_metrics.summary(job, start, end))
    except SlurmwebMetricsDBError as err:
        logger.warning(str(err))
        abort(500, str(err))


@check_jwt
def jobs_past():
    allowed = jobs_scope("user", past=True)
    if allowed is None:
        abort(403, "User is not allowed to view past jobs")
    settings = current_app.settings.slurmdbd
    if "hours" not in request.args:
        abort(400, "Missing hours query parameter")
    try:
        hours = int(request.args.get("hours"))
    except (TypeError, ValueError):
        abort(400, "Invalid hours query parameter")
    hours = max(1, min(hours, settings.jobs_max_hours))
    # Always fetch all past jobs from slurmrestd (shared cache); own/coord filters
    # are applied here so restricted users never receive other users' jobs.
    jobs_list = slurmrest("jobs_past", hours)
    jobs_list = [job for job in jobs_list if allowed(job)]
    return jsonify(jobs_list)


@rbac_action("nodes-view")
def nodes():
    return jsonify(slurmrest("nodes"))


@rbac_action("nodes-view")
def node(name: str):
    return jsonify(slurmrest("node", name))


@rbac_action("partitions-view")
def partitions():
    return jsonify(slurmrest("partitions"))


@rbac_action("qos-view")
def qos():
    return jsonify(slurmrest("qos"))


@rbac_action("reservations-view")
def reservations():
    return jsonify(slurmrest("reservations"))


@rbac_action("accounts-view")
def accounts():
    return jsonify(slurmrest("accounts"))


@rbac_action("associations-view")
def associations():
    return jsonify(slurmrest("associations"))


@rbac_action("diag-view")
def diag():
    return jsonify(slurmrest("diag"))


@rbac_action("cache-view")
def cache_stats():
    if current_app.cache is None:
        error = "Cache service is disabled, unable to query cache statistics"
        logger.warning(error)
        abort(501, error)
    (cache_hits, cache_misses, total_hits, total_misses) = current_app.cache.metrics()
    return jsonify(
        {
            "hit": {"keys": cache_hits, "total": total_hits},
            "miss": {"keys": cache_misses, "total": total_misses},
        }
    )


@rbac_action("cache-reset")
def cache_reset():
    if current_app.cache is None:
        error = "Cache service is disabled, unable to reset cache"
        logger.warning(error)
        abort(501, error)

    # Reset values in caching service
    current_app.cache.reset()

    # Return fresh values right after reset
    (cache_hits, cache_misses, total_hits, total_misses) = current_app.cache.metrics()
    return jsonify(
        {
            "hit": {"keys": cache_hits, "total": total_hits},
            "miss": {"keys": cache_misses, "total": total_misses},
        }
    )


@check_jwt
def metrics(metric):
    if current_app.metrics_db is None:
        error = "Metrics are disabled, unable to query values"
        logger.warning(error)
        abort(501, error)

    # Dictionnary of metrics and required policy actions associations
    metrics_policy_actions = {
        "nodes": "nodes-view",
        "cores": "nodes-view",
        "gpus": "nodes-view",
        "jobs": "jobs-view",
        "cache": "cache-view",
    }

    # Check metric is supported or send HTTP/404
    if metric not in metrics_policy_actions.keys():
        abort(404, f"Metric {metric} not found")

    # Check permission to request metric or send HTTP/403
    action = metrics_policy_actions[metric]
    if not current_app.policy.allowed_user_action(request.user, action):
        logger.warning(
            "Unauthorized access from user %s to %s metric (missing permission on %s)",
            request.user,
            metric,
            action,
        )
        abort(403, f"Access to {metric} metric not permitted")

    # Send metrics from DB

    try:
        return jsonify(
            current_app.metrics_db.request(metric, request.args.get("range", "hour"))
        )
    except SlurmwebMetricsDBError as err:
        logger.warning(str(err))
        abort(500, str(err))

# Copyright (c) 2026 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

"""Idempotent preparation of development clusters state before recording
screenshots data (reservations, nodes states, QOS), with checks of the jobs
load."""

from __future__ import annotations

import collections
import functools
import logging
import shlex

from crawler.lib import (
    CrawlerError,
    DevelopmentHostCluster,
    development_cluster,
    development_tmp_dir,
)
from fhpc import cluster_status, run_firehpc

logger = logging.getLogger(__name__)

CLUSTERS = ["nova", "zenith", "titan"]
LOADED_CLUSTERS = ["nova", "zenith", "titan"]


@functools.lru_cache(maxsize=None)
def slurmrestd(cluster: str) -> DevelopmentHostCluster:
    """Cluster reached through slurmrestd with the settings of its agent in the
    running development environment."""
    return development_cluster(cluster, development_tmp_dir())


def admin_run(cluster: str, *cmd: str, check: bool = True) -> tuple[int, str]:
    """Run command on admin node of the cluster, return exit code and output."""
    rc, stdout, stderr = run_firehpc("ssh", f"admin.{cluster}", "--", *cmd)
    if check and rc:
        raise RuntimeError(
            f"Command {shlex.join(cmd)} failed on {cluster} ({rc}): {stderr.strip()}"
        )
    return rc, stdout


def reservation_training(cluster: str) -> None:
    """Reservation for biology users, displayed in reservations pages. It starts
    one day later, so it does not block jobs of the clusters load. It is
    created again on each preparation, to remain in the future."""
    rc, _ = admin_run(
        cluster, "scontrol", "show", "reservation", "training", check=False
    )
    if rc == 0:
        admin_run(cluster, "scontrol", "delete", "reservation=training")
    biology = cluster_status(cluster)["groups"][2]["members"][:2]
    admin_run(
        cluster,
        "scontrol",
        "create",
        "reservation",
        "Reservation=training",
        "StartTime=now+1days",
        "Duration=2-07:00:00",
        f"Users={','.join(biology)}",
        "Accounts=biology",
        "Nodes=cn[1-4]",
        "Flags=FLEX,IGNORE_JOBS",
    )
    logger.info("Reservation training created on %s, starting tomorrow", cluster)


def qos_fulltest(cluster: str) -> None:
    """QOS with many limits, displayed in QOS page."""
    _, stdout = admin_run(
        cluster, "sacctmgr", "--noheader", "--parsable2", "show", "qos", "fulltest"
    )
    if stdout.strip():
        logger.info("QOS fulltest already exists on %s", cluster)
        return
    admin_run(
        cluster,
        "sacctmgr",
        "--immediate",
        "create",
        "qos",
        "fulltest",
        "Flags=OverPartQOS",
        "GrpTRES=node=50",
        "GrpJobs=60",
        "MaxTRES=cpu=48",
        "MaxWall=8:00:00",
        "MaxTRESPU=cpu=10,mem=5",
        "MaxTRESPA=cpu=15,mem=10",
        "MaxJobsPU=10",
        "MaxSubmitJobsPU=20",
        "MaxSubmitJobsPA=30",
        "Priority=100",
    )
    logger.info("QOS fulltest created on %s", cluster)


def account_limits(cluster: str) -> None:
    """Limits on acoustic account, displayed in account page. The total wall time
    limit is a cumulative usage limit: it is large enough not to block jobs of
    the clusters load."""
    rc, _ = admin_run(
        cluster,
        "sacctmgr",
        "--immediate",
        "modify",
        "account",
        "acoustic",
        "set",
        "GrpJobs=10",
        "GrpSubmitJobs=5",
        "MaxJobs=30",
        "MaxSubmitJobs=8",
        "GrpTRES=cpu=300",
        "MaxTRES=cpu=150",
        "MaxTRESPerNode=cpu=32",
        "GrpWall=30-00:00:00",
        "MaxWall=08:00:00",
        check=False,
    )
    # sacctmgr exits with code 1 when limits are already set.
    logger.info(
        "Limits %s on account acoustic on %s",
        "set" if rc == 0 else "already set",
        cluster,
    )


MULTINODE_JOB = "cfd_openfoam_multinode"
# Jobs submitted through slurmrestd only get the environment given in request,
# without PATH: it is set for the commands launched by srun on nodes.
MULTINODE_JOB_SCRIPT = """#!/bin/bash
export PATH=/usr/local/bin:/usr/bin:/bin
srun sleep 3600
"""
# Delay to wait for the multi-nodes job to start, in seconds
MULTINODE_JOB_START_TIMEOUT = 120


def job_pending_reason(rest: DevelopmentHostCluster, job_id: int) -> str:
    job = rest.query_slurmrestd_json(f"/slurm/v{rest.api}/job/{job_id}")["jobs"][0]
    return job.get("state_reason", "unknown")


def multinode_job(cluster: str) -> None:
    """Job running on 2 nodes for an hour, displayed in job metrics per node, as
    jobs of the clusters load run on their first node only. A warning is
    emitted when it does not start, with its pending reason."""
    rest = slurmrestd(cluster)
    jobs = rest.query_slurmrestd_json(f"/slurm/v{rest.api}/jobs")["jobs"]
    active = [
        job
        for job in jobs
        if job["name"] == MULTINODE_JOB
        and {"RUNNING", "PENDING"} & set(job["job_state"])
    ]
    if active:
        job_id = active[0]["job_id"]
        logger.info("Multi-nodes job %s already submitted on %s", job_id, cluster)
    else:
        user = cluster_status(cluster)["groups"][2]["members"][0]
        job_id = rest.submit(
            user,
            {
                "name": MULTINODE_JOB,
                "partition": "normal",
                "minimum_nodes": 2,
                "maximum_nodes": 2,
                "standard_output": "/dev/null",
            },
            timelimit=90,
            wait_running=False,
            script=MULTINODE_JOB_SCRIPT,
        )
        logger.info("Multi-nodes job %s submitted by %s on %s", job_id, user, cluster)
    try:
        rest.wait_for_job_state(
            job_id,
            {"RUNNING"},
            timeout_sec=MULTINODE_JOB_START_TIMEOUT,
            abort_states=("FAILED", "TIMEOUT", "CANCELLED", "COMPLETED"),
        )
    except CrawlerError as err:
        logger.warning(
            "Multi-nodes job %s on %s is not running (%s, reason: %s)",
            job_id,
            cluster,
            err,
            job_pending_reason(rest, job_id),
        )


ACTIONS = {
    "nova": [qos_fulltest, account_limits, multinode_job],
    "zenith": [reservation_training],
}


# Range of allocated nodes in titan batch partition for racks diagrams with free,
# mixed and allocated nodes.
TITAN_ALLOCATED_NODES = (250, 420)
# Maximum ratio of pending jobs blocked by QOS or associations limits, above
# which jobs lists are not representative of busy clusters.
BLOCKED_JOBS_RATIO = 0.5
# Partitions with running jobs required by scenes (ex: job metrics on GPU)
RUNNING_PARTITIONS = {"nova": ["gpu"]}


def blocked_by_limits(job: dict) -> bool:
    """Return True if the pending job is blocked by QOS or association limits
    (ex: QOSMaxCpuPerUserLimit, AssocGrpWallLimit)."""
    reason = job.get("state_reason", "")
    return reason.startswith(("QOS", "Assoc")) and reason.endswith("Limit")


def check_jobs(cluster: str) -> bool:
    """Check the cluster has running and pending jobs, mostly not blocked by
    limits, and running jobs in partitions required by scenes."""
    rest = slurmrestd(cluster)
    jobs = rest.query_slurmrestd_json(f"/slurm/v{rest.api}/jobs")["jobs"]
    running = [job for job in jobs if "RUNNING" in job["job_state"]]
    pending = [job for job in jobs if "PENDING" in job["job_state"]]
    if not running and not pending:
        logger.warning(
            "No job in %s queue: run `firehpc load %s --time-off-factor 1` about "
            "30 minutes before recording, so clusters have running, pending and "
            "terminated jobs",
            cluster,
            " ".join(LOADED_CLUSTERS),
        )
        return False
    logger.info(
        "%d running and %d pending jobs on %s", len(running), len(pending), cluster
    )
    ok = True
    if not running or not pending:
        logger.warning(
            "No %s job on %s: jobs lists are not representative",
            "running" if not running else "pending",
            cluster,
        )
        ok = False
    blocked = [job for job in pending if blocked_by_limits(job)]
    if pending and len(blocked) / len(pending) > BLOCKED_JOBS_RATIO:
        reasons = collections.Counter(job["state_reason"] for job in blocked)
        logger.warning(
            "%d of %d pending jobs on %s are blocked by limits (%s): raise these "
            "limits in FireHPC configuration or on the cluster",
            len(blocked),
            len(pending),
            cluster,
            ", ".join(f"{reason}: {count}" for reason, count in reasons.most_common(3)),
        )
        ok = False
    for partition in RUNNING_PARTITIONS.get(cluster, []):
        if not any(partition in job["partition"].split(",") for job in running):
            logger.warning("No running job in %s partition on %s", partition, cluster)
            ok = False
    return ok


def check_titan_nodes() -> bool:
    """Check titan batch partition is partially allocated."""
    rest = slurmrestd("titan")
    nodes = rest.query_slurmrestd_json(f"/slurm/v{rest.api}/nodes")["nodes"]
    batch = [node for node in nodes if "batch" in node["partitions"]]
    allocated = [node for node in batch if {"ALLOCATED", "MIXED"} & set(node["state"])]
    low, high = TITAN_ALLOCATED_NODES
    if not low <= len(allocated) <= high:
        logger.warning(
            "%d of %d nodes allocated in titan batch partition, racks diagrams "
            "look best with %d to %d allocated nodes: %s",
            len(allocated),
            len(batch),
            low,
            high,
            "wait for the load to increase"
            if len(allocated) < low
            else "cancel some large jobs",
        )
        return False
    logger.info(
        "%d of %d nodes allocated in titan batch partition",
        len(allocated),
        len(batch),
    )
    return True


def check_load(cluster: str) -> bool:
    ok = check_jobs(cluster)
    if cluster == "titan":
        ok = check_titan_nodes() and ok
    return ok


def prepare(clusters: list[str]) -> bool:
    """Prepare clusters, return False if a check failed."""
    ok = True
    for cluster in clusters:
        for action in ACTIONS.get(cluster, []):
            action(cluster)
        if cluster in LOADED_CLUSTERS:
            ok = check_load(cluster) and ok
    return ok

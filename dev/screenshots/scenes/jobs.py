# Copyright (c) 2026 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

"""Jobs scenes."""

from shots.patches import json_patch, trim
from shots.registry import scene
from shots.shot import Shot

# Order of job states in badges screenshot, with the page listing them.
BADGES = [
    ("jobs", "running"),
    ("jobs/past", "failed"),
    ("jobs", "pending"),
    ("jobs/past", "timeout"),
    ("jobs/past", "cancelled"),
    ("jobs/past", "completed"),
]


# Terminated jobs kept in dataset: most recent jobs, most recent job of each
# state and most recent jobs with multiple GPUs (see job_metrics scenes).
RECENT_TERMINATED_JOBS = 50
MULTI_GPUS_JOBS = 10
MULTI_GPUS = 3


def job_gpus(job: dict) -> int:
    return sum(
        tres["count"]
        for tres in job.get("tres", {}).get("allocated", [])
        if tres["type"] == "gres" and tres["name"].startswith("gpu")
    )


def keep_useful_terminated_jobs(jobs: list[dict]) -> list[dict]:
    """Keep the terminated jobs displayed by scenes, out of the hundreds of jobs
    terminated in the time window."""
    recent = sorted(jobs, key=lambda job: job["time"]["end"], reverse=True)
    kept = {job["job_id"] for job in recent[:RECENT_TERMINATED_JOBS]}
    states = set()
    for job in recent:
        state = tuple(job["state"]["current"])
        if state not in states:
            states.add(state)
            kept.add(job["job_id"])
    kept.update(
        [job["job_id"] for job in recent if job_gpus(job) >= MULTI_GPUS][
            :MULTI_GPUS_JOBS
        ]
    )
    return [job for job in jobs if job["job_id"] in kept]


trim(r"/api/agents/[^/]+/jobs/past", keep_useful_terminated_jobs)


def ensure_terminated_states(jobs: list[dict]) -> None:
    """Make sure terminated jobs in all states of the badges are present. Some
    states are rare with the development clusters load (ex: timeout) and would
    require a large window of terminated jobs. For each missing state, a
    completed job is set in this state, among those which ended first: they are
    last in the list sorted by end time, so they are not displayed as the
    completed job."""
    completed = sorted(
        (job for job in jobs if job["state"]["current"] == ["COMPLETED"]),
        key=lambda job: job["time"]["end"],
    )
    present = {state for job in jobs for state in job["state"]["current"]}
    for state in [state for page, state in BADGES if page == "jobs/past"]:
        if state.upper() not in present and completed:
            completed.pop(0)["state"]["current"] = [state.upper()]


@scene(
    "job_badges",
    patches=[json_patch(r"/api/agents/nova/jobs/past", ensure_terminated_states)],
)
def job_badges(shot: Shot) -> bytes:
    """One job row for each state. Active and terminated jobs are listed in
    different pages, rows are captured in jobs filtered by state and stacked.
    Terminated jobs are taken in the default time window of the page, to keep
    the dataset small."""
    rows = []
    for page, state in BADGES:
        shot.goto(f"/nova/{page}?states={state}")
        # Only identifier and state columns of the row are visible
        shot.hide("table tbody tr td:nth-child(n+3)")
        rows.append(
            shot.clip(
                "table tbody tr:first-child td:nth-child(-n+2)",
                size=(331, None),
                anchor="top-left",
            )
        )
    return shot.stack(rows)


@scene("jobs_laptop", viewport=(2108, 1352))
def jobs_laptop(shot: Shot) -> bytes:
    """Active jobs with state filters on a large screen, displayed in laptop
    of devices assembly."""
    shot.goto("/nova/jobs?states=running,pending&sort=id&order=desc")
    return shot.viewport()


def mix_job_states(jobs: list[dict]) -> None:
    """Set some of the latest running jobs pending, waiting for priority or
    resources. Pending jobs of development clusters are older jobs blocked by
    limits, while recent jobs are all running: in a jobs list sorted by
    identifier, states would not be mixed like in actual busy clusters."""
    latest = sorted(jobs, key=lambda job: job["job_id"], reverse=True)[:12]
    for index, job in enumerate(latest):
        if index % 3 == 2 and job["job_state"] == ["RUNNING"]:
            job["job_state"] = ["PENDING"]
            job["state_reason"] = "Priority" if index % 2 else "Resources"
            job["nodes"] = ""


@scene(
    "jobs_{scheme}",
    params={"scheme": ["light", "dark"]},
    viewport=(1280, 920),
    dark=lambda scheme: scheme == "dark",
    patches=[json_patch(r"/api/agents/nova/jobs", mix_job_states)],
)
def jobs(shot: Shot, scheme: str) -> bytes:
    """Active jobs in light and dark modes, with the same data and framing for
    the dark mode assembly."""
    shot.goto("/nova/jobs?states=running,pending&sort=id&order=desc")
    return shot.viewport()


@scene("jobs_filters", viewport=(1300, 800))
def jobs_filters(shot: Shot) -> bytes:
    """Active jobs filtered by state, name, users, accounts and QOS."""
    shot.goto(
        "/nova/jobs?states=running,pending&name=/m/&users=jlam,jsantos"
        "&accounts=biology,acoustic&qos=normal"
    )
    return shot.clip("main", size=(997, 562), anchor="top-left", offset=(8, 74))

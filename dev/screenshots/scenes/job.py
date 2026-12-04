# Copyright (c) 2026 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

"""Job page scenes.

Jobs are not selected by identifier, which change with each recording: the job
is opened by clicking the first row of the jobs list with some filters, so the
job comes from the dataset.
"""

from shots.patches import fake_job_metrics, fake_job_metrics_summary
from shots.prepare import MULTINODE_JOB
from shots.registry import scene
from shots.shot import Shot

# Running GPU jobs on the cluster with jobs metrics (CEEMS)
GPU_JOBS = "/nova/jobs?states=running&partitions=gpu"
# Jobs of development clusters load run a few minutes. Charts of metrics are
# displayed for a completed job with multiple GPUs, with metrics during its whole
# run, and for the multi-nodes job submitted by prepare command, as jobs of the
# load run on their first node only.
COMPLETED_GPU_JOBS = "/nova/jobs/past?states=completed&partitions=gpu"
MULTINODE_JOBS = f"/nova/jobs?states=running&name={MULTINODE_JOB}"
# Minimal number of GPUs of the job
MIN_GPUS = 3
# Jobs of development clusters load just sleep: metrics values are synthetic,
# and the summary of metrics is computed from these synthetic values.
METRICS = [fake_job_metrics("nova"), fake_job_metrics_summary("nova")]


def open_job(shot: Shot, jobs: str, min_gpus: int = 0) -> None:
    """Open the page of the first job of the given jobs list, with at least the
    given number of GPUs (read in the resources column)."""
    shot.goto(jobs)
    index = shot.page.evaluate(
        r"""(minGpus) => {
          const headers = [...document.querySelectorAll('table thead th')];
          const column = headers.findIndex((th) => th.innerText.trim() === 'Resources');
          const rows = [...document.querySelectorAll('table tbody tr')];
          return rows.findIndex((row) => {
            if (!minGpus) return true;
            // Resources cell: nodes, CPUs and GPUs (if any) counts
            const counts = row.cells[column].innerText.match(/\d+/g) || [];
            return counts.length >= 3 && parseInt(counts[2]) >= minGpus;
          });
        }""",
        min_gpus,
    )
    if index < 0:
        raise RuntimeError(f"No job with {min_gpus} GPUs in {jobs}")
    shot.click(f"table tbody tr:nth-child({index + 1}) a[href*='/job/']")


def open_metric(shot: Shot, metric: str) -> None:
    """Open the job metric chart in fullscreen view, from the job page."""
    chart = shot.page.locator(f"#job-metric-{metric}")
    shot.hover(chart)
    shot.click(chart.locator("[data-testid=job-metric-fullscreen]"))


@scene("job_status", viewport=(1280, 1042), patches=[fake_job_metrics_summary("nova")])
def job_status(shot: Shot) -> bytes:
    """Details and progress of a running GPU job."""
    open_job(shot, GPU_JOBS)
    return shot.viewport()


@scene("job_control", scale=2)
def job_control(shot: Shot) -> bytes:
    """Buttons to hold and cancel a pending job, with its state, at high pixel
    density to be displayed in a small region of the docs."""
    open_job(shot, "/nova/jobs?states=pending")
    return shot.clip(
        ["#job-hold-button", "#job-cancel-button", "#job-state-reason"],
        size=(225, 202),
    )


@scene("job_metrics", viewport=(1280, 1000), patches=METRICS)
def job_metrics(shot: Shot) -> bytes:
    """Resources usage charts of a job with multiple GPUs."""
    open_job(shot, COMPLETED_GPU_JOBS, MIN_GPUS)
    shot.scroll_to("h3:text-is('Resources usage')", offset=16)
    return shot.viewport()


@scene("job_metric_fullscreen", patches=METRICS)
def job_metric_fullscreen(shot: Shot) -> bytes:
    """GPU usage chart of a job in fullscreen view, with one series per GPU."""
    open_job(shot, COMPLETED_GPU_JOBS, MIN_GPUS)
    open_metric(shot, "gpu")
    shot.click("[data-testid=job-metric-settings-open]")
    shot.click("[data-testid=job-metric-display-detail]")
    shot.click("[data-testid=job-metric-settings-close]")
    return shot.viewport()


@scene("job_metric_options", patches=METRICS)
def job_metric_options(shot: Shot) -> bytes:
    """Settings pane of a job metric chart, with series per node and a time
    range narrowed to a part of the job, for a job on multiple nodes."""
    open_job(shot, MULTINODE_JOBS)
    open_metric(shot, "cpu")
    shot.click("[data-testid=job-metric-settings-open]")
    shot.click("[data-testid=job-metric-display-detail]")
    # Range starts one minute after the job start. The value does not depend on
    # the current time, so the request is the same when recording and rendering.
    start = shot.page.locator("[data-testid=job-metric-range-start]")
    start.fill("60")
    shot.settle()
    return shot.viewport()

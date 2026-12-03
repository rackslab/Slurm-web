# Copyright (c) 2026 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

"""Dashboard scenes."""

from shots.patches import fake_history, trim
from shots.registry import scene
from shots.shot import Shot

PERIOD = "day"
# Number of latest points of metrics histories kept in dataset
HISTORY_POINTS = 12


def keep_latest_points(data: dict) -> None:
    """Keep the latest points of metrics histories: older points are replaced
    by synthetic load (fake_history), which adds missing points to cover the
    period of charts."""
    for name, points in data.items():
        data[name] = points[-HISTORY_POINTS:]


trim(r"/api/agents/[^/]+/metrics/(nodes|cores|jobs)", keep_latest_points)


def history(cluster: str, keep: int | None = None) -> list:
    """Development clusters are loaded with jobs only a short time before
    recording, or with a steady load: the past of charts is filled with a
    synthetic load, except the recent actual load (or the given number of
    latest points)."""
    return [
        fake_history(cluster, metric, PERIOD, keep=keep)
        for metric in ("nodes", "cores", "jobs")
    ]


@scene(
    "dashboard_{scheme}",
    params={"scheme": ["light", "dark"]},
    viewport=(1280, 920),
    dark=lambda scheme: scheme == "dark",
    patches=history("titan"),
)
def dashboard(shot: Shot, scheme: str) -> bytes:
    """Dashboard of the large emulated cluster with a history of resources and
    jobs."""
    shot.goto("/titan/dashboard")
    shot.click(f"button:text-is('{PERIOD}')")
    return shot.viewport()


# Last hour of actual load on nova (10 minutes points)
@scene("dashboard_tablet", viewport=(1280, 820), patches=history("nova", keep=6))
def dashboard_tablet(shot: Shot) -> bytes:
    """Dashboard of a small cluster with GPU, displayed in tablet of devices
    assembly."""
    shot.goto("/nova/dashboard")
    shot.click(f"button:text-is('{PERIOD}')")
    return shot.viewport()


@scene("charts", viewport=(810, 1120), patches=history("titan"))
def charts(shot: Shot) -> bytes:
    """Resources and jobs charts of the dashboard on a narrow screen, scrolled to
    the charts. The header is hidden by the charts assembly."""
    shot.goto("/titan/dashboard")
    period = shot.page.locator(f"button:text-is('{PERIOD}')").first
    shot.click(period)
    shot.scroll_to(period, offset=8)
    return shot.viewport()

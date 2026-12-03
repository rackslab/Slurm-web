# Copyright (c) 2026 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

"""Scheduling statistics scenes."""

from __future__ import annotations

import json
from dataclasses import dataclass

from shots.dataset import SCOPE_GATEWAY, RequestKey
from shots.patches import Patch, Response
from shots.registry import scene
from shots.shot import Shot

DIAG = r"/api/agents/[^/]+/diag"


@dataclass
class ShorterLastCycle(Patch):
    """Shorten the last main scheduling cycle in the final poll of statistics,
    compared to the previous poll. Trends badges of recorded polls mostly show
    increases, displayed in red for cycles durations: the badge of the last
    cycle then shows an improvement, in green."""

    # Ratio of the last cycle duration to the one of the previous poll
    ratio: float = 2 / 3

    def apply(self, key: RequestKey, response: Response | None) -> Response | None:
        if response is None:
            return None
        polls = []
        for position in range(len(self.dataset.entries[key.id].files)):
            polls.append(json.loads(self.dataset.lookup(key, position)[1]))
        status, content_type, body = response
        data = json.loads(body)
        if len(polls) >= 2 and data["req_time"] == polls[-1]["req_time"]:
            data["schedule_cycle_last"] = int(
                polls[-2]["schedule_cycle_last"] * self.ratio
            )
        return status, content_type, json.dumps(data).encode()


@scene(
    "scheduling",
    # Trends badges compare successive polls of scheduling statistics: their
    # responses are recorded and replayed in sequence.
    sequences=[DIAG],
    patches=[ShorterLastCycle(SCOPE_GATEWAY, "GET", DIAG)],
)
def scheduling(shot: Shot) -> bytes:
    """Scheduling statistics with trends, and the help popover of a metric."""
    shot.goto("/nova/scheduling")
    # Wait for the third poll of statistics (every 30 seconds) to display
    # trends: the main scheduler runs about twice per minute, its statistics
    # may not change between two successive polls.
    shot.wait(62000)
    shot.scroll_to("#section-jobs", offset=16)
    shot.click(
        shot.page.locator("#section-main").get_by_role(
            "button", name="Help on Mean cycle"
        )
    )
    return shot.viewport()

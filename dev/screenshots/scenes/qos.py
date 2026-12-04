# Copyright (c) 2026 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

"""QOS scenes."""

from playwright.sync_api import Locator

from shots.registry import scene
from shots.shot import Shot

# QOS with many limits defined on development clusters
QOS = "study"


@scene("qos")
def qos(shot: Shot) -> bytes:
    """QOS and their limits."""
    shot.goto("/nova/qos")
    return shot.viewport()


def hover_help(shot: Shot) -> Locator:
    """Hover the maximum resources per account limit of the QOS, which reveals
    its help button, then hover this button with the mouse cursor. Return the
    help button."""
    shot.goto("/nova/qos")
    shot.scroll_to("table", offset=16)
    limit = (
        shot.page.locator("tbody tr", has_text=QOS)
        .locator("td:nth-child(4) dl > div", has_text="Max / Account")
        .first
    )
    shot.hover(limit.locator("dt"))
    button = limit.locator("button[id^=headlessui-popover-button]")
    shot.hover(button, cursor=True)
    return button


@scene("included_help")
def included_help(shot: Shot) -> bytes:
    """Help button revealed when hovering a QOS limit."""
    hover_help(shot)
    return shot.clip("table", size=(793, 518), anchor="top-left", offset=(0, -16))


@scene("help_popover")
def help_popover(shot: Shot) -> bytes:
    """Help popover of a QOS limit, opened with its help button."""
    button = hover_help(shot)
    shot.click(button, cursor=True)
    return shot.clip([button, "[id^=headlessui-popover-panel]"], size=(709, 382))

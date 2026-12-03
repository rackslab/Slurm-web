# Copyright (c) 2026 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

"""Accounts scenes."""

from shots.registry import scene
from shots.shot import Shot


@scene("accounts_tree", viewport=(1080, 810))
def accounts_tree(shot: Shot) -> bytes:
    """Tree of accounts, automatically expanded on first levels."""
    shot.goto("/titan/accounts")
    return shot.viewport()


@scene("account_page", viewport=(1080, 810))
def account_page(shot: Shot) -> bytes:
    """Account details with its limits, scrolled to the account title."""
    shot.goto("/nova/accounts/acoustic")
    shot.scroll_to(shot.page.get_by_text("Account acoustic", exact=True), offset=24)
    return shot.viewport()

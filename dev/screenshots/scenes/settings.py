# Copyright (c) 2026 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

"""Settings scenes."""

from shots.registry import scene
from shots.shot import Shot


@scene("perms", identity="restricted", viewport=(809, 800))
def perms(shot: Shot) -> bytes:
    """Account settings with permissions of a user allowed on some clusters
    only, on the whole page height."""
    # Permissions are displayed for clusters loaded by the clusters page.
    shot.goto("/clusters")
    shot.goto("/settings/account")
    return shot.full_page()

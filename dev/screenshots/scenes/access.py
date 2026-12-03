# Copyright (c) 2026 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

"""Login, branding, clusters and permissions scenes."""

from shots.identities import LOGGED_OUT
from shots.patches import (
    branding,
    config,
    fake_history,
    login_message,
    no_login_message,
)
from shots.registry import scene
from shots.shot import Shot

# Example of service message in docs/modules/conf/pages/messages.adoc
SERVICE_MESSAGE = """\
# _Welcome_ to **Big Corp** HPC Clusters!

Access is restricted to:

* *engineers*
* *researchers*

Login with your **enterprise login** and **password**.

Read [documentation](https://docs.bigcorp.com) to get more information.
"""


# Page displayed for each branding theme
THEMES_PAGES = {
    "default": "/titan/dashboard",
    "green": "/login",
    "orange": "/nova/jobs?states=running",
}


@scene(
    "theme_{theme}",
    params={"theme": list(THEMES_PAGES)},
    identity=lambda theme: LOGGED_OUT if THEMES_PAGES[theme] == "/login" else "admin",
    patches=lambda theme: (
        [no_login_message()]
        + (
            # Dashboard chart with the last hour of synthetic load
            [fake_history("titan", metric, "hour") for metric in ("nodes", "jobs")]
            if theme == "default"
            else [branding(theme)]
        )
    ),
)
def theme(shot: Shot, theme: str) -> bytes:
    """Default and development branding themes, on different pages."""
    shot.goto(THEMES_PAGES[theme])
    return shot.viewport()


@scene(
    "login_service_message",
    identity=LOGGED_OUT,
    viewport=(1280, 900),
    patches=[login_message(SERVICE_MESSAGE)],
)
def login_service_message(shot: Shot) -> bytes:
    """Login form with the service message example of the documentation."""
    shot.goto("/login")
    # Login card and service message
    return shot.clip("section > div > div", size=(1004, 804))


@scene("rbac", identity="restricted", viewport=(1270, 785))
def rbac(shot: Shot) -> bytes:
    """Clusters list of a user denied on some clusters."""
    shot.goto("/clusters")
    shot.hover(".cursor-not-allowed >> nth=-1", cursor=True)
    return shot.viewport()


@scene("cluster_change")
def cluster_change(shot: Shot) -> bytes:
    """Clusters menu opened from the breadcrumb."""
    shot.goto("/nova/resources")
    shot.click("[id^=headlessui-popover-button]")
    shot.hover(
        "[id^=headlessui-popover-panel] .group >> nth=2", at=(0.4, 0.5), cursor=True
    )
    return shot.clip("body", size=(800, 417), anchor="top-left")


@scene(
    "auth_{method}",
    params={"method": ["ldap", "oidc"]},
    identity=LOGGED_OUT,
    viewport=(1024, 768),
    patches=lambda method: (
        [no_login_message()]
        + ([config(AUTHENTICATION_METHOD="oidc")] if method == "oidc" else [])
    ),
)
def auth(shot: Shot, method: str) -> bytes:
    """Login page with LDAP password form, or OIDC single sign-on button."""
    shot.goto("/login")
    return shot.viewport()


@scene(
    "auth_phone",
    identity=LOGGED_OUT,
    viewport=(359, 753),
    mobile=True,
    patches=[no_login_message()],
)
def auth_phone(shot: Shot) -> bytes:
    """Login page on a smartphone."""
    shot.goto("/login")
    return shot.viewport()


@scene("clusters", viewport=(1261, 781))
def clusters(shot: Shot) -> bytes:
    """List of clusters available to the user."""
    shot.goto("/clusters")
    return shot.viewport()

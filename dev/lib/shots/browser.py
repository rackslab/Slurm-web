# Copyright (c) 2026 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

"""Pinned render environment: browser, context settings, session bootstrap and
routing of backend requests to the dataset (render) or to the live gateway with
recording (record)."""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from playwright.sync_api import BrowserContext, Route, sync_playwright

from . import patches as patching
from .dataset import SCOPE_GATEWAY, SCOPE_UI, Dataset, RequestKey, local_timezone
from .identities import LOGGED_OUT, Identity

if TYPE_CHECKING:
    from .registry import Scene

logger = logging.getLogger(__name__)

FONT = "Cantarell"
LOCALE = "en-GB"
# Chromium flags for WebGL with software rendering in headless mode (3D views)
CHROMIUM_ARGS = [
    "--use-angle=swiftshader",
    "--enable-unsafe-swiftshader",
    "--ignore-gpu-blocklist",
]
# Paths served by the frontend server but provided by the gateway
UI_DATA_PREFIXES = ("/config.json", "/logo/", "/favicon.ico")


FONT_STYLE_ID = "screenshots-font"
FONT_CSS = f"* {{ font-family: {FONT}, sans-serif !important; }}"


def check_font() -> None:
    """Fail if the font forced in screenshots is not installed on host."""
    if shutil.which("fc-list") is None:
        logger.warning("fc-list not found, unable to check font %s", FONT)
        return
    families = subprocess.run(
        ["fc-list", ":", "family"], capture_output=True, text=True, check=True
    ).stdout
    if FONT.lower() not in families.lower():
        raise RuntimeError(
            f"Font {FONT} is not installed, it is required for consistent "
            "screenshots (Debian/Ubuntu package fonts-cantarell)"
        )


@dataclass
class Tracker:
    """State of backend requests of a scene."""

    inflight: int = 0
    missing: list[RequestKey] = field(default_factory=list)
    # Set once the scene image is captured, so responses of polling requests
    # received afterwards are not recorded and the dataset matches the image.
    frozen: bool = False
    # Positions of replayed responses of requests in sequence, by key
    positions: dict[str, int] = field(default_factory=dict)


class Browser:
    def __init__(
        self,
        frontend: str,
        dataset: Dataset,
        record: bool,
        identities: dict[str, Identity],
        no_clip: bool = False,
        version: str | None = None,
    ):
        self.frontend = frontend.rstrip("/")
        self.no_clip = no_clip
        # Version displayed in the application, current project version by default
        self.version = version
        self.dataset = dataset
        self.record = record
        self.identities = identities
        self._playwright = None
        self._browser = None

    def __enter__(self) -> Browser:
        self._playwright = sync_playwright().start()
        self._browser = self._playwright.chromium.launch(args=CHROMIUM_ARGS)
        return self

    def __exit__(self, *exc) -> None:
        self._browser.close()
        self._playwright.stop()

    @property
    def api_server(self) -> str:
        return self.dataset.meta["api_server"].rstrip("/")

    def open(self, scene: Scene):
        """Open a browser context and page configured for the scene, return the
        Shot used by the scene function."""
        from .shot import Shot

        context = self._browser.new_context(
            viewport={"width": scene.viewport[0], "height": scene.viewport[1]},
            device_scale_factor=scene.scale,
            is_mobile=scene.mobile,
            has_touch=scene.mobile,
            color_scheme="dark" if scene.dark else "light",
            reduced_motion="reduce",
            locale=LOCALE,
            timezone_id=(
                local_timezone()
                if self.record
                else self.dataset.meta.get("timezone", "UTC")
            ),
        )
        tracker = Tracker()
        self._bootstrap(context, scene)
        self._route(context, scene, tracker)
        page = context.new_page()
        if not self.record:
            # Relative dates and charts time ranges are computed with the scene
            # recording time.
            page.clock.set_system_time(self.dataset.recorded_at(scene.name))
        return Shot(self, scene, context, page, tracker)

    def _bootstrap(self, context: BrowserContext, scene: Scene) -> None:
        """Force the font, open the identity session and set entries of the scene
        in local storage."""
        context.add_init_script(
            "document.addEventListener('DOMContentLoaded', () => {"
            "  const style = document.createElement('style');"
            f"  style.id = {json.dumps(FONT_STYLE_ID)};"
            f"  style.textContent = {json.dumps(FONT_CSS)};"
            "  document.head.appendChild(style);"
            "});"
        )
        storage = {key: json.dumps(value) for key, value in scene.storage.items()}
        if scene.identity != LOGGED_OUT:
            identity = self.identities[scene.identity]
            storage.update(
                {
                    "token": identity.token or "recorded-session",
                    "username": identity.login,
                    "fullname": identity.fullname,
                    "groups": json.dumps(identity.groups),
                }
            )
        if not storage:
            return
        context.add_init_script(
            f"if (window.location.origin === {json.dumps(self.frontend)}) {{"
            f"  for (const [key, value] of Object.entries({json.dumps(storage)})) {{"
            "    if (window.localStorage.getItem(key) === null) {"
            "      window.localStorage.setItem(key, value);"
            "    }"
            "  }"
            "}"
        )

    def _scope(self, url: str) -> str | None:
        if url.startswith(self.api_server + "/"):
            return SCOPE_GATEWAY
        if url.startswith(self.frontend + "/") and urlsplit(url).path.startswith(
            UI_DATA_PREFIXES
        ):
            return SCOPE_UI
        return None

    def _route(self, context: BrowserContext, scene: Scene, tracker: Tracker) -> None:
        scene_patches = patching.flatten(
            [patching.version(self.version), *scene.patches]
        )
        for patch in scene_patches:
            patch.bind(self.dataset)

        def handler(route: Route) -> None:
            request = route.request
            scope = self._scope(request.url)
            if request.method == "OPTIONS":
                route.fulfill(status=204, headers=self._cors_headers(scope))
                return
            key = RequestKey.build(
                scene.identity,
                scope,
                request.method,
                request.url,
                request.post_data_buffer,
            )
            tracker.inflight += 1
            try:
                response = None
                if not patching.provided(scene_patches, key):
                    response = self._response(route, scene, key, tracker)
                response = patching.apply(scene_patches, key, response)
                if response is None:
                    tracker.missing.append(key)
                    logger.warning("Request not in dataset: %s", key)
                    route.abort()
                    return
                status, content_type, body = response
                route.fulfill(
                    status=status,
                    headers={
                        "content-type": content_type,
                        **self._cors_headers(scope),
                    },
                    body=body,
                )
            except Exception as err:
                # Errors are expected when the context is closed with polling
                # requests in flight.
                logger.debug("Route of %s interrupted: %s", key, err)
            finally:
                tracker.inflight -= 1

        context.route(lambda url: self._scope(url) is not None, handler)

    def _cors_headers(self, scope: str) -> dict[str, str]:
        if scope != SCOPE_GATEWAY:
            return {}
        return {
            "access-control-allow-origin": self.frontend,
            "access-control-allow-headers": "*",
            "access-control-allow-methods": "GET, POST, OPTIONS",
        }

    def _response(
        self, route: Route, scene: Scene, key: RequestKey, tracker: Tracker
    ) -> patching.Response | None:
        sequenced = scene.sequenced(key.path)
        if self.record and not tracker.frozen and not sequenced:
            if self.dataset.reusable(key):
                self.dataset.use(scene.name, key)
                entry, body = self.dataset.lookup(key)
                return entry.status, entry.content_type, body
        if self.record and not tracker.frozen:
            response = route.fetch()
            body = response.body()
            content_type = response.headers.get("content-type", "")
            if response.ok:
                body = patching.trimmed(key, body)
            self.dataset.store(
                scene.name, key, response.status, content_type, body, sequenced
            )
            return response.status, content_type, body
        position = 0
        if sequenced:
            position = tracker.positions.get(key.id, 0)
            tracker.positions[key.id] = position + 1
        found = self.dataset.lookup(key, position)
        if found is None:
            return None
        entry, body = found
        return entry.status, entry.content_type, body

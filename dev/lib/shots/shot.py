# Copyright (c) 2026 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

"""Helper API given to scene functions to drive the page and capture images."""

from __future__ import annotations

import base64
import logging
import time
from urllib.parse import urlsplit
from typing import TYPE_CHECKING, Union

from playwright.sync_api import BrowserContext, Locator, Page

from . import cursors
from .browser import FONT_CSS, FONT_STYLE_ID

if TYPE_CHECKING:
    from .browser import Browser, Tracker
    from .registry import Scene

logger = logging.getLogger(__name__)

Target = Union[str, Locator, list]

# Routes of the frontend that are not related to a cluster
GLOBAL_ROUTES = {"", "login", "anonymous", "clusters", "signout", "settings", "tests"}

# Height of the sticky header of the application in pixels
HEADER_HEIGHT = 64

CURSOR_OVERLAY_ID = "screenshots-cursor-overlay"


class MissingData(RuntimeError):
    pass


class Shot:
    def __init__(
        self,
        browser: Browser,
        scene: Scene,
        context: BrowserContext,
        page: Page,
        tracker: Tracker,
    ):
        self.browser = browser
        self.scene = scene
        self.context = context
        self.page = page
        self.tracker = tracker
        self._pointer: tuple[float, float] | None = None
        self._cursor: str | None = None

    # Navigation

    def goto(self, path: str, settle: bool = True) -> None:
        """Open a frontend path, like a user navigating in the application.

        Before the first page of a cluster, the clusters page is loaded as after
        a login, to fill available clusters and their statistics as required by
        the router and some components. Once the application is loaded, pages
        are opened with its router, without reload, to keep its runtime state.
        """
        segment = path.lstrip("/").split("/")[0].split("?")[0]
        if segment not in GLOBAL_ROUTES and not self._cluster_available(segment):
            self._navigate("/clusters")
            self.page.wait_for_function(
                "(cluster) => JSON.parse(localStorage.getItem('availableClusters')"
                " || '[]').some((item) => item.name === cluster)",
                arg=segment,
            )
            self.settle(delay=0)
        self._pointer = None
        self._navigate(path)
        if settle:
            self.settle()

    def _navigate(self, path: str) -> None:
        # The page is reloaded when the application is not loaded yet, or when
        # only the query changes: components of the same route are then kept by
        # the router and may ignore the new query (ex: jobs filters). The router is
        # reached through the Vue application instance, as the frontend does not
        # expose it.
        current = urlsplit(self.page.url).path
        if not self._app_loaded() or current == urlsplit(path).path:
            self.page.goto(f"{self.browser.frontend}{path}")
            return
        self.page.evaluate(
            "(path) => document.querySelector('#app').__vue_app__"
            ".config.globalProperties.$router.push(path)",
            path,
        )
        self.page.wait_for_function(
            "(path) => window.location.pathname + window.location.search === path"
            " || window.location.pathname === path.split('?')[0]",
            arg=path,
        )

    def _app_loaded(self) -> bool:
        if not self.page.url.startswith(self.browser.frontend):
            return False
        return self.page.evaluate(
            "() => Boolean(document.querySelector('#app')?.__vue_app__)"
        )

    def wait(self, delay: int) -> None:
        """Wait the given delay (ms), for timers of the application to fire (ex:
        polling). When rendering, the clock of the page is set to the recording
        time and its timers only fire when the clock is advanced."""
        if self.browser.record:
            self.page.wait_for_timeout(delay)
        else:
            # Advance the clock by steps, letting the responses of requests
            # sent by fired timers arrive before the next step, as polling
            # requests schedule the next poll when they receive the response.
            step = 1000
            for _ in range(0, delay, step):
                self.page.clock.run_for(step)
                self.page.wait_for_timeout(20)
                while self.tracker.inflight:
                    self.page.wait_for_timeout(20)
        self.settle()

    def _cluster_available(self, cluster: str) -> bool:
        if not self.page.url.startswith(self.browser.frontend):
            return False
        return self.page.evaluate(
            "(cluster) => JSON.parse(localStorage.getItem('availableClusters')"
            " || '[]').some((item) => item.name === cluster)",
            cluster,
        )

    def settle(
        self, delay: int = 1000, quiet: float = 0.5, timeout: float = 30
    ) -> None:
        """Wait for backend requests to be completed, fonts to be loaded and
        loading placeholders to disappear, then wait the given delay (ms) for
        charts animations."""
        deadline = time.monotonic() + timeout
        quiet_since = None
        while True:
            self.page.wait_for_timeout(100)
            now = time.monotonic()
            if self.tracker.inflight:
                quiet_since = None
            elif quiet_since is None:
                quiet_since = now
            elif now - quiet_since >= quiet:
                break
            if now > deadline:
                raise TimeoutError(
                    f"Backend requests still in flight after {timeout} seconds"
                )
        self._force_font()
        self.page.evaluate("() => document.fonts.ready.then(() => true)")
        self.page.wait_for_function(
            "() => document.querySelector('.animate-pulse') === null",
            timeout=timeout * 1000,
        )
        self.page.wait_for_timeout(delay)

    def _force_font(self) -> None:
        """Force the font in all frames, including iframes created dynamically
        (ex: login service message) that may miss the init script."""
        for frame in self.page.frames:
            try:
                frame.evaluate(
                    "([id, css]) => { if (!document.getElementById(id)) {"
                    " const style = document.createElement('style');"
                    " style.id = id; style.textContent = css;"
                    " document.head.appendChild(style); } }",
                    [FONT_STYLE_ID, FONT_CSS],
                )
            except Exception as err:
                logger.debug("Unable to force font in frame %s: %s", frame.url, err)
        # Iframes sized by the frontend to their content (ex: login service
        # message) are resized to fit the content with the forced font.
        self.page.evaluate(
            "() => { for (const iframe of document.querySelectorAll('iframe')) {"
            "  const body = iframe.contentDocument?.body;"
            "  if (iframe.height && body) {"
            "    iframe.height = body.scrollHeight + 'px'; } } }"
        )

    # Interactions

    def locator(self, target: Target) -> Locator:
        if isinstance(target, str):
            return self.page.locator(target).first
        return target

    def hover(
        self,
        target: Target,
        at: tuple[float, float] = (0.5, 0.5),
        cursor: bool | str = False,
        settle: bool = True,
    ) -> None:
        """Move the mouse over the target, at the given position relative to its
        box. With cursor, a mouse cursor is drawn at this position in
        screenshots (shape detected from the page, or the given shape)."""
        box = self._box(self.locator(target))
        self._pointer = (
            box["x"] + box["width"] * at[0],
            box["y"] + box["height"] * at[1],
        )
        self.page.mouse.move(*self._pointer)
        self._cursor = self._cursor_mode(cursor)
        if settle:
            self.settle(delay=500)

    def click(
        self,
        target: Target,
        at: tuple[float, float] | None = None,
        cursor: bool | str = False,
        settle: bool = True,
    ) -> None:
        """Click on the target, at its center or the given relative position."""
        locator = self.locator(target)
        box = self._box(locator)
        position = at or (0.5, 0.5)
        self._pointer = (
            box["x"] + box["width"] * position[0],
            box["y"] + box["height"] * position[1],
        )
        self.page.mouse.click(*self._pointer)
        self._cursor = self._cursor_mode(cursor)
        if settle:
            self.settle()

    @staticmethod
    def _cursor_mode(cursor: bool | str) -> str | None:
        if cursor is True:
            return "auto"
        return cursor or None

    def hide(self, *selectors: str) -> None:
        """Hide elements matching the selectors, keeping the layout."""
        self.page.evaluate(
            "(selectors) => { for (const selector of selectors) {"
            "  for (const element of document.querySelectorAll(selector)) {"
            "    element.style.visibility = 'hidden';"
            "  } } }",
            list(selectors),
        )

    def hide_text(self, tag: str, text: str) -> None:
        """Hide elements of the given tag containing the given text."""
        self.page.evaluate(
            "([tag, text]) => { for (const element of"
            "  document.querySelectorAll(tag)) {"
            "    if (element.innerText.includes(text)) {"
            "      element.style.visibility = 'hidden';"
            "    } } }",
            [tag, text],
        )

    @staticmethod
    def _box(locator: Locator) -> dict:
        # Like a user, scroll to the element if it is out of the viewport
        # before interacting with it.
        locator.scroll_into_view_if_needed()
        box = locator.bounding_box()
        if box is None:
            raise RuntimeError(f"Element {locator} is not visible")
        return box

    # Capture

    def viewport(self) -> bytes:
        """Capture the whole viewport."""
        return self._capture()

    def full_page(self) -> bytes:
        """Capture the whole page, beyond the viewport height."""
        return self._capture(full_page=True)

    def scroll_to(
        self, target: Target, below_header: bool = True, offset: float = 0
    ) -> None:
        """Scroll the page so the target is at the top of the viewport, below
        the sticky header of the application by default, then shifted by
        offset pixels."""
        top = self._box(self.locator(target))["y"]
        header = HEADER_HEIGHT if below_header else 0
        self.page.evaluate(
            "(delta) => window.scrollBy(0, delta)", top - header - offset
        )
        self._pointer = None
        self.settle(delay=500)

    def clip(
        self,
        target: Target,
        size: tuple[float | None, float | None] | None = None,
        anchor: str = "center",
        offset: tuple[float, float] = (0, 0),
        padding: float = 0,
    ) -> bytes:
        """Capture a region around the union of the targets boxes.

        The region has the given size (default: union size) and is positioned on
        the union center, on its top-left corner, or centered on the pointer
        (anchor). It is then shifted by offset and enlarged by padding.
        """
        targets = target if isinstance(target, list) else [target]
        boxes = []
        for item in targets:
            if isinstance(item, str):
                locators = self.page.locator(item).all()
            else:
                locators = [item]
            boxes.extend(loc.bounding_box() for loc in locators)
        boxes = [box for box in boxes if box is not None]
        if not boxes:
            raise RuntimeError(f"No visible element for {target}")
        x0 = min(box["x"] for box in boxes)
        y0 = min(box["y"] for box in boxes)
        x1 = max(box["x"] + box["width"] for box in boxes)
        y1 = max(box["y"] + box["height"] for box in boxes)
        width, height = size or (None, None)
        width = x1 - x0 if width is None else width
        height = y1 - y0 if height is None else height
        if anchor == "center":
            x0, y0 = (x0 + x1 - width) / 2, (y0 + y1 - height) / 2
        elif anchor == "pointer":
            if self._pointer is None:
                raise RuntimeError("No pointer position to anchor region")
            x0, y0 = self._pointer[0] - width / 2, self._pointer[1] - height / 2
        elif anchor != "top-left":
            raise ValueError(f"Unsupported anchor {anchor}")
        x0, y0 = x0 + offset[0] - padding, y0 + offset[1] - padding
        return self._capture(
            clip={
                "x": max(0, x0),
                "y": max(0, y0),
                "width": width + 2 * padding,
                "height": height + 2 * padding,
            }
        )

    def _capture(self, **options) -> bytes:
        if self.browser.no_clip:
            options.pop("clip", None)
        self._show_cursor()
        try:
            return self.page.screenshot(animations="disabled", caret="hide", **options)
        finally:
            self._remove_cursor()

    def _show_cursor(self) -> None:
        if self._cursor is None or self._pointer is None:
            return
        shape = self._cursor
        if shape == "auto":
            shape = self.page.evaluate(
                "([x, y]) => { const element = document.elementFromPoint(x, y);"
                " return element ? getComputedStyle(element).cursor : 'default'; }",
                list(self._pointer),
            )
        cursor = cursors.load(shape, self.scene.scale)
        image = base64.b64encode(cursor.png).decode()
        # The image is placed on whole CSS pixels and displayed at its natural
        # size (image matching device scale factor), so it is not resampled.
        self.page.evaluate(
            "([id, src, x, y, size]) => { const img = document.createElement('img');"
            " img.id = id; img.src = src;"
            " img.style.cssText = `position: fixed; left: ${x}px; top: ${y}px;"
            " width: ${size}px; height: ${size}px;"
            " z-index: 2147483647; pointer-events: none;`;"
            " document.body.appendChild(img);"
            " return img.decode(); }",
            [
                CURSOR_OVERLAY_ID,
                f"data:image/png;base64,{image}",
                round(self._pointer[0] - cursor.hotspot[0]),
                round(self._pointer[1] - cursor.hotspot[1]),
                cursor.size,
            ],
        )

    def _remove_cursor(self) -> None:
        self.page.evaluate(
            "(id) => document.getElementById(id)?.remove()", CURSOR_OVERLAY_ID
        )

    def stack(self, images: list[bytes]) -> bytes:
        """Return the images stacked vertically, in a single image."""
        page = self.context.new_page()
        try:
            sources = [
                f"data:image/png;base64,{base64.b64encode(image).decode()}"
                for image in images
            ]
            page.set_content(
                '<body style="margin: 0"><div id="stack" '
                'style="display: inline-block"></div></body>'
            )
            page.evaluate(
                "async (sources) => { const stack = document.getElementById('stack');"
                " for (const src of sources) {"
                "  const img = document.createElement('img'); img.src = src;"
                "  img.style.display = 'block';"
                "  stack.appendChild(img); await img.decode();"
                "  img.style.width = `${img.naturalWidth / devicePixelRatio}px`; } }",
                sources,
            )
            return page.locator("#stack").screenshot()
        finally:
            page.close()

    # Lifecycle

    def check(self) -> None:
        if self.tracker.missing:
            raise MissingData(
                "Requests not in dataset (record the scene again):\n"
                + "\n".join(f"  {key}" for key in self.tracker.missing)
            )

    def close(self) -> None:
        try:
            self.context.unroute_all(behavior="ignoreErrors")
        finally:
            self.context.close()

# Copyright (c) 2026 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

"""Scenes registry: @scene decorator, variants expansion and discovery of
scene modules."""

from __future__ import annotations

import importlib.util
import itertools
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from . import SCENES_DIR

SCENES: dict[str, Scene] = {}


@dataclass
class Scene:
    """A screenshot to produce, assets/screenshots/raw/screenshot_<name>.png."""

    name: str
    fn: Callable[..., bytes]
    params: dict[str, Any] = field(default_factory=dict)
    identity: str = "admin"
    # Assemblies (assets/screenshots/assemblies/) stretch embedded screenshots to
    # fixed boxes (preserveAspectRatio="none"): when updating a scene, keep the
    # size of its image, or at least its aspect ratio.
    viewport: tuple[int, int] = (1280, 800)
    scale: float = 1
    mobile: bool = False
    dark: bool = False
    patches: list = field(default_factory=list)
    # Entries set in local storage of the frontend before the page is loaded
    # (ex: user settings), values are encoded in JSON.
    storage: dict[str, Any] = field(default_factory=dict)
    # Regular expressions of paths of polled requests whose successive
    # responses are recorded and replayed in sequence (ex: to display trends)
    sequences: list[str] = field(default_factory=list)

    def sequenced(self, path: str) -> bool:
        return any(re.fullmatch(pattern, path) for pattern in self.sequences)

    def run(self, shot) -> bytes:
        return self.fn(shot, **self.params)


def scene(name: str, params: dict[str, list] | None = None, **options) -> Callable:
    """Register a scene function, which receives a Shot and returns the image.

    With params, one scene is registered for each combination of parameters
    values. The name is then a format string (ex: "dashboard_{scheme}"), the
    parameters are given to the function as keyword arguments and options can be
    callables receiving the parameters (ex: dark=lambda scheme: scheme == "dark").
    """

    def decorator(fn: Callable) -> Callable:
        names = list((params or {}).keys())
        for values in itertools.product(*(params or {}).values()):
            bound = dict(zip(names, values))
            resolved = {
                option: value(**bound) if callable(value) else value
                for option, value in options.items()
            }
            item = Scene(name.format(**bound), fn, bound, **resolved)
            if item.name in SCENES:
                raise ValueError(f"Duplicate scene {item.name}")
            SCENES[item.name] = item
        return fn

    return decorator


def discover(directory: Path = SCENES_DIR) -> dict[str, Scene]:
    """Import all scene modules and return registered scenes."""
    for path in sorted(directory.glob("*.py")):
        module_name = f"screenshots_scenes_{path.stem}"
        if module_name in sys.modules:
            continue
        spec = importlib.util.spec_from_file_location(module_name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
    return SCENES

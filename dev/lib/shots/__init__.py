# Copyright (c) 2026 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

"""Framework to generate Slurm-web documentation screenshots.

Scenes (dev/screenshots/scenes/*.py) drive the frontend served by Vite in a
headless Chromium. Backend responses are recorded once from the development
environment into a dataset committed in dev/screenshots/dataset/, then
screenshots are rendered from this dataset without the gateway.
"""

from paths import DEV_ROOT, REPO_ROOT

SCREENSHOTS_DIR = DEV_ROOT / "screenshots"
SCENES_DIR = SCREENSHOTS_DIR / "scenes"
DATASET_DIR = SCREENSHOTS_DIR / "dataset"
FAILED_DIR = SCREENSHOTS_DIR / "failed"
REVIEW_FILE = SCREENSHOTS_DIR / "review.html"
ASSETS_DIR = REPO_ROOT / "assets"
RAW_DIR = ASSETS_DIR / "screenshots" / "raw"

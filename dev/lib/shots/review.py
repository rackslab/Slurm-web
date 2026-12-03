# Copyright (c) 2026 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

"""HTML report comparing raw screenshots of the working tree with HEAD."""

from __future__ import annotations

import base64
import html
import logging
import shutil
import struct
import subprocess
from pathlib import Path

from paths import REPO_ROOT

from . import RAW_DIR, REVIEW_FILE

logger = logging.getLogger(__name__)


def changed_screenshots() -> list[Path]:
    """Raw screenshots modified or added compared to HEAD."""
    relative = RAW_DIR.relative_to(REPO_ROOT)
    output = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all", "--", str(relative)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return sorted(REPO_ROOT / line[3:] for line in output.splitlines() if line[3:])


def head_version(path: Path) -> bytes | None:
    result = subprocess.run(
        ["git", "show", f"HEAD:{path.relative_to(REPO_ROOT)}"],
        cwd=REPO_ROOT,
        capture_output=True,
    )
    return result.stdout if result.returncode == 0 else None


def png_size(data: bytes) -> tuple[int, int]:
    return struct.unpack(">II", data[16:24])


def different_pixels(old: bytes, new: Path) -> str:
    if png_size(old) != png_size(new.read_bytes()):
        return "size changed"
    if shutil.which("compare") is None:
        return "?"
    result = subprocess.run(
        ["compare", "-metric", "AE", "png:-", str(new), "null:"],
        input=old,
        capture_output=True,
    )
    return result.stderr.decode().split()[0] if result.stderr else "?"


def image(data: bytes) -> str:
    width, height = png_size(data)
    return (
        f'<img src="data:image/png;base64,{base64.b64encode(data).decode()}">'
        f"<div>{width}×{height}</div>"
    )


def review() -> Path:
    rows = []
    for path in changed_screenshots():
        old = head_version(path)
        if not path.exists():
            rows.append(
                "<tr>"
                f"<th>{html.escape(path.name)}<br><small>deleted</small></th>"
                f"<td>{image(old) if old else '—'}</td><td>—</td>"
                "</tr>"
            )
            continue
        new = path.read_bytes()
        rows.append(
            "<tr>"
            f"<th>{html.escape(path.name)}<br><small>"
            f"{different_pixels(old, path) if old else 'new'} pixels differ"
            "</small></th>"
            f"<td>{image(old) if old else '—'}</td>"
            f"<td>{image(new)}</td>"
            "</tr>"
        )
    REVIEW_FILE.write_text(
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        "<title>Screenshots review</title><style>"
        "body { font-family: sans-serif; margin: 1em; }"
        "table { border-collapse: collapse; }"
        "th, td { border-bottom: 1px solid #ccc; padding: 1em; vertical-align: top;"
        " text-align: left; }"
        "img { max-width: 45vw; box-shadow: 0 0 4px #888; }"
        "</style></head><body>"
        f"<h1>{len(rows)} raw screenshots changed</h1>"
        "<table><tr><th></th><th>HEAD</th><th>Working tree</th></tr>"
        + "".join(rows)
        + "</table></body></html>"
    )
    logger.info("Review of %d screenshots written in %s", len(rows), REVIEW_FILE)
    return REVIEW_FILE

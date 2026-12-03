# Copyright (c) 2026 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

"""Command line interface of documentation screenshots tool."""

from __future__ import annotations

import argparse
import logging
import subprocess
import sys
from pathlib import Path

import requests
from rfl.build.projectversion import project_version
from rfl.log import setup_logger

from . import ASSETS_DIR, DATASET_DIR, FAILED_DIR, RAW_DIR
from . import cursors
from .browser import Browser, check_font
from .dataset import Dataset
from .identities import LOGGED_OUT, Identity, login
from .prepare import CLUSTERS, prepare
from .registry import Scene, discover
from .review import review

logger = logging.getLogger("docs-screenshots")


def select(scenes: dict[str, Scene], names: list[str]) -> list[Scene]:
    unknown = [name for name in names if name not in scenes]
    if unknown:
        raise SystemExit(
            f"Unknown scenes: {', '.join(unknown)} (available: {', '.join(scenes)})"
        )
    return [scenes[name] for name in (names or scenes)]


def run_scenes(
    browser: Browser,
    dataset: Dataset,
    scenes: list[Scene],
    output: Path | None,
    record: bool,
) -> list[str]:
    """Run scenes, write their screenshots in output directory (if defined) and
    return the names of failed scenes."""
    if output is not None:
        output.mkdir(parents=True, exist_ok=True)
    failures = []
    for scene in scenes:
        logger.info("%s scene %s", "Recording" if record else "Rendering", scene.name)
        if record:
            dataset.begin_scene(scene.name)
        shot = browser.open(scene)
        try:
            image = scene.run(shot)
            shot.tracker.frozen = True
            shot.check()
            if output is not None:
                path = output / f"screenshot_{scene.name}.png"
                path.write_bytes(image)
                logger.info("Screenshot saved in %s", path)
        except Exception as err:
            failures.append(scene.name)
            FAILED_DIR.mkdir(parents=True, exist_ok=True)
            failed = FAILED_DIR / f"{scene.name}.png"
            try:
                shot.page.screenshot(path=failed)
            except Exception:
                pass
            logger.error(
                "Scene %s failed on %s: %s (page saved in %s)",
                scene.name,
                shot.page.url,
                err,
                failed,
            )
            if record:
                # Keep previous data of the scene
                dataset.rollback_scene(scene.name)
        finally:
            shot.close()
    return failures


def cmd_list(args, scenes: dict[str, Scene]) -> int:
    dataset = Dataset(DATASET_DIR).load()
    for scene in scenes.values():
        recorded = dataset.meta["scenes"].get(scene.name, "not recorded")
        print(
            f"{scene.name:28} {scene.identity:11} "
            f"{scene.viewport[0]}x{scene.viewport[1]}@{scene.scale:g}"
            f"{' dark' if scene.dark else ''}{' mobile' if scene.mobile else ''}"
            f"  {recorded}"
        )
    return 0


def cmd_prepare(args, scenes: dict[str, Scene]) -> int:
    return 0 if prepare(args.clusters) else 1


def check_host() -> None:
    """Fail early if font or cursors theme required by screenshots are
    missing."""
    check_font()
    cursors.load("default")


def cmd_record(args, scenes: dict[str, Scene]) -> int:
    check_host()
    selected = select(scenes, args.scenes)
    dataset = Dataset(DATASET_DIR).load()
    try:
        config = requests.get(f"{args.frontend}/config.json").json()
    except requests.exceptions.RequestException as err:
        raise SystemExit(f"Unable to get runtime configuration from frontend: {err}")
    # Login before changing the dataset, which is left untouched on failure.
    identities = {
        name: login(name, config["API_SERVER"])
        for name in sorted({scene.identity for scene in selected} - {LOGGED_OUT})
    }
    if not args.scenes:
        logger.info("Recording all scenes, previous dataset is replaced")
        dataset.keep_scenes([scene.name for scene in selected])
    elif dataset.meta["scenes"]:
        logger.warning(
            "Recording a subset of scenes: their data will not be consistent with "
            "the other scenes recorded at another time"
        )
    dataset.start_recording([scene.name for scene in selected])
    dataset.meta["api_server"] = config["API_SERVER"]
    dataset.meta["version"] = project_version()
    for name, identity in identities.items():
        dataset.meta["identities"][name] = identity.to_meta()
    try:
        with Browser(args.frontend, dataset, True, identities) as browser:
            # Only the dataset is updated, images captured live are discarded:
            # screenshots are produced by render command from the dataset.
            failures = run_scenes(browser, dataset, selected, None, record=True)
    finally:
        dataset.save()
    recorded = [scene.name for scene in selected if scene.name not in failures]
    if recorded:
        logger.info(
            "Dataset updated, generate screenshots with: dev/docs-screenshots render%s",
            "" if not args.scenes else " " + " ".join(recorded),
        )
    return report(failures)


def render(args, dataset: Dataset, scenes: list[Scene]) -> list[str]:
    """Render scenes from dataset, return the names of failed scenes."""
    identities = {
        name: Identity.from_meta(name, value)
        for name, value in dataset.meta["identities"].items()
    }
    with Browser(
        args.frontend,
        dataset,
        False,
        identities,
        no_clip=getattr(args, "no_clip", False),
        version=getattr(args, "app_version", None),
    ) as browser:
        return run_scenes(browser, dataset, scenes, args.output, record=False)


def cmd_render(args, scenes: dict[str, Scene]) -> int:
    check_host()
    selected = select(scenes, args.scenes)
    dataset = Dataset(DATASET_DIR).load()
    if "api_server" not in dataset.meta:
        raise SystemExit("Dataset is empty, run record first")
    failures = render(args, dataset, selected)
    if args.build and not failures:
        # Run with the current interpreter, which provides rfl.build.
        subprocess.run(
            [sys.executable, str(ASSETS_DIR / "update-assets")],
            cwd=ASSETS_DIR,
            check=True,
        )
    return report(failures)


def cmd_review(args, scenes: dict[str, Scene]) -> int:
    print(review())
    return 0


def report(failures: list[str]) -> int:
    if failures:
        logger.error("Failed scenes: %s", ", ".join(failures))
        return 1
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate Slurm-web documentation screenshots"
    )
    parser.add_argument("--debug", action="store_true", help="Enable debug logs")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("list", help="List scenes and their recording time")

    parser_prepare = subparsers.add_parser(
        "prepare", help="Prepare development clusters state before recording"
    )
    parser_prepare.add_argument(
        "--clusters", nargs="+", default=CLUSTERS, help="Clusters to prepare"
    )

    for name, help_text in [
        ("record", "Record backend data from the development environment"),
        ("render", "Render screenshots from recorded dataset"),
    ]:
        subparser = subparsers.add_parser(name, help=help_text)
        subparser.add_argument("scenes", nargs="*", help="Scenes (default: all)")
        subparser.add_argument(
            "--frontend",
            default="http://localhost:5173",
            help="URL of frontend development server (default: %(default)s)",
        )
    parser_render = subparsers.choices["render"]
    parser_render.add_argument(
        "--output",
        type=Path,
        default=RAW_DIR,
        help="Directory of screenshots (default: %(default)s)",
    )
    parser_render.add_argument(
        "--build",
        action="store_true",
        help="Build shadowed screenshots and assemblies with assets/update-assets",
    )
    parser_render.add_argument(
        "--no-clip",
        action="store_true",
        help="Capture whole viewport instead of scenes regions, to tune them",
    )
    parser_render.add_argument(
        "--app-version",
        help="Version displayed in screenshots (default: current project version)",
    )

    subparsers.add_parser("review", help="Compare changed screenshots with HEAD")

    args = parser.parse_args()
    setup_logger(
        debug=args.debug,
        log_flags=["ALL"],
        debug_flags=["docs-screenshots", "shots"],
    )
    # Playwright route handlers of polling requests in flight when a browser
    # context is closed are reported by asyncio as destroyed pending tasks. This
    # is harmless, hide these errors.
    logging.getLogger("asyncio").setLevel(logging.CRITICAL)

    scenes = discover()
    commands = {
        "list": cmd_list,
        "prepare": cmd_prepare,
        "record": cmd_record,
        "render": cmd_render,
        "review": cmd_review,
    }
    sys.exit(commands[args.command](args, scenes))

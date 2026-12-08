# Copyright (c) 2026 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

"""Resources scenes."""

from playwright.sync_api import Locator

from shots.patches import node_state
from shots.registry import scene
from shots.shot import Shot


# The emulated cluster does not keep nodes states set by administrators: nodes
# with issues are patched, in all scenes of titan racks so they are shown
# consistently in all screenshots.
NODES_ISSUES = [
    node_state("titan", "cn055", ["IDLE", "DRAIN"], "ECC memory error"),
    node_state("titan", "cn083", ["DOWN"], "CPU dead"),
    node_state("titan", "cn093", ["IDLE", "DRAIN"], "ECC memory error"),
]

# Nodes names are hidden in racks diagrams, as they are hardly readable in
# screenshots scaled down in documentation.
HIDE_NODES_NAMES = {"showNodeNames": False}

# Hovered node, drained to show both node and allocation states in the tooltip
HOVERED_NODE = "cn093"


def node_position(shot: Shot, canvas: Locator, node: str) -> tuple[float, float]:
    """Return the position of the center of the node in the racks diagram canvas,
    relative to its box. The canvas is scanned with mouse move events: the
    tooltip is moved when the pointer enters a node, its name is then read in
    the tooltip."""
    position = shot.page.evaluate(
        """async ([node, step]) => {
          const canvas = document.querySelector('canvas');
          const tooltip = document.querySelector('aside');
          const rect = canvas.getBoundingClientRect();
          let last = null;
          for (let y = 1; y < rect.height; y += step[1]) {
            for (let x = 1; x < rect.width; x += step[0]) {
              canvas.dispatchEvent(new MouseEvent('mousemove', {
                clientX: rect.left + x, clientY: rect.top + y, bubbles: true}));
              const current = tooltip.style.left + ' ' + tooltip.style.bottom;
              if (current === last) continue;
              last = current;
              // Wait for the tooltip content to be rendered
              await new Promise((resolve) => setTimeout(resolve, 0));
              if (tooltip.innerText.includes(`Node ${node}`)) {
                // Scan right to the end of the node, to return its center
                let end = x;
                for (let next = x + 1; next < rect.width; next++) {
                  canvas.dispatchEvent(new MouseEvent('mousemove', {
                    clientX: rect.left + next, clientY: rect.top + y,
                    bubbles: true}));
                  if (tooltip.style.left + ' ' + tooltip.style.bottom !== current) {
                    break;
                  }
                  end = next;
                }
                return [(x + end) / 2 / rect.width, y / rect.height];
              }
            }
          }
          return null;
        }""",
        [node, [6, 3]],
    )
    if position is None:
        raise RuntimeError(f"Node {node} not found in racks diagram")
    return tuple(position)


@scene("nodes_hovering", patches=NODES_ISSUES, storage=HIDE_NODES_NAMES)
def nodes_hovering(shot: Shot) -> bytes:
    """Tooltip of a node hovered in the racks diagram."""
    shot.goto("/titan/resources")
    canvas = shot.page.locator("canvas").first
    shot.hover(canvas, at=node_position(shot, canvas, HOVERED_NODE), cursor=True)
    # Buttons displayed over the diagram on hover and the filters button next to
    # it are hidden to focus on racks.
    shot.hide(
        "[data-testid=resources-thumbnail-mode-switch]",
        "[data-testid=resources-thumbnail-fullscreen]",
    )
    shot.hide_text("button", "Add filters")
    # Racks block (6 racks on titan) with ~45px margins around.
    return shot.clip(canvas, size=(733, 384), offset=(0, 13))


# Position of the camera of 3D view: rotation around the racks from their front
# (radians, positive to view them from their right side), and zoom factor of
# the distance to view all racks.
CAMERA_ROTATION_3D = 0.35
CAMERA_ZOOM_3D = 0.85
# Elevation of camera initial position in frontend (lib/resources3d/camera.ts)
CAMERA_ELEVATION_3D = 25


def move_camera_3d(shot: Shot, rotation: float, zoom: float) -> None:
    """Place the camera of the 3D view, computed like its initial position in
    the frontend, rotated around the racks and zoomed. The viewer is reached
    through the component internal state (available with Vite development
    server), as simulated mouse drags are not deterministic with the camera
    transitions and damping of the viewer."""
    shot.page.evaluate(
        """([rotation, zoom, elevationDegrees]) => {
          const element = document.querySelector('[data-testid=resources-scene-3d]');
          const viewer = element.__vueParentComponent.setupState.viewer;
          // Stop transition and damping, so the camera stays where it is set.
          viewer.transition = null;
          viewer.controls.enableDamping = false;
          const focus = viewer.focus;
          const camera = viewer.camera;
          const fov = (camera.fov * Math.PI) / 180;
          const distance = (focus.radius / Math.sin(fov / 2)) * 1.05 * zoom;
          const elevation = (elevationDegrees * Math.PI) / 180;
          const azimuth = focus.azimuth + rotation;
          const horizontal = distance * Math.cos(elevation);
          viewer.controls.target.copy(focus.center);
          camera.position.set(
            focus.center.x + horizontal * Math.sin(azimuth),
            focus.center.y + distance * Math.sin(elevation),
            focus.center.z + horizontal * Math.cos(azimuth),
          );
          camera.lookAt(focus.center);
          viewer.controls.update();
        }""",
        [rotation, zoom, CAMERA_ELEVATION_3D],
    )
    shot.settle(delay=1000)


@scene("cores_3d", viewport=(1316, 856), patches=NODES_ISSUES)
def cores_3d(shot: Shot) -> bytes:
    """3D view of the racks with cores allocation."""
    shot.goto("/titan/resources/3d/cores")
    canvas = shot.page.locator("[data-testid=resources-scene-3d] canvas").first
    canvas.wait_for()
    # Let WebGL scene render and camera settle
    shot.settle(delay=3000)
    # View the racks from their right side, closer
    move_camera_3d(shot, CAMERA_ROTATION_3D, CAMERA_ZOOM_3D)
    return shot.viewport()


@scene("responsive_smartphone", viewport=(428, 916), mobile=True)
def responsive_smartphone(shot: Shot) -> bytes:
    """Reservations page on a smartphone."""
    shot.goto("/zenith/reservations")
    return shot.viewport()


@scene(
    "nodes_issues",
    viewport=(1440, 1060),
    patches=NODES_ISSUES,
)
def nodes_issues(shot: Shot) -> bytes:
    """Nodes filtered on issues states."""
    shot.goto("/titan/resources?states=drain,down,fail,error")
    return shot.clip("main", size=(1138, 892), anchor="top-left", offset=(1, 82))


@scene(
    "{mode}_tablet",
    params={"mode": ["nodes", "cores"]},
    viewport=(1076, 797),
    patches=NODES_ISSUES,
    storage=HIDE_NODES_NAMES,
)
def diagram_tablet(shot: Shot, mode: str) -> bytes:
    """Racks diagram in fullscreen on a tablet, in nodes and cores modes."""
    shot.goto(f"/titan/resources/diagram/{mode}")
    shot.settle(delay=1500)
    return shot.viewport()


# Ratio of the monitor screen in nodes fullscreen assembly
# (assets/screenshots/assemblies/slurm-web_nodes_fullscreen.svg).
@scene(
    "nodes_monitor",
    viewport=(1920, 1087),
    patches=NODES_ISSUES,
    storage=HIDE_NODES_NAMES,
)
def nodes_monitor(shot: Shot) -> bytes:
    """Racks diagram in fullscreen on a large monitor."""
    shot.goto("/titan/resources/diagram/nodes")
    shot.settle(delay=1500)
    return shot.viewport()


@scene("reservations")
def reservations(shot: Shot) -> bytes:
    """Reservations page (reservation created by prepare command)."""
    shot.goto("/zenith/reservations")
    return shot.viewport()


@scene("responsive_fullhd", viewport=(1920, 1080))
def responsive_fullhd(shot: Shot) -> bytes:
    """Reservations page on a full HD screen, with additional columns."""
    shot.goto("/zenith/reservations")
    return shot.viewport()

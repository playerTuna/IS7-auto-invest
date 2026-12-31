#!/usr/bin/env python3
"""
Pure-pixel (zero-OCR) Floor 1 map perception & E2 Mechanist Standard-Engine
fixed-Trader navigator for Arknights IS7 (BlackFlow) on MaaFramework v6.0.0.

Verified Floor 1 fixed Rogue Trader coordinates (from IS Central `Rogue-Trade-Locations.png`
& MAA `map_templates.json`, 3x5 grid with 101px tile spacing at 1280x720 zoomed out):
  1. `floor-1-vertical-fork`   start=(1,2) [x≈640] -> Fixed Trader at (0,1) [1 jump!]
  2. `floor-1-single-exit`     start=(1,1) [x≈539] -> Fixed Trader at (1,3) via (0,2) or (2,2) [2 jumps]
  3. `floor-1-horizontal-fork` start=(1,0) [x≈438] -> Fixed Trader at (1,3) via (0,1)/(2,1) -> (1,2) [3 jumps]
"""

from __future__ import annotations

import collections
import json
import logging
import math
import pathlib
from dataclasses import dataclass
from typing import Any

import numpy as np
from maa.context import Context
from maa.custom_action import CustomAction

logger = logging.getLogger("is7_farm.navigator")

# Playable Floor 1 zoomed-out map region on 1280x720
MAP_SCAN_ROI = [250, 120, 780, 440]

# Live-calibrated node icon definitions: (node_type, template, threshold, category)
NODE_ICON_SPECS: list[tuple[str, str, float, str]] = [
    ("shop", "bf_node_shop.png", 0.76, "target"),
    ("current", "bf_current_marker.png", 0.72, "current"),
    ("mystery", "bf_node_hide_invisible.png", 0.72, "mystery"),
    ("final", "bf_node_final.png", 0.70, "terminal"),
    ("empty", "bf_node_empty.png", 0.72, "safe"),
    ("light", "bf_node_light.png", 0.76, "safe"),
    ("incident", "bf_node_incident.png", 0.76, "safe"),
    ("rest", "bf_node_rest.png", 0.76, "safe"),
    ("wish", "bf_node_wish.png", 0.76, "safe"),
    ("scrap_shop", "bf_node_scrap_shop.png", 0.76, "safe"),
    ("hide_battle", "bf_node_hide_battle.png", 0.72, "combat"),
    ("battle_normal", "bf_node_battle_normal.png", 0.80, "combat"),
    ("battle_elite", "bf_node_battle_elite.png", 0.80, "combat"),
    ("battle_savage", "bf_node_battle_savage.png", 0.80, "combat"),
]

# On zoomed-out 1280x720 Floor 1, tile spacing is ~101px; current_marker sits ~24px left of player tile.
GRID_STEP_PX = 101.0
CURRENT_MARKER_DX = 24.0
ENGINE_REACH_AXIS_PX = 135.0
SELF_TILE_RADIUS_PX = 45.0

# Exact Floor 1 fixed Rogue Trader routes (relative to 3x5 grid)
# map_id -> (start_grid, primary_waypoints, alternate_first_hop)
FLOOR1_TRADER_PLANS: dict[str, dict[str, Any]] = {
    "floor-1-vertical-fork": {
        "start": (1, 2),
        "trader_goals": [(0, 1), (1, 4)],
        "routes": [
            [(0, 1)],
            [(0, 3), (1, 4)],
            [(2, 3), (1, 4)],
        ],
    },
    "floor-1-single-exit": {
        "start": (1, 1),
        "trader_goals": [(1, 3)],
        "routes": [
            [(0, 2), (1, 3)],
            [(2, 2), (1, 3)],
        ],
    },
    "floor-1-horizontal-fork": {
        "start": (1, 0),
        "trader_goals": [(1, 3)],
        "routes": [
            [(0, 1), (1, 2), (1, 3)],
            [(0, 1), (0, 2), (1, 3)],
            [(2, 1), (1, 2), (1, 3)],
            [(2, 1), (2, 2), (1, 3)],
        ],
    },
}


@dataclass
class DetectedNode:
    node_type: str
    category: str
    cx: float
    cy: float
    score: float
    grid: tuple[int, int] | None = None


def _box_center(box: Any) -> tuple[float, float] | None:
    """Handle both list/tuple [x, y, w, h] and Rect(x, y, w, h) from maafw 6.0.0."""
    if box is None:
        return None
    if isinstance(box, (list, tuple)) and len(box) == 4:
        return (float(box[0]) + float(box[2]) / 2.0, float(box[1]) + float(box[3]) / 2.0)
    if hasattr(box, "x") and hasattr(box, "w"):
        return (float(box.x) + float(box.w) / 2.0, float(box.y) + float(box.h) / 2.0)
    return None


def _deduplicate_detections(nodes: list[DetectedNode], min_dist: float = 36.0) -> list[DetectedNode]:
    priority = {"target": 5, "current": 5, "combat": 4, "mystery": 3, "terminal": 3, "safe": 1}
    ordered = sorted(
        nodes,
        key=lambda n: (priority.get(n.category, 0), n.score),
        reverse=True,
    )
    kept: list[DetectedNode] = []
    for cand in ordered:
        if cand.node_type == "current":
            if not any(
                k.node_type == "current" and math.hypot(k.cx - cand.cx, k.cy - cand.cy) < min_dist
                for k in kept
            ):
                kept.append(cand)
            continue

        if not any(
            k.node_type != "current" and math.hypot(k.cx - cand.cx, k.cy - cand.cy) < min_dist
            for k in kept
        ):
            kept.append(cand)
    return kept


def identify_floor1_map_by_start_x(player_x: float) -> str:
    """
    Identify which of the 3 Floor 1 3x5 layouts we spawned on from the initial player X:
      - floor-1-horizontal-fork: start=(1,0) -> x ≈ 438
      - floor-1-single-exit:     start=(1,1) -> x ≈ 539
      - floor-1-vertical-fork:   start=(1,2) -> x ≈ 640
    """
    if player_x < 490.0:
        return "floor-1-horizontal-fork"
    if player_x < 590.0:
        return "floor-1-single-exit"
    return "floor-1-vertical-fork"


def find_zero_combat_path(
    template: dict[str, Any],
    start: tuple[int, int],
    goal: tuple[int, int],
    combat_grids: set[tuple[int, int]],
) -> list[tuple[int, int]] | None:
    """BFS shortest path on a Floor 1 graph avoiding combat nodes."""
    adj: dict[tuple[int, int], list[tuple[int, int]]] = collections.defaultdict(list)
    for u_raw, v_raw in template.get("edges", []):
        u, v = tuple(u_raw), tuple(v_raw)
        adj[u].append(v)
        adj[v].append(u)

    if start == goal:
        return [start]

    queue: collections.deque[list[tuple[int, int]]] = collections.deque([[start]])
    visited: set[tuple[int, int]] = {start}
    while queue:
        path = queue.popleft()
        for nxt in adj.get(path[-1], ()):
            if nxt in visited or (nxt in combat_grids and nxt != goal):
                continue
            new_path = path + [nxt]
            if nxt == goal:
                return new_path
            visited.add(nxt)
            queue.append(new_path)
    return None


class IS7NavResetAction(CustomAction):
    """Reset per-run jump counter & map state at the start of each run."""

    def __init__(self, navigator: IS7Floor1Navigator) -> None:
        super().__init__()
        self.navigator = navigator

    def run(self, context: Context, argv: CustomAction.RunArg) -> CustomAction.RunResult:
        self.navigator.reset_run()
        return CustomAction.RunResult(success=True)


class IS7SetMovementModeAction(CustomAction):
    """Notify navigator of the equipped movement artifact ('any_node' vs 'surrounding_8')."""

    def __init__(self, navigator: IS7Floor1Navigator, mode: str) -> None:
        super().__init__()
        self.navigator = navigator
        self.mode = mode

    def run(self, context: Context, argv: CustomAction.RunArg) -> CustomAction.RunResult:
        self.navigator.set_movement_mode(self.mode)
        return CustomAction.RunResult(success=True)


class IS7Floor1Navigator(CustomAction):
    """
    Pure-pixel Floor 1 navigator using E2 Mechanist's Standard Engine (8-neighbor jump)
    combined with exact fixed Rogue Trader coordinates for all 3 Floor 1 map layouts.
    """

    def __init__(
        self,
        floor1_templates_path: pathlib.Path,
        allow_combat: bool = False,
        max_jumps: int = 3,
    ) -> None:
        super().__init__()
        self.allow_combat = allow_combat
        self.max_jumps = max_jumps
        self.jumps_taken = 0
        self.movement_mode: str = "surrounding_8"
        self.map_id: str | None = None
        self.current_grid: tuple[int, int] | None = None
        self.active_route: list[tuple[int, int]] = []
        self.route_step_idx: int = 0
        self.last_player_pos: tuple[float, float] | None = None
        self.pending_target_grid: tuple[int, int] | None = None
        self.templates: list[dict[str, Any]] = []
        if floor1_templates_path.is_file():
            data = json.loads(floor1_templates_path.read_text(encoding="utf-8"))
            self.templates = data.get("templates", [])
            logger.info(
                "Loaded %d Floor 1 map topologies from %s",
                len(self.templates),
                floor1_templates_path,
            )

    def reset_run(self) -> None:
        self.jumps_taken = 0
        self.movement_mode = "surrounding_8"
        self.map_id = None
        self.current_grid = None
        self.active_route = []
        self.route_step_idx = 0
        self.last_player_pos = None
        self.pending_target_grid = None
        logger.debug("[Navigator] Reset per-run Floor 1 state.")

    def set_movement_mode(self, mode: str) -> None:
        self.movement_mode = mode
        logger.info("[Navigator] Movement mode set to '%s'", mode)

    def _within_engine_range(self, px: float, py: float, node: DetectedNode) -> bool:
        dx = abs(node.cx - px)
        dy = abs(node.cy - py)
        dist = math.hypot(dx, dy)
        return dist > SELF_TILE_RADIUS_PX and dx <= ENGINE_REACH_AXIS_PX and dy <= ENGINE_REACH_AXIS_PX

    def _find_node_near(
        self, detections: list[DetectedNode], x: float, y: float, radius: float = 40.0
    ) -> DetectedNode | None:
        matches = [
            d
            for d in detections
            if d.node_type != "current" and math.hypot(d.cx - x, d.cy - y) <= radius
        ]
        if not matches:
            return None
        return min(matches, key=lambda d: math.hypot(d.cx - x, d.cy - y))

    def _choose_best_route(
        self,
        map_id: str,
        start_grid: tuple[int, int],
        px: float,
        py: float,
        detections: list[DetectedNode],
    ) -> list[tuple[int, int]]:
        """Pick the cleanest 0-combat route among the fixed Trader routes for this Floor 1 map."""
        plan = FLOOR1_TRADER_PLANS[map_id]
        # With Structural Principle ('any_node'), teleport directly to fixed Rogue Trader(s) in 1 jump!
        if self.movement_mode == "any_node":
            return list(plan["trader_goals"])

        routes: list[list[tuple[int, int]]] = plan["routes"]

        best_route: list[tuple[int, int]] | None = None
        best_score = -10_000
        for route in routes:
            score = -len(route) * 10
            valid = True
            for step_r, step_c in route:
                sx = px + (step_c - start_grid[1]) * GRID_STEP_PX
                sy = py + (step_r - start_grid[0]) * GRID_STEP_PX
                node = self._find_node_near(detections, sx, sy)
                if node is not None:
                    if node.category == "combat" and not self.allow_combat:
                        valid = False
                        break
                    if node.node_type == "shop":
                        score += 100
                    elif node.node_type in ("empty", "light"):
                        score += 20  # Prefer zero-encounter pass-through tiles!
                    elif node.node_type == "mystery":
                        score += 5
            if valid and score > best_score:
                best_score = score
                best_route = route

        return list(best_route) if best_route is not None else []

    def _scan_map_icons(self, context: Context, image: np.ndarray) -> list[DetectedNode]:
        detections: list[DetectedNode] = []
        for node_type, tpl_file, threshold, category in NODE_ICON_SPECS:
            override = {
                "IS7_RecoProbe": {
                    "recognition": {
                        "type": "TemplateMatch",
                        "param": {
                            "template": [tpl_file],
                            "roi": MAP_SCAN_ROI,
                            "threshold": [threshold],
                        },
                    }
                }
            }
            detail = context.run_recognition("IS7_RecoProbe", image, override)
            if not detail or not detail.hit:
                continue

            results = detail.filtered_results or ([detail.best_result] if detail.best_result else [])
            for r in results:
                center = _box_center(getattr(r, "box", None))
                if center is None:
                    continue
                detections.append(
                    DetectedNode(
                        node_type=node_type,
                        category=category,
                        cx=center[0],
                        cy=center[1],
                        score=float(getattr(r, "score", threshold)),
                    )
                )
        return _deduplicate_detections(detections)

    def run(self, context: Context, argv: CustomAction.RunArg) -> CustomAction.RunResult:
        if self.jumps_taken >= self.max_jumps:
            logger.info(
                "[Navigator] Reached max Floor 1 jumps (%d/%d) without entering Trader -> abandoning run.",
                self.jumps_taken,
                self.max_jumps,
            )
            context.override_next(argv.node_name, ["IS7_ExitToLobby"])
            return CustomAction.RunResult(success=True)

        cap_job = context.tasker.controller.post_screencap().wait()
        if not cap_job.succeeded:
            logger.warning("[Navigator] Screencap failed on map.")
            return CustomAction.RunResult(success=False)

        image = cap_job.get()
        detections = self._scan_map_icons(context, image)
        if not detections:
            logger.warning("[Navigator] No Floor 1 map icons detected -> abandoning run.")
            context.override_next(argv.node_name, ["IS7_ExitToLobby"])
            return CustomAction.RunResult(success=True)

        currents = [d for d in detections if d.node_type == "current"]
        shops = [d for d in detections if d.node_type == "shop"]
        mysteries = [d for d in detections if d.node_type == "mystery"]
        combats = [d for d in detections if d.category == "combat"]

        if currents:
            best_cur = max(currents, key=lambda d: d.score)
            px, py = best_cur.cx + CURRENT_MARKER_DX, best_cur.cy
        else:
            px, py = 640.0, 340.0

        # Initialize map layout & fixed-Trader route on Jump #1
        if self.map_id is None:
            self.map_id = identify_floor1_map_by_start_x(px)
            self.current_grid = FLOOR1_TRADER_PLANS[self.map_id]["start"]
            self.active_route = self._choose_best_route(
                self.map_id, self.current_grid, px, py, detections
            )
            self.route_step_idx = 0
            logger.info(
                "[Navigator] Identified Floor 1 map=%s | start=%s (x≈%.0f) | fixed-Trader route=%s",
                self.map_id,
                self.current_grid,
                px,
                self.active_route,
            )
        elif self.last_player_pos is not None and self.pending_target_grid is not None:
            # Advance grid position only if player actually moved
            moved_dist = math.hypot(px - self.last_player_pos[0], py - self.last_player_pos[1])
            if moved_dist > 55.0:
                self.current_grid = self.pending_target_grid
                self.route_step_idx += 1
                logger.info(
                    "[Navigator] Confirmed move to %s (delta=%.0fpx); next step idx=%d/%d",
                    self.current_grid,
                    moved_dist,
                    self.route_step_idx,
                    len(self.active_route),
                )
            else:
                logger.warning(
                    "[Navigator] Player did not move (delta=%.0fpx); retrying step %s.",
                    moved_dist,
                    self.pending_target_grid,
                )

        logger.info(
            "[Navigator] Jump #%d/%d | mode=%s map=%s grid=%s pos≈(%.0f,%.0f) | shop=%d mystery=%d combat=%d",
            self.jumps_taken + 1,
            self.max_jumps,
            self.movement_mode,
            self.map_id,
            self.current_grid,
            px,
            py,
            len(shops),
            len(mysteries),
            len(combats),
        )

        click_x: int | None = None
        click_y: int | None = None
        target_label = "planned"

        # Priority 1: Revealed Rogue Trader (`bf_node_shop.png`) — anywhere on map if 'any_node', else within 8-tile reach
        reach_shops = (
            shops
            if self.movement_mode == "any_node"
            else [s for s in shops if self._within_engine_range(px, py, s)]
        )
        if reach_shops:
            s = reach_shops[0]
            click_x, click_y = int(round(s.cx)), int(round(s.cy))
            target_label = "revealed_shop"
            self.pending_target_grid = None
            logger.info("[Navigator] Locking directly onto revealed Rogue Trader at (%d, %d)!", click_x, click_y)

        # Priority 2: Follow the exact fixed-Trader route for this Floor 1 template
        if click_x is None and self.current_grid is not None and self.route_step_idx < len(self.active_route):
            nxt_r, nxt_c = self.active_route[self.route_step_idx]
            cur_r, cur_c = self.current_grid
            est_x = px + (nxt_c - cur_c) * GRID_STEP_PX
            est_y = py + (nxt_r - cur_r) * GRID_STEP_PX
            snapped = self._find_node_near(detections, est_x, est_y, radius=42.0)
            if snapped is not None and snapped.category == "combat" and not self.allow_combat:
                logger.info(
                    "[Navigator] Next waypoint (%d, %d) is a COMBAT node (%s) -> abandoning run cleanly!",
                    nxt_r,
                    nxt_c,
                    snapped.node_type,
                )
                context.override_next(argv.node_name, ["IS7_ExitToLobby"])
                return CustomAction.RunResult(success=True)
            if snapped is not None:
                click_x, click_y = int(round(snapped.cx)), int(round(snapped.cy))
                target_label = f"route_{snapped.node_type}@({nxt_r},{nxt_c})"
            else:
                click_x, click_y = int(round(est_x)), int(round(est_y))
                target_label = f"route_grid@({nxt_r},{nxt_c})"
            self.pending_target_grid = (nxt_r, nxt_c)

        if click_x is None or click_y is None:
            logger.info(
                "[Navigator] No 0-combat path to Trader on %s (blocked by combat or exhausted) -> abandoning run.",
                self.map_id,
            )
            context.override_next(argv.node_name, ["IS7_ExitToLobby"])
            return CustomAction.RunResult(success=True)

        self.jumps_taken += 1
        self.last_player_pos = (px, py)
        logger.info("[Navigator] Clicking %s at (%d, %d)", target_label, click_x, click_y)
        context.tasker.controller.post_click(click_x, click_y).wait()

        context.override_next(
            argv.node_name,
            [
                "IS7_MovePreviewEnter",
                "IS7_InTraderShop",
                "IS7_ExitToLobby",
            ],
        )
        return CustomAction.RunResult(success=True)

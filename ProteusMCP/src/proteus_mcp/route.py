"""Grid maze router for new wires (A* over 0.1 inch grid nodes, with a bend penalty).

Rules, so that a new wire never looks like (or later becomes) a connection it is not:
- never pass through a pin end, wire end, junction, terminal or a part body (box spanned by its pin anchors);
- never run along an existing wire or pin line; crossing one at right angles is allowed (no dot = no join);
- never turn on top of an existing wire;
- leave a pin in the direction it faces first.
Off-grid pins (some parts sit on half-grid positions) get a short jog onto the grid.
"""
from __future__ import annotations

from . import dsn
from .grid_search import find_path
from .route_geometry import GridObstacles, junction_landings, nearest_grid, pin_escape
from .devices import GLYPH_LENGTH, pins

GRID = dsn.GRID
DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def _g(v: int) -> float:
    return v / GRID


class Obstacles(GridObstacles):
    def __init__(self, sheet: dsn.Sheet, allow: set[tuple[int, int]] = frozenset(), pad: int = 1):
        super().__init__(GRID)
        for component in sheet.components():
            try:
                visible = [pin for pin in pins(sheet, component) if not pin["hidden"]]
            except dsn.DsnError:
                self._around(component["origin"], 3, 3)
                continue
            if visible:
                self._component(visible, pad)
        for wire in sheet.wires():
            points = wire["points"]
            self.block_point(points[0])
            self.block_point(points[-1])
            for a, b in zip(points, points[1:]):
                self.add_segment(a, b, self.on_wire)
        for obj in sheet.objects:
            kind = obj["type"]
            if kind in ("junction", "terminal"):
                self.block_point(obj["origin"])
            elif kind == "instrument":
                self._around(obj["origin"], 3, 1)
        self.allow_points(allow)

    def _around(self, point, x_radius, y_radius):
        x, y = (nearest_grid(coord, GRID) * GRID for coord in point)
        self.block_box(x - x_radius * GRID, y - y_radius * GRID,
                       x + x_radius * GRID, y + y_radius * GRID)

    def _component(self, visible, padding):
        anchors = []
        for pin in visible:
            end = pin["xy"]
            glyph_length = GLYPH_LENGTH.get(pin["glyph"], 2 * GRID)
            anchor = tuple(coord - heading * glyph_length for coord, heading in zip(end, pin["out"]))
            anchors.append(anchor)
            self.block_point(end)
            nodes = set()
            self.add_segment(end, anchor, nodes)
            self.nodes.update((x, y) for x, y in nodes if [x * GRID, y * GRID] != list(end))
        xs, ys = zip(*anchors)
        left, bottom, right, top = min(xs), min(ys), max(xs), max(ys)
        thickness = GRID if padding else GRID // 2
        if right - left < GRID:
            left, right = left - thickness, right + thickness
        if top - bottom < GRID:
            bottom, top = bottom - thickness, top + thickness
        if len(visible) == 1:
            dx, dy = visible[0]["out"]
            left += min(0, -2 * dx) * GRID
            right += max(0, -2 * dx) * GRID
            bottom += min(0, -2 * dy) * GRID
            top += max(0, -2 * dy) * GRID
        margin = padding * GRID
        self.block_box(left - margin, bottom - margin, right + margin, top + margin)


def path_clear(ob: Obstacles, pts: list[list[int]]) -> bool:
    return ob.path_clear(pts)


def entry(xy: list[int], out) -> list[list[int]]:
    return pin_escape(xy, out, GRID)


def _sign(v):
    return (v > 0) - (v < 0)


def route(sheet: dsn.Sheet, start: dict, goals: dict, allow: set[tuple[int, int]],
          margin: int = 25, obstacles: Obstacles | None = None) -> tuple[list[list[int]], object]:
    """start: pin dict (xy, out).  goals: grid node -> (tail points in raw units, goal payload).
    Returns (raw points from the pin to the end of the tail, payload of the goal reached)."""
    ob = obstacles or Obstacles(sheet, allow)
    head = entry(start["xy"], start["out"])
    s = (round(_g(head[-1][0])), round(_g(head[-1][1])))
    if s in ob.nodes and s not in goals:
        raise dsn.DsnError("the pin's first grid point is blocked")
    xs = [s[0]] + [g[0] for g in goals]
    ys = [s[1]] + [g[1] for g in goals]
    box = (min(xs) - margin, max(xs) + margin, min(ys) - margin, max(ys) + margin)
    first_dir = tuple(start["out"])
    if len(head) == 3:                       # entry ends with a jog: the jog sets the direction
        first_dir = (_sign(head[2][0] - head[1][0]), _sign(head[2][1] - head[1][1]))

    def tail_ok(node, d, tail):
        if not tail:
            return True
        t0 = (_sign(tail[0][0] - node[0] * GRID), _sign(tail[0][1] - node[1] * GRID))
        return t0 == (0, 0) or t0 != (-d[0], -d[1])

    nodes = find_path(s, first_dir, goals, (box[0], box[2], box[1], box[3]), ob.nodes, ob.on_wire, ob.edge_free,
                      lambda cell, direction: tail_ok(cell, direction, goals[cell][0]))
    if nodes is None:
        raise dsn.DsnError("no free route")
    tail, target = goals[nodes[-1]]
    pts = head[:-1] + [[x * GRID, y * GRID] for x, y in nodes] + list(tail)
    out = []
    for q in pts:
        if out and q == out[-1]:
            continue
        if len(out) >= 2:
            a, b = out[-2], out[-1]
            if (a[0] == b[0] == q[0] or a[1] == b[1] == q[1]) and \
                    not ((b[0] - a[0]) * (q[0] - b[0]) < 0 or (b[1] - a[1]) * (q[1] - b[1]) < 0):
                out[-1] = q
                continue
        out.append(q)
    return out, target


def pin_goal(pin: dict) -> dict:
    """Goal for routing onto a free pin: its entry node, with the entry reversed as the tail."""
    e = entry(pin["xy"], pin["out"])
    node = (round(_g(e[-1][0])), round(_g(e[-1][1])))
    return {node: (e[:-1][::-1], None)}


def wire_goals(wires: list[dict], skip: set[tuple[int, int]]) -> dict:
    """Associate exact branch landing points with their Proteus wire records."""
    goals = {}
    for wire in wires:
        points = wire["points"]
        for a, b in zip(points, points[1:]):
            for grid, contact, tail in junction_landings(a, b, GRID):
                if contact not in skip:
                    goals.setdefault(grid, (tail, (list(contact), wire)))
    return goals

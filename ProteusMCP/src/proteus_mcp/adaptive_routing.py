"""Plan a wire batch on scratch copies before changing the project."""
from itertools import combinations
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory

from . import dsn, schematic
from .devices import find_pin


def measures(sheet):
    wires = [wire["points"] for wire in sheet.wires()]
    segments = [tuple(map(tuple, (a, b))) for points in wires for a, b in zip(points, points[1:])]
    length = sum(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in segments)
    crossings = 0
    for (a, b), (c, d) in combinations(segments, 2):
        if a[0] == b[0] and c[1] == d[1]:
            a, b, c, d = c, d, a, b
        if a[1] == b[1] and c[0] == d[0]:
            if min(a[0], b[0]) < c[0] < max(a[0], b[0]) and min(c[1], d[1]) < a[1] < max(c[1], d[1]):
                crossings += 1
    return {"length_grid": round(length / dsn.GRID, 3), "crossings": crossings,
            "bends": sum(max(0, len(points) - 2) for points in wires)}


def route_batch(project, connections, preference="clear", placements=None, apply=True):
    """Try caller-supplied placement and multiple valid wire orders on copies."""
    priorities = {"clear": ("crossings", "bends", "length_grid"),
                  "compact": ("length_grid", "crossings", "bends")}
    if preference not in priorities or not 1 <= len(connections) <= 64:
        raise ValueError("Choose clear or compact and supply 1 to 64 free-pin pairs.")
    pairs = [(wire["a"], wire["b"]) for wire in connections]
    endpoints = [pin.casefold() for pair in pairs for pin in pair]
    if len(set(endpoints)) != len(endpoints):
        raise ValueError("Each pin can occur once per batch. Use a junction tap for additional branches.")
    original = Path(project).resolve()
    original_bytes = original.read_bytes()

    def span(sheet, pair):
        pins = [find_pin(sheet, *pin.split(".", 1))[1] for pin in pair]
        if any(pin["connected"] for pin in pins):
            raise ValueError(f"Both pins must be free: {pair}")
        return sum(abs(a - b) for a, b in zip(*(pin["xy"] for pin in pins)))

    errors = []
    trials = []
    best = None
    with TemporaryDirectory(prefix="proteus-route-", dir=original.parent) as scratch:
        baseline = Path(scratch) / "candidate-placement.pdsprj"
        baseline.write_bytes(original_bytes)
        if placements:
            schematic.move_parts(baseline, placements)
        sheet = schematic.load(baseline)
        short = sorted(pairs, key=lambda pair: span(sheet, pair))
        orders = dict.fromkeys(map(tuple, (pairs, pairs[::-1], short, short[::-1])))
        for index, order in enumerate(orders):
            candidate = Path(scratch) / f"try-{index}.pdsprj"
            copy2(baseline, candidate)
            routed = []
            try:
                for a, b in order:
                    routed.append(schematic.connect(candidate, a, b))
                stats = measures(schematic.load(candidate))
            except dsn.DsnError as error:
                errors.append({"order": index, "connection": [a, b], "error": str(error)})
                continue
            trials.append({"order": index, **stats})
            score = tuple(stats[k] for k in priorities[preference])
            if best is None or score < best[0]:
                best = (score, candidate, routed, stats, index)
        if best is None:
            return {"success": False, "applied": False, "failed_trials": errors}
        _, candidate, routed, stats, index = best
        if apply:
            if original.read_bytes() != original_bytes:
                raise RuntimeError("Project changed during routing. Retry on the latest version.")
            candidate.replace(original)
    return {"success": True, "applied": apply, "preference": preference, "selected_order": index, "metrics": stats,
            "trials": trials, "failed_trials": errors, "connections": routed}

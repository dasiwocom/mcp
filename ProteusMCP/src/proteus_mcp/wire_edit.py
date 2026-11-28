"""Edit wires using ordered record attachments and exact junction coordinates."""
from .dsn import DsnError


def on_segment(point, a, b):
    if a[0] == b[0] == point[0]:
        return min(a[1], b[1]) <= point[1] <= max(a[1], b[1])
    if a[1] == b[1] == point[1]:
        return min(a[0], b[0]) <= point[0] <= max(a[0], b[0])
    return False


def split_points(points, at):
    if at == points[0] or at == points[-1]:
        raise DsnError("tap point is a wire end; use the object there instead")
    for index, (a, b) in enumerate(zip(points, points[1:])):
        if on_segment(at, a, b):
            return (points[:index + 1] + ([] if a == at else [at]),
                    ([] if b == at else [at]) + points[index + 1:])
    raise DsnError("tap point is not on the wire")


def attachments(sheet, key):
    return [(obj, slot) for obj in sheet.objects for slot, value in enumerate(obj.get("pointers", ()))
            if value == key]


def _record(wire, key, points, labels=None):
    return {"type": "wire", "start": key, "flags": wire["flags"], "style": wire["style"],
            "labels": [] if labels is None else labels, "points": points}


def _distance(label, points):
    x, y = label["xy"]
    return min(max(min(a[0], b[0]) - x, x - max(a[0], b[0]), 0)
               + max(min(a[1], b[1]) - y, y - max(a[1], b[1]), 0)
               for a, b in zip(points, points[1:]))


def attach_branch(sheet, wire, at, part, slot, points, junction=None):
    if junction is None:
        key = wire["start"]
        holders = attachments(sheet, key)
        if len(holders) != 2:
            raise DsnError("that wire is attached at one end only; it cannot be tapped")
        left, right = split_points(wire["points"], at)
        kept, moved = [], []
        for label in wire["labels"]:
            (moved if _distance(label, right) < _distance(label, left) else kept).append(label)
        right_key = sheet.new_key()
        other, other_slot = holders[1]
        other["pointers"][other_slot] = right_key
        wire["points"], wire["labels"] = left, kept
        sheet.objects.append(_record(wire, right_key, right[::-1], moved))
        branch_key = sheet.new_key()
        sheet.objects.append(_record(wire, branch_key, points))
        sheet.objects.append({"type": "junction", "origin": at, "pointers": [key, right_key, branch_key, 0]})
    else:
        branch_key = sheet.new_key()
        junction["pointers"][junction["pointers"].index(0)] = branch_key
        order = {id(obj): i for i, obj in enumerate(sheet.objects)}
        if order[id(part)] > order[id(junction)]:
            points = points[::-1]
        sheet.objects.append(_record(wire, branch_key, points))
    part["pointers"][slot] = branch_key
    return points


def _away(wire, origin):
    points = wire["points"]
    if points[0] == origin:
        return points
    if points[-1] == origin:
        return points[::-1]
    raise DsnError("wire does not terminate at its junction")


def merge_junction(sheet, junction, simplify):
    keys = [key for key in junction["pointers"] if key]
    if len(keys) != 2 or keys[0] == keys[1]:
        raise DsnError("expected two distinct wires at the junction")
    wires = {wire["start"]: wire for wire in sheet.wires()}
    a, b = (wires[key] for key in keys)
    if a["flags"] != b["flags"]:
        raise DsnError("cannot merge different wire types")
    ends = [[(obj, i) for obj, i in attachments(sheet, key) if obj is not junction] for key in keys]
    if any(len(end) != 1 for end in ends):
        raise DsnError("cannot merge a wire without exactly one other attachment")
    (left, left_slot), (right, right_slot) = (end[0] for end in ends)
    points = _away(a, junction["origin"])[::-1] + _away(b, junction["origin"])[1:]
    ranks = {id(obj): index for index, obj in enumerate(sheet.objects)}
    if (ranks[id(left)], left_slot) > (ranks[id(right)], right_slot):
        points.reverse()
    try:
        points = simplify(points)
    except DsnError:
        pass
    a["points"], a["labels"] = points, a["labels"] + b["labels"]
    right["pointers"][right_slot] = keys[0]
    sheet.objects = [obj for obj in sheet.objects if obj is not b and obj is not junction]

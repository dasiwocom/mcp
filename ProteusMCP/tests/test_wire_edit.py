from types import SimpleNamespace

import pytest

from proteus_mcp.dsn import DsnError
from proteus_mcp.wire_edit import attach_branch, merge_junction, split_points


def test_partition_at_bend_and_refuse_endpoint():
    points = [[0, 0], [0, 4], [8, 4]]
    assert split_points(points, [0, 4]) == ([[0, 0], [0, 4]], [[0, 4], [8, 4]])
    with pytest.raises(DsnError, match="wire end"):
        split_points(points, [8, 4])


def test_label_follows_its_segment_then_survives_merge():
    label = {"text": "SENSE", "xy": [15, 1]}
    left, right, third = ({"type": "component", "pointers": [p]} for p in (1, 1, 0))
    wire = {"type": "wire", "start": 1, "points": [[0, 0], [20, 0]],
            "flags": 0, "style": b"", "labels": [label]}
    sheet = SimpleNamespace(objects=[left, right, third, wire])
    sheet.new_key = iter((2, 3)).__next__
    sheet.wires = lambda: [obj for obj in sheet.objects if obj["type"] == "wire"]
    attach_branch(sheet, wire, [5, 0], third, 0, [[5, 9], [5, 0]])
    assert not wire["labels"]
    assert sheet.wires()[1]["labels"] == [label]
    branch = sheet.wires()[2]
    junction = sheet.objects[-1]
    junction["pointers"][2] = 0
    third["pointers"][0] = 0
    sheet.objects.remove(branch)
    merge_junction(sheet, junction, lambda points: points)
    assert left["pointers"] == right["pointers"] == [1]
    assert sheet.wires() == [wire]
    assert wire["labels"] == [label]

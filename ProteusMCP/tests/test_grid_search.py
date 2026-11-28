from proteus_mcp.grid_search import find_path


def test_route_uses_non_square_bounds_and_respects_obstacles():
    occupied = {(16, -8), (16, -7), (16, -6)}
    blocked = {(14, -7), (15, -7), (15, -8)}

    def edge_free(a, b):
        return not (a in occupied and b in occupied)

    points = find_path((12, -9), (1, 0), {(18, -7)}, (11, -10, 19, -5),
                       blocked, occupied, edge_free, lambda point, direction: direction == (1, 0))
    assert points[0] == (12, -9)
    assert points[-2:] == [(17, -7), (18, -7)]
    assert not (blocked & set(points))
    assert all(11 <= x <= 19 and -10 <= y <= -5 for x, y in points)


def test_crossing_through_a_wire_keeps_its_heading():
    points = find_path((0, 0), (1, 0), {(2, 1)}, (0, 0, 2, 1), {(0, 1)}, {(1, 0)},
                       lambda a, b: True, lambda point, direction: True)
    assert points == [(0, 0), (1, 0), (2, 0), (2, 1)]

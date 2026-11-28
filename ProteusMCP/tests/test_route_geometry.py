from proteus_mcp.route_geometry import GridObstacles, junction_landings, pin_escape, segment_nodes


def test_negative_off_grid_pin_exits_on_the_facing_side():
    assert pin_escape((-15, -15), (-1, 0), 10) == [[-15, -15], [-20, -15], [-20, -20]]
    assert pin_escape((15, 15), (0, 1), 10) == [[15, 15], [15, 20], [20, 20]]
    assert pin_escape((10, 20), (1, 0), 10) == [[10, 20], [20, 20]]


def test_wire_can_be_crossed_but_not_followed_or_joined_at_an_endpoint():
    obstacles = GridObstacles(10)
    obstacles.add_segment((0, -20), (0, 20), obstacles.on_wire)
    obstacles.block_point((0, 20))
    assert obstacles.path_clear([[-10, 0], [10, 0]])
    assert not obstacles.path_clear([[0, -10], [0, 10]])
    assert not obstacles.path_clear([[-10, 20], [10, 20]])
    assert segment_nodes((0, -15), (0, 15), 10) == [(0, -1), (0, 0), (0, 1)]


def test_branch_approaches_keep_exact_half_grid_contact():
    assert list(junction_landings((-15, -5), (-15, 5), 10)) == [
        ((-2, 0), (-15, 0), [[-15, 0]]), ((-1, 0), (-15, 0), [[-15, 0]])
    ]

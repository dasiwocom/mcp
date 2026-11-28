"""Convert orthogonal drawing geometry into routing-grid constraints."""


def ceil_grid(value, step):
    return -((-value) // step)


def nearest_grid(value, step):
    base, remainder = divmod(value, step)
    return base + int(2 * remainder > step or (2 * remainder == step and base % 2 != 0))


def segment_nodes(a, b, step):
    if a[0] == b[0] and a[0] % step == 0:
        low, high = sorted((a[1], b[1]))
        return [(a[0] // step, y) for y in range(ceil_grid(low, step), high // step + 1)]
    if a[1] == b[1] and a[1] % step == 0:
        low, high = sorted((a[0], b[0]))
        return [(x, a[1] // step) for x in range(ceil_grid(low, step), high // step + 1)]
    return []


def pin_escape(point, direction, step):
    """Leave the pin in its facing direction before snapping the other axis."""
    axis = 0 if direction[0] else 1
    parallel = point[axis]
    next_grid = parallel // step + 1 if direction[axis] > 0 else ceil_grid(parallel, step) - 1
    lead = list(point)
    lead[axis] = next_grid * step
    end = list(lead)
    end[1 - axis] = nearest_grid(lead[1 - axis], step) * step
    return [list(point), lead] + ([end] if end != lead else [])


def junction_landings(a, b, step):
    """Yield each legal grid approach and its exact contact on a wire segment."""
    if a[0] == b[0]:
        axis = 0
    elif a[1] == b[1]:
        axis = 1
    else:
        return
    along = 1 - axis
    low, high = sorted((a[along], b[along]))
    side = a[axis]
    approaches = range(side // step, ceil_grid(side, step) + 1)
    for position in range(ceil_grid(low, step), high // step + 1):
        raw = [0, 0]
        raw[axis], raw[along] = side, position * step
        for grid_side in approaches:
            point = (grid_side, position) if axis == 0 else (position, grid_side)
            yield point, tuple(raw), ([] if grid_side * step == side else [raw])


class GridObstacles:
    def __init__(self, step):
        self.step = step
        self.nodes = set()
        self.edges = set()
        self.on_wire = set()

    def block_point(self, point):
        x, y = point
        if x % self.step == y % self.step == 0:
            self.nodes.add((x // self.step, y // self.step))

    def block_box(self, left, bottom, right, top):
        xs = range(ceil_grid(left, self.step), right // self.step + 1)
        ys = range(ceil_grid(bottom, self.step), top // self.step + 1)
        self.nodes.update((x, y) for x in xs for y in ys)

    def add_segment(self, a, b, interior=None):
        nodes = segment_nodes(a, b, self.step)
        self.edges.update(zip(nodes, nodes[1:]))
        if interior is not None:
            interior.update(nodes)

    def allow_points(self, points):
        self.nodes.difference_update((x // self.step, y // self.step) for x, y in points
                                     if x % self.step == y % self.step == 0)

    def edge_free(self, a, b):
        return (min(a, b), max(a, b)) not in self.edges

    def path_clear(self, points):
        ends = {tuple(points[0]), tuple(points[-1])}
        for a, b in zip(points, points[1:]):
            nodes = segment_nodes(a, b, self.step)
            for x, y in nodes:
                if (x, y) in self.nodes and (x * self.step, y * self.step) not in ends:
                    return False
            if any(not self.edge_free(u, v) for u, v in zip(nodes, nodes[1:])):
                return False
        return True

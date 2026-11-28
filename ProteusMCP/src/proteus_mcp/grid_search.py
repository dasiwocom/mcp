"""Orthogonal grid search. The caller supplies geometry and legal targets."""
from heapq import heappop, heappush


def find_path(start, heading, targets, bounds, blocked, occupied, edge_free, can_finish):
    """Return a list of grid points ending at a legal target, or None."""
    if not targets or (start in blocked and start not in targets):
        return None
    low_x, low_y, high_x, high_y = bounds
    x_min = min(x for x, _ in targets)
    x_max = max(x for x, _ in targets)
    y_min = min(y for _, y in targets)
    y_max = max(y for _, y in targets)

    def estimate(x, y):
        return max(x_min - x, x - x_max, 0) + max(y_min - y, y - y_max, 0)

    initial = start, heading
    frontier = [(estimate(*start), 0, initial)]
    distance = {initial: 0}
    parent = {}
    while frontier:
        _, cost, state = heappop(frontier)
        if distance[state] != cost:
            continue
        point, direction = state
        if point in targets and can_finish(point, direction):
            path = [point]
            while state in parent:
                state = parent[state]
                path.append(state[0])
            return list(reversed(path))
        x, y = point
        straight_only = point in occupied and point != start
        for step in ((0, 1), (1, 0), (0, -1), (-1, 0)):
            turn = step != direction
            if (straight_only and turn) or step == (-direction[0], -direction[1]):
                continue
            nx, ny = next_point = x + step[0], y + step[1]
            if not (low_x <= nx <= high_x and low_y <= ny <= high_y):
                continue
            is_target = next_point in targets
            if (not is_target and next_point in blocked) or not edge_free(point, next_point):
                continue
            proposed = cost + 1 + 4 * turn + 2 * (not is_target and next_point in occupied)
            successor = (next_point, step)
            prior = distance.get(successor)
            if prior is None or proposed < prior:
                distance[successor] = proposed
                parent[successor] = state
                heappush(frontier, (proposed + estimate(nx, ny), proposed, successor))
    return None

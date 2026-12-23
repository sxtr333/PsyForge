"""Collision and pathfinding aligned with PsyForgeWhite/movement.gd."""

from __future__ import annotations

import heapq
import math
from typing import Sequence

# Studio movement.gd constants
RAD = 0.61
PATH_STEP = 0.06
GRID = 0.25
WALK_SPEED = 1.52

_OBJECT_RADIUS_IDLE = 0.58
_OBJECT_RADIUS_CARRY = 1.14


def _dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def figure_positions(
    standing_xz: tuple[tuple[float, float], tuple[float, float], tuple[float, float]],
    *,
    client_xz: tuple[float, float],
    psych_xz: tuple[float, float],
) -> tuple[tuple[float, float], ...]:
    return (
        standing_xz[0],
        standing_xz[1],
        standing_xz[2],
        client_xz,
        psych_xz,
    )


def blocked(
    x: float,
    z: float,
    *,
    selected: int,
    figures: Sequence[tuple[float, float]],
    object_xz: Sequence[tuple[float, float]],
    holding_idx: int | None,
    carrying: bool,
    skip_obj: int = -1,
) -> bool:
    margin = 0.35 if not carrying else 0.87
    if abs(x) > 5.27 - margin or abs(z) > 3.96 - margin:
        return True
    for i, (fx, fz) in enumerate(figures):
        if i == selected:
            continue
        distance = 0.805 if i < 3 else 1.15
        if carrying:
            distance += 0.43
        if math.hypot(x - fx, z - fz) < distance:
            return True
    for j, (ox, oz) in enumerate(object_xz):
        if j == skip_obj or (holding_idx is not None and j == holding_idx):
            continue
        thresh = _OBJECT_RADIUS_IDLE if not carrying else _OBJECT_RADIUS_CARRY
        if math.hypot(x - ox, z - oz) < thresh:
            return True
    return False


def clear_path(
    a: tuple[float, float],
    b: tuple[float, float],
    *,
    selected: int,
    figures: Sequence[tuple[float, float]],
    object_xz: Sequence[tuple[float, float]],
    holding_idx: int | None,
    carrying: bool,
    skip_obj: int = -1,
) -> bool:
    n = max(1, math.ceil(_dist(a, b) / PATH_STEP))
    for j in range(n + 1):
        t = j / n
        x = a[0] + (b[0] - a[0]) * t
        z = a[1] + (b[1] - a[1]) * t
        if blocked(
            x,
            z,
            selected=selected,
            figures=figures,
            object_xz=object_xz,
            holding_idx=holding_idx,
            carrying=carrying,
            skip_obj=skip_obj,
        ):
            return False
    return True


def _grid_id(ix: int, iz: int) -> int:
    return (iz + 15) * 41 + ix + 22


def path_to(
    origin: tuple[float, float],
    goal: tuple[float, float],
    *,
    selected: int,
    figures: Sequence[tuple[float, float]],
    object_xz: Sequence[tuple[float, float]],
    holding_idx: int | None,
    carrying: bool,
    skip_obj: int = -1,
) -> list[tuple[float, float]]:
    """Return waypoint list in (x, z); empty if unreachable."""
    if blocked(
        goal[0],
        goal[1],
        selected=selected,
        figures=figures,
        object_xz=object_xz,
        holding_idx=holding_idx,
        carrying=carrying,
        skip_obj=skip_obj,
    ):
        return []

    if clear_path(
        origin,
        goal,
        selected=selected,
        figures=figures,
        object_xz=object_xz,
        holding_idx=holding_idx,
        carrying=carrying,
        skip_obj=skip_obj,
    ):
        return [goal]

    nodes: dict[int, tuple[float, float]] = {0: origin, 1: goal}
    neighbors: dict[int, list[tuple[int, float]]] = {0: [], 1: []}

    def link(a_id: int, b_id: int) -> None:
        if b_id not in neighbors[a_id]:
            pa, pb = nodes[a_id], nodes[b_id]
            w = _dist(pa, pb)
            neighbors[a_id].append((b_id, w))
            neighbors[b_id].append((a_id, w))

    for iz in range(-15, 16):
        for ix in range(-20, 21):
            q = (ix * GRID, iz * GRID)
            if blocked(
                q[0],
                q[1],
                selected=selected,
                figures=figures,
                object_xz=object_xz,
                holding_idx=holding_idx,
                carrying=carrying,
                skip_obj=skip_obj,
            ):
                continue
            nid = _grid_id(ix, iz)
            nodes[nid] = q
            neighbors[nid] = []
            for dix, diz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                prev_id = _grid_id(ix - dix, iz - diz)
                if prev_id not in nodes:
                    continue
                pu = nodes[prev_id]
                max_edge = 0.56 if prev_id < 2 else 0.37
                if _dist(q, pu) < max_edge and clear_path(
                    q,
                    pu,
                    selected=selected,
                    figures=figures,
                    object_xz=object_xz,
                    holding_idx=holding_idx,
                    carrying=carrying,
                    skip_obj=skip_obj,
                ):
                    link(nid, prev_id)
            for special in (0, 1):
                if special in nodes:
                    pu = nodes[special]
                    if _dist(q, pu) < 0.56 and clear_path(
                        q,
                        pu,
                        selected=selected,
                        figures=figures,
                        object_xz=object_xz,
                        holding_idx=holding_idx,
                        carrying=carrying,
                        skip_obj=skip_obj,
                    ):
                        link(nid, special)

    if 0 not in neighbors or 1 not in neighbors:
        return []

    # Dijkstra 0 -> 1
    dist_map: dict[int, float] = {0: 0.0}
    prev: dict[int, int | None] = {0: None}
    heap: list[tuple[float, int]] = [(0.0, 0)]
    while heap:
        d, u = heapq.heappop(heap)
        if d > dist_map.get(u, math.inf):
            continue
        if u == 1:
            break
        for v, w in neighbors.get(u, []):
            nd = d + w
            if nd < dist_map.get(v, math.inf):
                dist_map[v] = nd
                prev[v] = u
                heapq.heappush(heap, (nd, v))

    if 1 not in dist_map:
        return []

    route: list[int] = []
    cur: int | None = 1
    while cur is not None:
        route.append(cur)
        cur = prev.get(cur)
    route.reverse()
    if len(route) < 2:
        return []

    points = [nodes[i] for i in route]
    result: list[tuple[float, float]] = []
    k = 0
    while k < len(points) - 1:
        next_k = len(points) - 1
        while next_k > k + 1 and not clear_path(
            points[k],
            points[next_k],
            selected=selected,
            figures=figures,
            object_xz=object_xz,
            holding_idx=holding_idx,
            carrying=carrying,
            skip_obj=skip_obj,
        ):
            next_k -= 1
        result.append(points[next_k])
        k = next_k
    return result


def path_length(waypoints: Sequence[tuple[float, float]], origin: tuple[float, float]) -> float:
    if not waypoints:
        return 0.0
    total = _dist(origin, waypoints[0])
    for i in range(len(waypoints) - 1):
        total += _dist(waypoints[i], waypoints[i + 1])
    return total


def approach_put(
    origin: tuple[float, float],
    target: tuple[float, float],
    *,
    selected: int,
    figures: Sequence[tuple[float, float]],
    object_xz: Sequence[tuple[float, float]],
    holding_idx: int,
) -> list[tuple[float, float]] | None:
    """Walk path while carrying; object may be placed at ``target`` separately."""
    tx, tz = target
    candidates: list[tuple[float, float]] = [(tx, tz)]
    for radius in (0.45, 0.65, 0.85, 1.05):
        for k in range(12):
            angle = 2 * math.pi * k / 12
            candidates.append((tx + radius * math.cos(angle), tz + radius * math.sin(angle)))
    for goal in candidates:
        if blocked(
            goal[0],
            goal[1],
            selected=selected,
            figures=figures,
            object_xz=object_xz,
            holding_idx=holding_idx,
            carrying=True,
        ):
            continue
        trail = path_to(
            origin,
            goal,
            selected=selected,
            figures=figures,
            object_xz=object_xz,
            holding_idx=holding_idx,
            carrying=True,
        )
        if trail:
            return trail
    return None


def approach_take(
    origin: tuple[float, float],
    dest: tuple[float, float],
    *,
    selected: int,
    figures: Sequence[tuple[float, float]],
    object_xz: Sequence[tuple[float, float]],
    obj_idx: int,
) -> tuple[list[tuple[float, float]], float] | None:
    """Path ending at arm's reach; returns (waypoints, facing_yaw_rad)."""
    dx, dz = dest[0] - origin[0], dest[1] - origin[1]
    length = math.hypot(dx, dz)
    if length < 0.1:
        vx, vz = 0.0, 1.0
    else:
        vx, vz = dx / length, dz / length
    for offset in (0, 1, -1, 2, -2, 3, -3, 4):
        angle = math.pi * offset / 4
        cos_a, sin_a = math.cos(angle), math.sin(angle)
        dir_x = vx * cos_a - vz * sin_a
        dir_z = vx * sin_a + vz * cos_a
        stop = (dest[0] - dir_x * RAD, dest[1] - dir_z * RAD)
        near = (dest[0] - dir_x * 0.69, dest[1] - dir_z * 0.69)
        if blocked(
            stop[0],
            stop[1],
            selected=selected,
            figures=figures,
            object_xz=object_xz,
            holding_idx=None,
            carrying=True,
            skip_obj=obj_idx,
        ):
            continue
        if not clear_path(
            near,
            stop,
            selected=selected,
            figures=figures,
            object_xz=object_xz,
            holding_idx=None,
            carrying=False,
            skip_obj=obj_idx,
        ):
            continue
        trail = path_to(
            origin,
            near,
            selected=selected,
            figures=figures,
            object_xz=object_xz,
            holding_idx=None,
            carrying=False,
            skip_obj=obj_idx,
        )
        if trail:
            trail.append(stop)
            facing = math.atan2(dir_x, dir_z)
            return trail, facing
    return None
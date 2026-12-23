"""Bounded regularized polygon overlay with exact rational boundary construction."""
from fractions import Fraction
from functools import cmp_to_key

from .polygon_mask import polygon_area
from .subtract_aligned import GridError


_REMEDY = (
    "Wellkit refuses results that touch at a point; move the vertex or edge of one "
    "input that meets the other there, so the boundaries overlap or stay apart"
)


def _cross(a, b):
    return a[0]*b[1] - a[1]*b[0]


def _sub(a, b):
    return a[0]-b[0], a[1]-b[1]


def _edges(ring):
    return list(zip(ring, ring[1:] + ring[:1]))


def _signed(ring):
    return sum(_cross(a, b) for a, b in _edges(ring)) / 2


def _on(p, a, b):
    return (_cross(_sub(b, a), _sub(p, a)) == 0
            and all(min(u, v) <= w <= max(u, v) for w, u, v in zip(p, a, b)))


def _meet(a, b, c, d):
    """Exact set of segment intersection endpoints (0, 1 or 2 points)."""
    u, v, delta = _sub(b, a), _sub(d, c), _sub(c, a)
    denominator = _cross(u, v)
    if denominator:
        t, s = _cross(delta, v)/denominator, _cross(delta, u)/denominator
        return {(a[0]+t*u[0], a[1]+t*u[1])} if 0 <= t <= 1 and 0 <= s <= 1 else set()
    if _cross(delta, u):
        return set()
    shared = sorted({p for p in (a, b, c, d) if _on(p, a, b) and _on(p, c, d)})
    return {shared[0], shared[-1]} if shared else set()


def _location(p, ring):
    inside = False
    for a, b in _edges(ring):
        if _on(p, a, b):
            return 0
        if (a[1] > p[1]) != (b[1] > p[1]):
            hit_x = a[0] + (p[1]-a[1])*(b[0]-a[0])/(b[1]-a[1])
            if hit_x > p[0]:
                inside = not inside
    return 1 if inside else -1


def _parse(polygon):
    # The existing public validator owns input limits and ring validity.
    polygon_area(polygon)
    rings = []
    for index, ring in enumerate(polygon['rings']):
        points = [tuple(Fraction(float(v)) for v in p) for p in ring[:-1]]
        if (_signed(points) > 0) != (index == 0):
            points.reverse()
        rings.append(points)
    return rings


def _sides(a, b, rings):
    middle = tuple((u+v)/2 for u, v in zip(a, b))
    locations = [_location(middle, ring) for ring in rings]
    for ring, location in zip(rings, locations):
        if location == 0:
            for c, d in _edges(ring):
                if _on(middle, c, d):
                    same = sum(u*v for u, v in zip(_sub(b, a), _sub(d, c))) > 0
                    return same, not same  # Every oriented ring has filled interior on its left.
    inside = locations[0] == 1 and all(v == -1 for v in locations[1:])
    return inside, inside


def _angle(u, v):
    half_u = 0 if u[1] > 0 or (u[1] == 0 and u[0] >= 0) else 1
    half_v = 0 if v[1] > 0 or (v[1] == 0 and v[0] >= 0) else 1
    if half_u != half_v:
        return -1 if half_u < half_v else 1
    cross = _cross(u, v)
    return -1 if cross > 0 else (1 if cross < 0 else 0)


def _canonical(ring):
    # Remove forward collinear vertices, retaining exact corners and orientation.
    while len(ring) >= 3:
        keep = [p for i, p in enumerate(ring)
                if _cross(_sub(p, ring[i-1]), _sub(ring[(i+1) % len(ring)], p))]
        if len(keep) == len(ring):
            break
        ring = keep
    seen = set()
    for point in ring:
        if point in seen:
            raise GridError('unsupported_topology', "ring", point,
                            'a result ring that does not pass twice through this point. ' + _REMEDY)
        seen.add(point)
    if len(ring) < 3 or _signed(ring) == 0:
        raise GridError(
            'unsupported_topology', "ring", ring,
            'at least 3 distinct vertices with nonzero area',
        )
    for i, (a, b) in enumerate(_edges(ring)):
        for j, (c, d) in enumerate(_edges(ring)):
            if j > i+1 and not (i == 0 and j == len(ring)-1) and _meet(a, b, c, d):
                raise GridError('unsupported_topology', "ring", min(_meet(a, b, c, d)),
                                'a result ring that does not touch itself at this point. ' + _REMEDY)
    start = min(range(len(ring)), key=ring.__getitem__)
    return ring[start:] + ring[:start]


def _cycles(boundary):
    outgoing = {}
    for a, b in boundary:
        outgoing.setdefault(a, []).append(b)
    following = {}
    for a, b in boundary:
        candidates = outgoing.get(b, [])
        if not candidates:
            raise GridError('unsupported_topology', "boundary", b, 'an outgoing edge at every vertex')
        ordered = sorted(candidates, key=cmp_to_key(lambda p, q: _angle(_sub(p, b), _sub(q, b))))
        reverse = _sub(a, b)
        earlier = [p for p in ordered if _angle(_sub(p, b), reverse) < 0]
        following[(a, b)] = (b, earlier[-1] if earlier else ordered[-1])
    if set(following.values()) != boundary:
        raise GridError(
            'unsupported_topology', "boundary", boundary,
            'closed cycles with one successor per edge',
        )
    visited, rings = set(), []
    for start in sorted(boundary):
        if start in visited:
            continue
        edge, ring = start, []
        while edge not in visited:
            visited.add(edge)
            ring.append(edge[0])
            edge = following[edge]
        if edge != start:
            raise GridError('unsupported_topology', "boundary", edge, 'a closed cycle')
        rings.append(_canonical(ring))
    return rings


def _round(rings):
    points = {p for ring in rings for p in ring}
    rounded = {p: tuple(Fraction(float(v)) for v in p) for p in points}
    if len(set(rounded.values())) != len(points):
        raise GridError('topology_rounding', "vertices", rounded, 'distinct rounded vertices')
    output = [[rounded[p] for p in ring] for ring in rings]
    for before, after in zip(rings, output):
        if (_signed(before) > 0) != (_signed(after) > 0) or _signed(after) == 0:
            raise GridError(
                'topology_rounding', "ring", after,
                'nonzero rounded area with the original orientation',
            )
    # Preserve segment contacts/overlap and ring containment after binary64 rounding.
    edges = [edge for ring in rings for edge in _edges(ring)]
    for i, (a, b) in enumerate(edges):
        for c, d in edges[i+1:]:
            if len(_meet(a, b, c, d)) != len(_meet(rounded[a], rounded[b], rounded[c], rounded[d])):
                raise GridError(
                    'topology_rounding', "edges", (a,b,c,d),
                    'the same intersections after rounding',
                )
    for i, ring in enumerate(rings):
        for j, other in enumerate(rings):
            if i != j:
                for point in ring:
                    if _location(point, other) != _location(rounded[point], output[j]):
                        raise GridError(
                            'topology_rounding', "point", point,
                            'the same containment after rounding',
                        )
    return output


def overlay_polygons(left, right, *, operation):
    """Return tuple of polygon dicts for a bounded regularized binary overlay.

    Operations: intersection, union, difference (left minus right),
    symmetric_difference. Inputs follow public polygon_mask.polygon_area.
    Isolated points/edges are omitted. Simple output components may touch at
    vertices; touching holes or non-simple rings fail rather than being repaired.
    """
    operations = {
        'intersection': lambda a, b: a and b,
        'union': lambda a, b: a or b,
        'difference': lambda a, b: a and not b,
        'symmetric_difference': lambda a, b: a != b,
    }
    if type(operation) is not str or operation not in operations:
        raise GridError('invalid_operation', "operation", operation, f'one of {tuple(operations)!r}')
    first, second = _parse(left), _parse(right)
    for label in ('crs', 'coordinate_unit'):
        if left[label] != right[label]:
            raise GridError(
                label + "_mismatch", label, right[label],
                f'the same value as the left polygon ({left[label]!r})',
            )
    a_edges = [edge for ring in first for edge in _edges(ring)]
    b_edges = [edge for ring in second for edge in _edges(ring)]
    splits = {edge: set(edge) for edge in a_edges+b_edges}
    for a, b in a_edges:
        for c, d in b_edges:
            shared = _meet(a, b, c, d)
            splits[(a, b)].update(shared)
            splits[(c, d)].update(shared)
    atoms = set()
    for points in splits.values():
        ordered = sorted(points)
        atoms.update(zip(ordered, ordered[1:]))
    if len(atoms) > 2048:
        raise GridError('output_limit', "edges", len(atoms), 'at most 2048 split edges')
    boundary, combine = set(), operations[operation]
    for a, b in sorted(atoms):
        al, ar = _sides(a, b, first)
        bl, br = _sides(a, b, second)
        l, r = combine(al, bl), combine(ar, br)
        if l != r:
            boundary.add((a, b) if l else (b, a))
    rings = _cycles(boundary)
    if sum(map(len, rings)) > 512:
        raise GridError('output_limit', "vertices", sum(map(len, rings)), 'at most 512 output vertices')
    exteriors = sorted((ring for ring in rings if _signed(ring) > 0), key=tuple)
    parts = [[outer] for outer in exteriors]
    for hole in (ring for ring in rings if _signed(ring) < 0):
        containing = [i for i, outer in enumerate(exteriors) if _location(hole[0], outer) == 1]
        if not containing:
            raise GridError('unsupported_topology', "hole", hole, 'strict containment by an exterior')
        owner = min(containing, key=lambda i: _signed(exteriors[i]))
        parts[owner].append(hole)
    for part in parts:
        part[1:] = sorted(part[1:], key=tuple)
        if len(part) > 9 or any(len(r) > 64 for r in part) or sum(map(len, part)) > 256:
            raise GridError(
                'output_limit', "rings", tuple(map(len, part)),
                'at most 9 rings, 64 vertices per ring and 256 vertices total',
            )
        # Existing validation forbids contacts between holes/exterior. Check exactly
        # before rounding so unsupported topology is distinguished from precision loss.
        for i, ring in enumerate(part):
            for other in part[i+1:]:
                contact = next((shared for a, b in _edges(ring) for c, d in _edges(other)
                                if (shared := _meet(a, b, c, d))), None)
                if contact:
                    raise GridError(
                        'unsupported_topology', "rings", min(contact),
                        'result rings that do not touch each other at this point. ' + _REMEDY,
                    )
    rounded = _round([ring for part in parts for ring in part])
    result, cursor = [], 0
    for part in parts:
        selected = rounded[cursor:cursor+len(part)]
        cursor += len(part)
        polygon = {'rings': [[[float(x), float(y)] for x, y in ring+ring[:1]] for ring in selected],
                   'crs': left['crs'], 'coordinate_unit': left['coordinate_unit']}
        try:
            polygon_area(polygon)
        except GridError as exc:
            if getattr(exc, 'code', None) == 'numeric_range':
                raise GridError(
                    'numeric_range', "area", exc.value,
                    'a representable area',
                    unit=exc.unit,
                ) from exc
            raise GridError(
                'topology_rounding', "polygon", polygon,
                'valid topology after rounding',
            ) from exc
        result.append(polygon)
    return tuple(result)

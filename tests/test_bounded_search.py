"""The one-parameter search behind the bounded fits."""
from math import inf

import pytest

from wellkit._kernels.bounded_search import bounded_minimum as search

GRID = [i/8 for i in range(9)]


def bounded_minimum(cost, grid, **options):
    return search(lambda x: (cost(x),), grid, **options)


@pytest.mark.parametrize("at", [1e-6, 0.03, 0.125, 0.4, 0.97, 1-1e-6])
def test_finds_a_minimum_in_any_interval(at):
    found = bounded_minimum(lambda x: (x-at)**2, reversed(GRID))
    assert found.at == pytest.approx(at, rel=1e-9)
    assert found.sampled == tuple((x-at)**2 for x in GRID)


@pytest.mark.parametrize(("at", "limit"), [(-1, 0), (0, 0), (1, 1), (3, 1)])
def test_returns_the_limit_itself_when_the_minimum_is_not_inside(at, limit):
    for offset in (0, 0.01):
        found = bounded_minimum(lambda x: (x-at)**2+offset, GRID)
        assert (found.at, found.solved) == (limit, ((limit-at)**2+offset,))


@pytest.mark.parametrize("limit", [0, 1])
def test_rounding_beside_a_limit_does_not_move_the_answer_off_it(limit):
    def objective(x):
        distance = abs(x-limit)
        return 0.1+distance-(1e-17 if 0 < distance < 1e-9 else 0)

    assert bounded_minimum(objective, [*GRID, 1e-17, 1-1e-12]).at == limit


@pytest.mark.parametrize("limit", [0, 1])
def test_the_caller_states_the_rounding_of_its_own_cost(limit):
    def fall(x):
        """Lower than the limit by 1e-13, in a cost whose default rounding is 4e-16."""
        return 0.01-(1e-13 if 0 < abs(x-limit) < 1e-9 else 0)+max(0, abs(x-limit)-1e-9)

    nodes = [*GRID, 1e-10, 1-1e-10]
    asked = []
    assert bounded_minimum(fall, nodes).at != limit
    assert bounded_minimum(fall, nodes, rounding=lambda x: asked.append(x) or 2e-13).at == limit
    assert bounded_minimum(fall, nodes, rounding=lambda x: 5e-14).at != limit
    assert limit in asked


def test_a_shallow_minimum_away_from_the_limits_is_kept():
    found = bounded_minimum(lambda x: 1e-20*(1+(x-0.3)**2), GRID)
    assert found.at == pytest.approx(0.3, rel=1e-6)


@pytest.mark.parametrize("scale", [1e-9, 1, 1e9])
def test_log_intervals_stay_inside_positive_limits(scale):
    seen = []

    def objective(x):
        seen.append(x)
        return (x/scale-3)**2

    found = bounded_minimum(objective, [scale*10**(i/4) for i in range(-8, 9)], log=True)
    assert found.at == pytest.approx(3*scale, rel=1e-9)
    assert min(seen) == scale*1e-2 and max(seen) == scale*1e2


@pytest.mark.parametrize("at", [0.5+1e-3, 0.5-1e-3])
def test_nodes_that_differ_by_rounding_do_not_hide_a_minimum(at):
    nodes = GRID+[0.5+1e-16, 0.5+2e-16, 0.5-1e-16, 1-1e-16]
    assert bounded_minimum(lambda x: (x-at)**2, nodes).at == pytest.approx(at, rel=1e-9)


def test_a_plateau_is_refined_at_its_edges_only():
    calls = []

    def objective(x):
        calls.append(x)
        return max(abs(x-0.5), 0.3)**2

    found = bounded_minimum(objective, [i/64 for i in range(65)])
    assert found.solved == (0.3**2,)
    assert len(calls) < 65+2*110


def test_the_lowest_of_several_minima_wins_and_a_tie_goes_to_the_lower_x():
    assert bounded_minimum(lambda x: min((x-0.2)**2+1e-6, (x-0.8)**2), GRID).at == pytest.approx(0.8)
    assert bounded_minimum(lambda x: 0.0 if x in (0.25, 0.75) else 1.0, GRID).at == 0.25


def test_returns_what_was_solved_with_the_cost_and_breaks_ties_by_it():
    found = search(lambda x: ((x-0.4)**2, 10*x), GRID)
    assert found.solved == ((found.at-0.4)**2, 10*found.at)
    assert search(lambda x: (1.0, -x), GRID).at == 1


def test_one_node_and_a_range_of_one_ulp():
    assert bounded_minimum(lambda x: x, [2.0]) == (2.0, (2.0,), (2.0,))
    assert bounded_minimum(lambda x: 2-x, [1.0, 1.0000000000000002]).sampled == (1.0, 2-1.0000000000000002)
    assert bounded_minimum(lambda x: inf if x == 0 else x, [0, 1, 2]).at == pytest.approx(0, abs=1e-9)

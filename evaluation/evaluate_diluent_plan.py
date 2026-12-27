"""Independent check of wellkit.diluent_plan against the ideal mass balance, on random groups.

Run with the installed wheel's python -I. The expectation is written here from the mass balance
and does not call wellkit.diluent. It is not a field uncertainty.
"""
import json
from math import isclose
from random import Random

from wellkit import diluent_plan

WATER = 999.016


def density(api):
    return WATER * 141.5 / (131.5 + api)


def gravity(kg_m3):
    return 141.5 * WATER / kg_m3 - 131.5


def main(groups=200, seed=7):
    random = Random(seed)
    for _ in range(groups):
        target = random.uniform(10, 20)
        rows = [(f"w{index}", random.uniform(1, 500), random.uniform(7, 24),
                 random.uniform(30, 70), random.uniform(0, 300))
                for index in range(random.randint(1, 8))]
        wells = [diluent_plan.WellDiluent(well=n, crude_stb_d=c, crude_api=a, diluent_api=b,
                                          diluent_stb_d=d) for n, c, a, b, d in rows]
        result = diluent_plan.diluent_balance(wells, target_api=target, volume_method="ideal")
        needs = [c * max(0.0, (density(a) - density(target)) / (density(target) - density(b)))
                 for _, c, a, b, _ in rows]
        mass = sum(c * density(a) + d * density(b) for _, c, a, b, d in rows)
        volume = sum(c + d for _, c, _, _, d in rows)
        for row, need in zip(result.wells, needs):
            assert isclose(row.needed_diluent_stb_d, need, rel_tol=1e-8, abs_tol=1e-8)
        assert isclose(result.pool_blend_api, gravity(mass / volume), rel_tol=1e-9)
        if sum(needs) > 0:
            total = random.uniform(0, 1000)
            share = diluent_plan.share_diluent(wells, total_diluent_stb_d=total,
                                               target_api=target, volume_method="ideal")
            for row, need in zip(share.wells, needs):
                assert isclose(row.shared_diluent_stb_d, total * need / sum(needs),
                               rel_tol=1e-8, abs_tol=1e-8)
    print(json.dumps({"groups": groups, "seed": seed, "passed": True}))


if __name__ == "__main__":
    main()

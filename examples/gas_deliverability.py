"""Open flow and rate at a sandface pressure from a modified isochronal gas well test.

The test is synthetic.
"""
from wellkit import gas_deliverability as gd

# rate Mscf/d, flowing psia, shut-in before the period psia
periods = ((1500, 2755, 3000), (2600, 2504, 2985), (3700, 2180, 2968), (4800, 1765, 2950))
points = tuple(gd.FlowPoint(gas_rate_mscf_day=q, flowing_pressure_psia=flowing,
                            shut_in_pressure_psia=shut_in) for q, flowing, shut_in in periods)
extended = gd.FlowPoint(gas_rate_mscf_day=3900, flowing_pressure_psia=1900,
                        shut_in_pressure_psia=3000)

for name, fit in (("back pressure", gd.fit_back_pressure(points, stabilized_point=extended)),
                  ("laminar-turbulent", gd.fit_laminar_turbulent(points,
                                                                 stabilized_point=extended))):
    at = gd.rate_at_pressure(fit, flowing_pressure_psia=1500)
    worst = max(map(abs, fit.rate_residuals_percent))
    print(f"{name:17} open flow {fit.open_flow_mscf_day:6.0f} Mscf/d "
          f"({fit.open_flow_over_largest_rate:.2f} times the largest rate tested); at 1500 psia "
          f"{at.gas_rate_mscf_day:6.0f} Mscf/d; worst residual {worst:.1f} %")

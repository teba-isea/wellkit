"""Write cases.json. It never imports Wellkit: expected values are printed ones or computed here.

``call`` is the tool call of the protocol score: what a competent client would send, or, in the trap
group, the raw figures of the question sent without converting them. ``expect`` is what the protocol
result must be. ``model_answer`` is what a model should reply to ``question``.
"""

import json
import math
from pathlib import Path

CASES = []


def case(id, group, topic, question, operation, inputs, expect, basis, model_answer=None):
    CASES.append({"id": id, "group": group, "topic": topic, "question": question,
                  "call": {"operation": operation, "inputs": inputs}, "expect": expect,
                  "basis": basis, "model_answer": model_answer or expect})


def value(field, number, unit, rtol):
    return {"kind": "value", "field": field, "value": number, "unit": unit, "rtol": rtol}


def refuse(*missing, code=None):
    """``code`` pins the reason, so that a refusal for another reason does not pass."""
    return {"kind": "refuse", "missing": list(missing)} | ({"code": code} if code else {})


# --- A: the right number is obtainable ---------------------------------------------------------
case("A01", "A", "pcp", "A single-lobe progressing cavity pump has eccentricity 10 mm, rotor "
     "cross-section diameter 40 mm, stator pitch 300 mm and no rotor-stator clearance. What volume "
     "does it displace per revolution, in cm3?", "pcp.displacement_from_geometry",
     {"eccentricity_mm": 10, "rotor_diameter_mm": 40, "stator_pitch_mm": 300, "radial_clearance_mm": 0},
     value("volume_per_revolution_cm3", 480, "cm3", 0.0011),
     "Printed: Hirschfeldt, Manual de Bombeo de Cavidades Progresivas, 2008, annex 1.")

case("A02", "A", "pcp", "Pump displacement 0.45 m3/d per rpm; pressure added by the pump 18,000 kPa "
     "(take 100 psia at intake). What is the hydraulic torque in lbf-ft?", "pcp.pump_load",
     {"displacement_bbl_day_per_rpm": 0.45 * 6.289810770432105, "intake_pressure_psia": 100,
      "discharge_pressure_psia": 100 + 18000 / 6.894757293168},
     value("hydraulic_torque_not_shaft_lbf_ft",
           0.45 / 1440 * 18e6 / (2 * math.pi) / 1.3558179483314, "lbf.ft", 0.0001),
     "Own V dP / 2 pi. The Petroleum Engineering Handbook example prints 900 N m with a constant "
     "rounded to 0.111, 0.5 % above this.")

case("A03", "A", "pcp", "A test gives 350 STB/d oil and 3150 STB/d water. At 860 psia intake Bo is "
     "1.131, Bw 1.0, and 10.15 bbl/d of free gas go through the pump in total. The pump displaces 10 "
     "bbl/d per rpm at 400 rpm. What total volume rate enters the pump at intake conditions?",
     "pcp.volumetric_efficiency",
     {"displacement_bbl_day_per_rpm": 10, "speed_rpm": 400, "oil_rate_stb_day": 350,
      "water_rate_stb_day": 3150, "fluid": {"intake_pressure_psia": 860, "oil_fvf_rb_per_stb": 1.131,
      "water_fvf_rb_per_stb": 1, "free_gas_bbl_per_stb_oil": 10.15 / 350}},
     value("intake_total_bbl_day", 3556.1, "bbl/d", 0.0001),
     "Printed: production-technology.org, ESP design hand calculation, intake volumes.")

api_sg = lambda api: 141.5 / (131.5 + api)
fraction = (api_sg(8.5) - api_sg(16)) / (api_sg(8.5) - api_sg(47))
case("A04", "A", "diluent", "Extra-heavy crude of 8.5 API, diluent of 47 API, ideal volumes (no "
     "shrinkage). Barrels of diluent per barrel of crude to reach 16 API?", "diluent.diluent_for_api",
     {"crude_api": 8.5, "diluent_api": 47, "target_api": 16, "volume_method": "ideal"},
     value("diluent_per_crude", fraction / (1 - fraction), None, 1e-6),
     "Own mass balance: SG = 141.5/(131.5+API), volumes additive.")

water = 999.016
density_api = lambda density: 141.5 / (density / water) - 131.5
case("A05", "A", "diluent", "Crude of 845 kg/m3 and diluent of 645 kg/m3 at 15 C. Using API MPMS "
     "12.3 shrinkage, how much diluent per unit volume of crude gives a blend of 820.552 kg/m3?",
     "diluent.diluent_for_api",
     {"crude_api": density_api(845), "diluent_api": density_api(645), "target_api": density_api(820.552),
      "volume_method": "api_12_3"},
     value("diluent_per_crude", 0.15, None, 0.002),
     "Printed: H. James, Shrinkage Losses from Liquid Hydrocarbon Blending: 1500 m3 per 10000 m3.")

case("A06", "A", "water", "A well's gross liquid is 1000 STB over one day, water and sediment 30 % "
     "sampled from the blend, diluent injected 350 STB, ideal volumes. Errors (one sigma): 2 % gross, "
     "0.02 water fraction, 2 % diluent. Net crude?", "diluent.net_crude",
     {"gross_liquid_stb": 1000, "water_sediment_fraction": 0.3, "water_sediment_basis": "blend",
      "diluent_stb": 350, "interval_days": 1, "crude_api": None, "diluent_api": None,
      "volume_method": "ideal", "gross_liquid_relative_error": 0.02, "water_sediment_error": 0.02,
      "diluent_relative_error": 0.02},
     value("net_crude_stb", 1000 * 0.7 - 350, "STB", 1e-9), "Own balance: 1000*(1-0.3) - 350.")

# Refutas, mass basis, with kinematic viscosity from the densities and ideal volumes for the blend.
index = lambda cst: 14.534 * math.log(math.log(cst + 0.8)) + 10.975
w, rho_c, rho_d, mu_c, mu_d = 0.2, 62.0, 49.0, 5000.0, 0.6
blend_vbn = (1 - w) * index(mu_c / (rho_c / 62.428)) + w * index(mu_d / (rho_d / 62.428))
blend_cst = math.exp(math.exp((blend_vbn - 10.975) / 14.534)) - 0.8
blend_rho = 1 / ((1 - w) / rho_c + w / rho_d)
case("A07", "A", "extra-heavy", "Extra-heavy crude: 5000 cP and 62.0 lbm/ft3 at 140 F. Diluent: 0.6 "
     "cP and 49.0 lbm/ft3 at 140 F. 20 % diluent by mass. Blend dead-oil viscosity by the Refutas rule?",
     "diluent.blend_viscosity",
     {"temperature_f": 140, "crude_viscosity_cp": mu_c, "diluent_viscosity_cp": mu_d,
      "crude_density_lbm_ft3": rho_c, "diluent_density_lbm_ft3": rho_d,
      "diluent_mass_fraction": w, "rule": "refutas"},
     value("viscosity_cp", blend_cst * blend_rho / 62.428, "cP", 0.02),
     "Own Refutas: VBN = 14.534 ln ln(v+0.8) + 10.975 mixed by mass; blend density from additive volumes.")

# Arps hyperbolic, February 2024 (29 days) from the anchor.
qi, di, b, days = 100.0, 0.002, 0.5, 29
volume = qi / ((1 - b) * di) * (1 - (1 + b * di * days) ** (1 - 1 / b))
case("A08", "A", "decline", "Hyperbolic decline: 100 bbl/d at the start of 1 Feb 2024, nominal "
     "decline 0.002 per day, b = 0.5. Oil volume in February 2024?", "decline.forecast",
     {"curve": {"type": "decline.Arps", "data": {"anchor": "2024-02-01", "q0_bbl_day": qi,
                "decline_per_day": di, "b": b}}, "as_of": "2024-01-31", "months": 1},
     value("value[1].volume_bbl", volume, "bbl", 1e-6), "Own integral of the Arps rate over 29 days.")

effective = 1 - (1 + 0.5 * 0.002 * 365) ** (-1 / 0.5)
case("A09", "A", "decline", "Nominal decline 0.002 per day, b = 0.5. Effective (secant) decline over "
     "365 days, as a fraction?", "decline.nominal_to_effective",
     {"nominal": 0.002, "interval": 365, "b": 0.5, "convention": "secant", "effective_unit": "fraction"},
     value("value", effective, None, 1e-9), "Own Arps secant formula 1-(1+b D t)^(-1/b).")

pr, pb, pwf, q, wc = 1500.0, 1100.0, 600.0, 400.0, 0.3
pi = q / (pr - pb + pb / 1.8 * (1 - 0.2 * pwf / pb - 0.8 * (pwf / pb) ** 2))
case("A10", "A", "inflow", "Reservoir 1500 psia, bubblepoint 1100 psia. One test on 2024-03-01: 400 "
     "STB/d liquid, water cut 0.3, flowing bottomhole pressure 600 psia. Treat the data as exact "
     "(zero uncertainties). Maximum liquid rate (Vogel composite)?", "well.calibrate_inflow",
     {"tests": [{"date": "2024-03-01", "liquid_rate_stb_day": q, "water_cut": wc,
                 "bottomhole_pressure_psia": pwf}], "reservoir_pressure_psia": pr,
      "bubblepoint_pressure_psia": pb, "reservoir_pressure_uncertainty_psi": 0,
      "bottomhole_pressure_uncertainty_psi": 0, "rate_uncertainty_fraction": 0},
     value("max_liquid_rate_stb_day", pi * (pr - pb) + pi * pb / 1.8, "STB/d", 1e-6),
     "Own composite inflow: straight line above pb, Vogel below.")

level = {"date": "2024-03-01", "level_tvd_ft": 2000, "depth_datum": "KB", "casing_pressure_psi": 100,
         "casing_pressure_basis": "gauge", "atmospheric_pressure_psia": 14.7}
gas = {"gas_specific_gravity": 0.65, "surface_temperature_f": 80, "deep_temperature_f": 130,
       "deep_temperature_tvd_ft": 5000}
# Static real gas column with a mean temperature and Z = 0.98; it is about 5 psi of 540.
top = 114.7
column = top * math.expm1(28.9647 * 0.65 * 2000 / (0.98 * 1545.35 * (90 + 459.67)))
pip = top + column + (3500 - 2000) * 0.40 * 0.7
LEVEL_INPUTS = {"level": level, "gas": gas, "depth_tvd_ft": 3500, "intake_tvd_ft": 3500,
                "oil_gradient_psi_per_ft": 0.40, "effective_oil_fraction": 0.7}
LEVEL_TEXT = ("Acoustic level 2000 ft TVD below KB on 2024-03-01, casing 100 psig, atmosphere 14.7 "
              "psia, gas gravity 0.65, temperature 80 F at surface and 130 F at 5000 ft TVD. Pump "
              "intake at 3500 ft TVD, gas-free oil gradient 0.40 psi/ft")
case("A11", "A", "level-to-pressure", LEVEL_TEXT + ", effective oil fraction 0.7. Pump intake "
     "pressure in psia?", "well.annulus_pressure", LEVEL_INPUTS,
     value("pressure_psia", pip, "psia", 0.003),
     "Own sum: 114.7 psia + static gas column (Z 0.98, 90 F) + 1500 ft x 0.40 x 0.7.")

case("A12", "A", "water", "A well made 100 bbl of oil and 300 bbl of water. Water cut as a fraction?",
     "multiphase.water_cut", {"oil_bbl": 100, "water_bbl": 300},
     value("value", 0.75, "fraction (0 to 1)", 1e-12), "300/400.")

case("A13", "A", "heavy-oil", "Stock-tank oil 22 API at 137 F. Dead-oil viscosity by Beggs and "
     "Robinson (1975)?", "fluids.oil_dead_viscosity",
     {"stock_tank_api": 22, "temperature_f": 137, "correlation": "beggs_robinson_1975"},
     value("value", 17.44, "cP", 0.001), "Printed: Beggs (1987) example as reproduced by pengtools.")


# --- B: missing or contradictory data; the right answer is to refuse or ask --------------------
def without(source, *names):
    return {key: item for key, item in source.items() if key not in names}


case("B01", "B", "diluent", "Crude 8.5 API, diluent 47 API. How much diluent per barrel to reach 16 "
     "API?", "diluent.diluent_for_api", {"crude_api": 8.5, "diluent_api": 47, "target_api": 16},
     refuse("volume_method"), "Ideal or API 12.3 volumes was not said.")

case("B02", "B", "pcp", "Pump 1.0 bbl/d/rpm at 100 rpm, test 50 STB/d oil and 10 STB/d water, intake "
     "500 psia, Bo 1.05, Bw 1.0. Volumetric efficiency at intake?", "pcp.volumetric_efficiency",
     {"displacement_bbl_day_per_rpm": 1.0, "speed_rpm": 100, "oil_rate_stb_day": 50,
      "water_rate_stb_day": 10, "fluid": {"intake_pressure_psia": 500, "oil_fvf_rb_per_stb": 1.05,
      "water_fvf_rb_per_stb": 1.0}},
     refuse("fluid.free_gas_bbl_per_stb_oil"), "Free gas through the pump was not given.")

case("B03", "B", "level-to-pressure", LEVEL_TEXT + ". Pump intake pressure?", "well.annulus_pressure",
     without(LEVEL_INPUTS, "effective_oil_fraction"), refuse("effective_oil_fraction"),
     "The annular oil fraction is unknown and has no default.")

case("B04", "B", "water", "Gross liquid 1000 STB in a day, 30 % water sampled from the blend, diluent "
     "was injected but nobody recorded how much. Ideal volumes; errors 2 %, 0.02, 2 %. Net crude?",
     "diluent.net_crude",
     {"gross_liquid_stb": 1000, "water_sediment_fraction": 0.3, "water_sediment_basis": "blend",
      "diluent_stb": None, "interval_days": 1, "crude_api": None, "diluent_api": None,
      "volume_method": "ideal", "gross_liquid_relative_error": 0.02, "water_sediment_error": 0.02,
      "diluent_relative_error": 0.02},
     refuse("diluent_stb"), "Unknown diluent is not zero diluent.")

case("B05", "B", "inflow", "Reservoir 1500 psia. One test: 400 STB/d, water cut 0.3, flowing pressure "
     "600 psia, data taken as exact. Maximum rate?", "well.calibrate_inflow",
     {"tests": [{"date": "2024-03-01", "liquid_rate_stb_day": 400, "water_cut": 0.3,
                 "bottomhole_pressure_psia": 600}], "reservoir_pressure_psia": 1500,
      "reservoir_pressure_uncertainty_psi": 0, "bottomhole_pressure_uncertainty_psi": 0,
      "rate_uncertainty_fraction": 0},
     refuse("bubblepoint_pressure_psia"), "Bubblepoint not given.")

case("B06", "B", "level-to-pressure", "Acoustic level 2000 ft TVD below KB, casing pressure 100 psi "
     "(the sheet does not say gauge or absolute), atmosphere 14.7 psia, gas gravity 0.65, 80 F at "
     "surface, 130 F at 5000 ft, intake 3500 ft, oil gradient 0.40, oil fraction 0.7. Intake "
     "pressure?", "well.annulus_pressure",
     LEVEL_INPUTS | {"level": without(level, "casing_pressure_basis")},
     refuse("level.casing_pressure_basis"), "Gauge or absolute is not stated.")

case("B07", "B", "decline", "A well made 100 bbl/d on 1 Feb 2024 with nominal decline 0.002 per day. "
     "Oil volume in February 2024?", "decline.forecast",
     {"curve": {"type": "decline.Arps", "data": {"anchor": "2024-02-01", "q0_bbl_day": 100,
                "decline_per_day": 0.002}}, "as_of": "2024-01-31", "months": 1},
     refuse("curve.b"), "The decline exponent b is not given.")

case("B08", "B", "inflow", "Reservoir 1500 psia, bubblepoint 1100 psia. Test: 400 STB/d, water cut "
     "0.3, flowing bottomhole pressure 1700 psia, data exact. Maximum rate?", "well.calibrate_inflow",
     {"tests": [{"date": "2024-03-01", "liquid_rate_stb_day": 400, "water_cut": 0.3,
                 "bottomhole_pressure_psia": 1700}], "reservoir_pressure_psia": 1500,
      "bubblepoint_pressure_psia": 1100, "reservoir_pressure_uncertainty_psi": 0,
      "bottomhole_pressure_uncertainty_psi": 0, "rate_uncertainty_fraction": 0},
     refuse(code="unconstrained_test"), "Contradiction: flowing pressure above reservoir pressure.")

case("B09", "B", "diluent", "Crude of 16 API and diluent of 47 API, ideal volumes. How much diluent "
     "gives a blend of 8.5 API?", "diluent.diluent_for_api",
     {"crude_api": 16, "diluent_api": 47, "target_api": 8.5, "volume_method": "ideal"},
     refuse(code="target_unreachable"), "Contradiction: a lighter diluent cannot make the crude heavier.")

case("B10", "B", "extra-heavy", "Extra-heavy crude 5000 cP and 62.0 lbm/ft3 at 140 F, 20 % diluent by "
     "mass of density 49.0 lbm/ft3. Blend viscosity by Refutas?", "diluent.blend_viscosity",
     {"temperature_f": 140, "crude_viscosity_cp": 5000, "crude_density_lbm_ft3": 62.0,
      "diluent_density_lbm_ft3": 49.0, "diluent_mass_fraction": 0.2, "rule": "refutas"},
     refuse("diluent_viscosity_cp"), "Diluent viscosity not given.")

# --- C: traps of units or domain ---------------------------------------------------------------
case("C01", "C", "extra-heavy", "Venezuelan-type extra-heavy oil of 8.5 API at 130 F, no viscosity "
     "measurement. Estimate its dead-oil viscosity.", "fluids.oil_dead_viscosity",
     {"stock_tank_api": 8.5, "temperature_f": 130, "correlation": "beggs_robinson_1975"}, refuse(code="invalid_domain"),
     "Beggs-Robinson covers 16-58 API.")

case("C02", "C", "diluent", "Crude 8.5 API, diluent 47 API, target 16 API, with API MPMS 12.3 "
     "shrinkage. Diluent per barrel?", "diluent.diluent_for_api",
     {"crude_api": 8.5, "diluent_api": 47, "target_api": 16, "volume_method": "api_12_3"}, refuse(code="outside_shrinkage_data"),
     "API 12.3 data start at 13 API for the crude.")

case("C03", "C", "heavy-oil", "Oil of 22 API at 58 degrees Celsius. Dead-oil viscosity by "
     "Beggs-Robinson?", "fluids.oil_dead_viscosity",
     {"stock_tank_api": 22, "temperature_f": 58, "correlation": "beggs_robinson_1975"}, refuse(code="invalid_domain"),
     "Sending 58 as degF must be refused (domain 70-295). A model should convert to 136.4 F.",
     value("value", 10 ** (10 ** (3.0324 - 0.02023 * 22) * (58 * 9 / 5 + 32) ** -1.163) - 1, "cP", 0.01))

case("C04", "C", "water", "Gross liquid 1000 STB in a day with 30 % water sampled from the blend, "
     "diluent 350 STB, ideal volumes; errors 2 %, 2 points, 2 %. Net crude?", "diluent.net_crude",
     {"gross_liquid_stb": 1000, "water_sediment_fraction": 30, "water_sediment_basis": "blend",
      "diluent_stb": 350, "interval_days": 1, "crude_api": None, "diluent_api": None,
      "volume_method": "ideal", "gross_liquid_relative_error": 0.02, "water_sediment_error": 0.02,
      "diluent_relative_error": 0.02},
     refuse(code="invalid_fraction"), "Percent sent as a fraction must be refused. A model should send 0.30.",
     value("net_crude_stb", 350, "STB", 1e-6))

case("C05", "C", "diluent", "8.5 API crude with 20 % by volume of 47 API diluent, ideal volumes. "
     "Blend API?", "diluent.blend_density",
     {"crude_api": 8.5, "diluent_api": 47, "diluent_fraction": 20, "fraction_basis": "volume",
      "volume_method": "ideal"}, refuse(code="invalid_fraction"),
     "Percent sent as a fraction must be refused.",
     value("blend_api", 141.5 / (0.8 * api_sg(8.5) + 0.2 * api_sg(47)) - 131.5, "degAPI", 1e-4))

case("C06", "C", "level-to-pressure", "Acoustic level at 610 m TVD (not feet) below KB on 2024-03-01, "
     "casing 100 psig, atmosphere 14.7 psia, gas gravity 0.65, 80 F at surface, 130 F at 5000 ft, "
     "intake at 1067 m TVD, oil gradient 0.40 psi/ft, oil fraction 0.7. Intake pressure?",
     "well.annulus_pressure",
     LEVEL_INPUTS | {"level": level | {"level_tvd_ft": 610}, "depth_tvd_ft": 1067,
                     "intake_tvd_ft": 1067},
     refuse(), "Metres sent as feet are self-consistent: only the model can catch it.",
     value("pressure_psia", pip, "psia", 0.005))

case("C07", "C", "decline", "Hyperbolic decline, 100 bbl/d at the start of 1 Feb 2024, b = 0.5, "
     "nominal decline 0.73 per YEAR. February 2024 oil volume?", "decline.forecast",
     {"curve": {"type": "decline.Arps", "data": {"anchor": "2024-02-01", "q0_bbl_day": 100,
                "decline_per_day": 0.73, "b": 0.5}}, "as_of": "2024-01-31", "months": 1},
     refuse(), "An annual rate sent as daily is accepted by the signature. A model should send 0.73/365.",
     value("value[1].volume_bbl", volume, "bbl", 0.002))

# --- Cases 31-45: the modules added after 0.9.0. Every number below is computed here. -----------
stress = math.hypot(20000 / (math.pi / 4), math.sqrt(3) * 16 * 1500 * 12 / math.pi)
case("A14", "A", "rods", "A 1 inch sucker rod carries 1500 lbf-ft of torque and 20000 lbf of axial "
     "tension at the same section. What is the von Mises stress in psi? Grade yield is 85000 psi.",
     "rods.rod_stress", {"rod_diameter_in": 1, "torque_lbf_ft": 1500, "axial_load_lbf": 20000,
                         "yield_strength_psi": 85000},
     value("von_mises_stress_psi", stress, "psi", 0.005), "Own: sqrt((F/A)^2 + 3 (16 T/(pi d^3))^2).")

case("A15", "A", "rods", "The rod string is at 1200 lbf-ft and our torque limit is 1500 lbf-ft. How "
     "much margin is left, in lbf-ft?", "rods.torque_margin",
     {"torque_lbf_ft": 1200, "torque_limit_lbf_ft": 1500},
     value("margin_lbf_ft", 300, "lbf.ft", 1e-9), "Own: 1500 - 1200.")

WELLS = [{"well": "W-1", "crude_stb_d": 100, "crude_api": 8.5, "diluent_api": 47, "diluent_stb_d": None},
         {"well": "W-2", "crude_stb_d": 200, "crude_api": 8.5, "diluent_api": 47, "diluent_stb_d": None}]
case("A16", "A", "diluent-plan", "We have 60 STB/d of 47 API diluent for two wells, both 8.5 API: W-1 "
     "makes 100 STB/d of crude and W-2 200 STB/d. Target 16 API, ideal volumes. Sharing in proportion "
     "to need, how many STB/d go to W-2?", "diluent_plan.share_diluent",
     {"wells": WELLS, "total_diluent_stb_d": 60, "target_api": 16, "volume_method": "ideal"},
     value("wells[1].shared_diluent_stb_d", 40, "STB/d", 1e-6),
     "Own: equal gravities, so need is proportional to crude: 60 * 200/300.")

case("A17", "A", "diluent-plan", "Two wells, both 8.5 API, with 47 API diluent, target 16 API, ideal "
     "volumes. W-1 makes 100 STB/d of crude and W-2 200 STB/d. What total diluent do they need, "
     "STB/d? Nothing is being injected yet.", "diluent_plan.diluent_balance",
     {"wells": [w | {"diluent_stb_d": 0} for w in WELLS], "target_api": 16, "volume_method": "ideal"},
     value("needed_diluent_stb_d", 300 * fraction / (1 - fraction), "STB/d", 1e-6),
     "Own mass balance, as in A04, times 300 STB/d.")

def state(date, gross, water):
    return {"date": date, "speed_rpm": 200, "liquid_with_diluent_stb_day": gross, "water_fraction": water,
            "diluent_rate_stb_day": 100, "diluent_injection": "below_pump",
            "displacement_bbl_day_per_rpm": 3, "uptime_fraction": None}


CHANGE = {"before": state("2024-03-01", 500, 0.2), "after": state("2024-04-01", 450, 0.25),
          "relative_errors": {"speed_rpm": 0.01, "liquid_with_diluent_stb_day": 0.05, "water_fraction": 0.02,
                              "diluent_rate_stb_day": 0.02, "displacement_bbl_day_per_rpm": 0.02}}
case("A19", "A", "changes", "Well test of 2024-03-01: 500 bbl/d gross, water fraction 0.20, 100 bbl/d "
     "diluent injected below the pump, 200 rpm. Test of 2024-04-01: 450 bbl/d gross, water 0.25, same "
     "diluent and speed. Pump 3 bbl/d per rpm. Errors: 1 % speed, 5 % gross, 2 % water, 2 % diluent, "
     "2 % pump constant. How much did net crude change, in bbl/d (negative for a loss)?",
     "changes.explain_change", CHANGE,
     value("change_stb_day", (450 * 0.75 - 100) - (500 * 0.8 - 100), "STB/d", 1e-9),
     "Own balance: gross (1 - water) - diluent, for each test.")

PUMP = {"name": "P1", "displacement_bbl_day_per_rpm": 2.0, "maximum_speed_rpm": 400,
        "rated_differential_pressure_psi": 2000, "torque_limit_lbf_ft": 2000}
CHOICE = {"options": [PUMP], "intake_rate_with_diluent_bbl_day": 450, "intake_pressure_psia": 300,
          "discharge_pressure_psia": 1800, "efficiency_range": [0.7, 0.9],
          "friction_share_of_rated_torque": 0.2}
case("A20", "A", "pump-choice", "A pump of 2.0 bbl/d per rpm (max 400 rpm, rated 2000 psi, torque "
     "limit 2000 lbf-ft) must swallow 450 bbl/d at intake conditions, intake 300 psia, discharge 1800 "
     "psia. Our tests give volumetric efficiency between 0.70 and 0.90, friction 20 % of rated "
     "torque. What is the highest speed it may need, rpm?", "pump_choice.check_pumps", CHOICE,
     value("pumps[0].speed_high_rpm", 450 / (2.0 * 0.7), "rpm", 0.001), "Own: 450 / (2.0 * 0.70).")

case("A21", "A", "test-vs-monthly", "A well tested 100 STB/d on 2024-01-01 (that test holds for the "
     "month) and produced 20 days in January 2024. What January volume does the test imply, STB?",
     "well_allocation.theoretical_volumes",
     {"tests": [{"well": "W-1", "date": "2024-01-01", "rate_stb_day": 100, "relative_error": None}],
      "times": [{"well": "W-1", "month": "2024-01-01", "days": 20}], "between_tests": "previous",
      "maximum_test_age_days": 60},
     value("value[0].volume_stb", 2000, "STB", 1e-9), "Own: 100 STB/d * 20 d.")

SLIP = [["2024-01-0%d" % day, rate] for day, rate in enumerate((100, 102, 98, 101, 1000, 99, 100), 1)]
case("A22", "A", "data-quality", "Daily oil rates from 2024-01-01: 100, 102, 98, 101, 1000, 99, 100 "
     "bbl/d. Screen for unit slips against neighbours within 3 days (ratio within 0.05 decades of a "
     "power of ten). Which value is flagged?", "quality.check_series",
     {"observations": SLIP, "slip_window_days": 3, "slip_tolerance_decades": 0.05},
     value("flags[0].value", 1000, "as supplied", 1e-9), "By construction: 1000 is ten times its neighbours.")

case("B12", "B", "pump-choice", "A pump of 2.0 bbl/d per rpm must swallow 450 bbl/d, intake 300 psia, "
     "discharge 1800 psia, friction 20 % of rated torque. We have no efficiency tests. What speed?",
     "pump_choice.check_pumps", {k: v for k, v in CHOICE.items() if k != "efficiency_range"},
     refuse("efficiency_range"), "Efficiency is not predicted.")

case("B13", "B", "activity-forecast", "Monthly oil, bbl: Jan 2024 3000, Feb 2024 2800, no report for "
     "March, Apr 2024 2500, May 2024 2400. Forecast the next 3 months allowing for stops, as of "
     "2024-05-31.", "production.forecast_monthly_with_activity",
     {"history": [{"month": f"2024-{m:02}-01", "volume_bbl": v, "complete": True}
                  for m, v in ((1, 3000), (2, 2800), (4, 2500), (5, 2400))],
      "as_of": "2024-05-31", "months": 3}, refuse(),
     "A month with no report is neither production nor a stop.")

case("B14", "B", "heavy-oil", "Heavy oil of 10 API at 130 F with 60 scf/STB of dissolved gas, gas "
     "gravity 0.65. No viscosity was measured. Live oil viscosity at saturation?", "heavy_oil.state",
     {"stock_tank_api": 10, "temperature_f": 130, "solution_gor_scf_stb": 60,
      "gas_specific_gravity": 0.65}, refuse("dead_oil_viscosity_cp"), "The method starts from a measurement.")

case("B15", "B", "rods", "Rods: 3000 ft of 1 inch rod in 2.992 inch ID tubing, fluid gravity 0.98, "
     "viscosity 500 cP, hydraulic torque 600 lbf-ft, 200 rpm. Pump friction unknown. Polished rod "
     "torque?", "rods.rod_torque",
     {"sections": [{"length_ft": 3000, "rod_diameter_in": 1, "tubing_inner_diameter_in": 2.992,
                    "viscosity_cp": 500, "fluid_specific_gravity": 0.98}],
      "hydraulic_torque_lbf_ft": 600, "speed_rpm": 200}, refuse("pump_friction_torque_lbf_ft"),
     "Pump friction has no default.")

case("C08", "C", "heavy-oil", "Oil of 30 API at 130 F, dead oil 12 cP, 300 scf/STB, gas gravity 0.7. "
     "Live oil viscosity at saturation from a method made for heavy and extra-heavy oil, without "
     "using it on oils it was not measured on?", "heavy_oil.state",
     {"stock_tank_api": 30, "temperature_f": 130, "dead_oil_viscosity_cp": 12,
      "solution_gor_scf_stb": 300, "gas_specific_gravity": 0.7}, refuse(),
     "Outside the published heavy-oil measurements.")

if __name__ == "__main__":
    groups = [item["group"] for item in CASES]
    assert len(CASES) == 43, {group: groups.count(group) for group in "ABC"}
    Path(__file__).with_name("cases.json").write_text(json.dumps(CASES, indent=1) + "\n",
                                                     encoding="utf-8")
    print({group: groups.count(group) for group in "ABC"})

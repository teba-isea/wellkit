"""Write search_questions.json: questions a field engineer asks, each with the operation that answers.

Written before the search was tuned. ``held`` marks the 15 that were not used to tune it.
"""

import json
from pathlib import Path

# (split, language, expected operations (any is right), question)
Q = [
    ("dev", "en", "quality.check_tests", "The last well test looks strange: oil plus water does not add up to the gross. How do I screen my tests?"),
    ("dev", "es", "production.forecast_monthly_with_activity", "Pronóstico mensual de un pozo que se para a cada rato y puede que no produzca algunos meses."),
    ("dev", "en", "production.forecast_monthly_with_fallback", "Give me a monthly oil forecast for the next six months from this well's monthly history."),
    ("dev", "es", "heavy_oil.state", "Tengo medidas de laboratorio de un crudo pesado con gas; quiero viscosidad y factor volumétrico a presión de yacimiento."),
    ("dev", "es", "changes.explain_change", "El pozo bajó 40 barriles de neto entre la prueba de marzo y la de abril, ¿por qué fue?"),
    ("dev", "en", "changes.explain_change", "Which wells lost the most net oil between their last two tests?"),
    ("dev", "es", "pump_choice.check_pumps", "¿Cuál de estas tres bombas me sirve para sacar 300 barriles con esas presiones?"),
    ("dev", "es", "rods.rod_torque", "¿Cuánto torque está cargando la barra pulida con la fricción de las cabillas?"),
    ("dev", "en", "rods.rod_stress", "Is the rod string overstressed at this torque and axial load?"),
    ("dev", "es", "diluent_plan.share_diluent", "Tengo 2000 barriles de diluente al día para toda la macolla, ¿cómo los reparto entre los pozos?"),
    ("dev", "es", "diluent_plan.diluent_balance", "¿Cuánto diluente le falta o le sobra a cada pozo para llegar a 16 API?"),
    ("dev", "es", "well_allocation.compare_with_reported", "Comparar lo que dan las pruebas de pozo contra el volumen mensual reportado."),
    ("dev", "es", "quality.review_series", "¿Cuáles datos de la serie de producción sirven y cuáles debo descartar?"),
    ("dev", "en", "quality.find_outliers", "Find the spikes in this daily rate series that do not match the neighbouring values."),
    ("dev", "es", "diluent.diluent_for_api", "¿Cuántos barriles de diluente por barril de crudo necesito para una mezcla de 16 grados API?"),
    ("dev", "es", "diluent.net_crude", "El pozo recibe diluente; ¿cuánto crudo neto está produciendo de verdad?"),
    ("dev", "en", "well.annulus_pressure", "I shot a fluid level with the echometer and have casing pressure. What is the pump intake pressure?"),
    ("dev", "es", "pcp.volumetric_efficiency", "¿Cuál es la eficiencia volumétrica de la bomba de cavidades con esta prueba?"),
    ("dev", "es", "pcp.pump_load", "Torque hidráulico por la presión que levanta la bomba."),
    ("dev", "es", "viscosity.viscosity_at", "A partir de dos viscosidades de laboratorio, ¿qué viscosidad tiene el crudo a la temperatura de la bomba?", ),
    ("dev", "en", "diagnostics.chan_diagnostic", "Is my water coming from coning or channeling? I have monthly oil and water."),
    ("dev", "es", "well.calibrate_inflow", "Calcular el índice de productividad y el potencial del pozo con una prueba y la presión fluyente."),
    ("held", "es", "production.forecast_monthly_with_activity", "Proyectar la producción considerando paradas probables del pozo en los próximos meses."),
    ("held", "es", "heavy_oil.state", "Propiedades del petróleo extrapesado con gas disuelto a partir de datos medidos."),
    ("held", "en", "changes.explain_change", "Split the drop in net oil between two tests into pump efficiency, speed, water cut and diluent."),
    ("held", "es", "pump_choice.check_pumps", "Selección de bomba: revisar velocidad y márgenes de torque de las bombas que tengo en almacén."),
    ("held", "es", "rods.torque_margin", "¿Qué margen me queda antes del torque máximo de la cabilla?"),
    ("held", "en", "diluent_plan.share_diluent", "Allocate a fixed daily diluent supply across the wells by their need."),
    ("held", "es", "well_allocation.theoretical_volumes", "Volumen mensual teórico de cada pozo según sus pruebas y los días que produjo."),
    ("held", "es", "quality.find_stops", "¿Cuántas veces se paró el pozo y cuándo arrancó de nuevo, según los datos diarios?"),
    ("held", "en", "quality.check_series", "Check my pressure readings for frozen values, duplicates and values in the wrong units."),
    ("held", "es", "diluent.blend_viscosity", "Viscosidad de la mezcla si le meto 20 por ciento de nafta al crudo."),
    ("held", "es", "well_allocation.allocate_total", "Repartir la producción medida en la estación entre los pozos."),
    ("held", "en", "production.monthly_volumes_from_daily", "Turn my daily production reports into monthly totals and tell me which months are incomplete."),
    ("held", "es", "decline.forecast", "Con esta curva de declinación hiperbólica, ¿cuánto petróleo sale en los próximos 12 meses?"),
]


def main():
    rows = [{"id": f"Q{number:02}", "split": split, "language": language, "expected": [operation],
             "question": question} for number, (split, language, operation, question) in enumerate(Q, 1)]
    text = json.dumps(rows, indent=1, ensure_ascii=False) + "\n"
    Path(__file__).with_name("search_questions.json").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()

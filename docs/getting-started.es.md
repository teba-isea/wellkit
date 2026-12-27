# Primeros pasos: del libro de campo a siete respuestas

[Volver al README](../README.es.md) · [English](getting-started.md)

Para un ingeniero de producción con pozos de bombeo de cavidades progresivas (BCP) y crudo pesado. Necesitas Python básico. Todos los números son inventados.

**Esta guía necesita una versión de Wellkit todavía no publicada (unreleased).** La 0.9.0 publicada no tiene estas funciones. Hasta la próxima versión, instala desde una copia de este repositorio.

Las funciones de tablas y varios de los cálculos que se usan aquí son **experimentales** (en prueba): no se han validado contra mediciones ([cuáles](stability.md#experimental), en inglés).

Ejecuta los bloques en orden, en un solo archivo. El mismo archivo es [examples/getting_started.py](../examples/getting_started.py). El código y sus comentarios están en inglés.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install ".[tables]"   # desde una copia de este repositorio
```

## Lee esto primero

- Las tasas son barriles fiscales por día. Las presiones van en psi. Wellkit no convierte tus unidades.
- **El corte de agua** es una fracción (20 % es 0.20). Di de qué es fracción. `water_cut_basis="with_diluent"` para una muestra de todo el flujo, `"without_diluent"` para agua sobre petróleo más agua. Cambia el petróleo.
- **No hace falta una columna de petróleo.** Wellkit lo calcula del líquido y el corte de agua si pasas `compute_missing_rates=True`.
- El líquido con diluente y sin diluente tienen nombres distintos. Usa el correcto.
- Un dato en blanco queda en blanco. Nunca escribas 0 por un blanco.
- `print(answer)` muestra el estado de cada pozo, 20 filas como máximo y lo que se usó. `answer.rows` es la tabla completa.

## Tu libro de datos

Guarda una hoja de pruebas de pozo. Una fila es una prueba. Este bloque crea una pequeña e inventada. Tiene comas decimales, algunos porcentajes, blancos y una unidad equivocada.

```python
"""From a field workbook to seven answers. All data is invented. Guide: docs/getting-started.md."""

# --- Step 0: a small invented workbook, kept the way many engineers keep it ---
import calendar
import io
from datetime import date, timedelta

import polars as pl

from wellkit import diluent, field, pcp, pump_choice, rods, tubing, viscosity

WELLS = [f"X-{n:02d}" for n in range(1, 13)]
TODAY = date(2025, 1, 10)


def comma(value):
    return str(value).replace(".", ",")


def sample_tests():
    lines = ["well;date;rpm;liquid_bpd;water_cut;diluent_bpd;intake_psig"]
    for i, well in enumerate(WELLS):
        for k in range(14):
            day = date(2023, 12, 3) + timedelta(days=30 * k + i)
            # Wells X-01 to X-03 lose pump efficiency in the second half of the year.
            worn = 1 - 0.035 * max(0, k - 7) * (i < 3)
            wobble = 1 + ((5 * i + 3 * k) % 7 - 3) / 100
            liquid = round((500 + 20 * i) * worn * wobble, 1)
            water = 0.10 + 0.01 * (i % 5) + 0.002 * ((i + k) % 3)
            if i % 4 == 0:  # some rows were typed in percent
                water = round(water * 100, 1)
            if (i, k) == (4, 13):  # one test was typed in m3/d instead of bbl/d
                liquid = round(liquid / 6.2898, 1)
            lines.append(f"{well};{day:%d/%m/%Y};{150 + 5 * (i % 3)};{comma(liquid)};{comma(round(water, 3))};"
                         f"{comma(100 + i)};{'' if k == 5 else 330 + 8 * i - 2 * k}")
    return "\n".join(lines)
```

## Pon a las columnas sus nombres estándar

Cambia los nombres de la derecha por los tuyos. Para leer tu archivo, cambia `io.StringIO(sample_tests())` por su ruta. `PUMP` es la constante de la bomba; si tus bombas son distintas, entrega una tabla `pumps` (ver [`wellkit.field`](python-api/field.md)). ¿Tienes una tabla de pandas con estos nombres? Pásala directo a `field`.

```python
# --- Step 1: a table with the standard column names ---
PUMP = 5.0  # bbl/d per rpm. From m3/d per 100 rpm: value / 100 * 6.2898

sheet = pl.read_csv(io.StringIO(sample_tests()), separator=";", decimal_comma=True)
tests = sheet.select(
    "well", date=pl.col("date").str.to_date("%d/%m/%Y"), speed_rpm="rpm",
    liquid_with_diluent_stb_day="liquid_bpd",  # measured at surface, diluent included
    water_cut=pl.when(pl.col("water_cut") > 1).then(pl.col("water_cut") / 100).otherwise("water_cut"),
    water_cut_basis=pl.lit("with_diluent"),  # the sheet's cut is of the whole stream
    diluent_rate_stb_day="diluent_bpd", diluent_injection=pl.lit("below_pump"),
    displacement_bbl_day_per_rpm=pl.lit(PUMP), intake_pressure_psi="intake_psig",
    pressure_basis=pl.lit("gauge"))
```

## 1. ¿En qué pruebas puedo confiar?

`suspect_tests` halla valores imposibles, una eficiencia de bomba muy por debajo del pasado de ese pozo y pruebas que no encajan con las anteriores. Las peores salen primero.

Una marca significa "revisa". No significa "está mal". Aquí dos marcas son desgaste real y una es un error de tecleo.

```python
# --- Question 1: which tests can I trust? ---
checked = field.suspect_tests(tests, compute_missing_rates=True)
print(checked)

# You checked the field sheets. X-02 and X-03 are real: their pumps are wearing.
# The X-05 test, on the first row, was typed in the wrong unit. A rejected test (valid=False)
# can still be used as today's rate, so leave the wrong one out completely.
wrong = checked.rows.row(0, named=True)
tests = tests.filter((pl.col("well") != wrong["well"]) | (pl.col("date") != wrong["date"]))
```

```text
suspect_tests: 3 of 168 tests to check, 12 not compared
12 wells, 168 tests: 153 ok, 12 not_compared, 3 outside_expected_range, 1 oil_below_zero
156 of 168 tests compared with the earlier ones; 12 not compared: 12 first of its well.
Nothing was changed. Correct a value, drop the row or set valid=False, and ask again. A test outside expected_low to expected_high may be a real change of the well.

well  date        status                                  quantity             tested  expected_low  expected_high
X-05  2024-12-31  oil_below_zero; outside_expected_range  liquid_with_diluent  92.2    518           580
X-03  2024-12-29  outside_expected_range                  liquid_with_diluent  414     415           464
X-02  2024-12-28  outside_expected_range                  liquid_with_diluent  407     407           456
(3 of 168 rows shown; .rows holds all)
(same in all rows shown: checks=repeats; negative_values; water_cut_limit; efficiency_limit; past_range)
(columns blank in these rows: computed, notes)

reasons:
- X-05: contradiction in the test of 2024-12-31: its water and diluent are more than its liquid, so oil is below zero; correct it or set valid=False; last test with oil 2024-12-01 (378.7 stb/d); does not fit the earlier tests of its well: the well changed or the test is wrong; test again
- X-03, X-02: does not fit the earlier tests of its well: the well changed or the test is wrong; test again

used: balance_tolerance=0.05; level=0.95; quantity=per well (column quantity); compute_missing_rates=True; age_limits_days=(30,)
```

## 2. ¿Cuánto produce hoy cada pozo?

El valor central es la última prueba. El rango dice lo que podría leer una prueba nueva. No dice que la bomba esté bien. Un pozo con prueba vieja no recibe rango.

Una última prueba fuera de lo que esperaban las anteriores sale nombrada en `reasons`. O el pozo cambió o la prueba está mal: repítela. Con nivel 0.8, también sale 1 de cada 5 pruebas buenas.

```python
# --- Question 2: what does each well make today, with a range? ---
print(field.rates_now(tests, as_of=TODAY, compute_missing_rates=True))
```

```text
rates_now: oil on 2025-01-10, stb/d
12 wells, 12 rows: 9 ok, 2 ok with a warning (see notes), 1 stale_test
oil_rate_stb_day is the last test brought to the current speed; low_ to high_ is the 80% range of what a test taken on 2025-01-10 would read, not of a true rate.

well  status      notes                                                oil_rate_stb_day  low_oil_rate_stb_day  high_oil_rate_stb_day  last_test_stb_day  test_date   age_days  speed_rpm  speed_from  speed_date
X-01  ok          own_well_in_range                                    258               245                   270                    258                2024-12-27  14        150        last_test   2024-12-27
X-02  ok          own_well_in_range; last_test_outside_expected_range  259               246                   271                    259                2024-12-28  13        155        last_test   2024-12-28
X-03  ok          own_well_in_range; last_test_outside_expected_range  262               248                   274                    262                2024-12-29  12        160        last_test   2024-12-29
X-04  ok          own_well_in_range                                    393               372                   410                    393                2024-12-30  11        150        last_test   2024-12-30
X-05  stale_test  -                                                    -                 -                     -                      379                2024-12-01  40        -          -           -
X-06  ok          own_well_in_range                                    424               402                   443                    424                2025-01-01  9         160        last_test   2025-01-01
X-07  ok          own_well_in_range                                    461               437                   481                    461                2025-01-02  8         150        last_test   2025-01-02
X-08  ok          own_well_in_range                                    459               435                   479                    459                2025-01-03  7         155        last_test   2025-01-03
X-09  ok          own_well_in_range                                    460               436                   481                    460                2025-01-04  6         160        last_test   2025-01-04
X-10  ok          own_well_in_range                                    457               433                   477                    457                2025-01-05  5         150        last_test   2025-01-05
X-11  ok          own_well_in_range                                    530               502                   553                    530                2025-01-06  4         155        last_test   2025-01-06
X-12  ok          own_well_in_range                                    530               502                   553                    530                2025-01-07  3         160        last_test   2025-01-07
(same in all rows shown: computed=oil_rate_stb_day)

reasons:
- X-02: the test of 2024-12-28 reads 259.3, outside 276.2 to 304.2 expected from the tests before it at level 0.8: either the well changed or the test is wrong. The value given follows this test; test again before relying on it
- X-03: the test of 2024-12-29 reads 262.1, outside 276.9 to 305 expected from the tests before it at level 0.8: either the well changed or the test is wrong. The value given follows this test; test again before relying on it
- X-05: stale_test: the last valid test is 40 days old and the learned range ends at 30

notes:
- own_well_in_range: the range includes earlier misses of this well
- last_test_outside_expected_range: the test used does not fit the earlier ones: test again

used: as_of=2025-01-10; quantity=oil; level=0.8; compute_missing_rates=True; tests_after_as_of_ignored=0; age_limits_days=(30,); past_misses=155
```

## 3. ¿Qué pozos perdieron más petróleo y por qué?

El "por qué" es aritmética: cuánto del cambio viene de la velocidad, la eficiencia de la bomba, el agua, el diluente y las paradas. No demuestra desgaste ni gas.

Las pruebas se toman con el pozo en marcha. Entrega `monthly` con `producing_days` y las paradas salen como una causa. Sin eso, la fila dice `downtime_not_seen`.

```python
# --- Question 3: which wells lost most oil, and why? ---
# Tests are taken while the well runs, so they miss downtime. Give the producing days of each month.
running = pl.DataFrame([  # X-12 was closed 6 days in each of the last three months
    {"well": well, "month": date(2024, m, 1),
     "producing_days": float(calendar.monthrange(2024, m)[1] - (6 if well == "X-12" and m >= 10 else 0))}
    for well in WELLS for m in range(1, 13)])
print(field.rate_changes(tests, as_of=TODAY, monthly=running, compute_missing_rates=True))
```

```text
rate_changes: net oil up to 2025-01-10, stb/d, largest loss first
12 wells, 12 rows: 8 ok with a warning (see notes), 4 ok
change = after - before; error is one standard deviation; the cause columns add to the change. This is arithmetic, not proof of why. calendar_day counts downtime; producing_day does not.

well  status  notes                 before_date  after_date  before_stb_day  after_stb_day  change_stb_day  error_stb_day  main_cause  efficiency_stb_day  water_stb_day  diluent_stb_day  downtime_stb_day
X-03  ok      -                     2024-08-01   2024-12-29  369             262            -107            21.1           efficiency  -81.3               0.711          -26.5            0
X-12  ok      -                     2024-08-10   2025-01-07  522             427            -94.7           29.4           downtime    4.75                1.06           1.23             -102
X-02  ok      -                     2024-07-31   2024-12-28  337             259            -77.4           20.1           efficiency  -56.3               -1.33          -19.7            0
X-01  ok      -                     2024-07-30   2024-12-27  332             258            -74.1           19.8           efficiency  -55.9               0.655          -18.9            0
X-10  ok      within_reading_error  2024-08-08   2025-01-05  491             457            -33.6           29.7           efficiency  -28.4               1.11           -6.29            0
X-05  ok      within_reading_error  2024-07-04   2024-12-01  407             379            -28.7           25.2           efficiency  -23.6               0.917          -6               0
X-08  ok      within_reading_error  2024-08-06   2025-01-03  456             459            3.05            28.7           efficiency  4.55                -2.09          0.577            0
X-11  ok      within_reading_error  2024-08-09   2025-01-06  526             530            3.44            32.5           efficiency  5.2                 -2.35          0.594            0
X-04  ok      within_reading_error  2024-08-02   2024-12-30  387             393            5.99            24.9           efficiency  3.84                0.899          1.25             0
X-06  ok      within_reading_error  2024-08-04   2025-01-01  418             424            6.56            26.6           efficiency  4.32                0.936          1.31             0
X-07  ok      within_reading_error  2024-08-05   2025-01-02  454             461            6.77            28.6           efficiency  4.47                1.03           1.27             0
X-09  ok      within_reading_error  2024-08-07   2025-01-04  453             460            7.04            28.7           efficiency  4.64                1.05           1.35             0
(same in all rows shown: rate_basis=calendar_day, computed=oil_rate_stb_day; water_rate_stb_day; uptime_fraction)
(zero in these rows: pump_displacement_stb_day, speed_stb_day)
(columns blank in these rows: rate_per_revolution_stb_day)

notes:
- within_reading_error: the change is at most twice its error: it may be noise

used: as_of=2025-01-10; min_days=150; max_days=240; maximum_test_age_days=90; balance_tolerance=0.05; relative_errors={displacement_bbl_day_per_rpm: 0.03, speed_rpm: 0.01, liquid_with_diluent_stb_day: 0.03193, water_fraction: 0.02036, diluent_rate_stb_day: 0, uptime_fraction: 0.02}; relative_errors_from=your close tests (rates, water), 1 % speed, 3 % pump constant, 2 % uptime; compute_missing_rates=True; tests_after_as_of_ignored=0
```

## 4. ¿Las cabillas aguantan el torque?

Necesitas dos viscosidades de laboratorio, el torque de fricción de la bomba (pídelo al proveedor) y el límite de torque de tus cabillas. El ejemplo usa un solo diámetro de cabilla y de tubería.

Si puedes, mide la viscosidad a la temperatura de la bomba. `rod_torque` rechaza con `rod_drag_not_laminar` cuando el fluido es demasiado delgado para su fórmula. `tubing_pressure` rechaza con `fluid_outside_grid` cuando tu rejilla de presiones es pequeña: agrega los puntos que nombra el mensaje. Estar por debajo del 100 % no prueba que las cabillas sean seguras. No incluye fatiga ni cuellos.

```python
# --- Question 4: does the rod string hold the torque? ---
one = tests.filter(pl.col("well") == "X-01").sort("date")
last = one.row(-1, named=True)
intake_psia = last["intake_pressure_psi"] + 14.7  # the sheet has gauge pressure
oil = last["liquid_with_diluent_stb_day"] * (1 - last["water_cut"]) - last["diluent_rate_stb_day"]
crude = viscosity.fit_temperature([  # your two laboratory points
    viscosity.ViscosityPoint(temperature_f=122, viscosity_cp=20000, density_lbm_ft3=61.6),
    viscosity.ViscosityPoint(temperature_f=176, viscosity_cp=2800, density_lbm_ft3=60.4)])
dead = viscosity.viscosity_at(crude, temperature_f=130, density_lbm_ft3=61.4, outside="refuse")
blend = diluent.blend_density(
    crude_api=8.5, diluent_api=47, fraction_basis="volume", volume_method="ideal",
    diluent_fraction=last["diluent_rate_stb_day"] / (last["diluent_rate_stb_day"] + oil))
mixed = diluent.blend_viscosity(
    temperature_f=130, crude_viscosity_cp=dead.viscosity_cp, diluent_viscosity_cp=1.0,
    crude_density_lbm_ft3=61.4, diluent_density_lbm_ft3=48.8,
    diluent_mass_fraction=blend.diluent_mass_fraction, rule="refutas")
sg = blend.blend_specific_gravity
grid = [tubing.FluidPoint(t, p, 1.0, sg * 62.37, mixed.viscosity_cp) for t in (110, 150) for p in (14.7, 6000)]
column = tubing.tubing_pressure(
    [tubing.Station(0, 0, 130), tubing.Station(3000, 2950, 130)],
    [tubing.TubingSection(3000, 2.992, 0.0018, 1.25)], grid,
    liquid_rate_stb_day=last["liquid_with_diluent_stb_day"], wellhead_pressure_psia=114.7, step_tolerance_psi=1)
load = pcp.pump_load(displacement_bbl_day_per_rpm=PUMP, intake_pressure_psia=intake_psia,
                     discharge_pressure_psia=column.bottom_pressure_psia)
string = [rods.RodSection(length_ft=3000, rod_diameter_in=1.25, tubing_inner_diameter_in=2.992,
                          viscosity_cp=mixed.viscosity_cp, fluid_specific_gravity=sg)]
torque = rods.rod_torque(string, hydraulic_torque_lbf_ft=load.hydraulic_torque_not_shaft_lbf_ft,
                         pump_friction_torque_lbf_ft=200,  # from your pump supplier
                         speed_rpm=last["speed_rpm"])
margin = rods.torque_margin(torque_lbf_ft=torque.surface_torque_lbf_ft,
                            torque_limit_lbf_ft=2000)  # your rod maker's value, with your safety factor
print(f"surface torque {torque.surface_torque_lbf_ft:.0f} lbf ft, {100 * margin.share_of_limit:.0f} % of the limit")
```

```text
surface torque 709 lbf ft, 35 % of the limit
```

## 5. ¿Cuánto diluente necesita cada pozo?

Da el diluente para llegar a una gravedad objetivo. No dice cuánto petróleo más trae más diluente.

```python
# --- Question 5: how much diluent does each well need? ---
print(field.diluent_need(tests, as_of=TODAY, target_api=16, crude_api=8.5, diluent_api=47,
                         compute_missing_rates=True))
```

```text
diluent_need: diluent for 16 API, stb/d, from tests up to 2025-01-10
12 wells, 12 rows: 12 ok
difference = injected - needed: negative means the well is short. excess and shortfall are summed apart. Gravities are predicted, not measured.

total:
wells  wells_left_out  crude_stb_day  needed_stb_day  injected_stb_day  difference_stb_day  excess_stb_day  shortfall_stb_day  pool_blend_api  notes
12     0               4873           1503            1266              -237                62.5            300                15.0            predicted_not_measured; shrinkage_ignored

well  status  test_date   crude_stb_day  needed_stb_day  injected_stb_day  difference_stb_day  blend_api
X-11  ok      2025-01-06  530            163             110               -53.4               13.9
X-12  ok      2025-01-07  530            163             111               -52.4               13.9
X-07  ok      2025-01-02  461            142             106               -36.2               14.4
X-08  ok      2025-01-03  459            142             107               -34.7               14.4
X-09  ok      2025-01-04  460            142             108               -34.0               14.5
X-10  ok      2025-01-05  457            141             109               -32.0               14.6
X-06  ok      2025-01-01  424            131             105               -25.9               14.8
X-04  ok      2024-12-30  393            121             103               -18.2               15.1
X-05  ok      2024-12-01  379            117             104               -12.8               15.3
X-01  ok      2024-12-27  258            79.7            100               20.3                17.5
X-02  ok      2024-12-28  259            80.0            101               21.0                17.5
X-03  ok      2024-12-29  262            80.9            102               21.1                17.5
(same in all rows shown: computed=oil_rate_stb_day)
(columns blank in these rows: notes)

notes:
- predicted_not_measured: gravities are computed, not measured
- shrinkage_ignored: ideal volumes: slightly too little diluent is asked for

used: as_of=2025-01-10; target_api=16; crude_api=8.5; diluent_api=47; volume_method=ideal; maximum_test_age_days=90; compute_missing_rates=True; tests_after_as_of_ignored=0
```

## 6. ¿Cuánto petróleo en 6 y 12 meses?

Usa volúmenes mensuales de petróleo, sin diluente. Si tienes volúmenes diarios, usa [`monthly_volumes_from_daily`](python-api/production.md#daily-volumes-to-months).

Lee las notas y `past_coverage`. El rango busca acertar el 80 % de las veces. `past_coverage_outside_70_90` significa que tu pasado no se portó así. El valor central de un pozo puede quedar fuera de su propio rango; su estado dice entonces `centre_outside_range`. No sumes los límites de los pozos: usa el total. Una parada de todo el campo no está cubierta.

```python
# --- Question 6: how much oil in 6 and 12 months, with a range? ---
monthly = []
for i, well in enumerate(WELLS):
    for k in range(48):
        year, month = 2021 + k // 12, k % 12 + 1
        rate = (300 + 12 * i) * 0.99**k * (1 + ((7 * i + 3 * k) % 9 - 4) / 40)
        monthly.append({"well": well, "month": date(year, month, 1),
                        "oil_stb": float(round(rate * calendar.monthrange(year, month)[1]))})
print(field.forecast(pl.DataFrame(monthly), as_of=TODAY))
```

```text
forecast: oil in the months after 2024-12-31, surface bbl
12 wells, 24 rows: 24 centre_outside_range
low_stb to high_stb is the 80 % range; the total's range is not the sum of the wells'. past_coverage is the share of past forecasts that fell inside (0.8 is as intended).

total:
months  oil_stb  low_stb  high_stb  wells  wells_left_out  past_coverage  status                outside_percent  notes
6       479010   489657   515458    12     0               0.772          centre_outside_range  2.22             past_coverage_outside_70_90
12      939096   989337   1055326   12     0               0.667          centre_outside_range  5.35             fewer_than_four_periods; centre_by_default; past_coverage_outside_70_90; past_coverage_one_phase
total: past forecasts missed to one side: wells produced more than forecast, so the whole range lies above the number. Do not use the number alone; outside_percent says how far it is outside

well  status                months  oil_stb  low_stb  high_stb  outside_percent
X-01  centre_outside_range  6       33100    33181    36590     0.244
X-02  centre_outside_range  6       33483    33564    36998     0.243
X-03  centre_outside_range  6       35453    35537    39101     0.238
X-04  centre_outside_range  6       34915    34998    38528     0.239
X-05  centre_outside_range  6       39352    39442    43256     0.23
X-06  centre_outside_range  6       39603    39693    43524     0.229
X-07  centre_outside_range  6       38920    39010    42797     0.23
X-08  centre_outside_range  6       40960    41053    44968     0.226
X-09  centre_outside_range  6       45869    45969    50183     0.218
X-10  centre_outside_range  6       45016    45115    49278     0.219
X-11  centre_outside_range  6       45071    45169    49336     0.219
X-12  centre_outside_range  6       47269    47371    51668     0.215
X-01  centre_outside_range  12      65262    67217    75968     2.99
X-02  centre_outside_range  12      64886    66833    75551     3
X-03  centre_outside_range  12      69890    71933    81083     2.92
X-04  centre_outside_range  12      68829    70852    79911     2.94
X-05  centre_outside_range  12      77588    79775    89568     2.82
X-06  centre_outside_range  12      76746    78917    88641     2.83
X-07  centre_outside_range  12      75423    77570    87185     2.85
X-08  centre_outside_range  12      80747    82991    93041     2.78
(20 of 24 rows shown; .rows holds all)
(columns blank in these rows: computed, notes)

reasons:
- X-01, X-02, X-03, X-04, X-05, X-06 and 6 more: past forecasts missed to one side: wells produced more than forecast, so the whole range lies above the number. Do not use the number alone; outside_percent says how far it is outside

notes:
- past_coverage_outside_70_90: the 80 % range did not hold on past forecasts
- fewer_than_four_periods: the range rests on fewer than four separate past periods
- past_coverage_one_phase: the past forecasts were all issued in one phase of the quarter

used: as_of=2025-01-10; cutoff=2024-12-31; months=(6, 12); range=80 %; months_after_cutoff_ignored=0; past_forecasts=every month; centre_6_months=activity_forecast; centre_12_months=activity_forecast
```

## 7. ¿Cuál de mis tres bombas sirve?

Lee `broken` (se rompe un límite), `partly broken` (se rompe en parte del rango) y `unknown` (no diste ese límite). La tasa de entrada debe incluir el gas libre, si lo hay. Revisa también tú el límite de torque de la bomba.

```python
# --- Question 7: which of my three pumps fits? ---
catalogue = {"small": (60, 1800, 350, 1100), "medium": (120, 1800, 300, 2000), "large": (200, 1500, 250, 2400)}
options = tuple(pump_choice.PumpOption(
    name, displacement_bbl_day_per_rpm=m3 / 100 * 6.2898, rated_differential_pressure_psi=psi,
    maximum_speed_rpm=rpm, torque_limit_lbf_ft=limit) for name, (m3, psi, rpm, limit) in catalogue.items())
efficiency = one["liquid_with_diluent_stb_day"] / (PUMP * one["speed_rpm"])
choice = pump_choice.check_pumps(
    options, intake_rate_with_diluent_bbl_day=600, intake_pressure_psia=intake_psia,
    discharge_pressure_psia=column.bottom_pressure_psia, efficiency_range=(efficiency.min(), efficiency.max()),
    friction_share_of_rated_torque=0.15)
for fit in choice.pumps:
    print(f"{fit.name}: {fit.speed_low_rpm:.0f} to {fit.speed_high_rpm:.0f} rpm; broken {fit.violates}; "
          f"partly broken {fit.violates_in_part}; unknown {fit.unknown}")
```

```text
small: 232 to 299 rpm; broken (); partly broken (); unknown ('surface_torque_limit',)
medium: 116 to 149 rpm; broken (); partly broken (); unknown ('surface_torque_limit',)
large: 69 to 90 rpm; broken (); partly broken (); unknown ('surface_torque_limit',)
```

## Antes de actuar

Cada respuesta es un cálculo con tus datos. Revisa primero las marcas. Guarda la versión de Wellkit con tus resultados. Mira la [referencia de la API](python-api/README.md).

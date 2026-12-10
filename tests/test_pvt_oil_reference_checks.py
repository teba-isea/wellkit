"""Synthetic equation audit; deliberately contains no published measured rows."""
import json
from decimal import Decimal as D, localcontext
from pathlib import Path
import unittest

from petro_methods._kernels.pvt.oil_equilibrium import bubblepoint_pressure, oil_equilibrium
from petro_methods._kernels.pvt.oil_transport import oil_transport

FIXTURE = Path(__file__).resolve().parents[1] / 'specs/cases/pvt-oil-reference-checks.json'


def checked_bg(record, fluid, pressure):
    """Test procedure only: existing public API cannot check Bg provenance."""
    expected = dict(pressure_psia=pressure, temperature_f=fluid['temperature_f'],
                    standard_pressure_psia=fluid['standard_pressure_psia'],
                    standard_temperature_f=fluid['standard_temperature_f'], unit='RB/scf')
    for key, value in expected.items():
        if record[key] != value:
            raise ValueError('Bg state/basis mismatch: ' + key)
    return record['value']


def audit():
    fixture = json.loads(FIXTURE.read_text())
    errors = {key: [] for key in ('pb', 'rs', 'bo', 'co', 'mu_dead', 'mu_live', 'equilibrium_rs', 'equilibrium_bo')}
    with localcontext() as ctx:
        ctx.prec = 80
        for case in fixture['cases']:
            t, api, g, rsb = (D(str(case[k])) for k in ('temperature_f', 'stock_tank_api', 'gas_specific_gravity', 'solution_gor_at_bubblepoint_scf_stb'))
            pb = D('18.2') * ((rsb/g)**D('.83') * D(10)**(D('.00091')*t-D('.0125')*api)-D('1.4'))
            # p is the actual binary64 public input; oracle uses that exact value.
            p_float = float(pb) * case['pressure_fraction_of_pb']
            p = D.from_float(p_float)
            fluid = dict(fluid_kind='black_oil', temperature_f=float(t), stock_tank_api=float(api),
                         gas_specific_gravity=float(g), solution_gor_at_bubblepoint_scf_stb=float(rsb),
                         standard_pressure_psia=fixture['standard_pressure_psia'], standard_temperature_f=fixture['standard_temperature_f'],
                         units=dict(pressure='psia', temperature='degF', solution_gor='scf/STB', formation_volume_factor='RB/STB',
                                    gas_gravity='air=1', oil_gravity='API', compressibility='1/psi'))
            below = p < pb
            phase = 'saturated_oil_with_free_gas' if below else 'undersaturated_oil'
            rs = g * ((p/D('18.2')+D('1.4'))*D(10)**(D('.0125')*api-D('.00091')*t))**(1/D('.83')) if below else rsb
            ratio = (g/(D('141.5')/(D('131.5')+api))).sqrt()
            bo = D('.9759') + D('.000120')*(rs*ratio+D('1.25')*t)**D('1.2')
            dead = D(10)**(D(10)**(D('1.8653')-D('.025086')*api-D('.5644')*t.log10()))-1
            mu = D('10.715')*(rs+100)**D('-.515') * dead**(D('5.44')*(rs+150)**D('-.338'))
            kwargs = {}
            if below:
                # Exact barrel conversion: 42 US gallons = 9702 cubic inches.
                bg = (t+D('459.67'))/D('519.67')*D('14.65')/p/(D(9702)/D(1728))
                record = dict(value=float(bg), pressure_psia=p_float, temperature_f=float(t),
                              standard_pressure_psia=14.65, standard_temperature_f=60, unit='RB/scf')
                supplied = checked_bg(record, fluid, p_float)
                kwargs = dict(gas_formation_volume_factor_rb_scf=supplied, gas_fvf_unit='RB/scf')
                # Evaluate against supplied rounded Bg, rather than an unpassed value.
                co = (D.from_float(supplied)-D('.000144')*(rs*ratio+D('1.25')*t)**D('.2')*ratio)*rs/(D('.83')*(p+D('25.48')))/bo
                eq = oil_equilibrium(fluid, pressure_psia=p_float, phase=phase)
                eqbo = bo
            else:
                k = (-1433+5*rsb+D('17.2')*t-1180*g+D('12.61')*api)/100000
                co = k/p
                eqbo = bo * (-D('.00001')*(p-pb)).exp()
                bo *= (pb/p)**k
                exponent = D('2.6')*p**D('1.187')*(-D('11.513')-D('.0000898')*p).exp()
                mu *= (p/pb)**exponent
                eq = oil_equilibrium(fluid, pressure_psia=p_float, phase=phase, above_pb_compressibility_per_psi=.00001)
            actual = oil_transport(fluid, pressure_psia=p_float, phase=phase, **kwargs)
            pairs = dict(pb=(bubblepoint_pressure(fluid),pb), rs=(actual['solution_gor_scf_stb'],rs),
                         bo=(actual['formation_volume_factor_rb_stb'],bo), co=(actual['compressibility_per_psi'],co),
                         mu_dead=(actual['dead_oil_viscosity_cp'],dead), mu_live=(actual['live_oil_viscosity_cp'],mu),
                         equilibrium_rs=(eq['solution_gor_scf_stb'],rs), equilibrium_bo=(eq['formation_volume_factor_rb_stb'],eqbo))
            for key, (observed, expected) in pairs.items():
                errors[key].append(float(abs(D.from_float(observed)-expected)/abs(expected)))
    return errors


class OilReferenceChecks(unittest.TestCase):
    def test_public_apis_against_high_precision_synthetic_equations(self):
        for key, values in audit().items():
            with self.subTest(property=key):
                self.assertEqual(len(values), 12)
                self.assertLess(max(values), 3e-12)

    def test_bg_procedure_rejects_mismatched_state_and_basis(self):
        fluid = dict(temperature_f=150, standard_pressure_psia=14.65, standard_temperature_f=60)
        record = dict(value=.003, pressure_psia=1000, temperature_f=150,
                      standard_pressure_psia=14.65, standard_temperature_f=60, unit='RB/scf')
        self.assertEqual(checked_bg(record, fluid, 1000), .003)
        for key, wrong in [('pressure_psia',1001), ('temperature_f',151), ('standard_pressure_psia',14.7),
                           ('standard_temperature_f',59), ('unit','ft3/scf')]:
            with self.subTest(field=key), self.assertRaisesRegex(ValueError, key):
                checked_bg(dict(record, **{key: wrong}), fluid, 1000)

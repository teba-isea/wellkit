from dataclasses import FrozenInstanceError, replace
import json
import math
from pathlib import Path
import unittest

from petro_methods._kernels.pvt.gas_composition import GasComponent, GasCompositionInputError, mix_kay

FIXTURE=Path(__file__).resolve().parents[1]/'specs/cases/pvt-gas-composition.json'


def components(rows):
    return [GasComponent(**row) for row in rows]


class GasCompositionTests(unittest.TestCase):
    def setUp(self):
        self.data=json.loads(FIXTURE.read_text())
        self.rows=components(self.data['cases'][1]['components'])

    def test_portable_independent_decimal_fixtures(self):
        for case in self.data['cases']:
            with self.subTest(case=case['id']):
                result=mix_kay(components(case['components']),fraction_policy=case['fraction_policy'])
                for field,expected in case['expected'].items():
                    self.assertTrue(math.isclose(getattr(result,field),float(expected),
                                                rel_tol=self.data['relative_tolerance'],abs_tol=1e-15))
                self.assertAlmostEqual(result.input_fraction_sum,float(case['input_fraction_sum']))
                self.assertAlmostEqual(result.used_fraction_sum,float(case['used_fraction_sum']))

    def test_fixture_rejections(self):
        for case in self.data['rejections']:
            with self.subTest(case=case['id']):
                with self.assertRaises(GasCompositionInputError) as error:
                    mix_kay(components(case['components']),fraction_policy=case['fraction_policy'])
                self.assertEqual(error.exception.code,case['expected_error'])
                self.assertEqual(error.exception.field,case['expected_field'])

    def test_pure_component_and_analytical_binary_mix(self):
        pure=replace(self.rows[0],mole_fraction=1)
        result=mix_kay([pure],fraction_policy='strict')
        self.assertEqual(result.molar_mass_g_mol,pure.molar_mass_g_mol)
        self.assertEqual(result.pseudocritical_pressure_psia,pure.critical_pressure_psia)
        self.assertEqual(result.pseudocritical_temperature_rankine,pure.critical_temperature_rankine)
        dry=mix_kay(self.rows,fraction_policy='strict')
        self.assertEqual(dry.molar_mass_g_mol,18.8)
        self.assertEqual(dry.pseudocritical_pressure_psia,620)
        self.assertEqual(dry.pseudocritical_temperature_rankine,390)
        self.assertEqual((dry.co2_mole_fraction,dry.h2s_mole_fraction,dry.n2_mole_fraction),(0,0,0))

    def test_explicit_normalization_and_strict_tolerance_no_hidden_rescale(self):
        raw=[replace(r,mole_fraction=r.mole_fraction/2) for r in self.rows]
        normalized=mix_kay(raw,fraction_policy='normalize')
        self.assertEqual(normalized.input_fraction_sum,.5)
        self.assertEqual(tuple(c.mole_fraction for c in normalized.used_components),(.8,.2))
        near=replace(self.rows[0],mole_fraction=1-5e-13)
        strict=mix_kay([near],fraction_policy='strict')
        self.assertEqual(strict.used_components[0].mole_fraction,near.mole_fraction)
        self.assertLess(strict.molar_mass_g_mol,16)
        self.assertEqual(mix_kay([near],fraction_policy='normalize').molar_mass_g_mol,16)
        with self.assertRaises(TypeError):
            mix_kay(self.rows)
        for policy in ('automatic','Strict',True,None):
            with self.assertRaises(GasCompositionInputError) as error:
                mix_kay(self.rows,fraction_policy=policy)
            self.assertEqual(error.exception.code,'INVALID_POLICY')

    def test_impurity_identity_zero_and_limits_do_not_apply_correction(self):
        zero=self.data['cases'][2]
        result=mix_kay(components(zero['components']),fraction_policy='strict')
        dry=mix_kay(self.rows,fraction_policy='strict')
        self.assertEqual(result.molar_mass_g_mol,dry.molar_mass_g_mol)
        self.assertEqual(result.pseudocritical_pressure_psia,dry.pseudocritical_pressure_psia)
        self.assertEqual(result.pseudocritical_temperature_rankine,dry.pseudocritical_temperature_rankine)
        for kind in ('CO2','H2S','N2'):
            row=GasComponent(kind,kind,1,40,1000,600)
            pure=mix_kay([row],fraction_policy='strict')
            self.assertEqual(pure.pseudocritical_pressure_psia,1000)
            fractions=(pure.co2_mole_fraction,pure.h2s_mole_fraction,pure.n2_mole_fraction)
            self.assertEqual(sum(fractions),1)
            self.assertEqual(fractions[('CO2','H2S','N2').index(kind)],1)
        with self.assertRaises(GasCompositionInputError) as error:
            mix_kay([GasComponent('CO2','N2',1,40,1000,600)],fraction_policy='strict')
        self.assertEqual(error.exception.code,'SPECIES_CLASS_MISMATCH')

    def test_deterministic_order_and_immutable_trace(self):
        result=mix_kay(self.rows,fraction_policy='strict')
        self.assertEqual(result,mix_kay(reversed(self.rows),fraction_policy='strict'))
        self.assertEqual(result,mix_kay((r for r in self.rows),fraction_policy='strict'))
        self.rows.append(replace(self.rows[0],name='later',mole_fraction=0))
        self.assertEqual(len(result.used_components),2)
        with self.assertRaises(FrozenInstanceError):
            result.used_components[0].mole_fraction=.4
        with self.assertRaises(FrozenInstanceError):
            result.molar_mass_g_mol=99

    def test_numeric_types_domains_and_zero_fraction_properties(self):
        row=replace(self.rows[0],mole_fraction=1)
        for field in ('mole_fraction','molar_mass_g_mol','critical_pressure_psia','critical_temperature_rankine'):
            for value in (True,None,'1',[],math.nan,math.inf,-math.inf,10**400):
                with self.subTest(field=field,value=repr(value)):
                    with self.assertRaises(GasCompositionInputError) as error:
                        mix_kay([replace(row,**{field:value})],fraction_policy='strict')
                    self.assertEqual(error.exception.code,'INVALID_NUMBER')
                    self.assertEqual(error.exception.field,'components[0].'+field)
        for field in ('molar_mass_g_mol','critical_pressure_psia','critical_temperature_rankine'):
            with self.assertRaises(GasCompositionInputError):
                mix_kay([row,replace(row,name='zero',mole_fraction=0,**{field:0})],fraction_policy='strict')
        for value in (math.nextafter(0,-math.inf),math.nextafter(1,math.inf)):
            with self.assertRaises(GasCompositionInputError) as error:
                mix_kay([replace(row,mole_fraction=value)],fraction_policy='normalize')
            self.assertEqual(error.exception.code,'OUTSIDE_DOMAIN')

    def test_structure_names_and_explicit_characterization(self):
        for rows,code in (([],'EMPTY_COMPOSITION'),(None,'INVALID_COMPONENTS'),([{}],'INVALID_COMPONENT'),
                          ([self.rows[0],self.rows[0]],'DUPLICATE_COMPONENT')):
            with self.assertRaises(GasCompositionInputError) as error:
                mix_kay(rows,fraction_policy='strict')
            self.assertEqual(error.exception.code,code)
        for name in ('',' HC-A','HC-A ',None):
            with self.assertRaises(GasCompositionInputError) as error:
                mix_kay([replace(self.rows[0],name=name)],fraction_policy='strict')
            self.assertEqual(error.exception.code,'INVALID_NAME')
        with self.assertRaises(GasCompositionInputError) as error:
            mix_kay([replace(self.rows[0],species_class='unknown')],fraction_policy='strict')
        self.assertEqual(error.exception.code,'UNSUPPORTED_SPECIES_CLASS')
        with self.assertRaises(TypeError):
            GasComponent(name='C7+',species_class='hydrocarbon',mole_fraction=.1)

    def test_extreme_normalization_is_explicit_or_rejected(self):
        row=self.rows[0]
        result=mix_kay([replace(row,mole_fraction=5e-324)],fraction_policy='normalize')
        self.assertEqual(result.used_components[0].mole_fraction,1)
        tiny=replace(row,name='tiny',mole_fraction=5e-324)
        one=replace(row,name='one',mole_fraction=1)
        two=replace(row,name='two',mole_fraction=1)
        with self.assertRaises(GasCompositionInputError) as error:
            mix_kay([tiny,one,two],fraction_policy='normalize')
        self.assertEqual(error.exception.code,'UNREPRESENTABLE_FRACTION')
        huge=float.fromhex('0x1.fffffffffffffp+1023')
        rows=[replace(row,name='one',mole_fraction=.5,molar_mass_g_mol=huge),
              replace(row,name='two',mole_fraction=.5+5e-13,molar_mass_g_mol=huge)]
        with self.assertRaises(GasCompositionInputError) as error:
            mix_kay(rows,fraction_policy='strict')
        self.assertEqual(error.exception.code,'UNREPRESENTABLE_RESULT')


if __name__=='__main__':
    unittest.main()

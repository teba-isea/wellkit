"""Bounded centered full-penetration Babu–Odeh anisotropy, mean-extrema pwf."""
from dataclasses import dataclass, field
from fractions import Fraction
from math import isfinite, log, pi, sqrt

from .pss_material_balance import pss_material_balance
from .well_rejection import WellRejection, finite, number
from .well_rejection import ratio as shown_ratio


class AnisotropicHorizontalPSSError(WellRejection):
    """Rejected scope or numeric range; code is stable."""


def _outside_range(name):
    return AnisotropicHorizontalPSSError(
        'productivity_range', f'{name} must round to a positive finite float',
        field=name, unit='m2' if name == 'effective_permeability_m2' else 'm3/(Pa*s)')


@dataclass(frozen=True)
class CenteredAnisotropicHorizontalPSS:
    permeability_x_m2: float
    permeability_z_m2: float
    viscosity_pa_s: float
    box_x_m: float
    box_y_m: float
    thickness_m: float
    well_length_m: float
    well_radius_m: float
    context: str
    permeability_unit: str
    length_unit: str
    viscosity_unit: str
    anisotropy_ratio: float = field(init=False)
    scaled_aspect: float = field(init=False)
    effective_permeability_m2: float = field(init=False)
    log_shape_factor: float = field(init=False)
    total_resistance: float = field(init=False)
    productivity_m3_per_pa_s: float = field(init=False)

    def __post_init__(self):
        if self.context != 'babu_odeh_1989_centered_anisotropic_full_penetration_pss_mean_extrema':
            raise AnisotropicHorizontalPSSError('unsupported_context')
        if (self.permeability_unit, self.length_unit, self.viscosity_unit) != ('m2', 'm', 'Pa*s'):
            raise AnisotropicHorizontalPSSError('unsupported_units')
        for name, unit in (('permeability_x_m2', 'm2'), ('permeability_z_m2', 'm2'),
                           ('viscosity_pa_s', 'Pa*s'), ('box_x_m', 'm'), ('box_y_m', 'm'),
                           ('thickness_m', 'm'), ('well_length_m', 'm'), ('well_radius_m', 'm')):
            object.__setattr__(self, name, number(getattr(self, name),
                                                  AnisotropicHorizontalPSSError, name, unit))
        if self.well_length_m != self.box_y_m:
            raise AnisotropicHorizontalPSSError('unsupported_penetration',
                f'well_length_m must equal box_y_m = {self.box_y_m} m, got {self.well_length_m} m',
                field='well_length_m', value=self.well_length_m, unit='m', limit=self.box_y_m)
        ratio_exact = Fraction(self.permeability_x_m2)/Fraction(self.permeability_z_m2)
        if not 1 <= ratio_exact <= 100:
            raise AnisotropicHorizontalPSSError('anisotropy_domain',
                'permeability_x_m2 / permeability_z_m2 must be from 1 to 100, got '
                f'{shown_ratio(ratio_exact)}', field='permeability_x_m2',
                value=finite(shown_ratio(ratio_exact)), unit='dimensionless', limit=[1, 100])
        ratio = float(ratio_exact)
        aspect = (self.box_x_m/self.thickness_m)/sqrt(ratio)
        if not 5 <= aspect <= 20:
            raise AnisotropicHorizontalPSSError('aspect_domain',
                '(box_x_m / thickness_m) / sqrt(kx/kz) must be from 5 to 20, got '
                f'{aspect}', field='box_x_m', value=finite(aspect), unit='dimensionless',
                limit=[5, 20])
        # Algebraic determinant-one scaling. This is not an isopotential
        # ellipse-capacity radius correction: the original physical rw stays.
        scaled_h = self.thickness_m*sqrt(sqrt(ratio))
        length = Fraction(self.box_y_m)/Fraction(scaled_h)
        if length < 10:
            raise AnisotropicHorizontalPSSError('length_domain',
                'box_y_m / (thickness_m * (kx/kz)**0.25) must be >= 10, got '
                f'{shown_ratio(length)}', field='box_y_m', value=shown_ratio(length),
                unit='dimensionless', limit=10)
        radius_ratio = self.well_radius_m/scaled_h
        if not 1e-6 <= radius_ratio <= 1e-3:
            raise AnisotropicHorizontalPSSError('radius_domain',
                'well_radius_m / (thickness_m * (kx/kz)**0.25) must be from 1e-06 to 0.001, got '
                f'{radius_ratio}', field='well_radius_m', value=finite(radius_ratio),
                unit='dimensionless', limit=[1e-6, 1e-3])
        log_shape = 6.28*aspect/12 - 0.5*log(aspect) - 1.088
        # ln(sqrt(a*h)/rw) + ln(CH) - 0.75, evaluated without area products.
        resistance = -log(radius_ratio) + 6.28*aspect/12 - 1.838
        kx, kz = self.permeability_x_m2, self.permeability_z_m2
        effective_k = kx if kx == kz else sqrt(kx)*sqrt(kz)
        if not isfinite(effective_k) or effective_k <= 0:
            raise _outside_range('effective_permeability_m2')
        exact = (Fraction(2*pi)*Fraction(effective_k)*Fraction(self.box_y_m)
                 /(Fraction(self.viscosity_pa_s)*Fraction(resistance)))
        try:
            productivity = float(exact)
        except OverflowError:
            raise _outside_range('productivity_m3_per_pa_s') from None
        if not isfinite(productivity) or productivity <= 0:
            raise _outside_range('productivity_m3_per_pa_s')
        for name, value in (('anisotropy_ratio', ratio), ('scaled_aspect', aspect),
                            ('effective_permeability_m2', effective_k),
                            ('log_shape_factor', log_shape), ('total_resistance', resistance),
                            ('productivity_m3_per_pa_s', productivity)):
            object.__setattr__(self, name, value)

    def forecast(self, times_s, *, initial_pressure_pa, bottomhole_pressure_pa,
                 storage_m3_per_pa, pressure_unit, volume_unit, time_unit):
        """Quasi-static PSS balance; bottomhole p is the stated perimeter representative."""
        return pss_material_balance(
            times_s, initial_pressure_pa=initial_pressure_pa,
            bottomhole_pressure_pa=bottomhole_pressure_pa,
            storage_m3_per_pa=storage_m3_per_pa,
            productivity_m3_per_pa_s=self.productivity_m3_per_pa_s,
            pressure_unit=pressure_unit, volume_unit=volume_unit, time_unit=time_unit,
        )

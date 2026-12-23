"""One explicit dry/sweet gravity-to-state contract; see specs/pvt-gas-state.md."""
from ..._errors import _ValueRejection, _number_text

from dataclasses import dataclass
import math

from .gas_gravity import (GasGravityInputError, pseudocritical_mccain,
                          pseudoreduced_mccain, bg_from_z)
from .gas_z import GasZInputError, z_kareem
from .gas_transport import (GasTransportInputError, density_from_z,
                            viscosity_lee1966, cg_from_z_derivative,
                            VISCOSITY_DOMAIN)


class GasStateInputError(_ValueRejection):
    """Total state failure with stable code and field attributes."""



@dataclass(frozen=True)
class GravityGasState:
    pressure_psia: float
    temperature_rankine: float
    gas_specific_gravity_air: float
    air_molar_mass_g_mol: float
    molar_mass_g_mol: float
    pseudocritical_pressure_psia: float
    pseudocritical_temperature_rankine: float
    pressure_reduced: float
    temperature_reduced: float
    z_factor: float
    dz_dp_per_psi: float
    bg_rcf_scf: float
    bg_rb_scf: float
    density_lbm_ft3: float
    density_g_cm3: float
    viscosity_cp: float | None
    cg_per_psi: float
    standard_pressure_psia: float
    standard_temperature_rankine: float
    standard_z_factor: float
    # Fields outside VISCOSITY_DOMAIN; viscosity_cp is None when any is.
    viscosity_outside: tuple[str, ...]


def _positive_numbers(fields, inputs):
    values=[]
    for field,value in zip(fields, inputs):
        if isinstance(value,bool) or not isinstance(value,(int,float)):
            raise GasStateInputError("invalid_number",field, value, 'a finite real number')
        try:
            value=float(value)
        except (ValueError,OverflowError):
            raise GasStateInputError("invalid_number",field, value, 'a finite real number') from None
        if not math.isfinite(value):
            raise GasStateInputError("invalid_number",field, value, 'a finite real number')
        values.append(value)
    for field,value in zip(fields,values):
        if value<=0:
            raise GasStateInputError("invalid_domain",field, value, 'greater than 0')
    return values


def _kareem_slope(pr, tr, ppc, expected_z):
    # Fixed Table 3 version from Kareem et al. (2016), equations 14–15.
    # Tpr, gas gravity and pseudocritical pressure stay fixed during differentiation.
    t=1/tr
    a=.317842*t*math.exp(.382216*(1-t)**2)*pr
    da=a/pr
    b=-7.768354*t+14.290531*t**2+.000002*t**6*pr**6
    db=6*.000002*t**6*pr**5
    c=.966910+.166720*t*pr+.096254*t**2*pr**2-.004693*t**3*pr**3
    dc=.166720*t+2*.096254*t**2*pr-3*.004693*t**3*pr**2
    d=.063069*t*math.exp(-1.966847*(1-t)**2)
    e=21.0581*t-27.0246*t**2+16.23*t**3
    f=207.783*t-488.161*t**2+176.29*t**3
    g=1.88453+3.05921*t
    seed=(1+a*a)/c-a*a*b/c**3
    dseed=(2*a*da/c-(1+a*a)*dc/c**2
           -(2*a*da*b+a*a*db)/c**3+3*a*a*b*dc/c**4)
    y=d*pr/seed
    dy=d/seed-d*pr*dseed/seed**2
    h=1+y+y*y-y**3
    j=d*pr+e*y*y-f*y**g
    computed_z=d*pr*h/(j*(1-y)**3)
    if not math.isclose(computed_z,expected_z,rel_tol=1e-12,abs_tol=0):
        raise GasStateInputError(
            "derivative_model_mismatch", "z_factor", expected_z,
            f'within 1e-12 relative of {_number_text(computed_z)}',
        )
    dh=(1+2*y-3*y*y)*dy
    dj=d+(2*e*y-f*g*y**(g-1))*dy
    slope=expected_z*(1/pr+dh/h-dj/j+3*dy/(1-y))/ppc
    if not math.isfinite(slope):
        raise GasStateInputError("numeric_range","dz_dp_per_psi", slope, 'finite')
    return slope


def gas_state_from_gravity(*, gas_specific_gravity_air: float,
        air_molar_mass_g_mol: float, pressure_psia: float, temperature_rankine: float,
        standard_pressure_psia: float, standard_temperature_rankine: float,
        standard_z_factor: float, dry_sweet_hydrocarbon_gas: bool) -> GravityGasState:
    """Compose McCain pseudocriticals, Kareem Z, explicit-reference Bg and transport.

    All inputs are explicit. The state must satisfy gamma=0.57–1.68,
    Mair=28.964–29, Ppr=0.2–15 and Tpr=1.15–3. Viscosity also needs
    VISCOSITY_DOMAIN (p, T and M=gamma*Mair of the Lee data); outside it
    viscosity_cp is None and viscosity_outside names the fields.
    Standard Z is always supplied, not inferred.
    """
    fields=("gas_specific_gravity_air","air_molar_mass_g_mol","pressure_psia",
            "temperature_rankine","standard_pressure_psia",
            "standard_temperature_rankine","standard_z_factor")
    gamma,air,p,t,ps,ts,zs=_positive_numbers(fields,(gas_specific_gravity_air,
        air_molar_mass_g_mol,pressure_psia,temperature_rankine,standard_pressure_psia,
        standard_temperature_rankine,standard_z_factor))
    if dry_sweet_hydrocarbon_gas is not True:
        raise GasStateInputError(
            "unsupported_gas", "dry_sweet_hydrocarbon_gas", dry_sweet_hydrocarbon_gas,
            'True',
        )
    if not 28.964<=air<=29.:
        raise GasStateInputError("invalid_domain","air_molar_mass_g_mol", air,
                                 'from 28.964 to 29, inclusive')
    mass=gamma*air
    state_values={"pressure_psia":p,"temperature_rankine":t,"molar_mass_g_mol":mass}
    outside=tuple(field for field,(lo,hi) in VISCOSITY_DOMAIN.items()
                  if not lo<=state_values[field]<=hi)
    try:
        critical=pseudocritical_mccain(gas_specific_gravity_air=gamma,dry_hydrocarbon_gas=True)
        reduced=pseudoreduced_mccain(gas_specific_gravity_air=gamma,dry_hydrocarbon_gas=True,
                                    pressure_psia=p,temperature_rankine=t)
        z=z_kareem(pressure_reduced=reduced.pressure_reduced,
                   temperature_reduced=reduced.temperature_reduced,dry_hydrocarbon_gas=True)
        rho=density_from_z(pressure_psia=p,temperature_rankine=t,z_factor=z,
                           molar_mass_g_mol=mass,dry_sweet_hydrocarbon_gas=True)
        rho_metric=rho*.45359237/(.3048**3)/1000
        mu=None if outside else viscosity_lee1966(
            pressure_psia=p,temperature_rankine=t,molar_mass_g_mol=mass,
            density_g_cm3=rho_metric,dry_sweet_hydrocarbon_gas=True)
        slope=_kareem_slope(reduced.pressure_reduced,reduced.temperature_reduced,
                            critical.pressure_psia,z)
        cg=cg_from_z_derivative(pressure_psia=p,z_factor=z,dz_dp_per_psi=slope,
                               dry_sweet_hydrocarbon_gas=True)
        bg=bg_from_z(pressure_psia=p,temperature_rankine=t,z_factor=z,
                     standard_pressure_psia=ps,standard_temperature_rankine=ts,
                     standard_z_factor=zs,dry_hydrocarbon_gas=True)
    except (GasGravityInputError,GasZInputError,GasTransportInputError) as error:
        expected=error.expected
        origin={"pressure_reduced":("pressure_psia",p,"pseudocritical_pressure_psia",0),
                "temperature_reduced":("temperature_degR",t,"pseudocritical_temperature_r",1)}
        if error.field in origin:
            name,value,critical_name,index=origin[error.field]
            pseudo=pseudocritical_mccain(gas_specific_gravity_air=gamma,dry_hydrocarbon_gas=True)
            divisor=(pseudo.pressure_psia,pseudo.temperature_rankine)[index]
            expected=(f'{expected}; it is {name} {_number_text(value)} over '
                      f'{critical_name} {_number_text(divisor)}')
        raise GasStateInputError(
            error.code, error.field, error.value,
            expected,
            unit=error.unit,
        ) from error
    return GravityGasState(p,t,gamma,air,mass,critical.pressure_psia,critical.temperature_rankine,
                    reduced.pressure_reduced,reduced.temperature_reduced,z,slope,
                    bg.bg_rcf_scf,bg.bg_rb_scf,rho,rho_metric,mu,cg,ps,ts,zs,outside)

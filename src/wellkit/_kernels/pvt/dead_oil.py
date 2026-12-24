"""Dead-oil viscosity of Beggs and Robinson (1975), only inside its data."""
import math

from ..._errors import _number_text
from .oil_equilibrium import OilEquilibriumError, _number, _positive

BEGGS_ROBINSON = 'beggs_robinson_1975'
_DATA = dict(temperature_f=(70.0, 295.0, 'degF'), stock_tank_api=(16.0, 58.0, 'degAPI'))


def dead_oil_viscosity(correlation, *, temperature_f, stock_tank_api):
    """Viscosity in cP. See specs/pvt-dead-oil-viscosity.md."""
    if not isinstance(correlation, str) or correlation != BEGGS_ROBINSON:
        raise OilEquilibriumError('invalid_option', 'correlation', correlation, BEGGS_ROBINSON)
    values = dict(temperature_f=_number(temperature_f, 'temperature_f'),
                  stock_tank_api=_number(stock_tank_api, 'stock_tank_api'))
    for field, value in values.items():
        low, high, unit = _DATA[field]
        if not low <= value <= high:
            raise OilEquilibriumError(
                'invalid_domain', field, value,
                f'from {_number_text(low)} to {_number_text(high)}, the data of {correlation}',
                unit=unit)
    exponent = 10**(3.0324 - .02023*values['stock_tank_api']) * values['temperature_f']**-1.163
    return _positive(math.expm1(math.log(10)*exponent), 'dead_oil_viscosity_cp')

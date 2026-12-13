"""Deterministic versioned normalization; dimensions are never interchanged."""
from decimal import Decimal, Inexact, Rounded, Underflow, Overflow, localcontext
from .contracts import InputError, field_value

UNITS = {
    'umol/h': ('umol/h', 1), 'μmol/h': ('umol/h', 1),
    'mmol/h': ('umol/h', 1000), 'mol/h': ('umol/h', 1000000),
    'umol/g/h': ('umol/g/h', 1), 'μmol/g/h': ('umol/g/h', 1),
    'mmol/g/h': ('umol/g/h', 1000), 'mol/g/h': ('umol/g/h', 1000000),
    'μmol·g⁻¹·h⁻¹': ('umol/g/h', 1), 'mmol·g⁻¹·h⁻¹': ('umol/g/h', 1000),
}


def normalize(field, value, unit):
    field_value(field, value, '$.value')
    if value is None:
        return None, unit
    if field != 'rate':
        if unit is not None:
            raise InputError('$.unit: nonnumeric field has a unit')
        return value, None
    if unit not in UNITS:
        raise InputError('$.unit: unregistered or incompatible rate unit')
    canonical, scale = UNITS[unit]
    number = Decimal(str(value))
    # Decimal arithmetic must not round a long, valid input silently.
    with localcontext() as ctx:
        ctx.prec = max(28, len(number.as_tuple().digits) + 10)
        for signal in (Inexact, Rounded, Underflow, Overflow):
            ctx.traps[signal] = True
        number *= scale
    rendered = format(number, 'f')
    if '.' in rendered:
        rendered = rendered.rstrip('0').rstrip('.')
    field_value(field, rendered, '$.normalized_value')
    return rendered, canonical

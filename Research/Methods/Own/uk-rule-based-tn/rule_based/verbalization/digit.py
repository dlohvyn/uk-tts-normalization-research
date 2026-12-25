"""Shared digit reading modes. Grouping never changes the digit sequence."""
from ..parsing.digit import DigitValue
from .cardinal import cardinal


def reading_groups(value: DigitValue, *, mode='DIGIT_BY_DIGIT', grouping_strategy=None,
                   group_size=None, grouping_direction=None, custom_groups=None):
    digits=value.digits
    if mode=='DIGIT_BY_DIGIT':
        if any(x is not None for x in (grouping_strategy,group_size,grouping_direction,custom_groups)):
            raise ValueError('grouping_parameters_require_grouped_mode')
        return tuple(digits)
    if mode!='GROUPED_DIGITS': raise ValueError('invalid_digit_reading_mode')
    if grouping_strategy=='PRESERVE_INPUT':
        if any(x is not None for x in (group_size,grouping_direction,custom_groups)):
            raise ValueError('unexpected_grouping_parameter')
        groups=value.input_groups
    elif grouping_strategy=='FIXED_SIZE':
        if type(group_size) is not int or not 1<=group_size<=3 or custom_groups is not None:
            raise ValueError('invalid_fixed_group_size')
        direction='LEFT_TO_RIGHT' if grouping_direction is None else grouping_direction
        if direction not in ('LEFT_TO_RIGHT','RIGHT_TO_LEFT'): raise ValueError('invalid_grouping_direction')
        remainder=len(digits)%group_size if direction=='RIGHT_TO_LEFT' else 0
        groups=((digits[:remainder],) if remainder else ()) + tuple(digits[i:i+group_size] for i in range(remainder,len(digits),group_size))
    elif grouping_strategy=='CUSTOM':
        if group_size is not None or grouping_direction is not None or not isinstance(custom_groups,(tuple,list)):
            raise ValueError('invalid_custom_groups')
        groups=tuple(custom_groups)
    else: raise ValueError('explicit_grouping_strategy_required')
    if not groups or any(not isinstance(g,str) or not 1<=len(g)<=3 or any(c not in '0123456789' for c in g) for g in groups) or ''.join(groups)!=digits:
        raise ValueError('invalid_reading_groups')
    return groups


def verbalize_digit(value: DigitValue, **kwargs) -> str:
    parts=[]
    for group in reading_groups(value,**kwargs):
        tail=group.lstrip('0')
        parts.extend(cardinal(0) for _ in range(len(group)-len(tail)))
        if tail: parts.append(cardinal(int(tail)))
    return ' '.join(parts)

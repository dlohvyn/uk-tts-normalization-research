"""Exact ordered ASCII digit sequence; no integer conversion of the sequence."""
from dataclasses import dataclass
import re
from ..patterns import SPACE

DIGIT_SEQUENCE = rf'[0-9]+(?:{SPACE}+[0-9]+)*'

@dataclass(frozen=True)
class DigitValue:
    original: str
    input_groups: tuple[str, ...]
    separators: tuple[str, ...]

    @property
    def digits(self):
        return ''.join(self.input_groups)

    def attributes(self):
        digits = self.digits
        return {'number_type':'DIGIT','original':self.original,'digits':digits,
                'digit_count':len(digits),'input_groups':list(self.input_groups),
                'separators':list(self.separators),'leading_zero_count':len(digits)-len(digits.lstrip('0')),
                'grouped':len(self.input_groups)>1}


def parse_digit(text: str, locale=None) -> DigitValue:
    """The three input locales share this ASCII digit and space inventory."""
    if not re.fullmatch(DIGIT_SEQUENCE,text):
        raise ValueError('invalid_digit_sequence')
    parts=re.split(rf'({SPACE}+)',text)
    return DigitValue(text,tuple(parts[::2]),tuple(parts[1::2]))

"""Keep actual received totals distinct from the undamaged subset."""
import re


def normalize_counts(parsed, text=''):
    if not isinstance(parsed, dict):
        raise ValueError('Expected receiving details')
    # A short damage-only answer cannot establish an actual total, even if a
    # model filled an unknown field with zero or copied the document quantity.
    damage_only = re.fullmatch(r'\s*(?:only\s+)?(\d+)\s*(?:(?:cartons?|boxes|bags|units?)\s+)?(?:are\s+)?(?:damaged|broken|wet)\s*[.!]?\s*', text, re.I)
    if damage_only:
        parsed['cartons_received'] = None
        parsed['cartons_damaged'] = int(damage_only[1])
        parsed.pop('cartons_good', None)
    good, damaged = parsed.pop('cartons_good', None), parsed.get('cartons_damaged')
    if good is not None and damaged is not None:
        if any(isinstance(n, bool) or not isinstance(n, int) or n < 0 for n in (good, damaged)):
            raise ValueError('Invalid good or damaged count')
        parsed['cartons_received'] = good + damaged
    return parsed

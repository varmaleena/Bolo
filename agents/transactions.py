"""Shared transaction predicates and write descriptions for all persistent stores."""
import copy


def matches(document, expected):
    if expected is None:
        return document is None
    if document is None:
        return False
    for key, value in expected.items():
        current = document
        for part in key.split('.'):
            current = current.get(part) if isinstance(current, dict) else None
        if current != value:
            return False
    return True


def put(collection, identifier, data):
    return {'collection': collection, 'id': identifier, 'data': copy.deepcopy(data)}


def check(collection, identifier, expected):
    return {'collection': collection, 'id': identifier, 'expected': expected}

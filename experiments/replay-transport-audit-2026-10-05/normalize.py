"""Proposed wire-only correction, not installed in the frozen experiment."""
from copy import deepcopy


def omit_null_reasoning(body):
    result = deepcopy(body)
    for message in result['messages']:
        if 'reasoning_content' in message and message['reasoning_content'] is None:
            del message['reasoning_content']
    return result

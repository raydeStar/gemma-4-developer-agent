"""Owner-requested deterministic timing derivative; no inference or upload."""


def derive_members(members, cap):
    if type(cap) is not int or cap not in (5, 6, 7, 8):
        raise ValueError('Day-A cap must be 8, 7, 6, or 5 minutes')
    result = dict(members)
    if cap == 8:
        return result
    config = result['eval_config.yaml'].decode('utf-8')
    prompt = result['prompts/system.md'].decode('utf-8')
    if config.count('  max_time_minutes: 8\n') != 1 or prompt.count('8 minutes') != 2:
        raise ValueError('Frozen eight-minute configuration or budget wording differs')
    result['eval_config.yaml'] = config.replace('  max_time_minutes: 8\n', f'  max_time_minutes: {cap}\n').encode('utf-8')
    result['prompts/system.md'] = prompt.replace('8 minutes', f'{cap} minutes').encode('utf-8')
    note = (f'\nDay-A timing derivative: {cap}-minute limit and matching prompt numbers only; '
            '28 calls, tools, model and sampling unchanged. Selected by the owner-specified '
            'cap projection, an approximation rather than a measured rerun at this limit.\n')
    result['DERIVED_FROM.md'] += note.encode('utf-8')
    return result

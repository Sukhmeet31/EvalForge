"""Deterministic exact-output grader for cases with an explicit rule."""

VERSION = 'exact-output-v1'
SUPPORTED_VERSIONS = {VERSION}
PREFIX = 'Exact output: '


def grade(pairs):
    grades = {}
    for pair in pairs:
        first_line = pair['case_data'].get('reference', '').split('\n', 1)[0]
        expected = first_line[len(PREFIX):].strip() if first_line.startswith(PREFIX) else ''
        if expected:
            grades[pair['id']] = {'expected': expected, 'checks': {side: text.strip() == expected for side, text in pair['outputs'].items()}}
    return grades


def compare(pairs, version='exact-output-v1', grades=None):
    if version not in SUPPORTED_VERSIONS:
        raise ValueError('Unrecognized grader version.')
    items = []
    if grades is None:
        grades = grade(pairs)
    for pair in pairs:
        checked = grades.get(pair['id'], {})
        expected, checks = checked.get('expected'), checked.get('checks')
        automated = None
        if checks:
            automated = 'tie' if checks['A'] == checks['B'] else 'A' if checks['A'] else 'B'
        human = pair['human']
        agreement = automated == human if automated and human in {'A', 'B', 'tie'} else None
        items.append({'id': pair['id'], 'title': pair['title'], 'human': human, 'automated': automated,
                      'category': pair.get('category'), 'repetition': pair.get('repetition', 1),
                      'checks': checks, 'expected': expected or None, 'agreement': agreement,
                      'outputs': pair['outputs'] if expected else None, 'evidence': pair.get('evidence', []),
                      'rationale': pair.get('rationale')})
    graded = sum(item['automated'] is not None for item in items)
    agreements = sum(item['agreement'] is True for item in items)
    disagreements = sum(item['agreement'] is False for item in items)
    return {'version': version, 'graded': graded, 'ungraded': len(items) - graded,
            'overlap': agreements + disagreements, 'agreements': agreements, 'disagreements': disagreements, 'items': items}

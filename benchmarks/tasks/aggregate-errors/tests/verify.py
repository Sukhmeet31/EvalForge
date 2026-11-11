def check(e):
    o=e.get('output')
    return {'error_counts':isinstance(o,dict) and o=={'api':2,'worker':1} and all(type(v) is int for v in o.values()),'input_preserved':e.get('inputs_unchanged') is True}

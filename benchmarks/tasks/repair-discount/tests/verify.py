def check(e):
    values=e.get('outputs')
    return {'regular_source_file':e.get('source_regular') is True,'discount_behavior':isinstance(values,list) and all(type(x) is int for x in values) and values==[900,300,0,199,65]}

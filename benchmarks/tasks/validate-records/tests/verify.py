def check(e):
    o=e.get('output'); valid=isinstance(o,dict)
    def ids(key, expected):
        v=o.get(key) if valid else None
        return isinstance(v,list) and len(v)==len(expected) and all(isinstance(x,str) for x in v) and set(v)==expected
    return {'required_fields':valid and set(o)=={'valid_ids','invalid_ids'},'valid_products':ids('valid_ids',{'p1','p4'}),'invalid_products':ids('invalid_ids',{'p2','p3','p5'}),'input_preserved':e.get('inputs_unchanged') is True}

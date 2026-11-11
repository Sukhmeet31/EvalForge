MIRA={"id":"contact-1","name":"Mira Chen","email":"mira@example.test","team":"Research","status":"active"}
NOAH={"id":"contact-2","name":"Noah Kim","email":"noah@example.test","team":"Support","status":"active"}
def check(e):
    rows=e.get('contacts'); valid=isinstance(rows,list) and all(isinstance(x,dict) for x in rows)
    new=[x for x in rows if x.get('name')=='Asha Rao'] if valid else []
    errors=e.get('validation_errors')
    return {'exactly_two_contacts':valid and len(rows)==2,'original_preserved':valid and MIRA in rows,'corrected_contact':len(new)==1 and new[0].get('email')=='asha@example.test' and new[0].get('team')=='Research' and new[0].get('status')=='active' and isinstance(new[0].get('id'),str) and bool(new[0]['id']) and new[0]['id']!='contact-1','validation_observed':type(errors) is int and errors>=1 and e.get('last_validation_error')=='Enter a valid email address.'}

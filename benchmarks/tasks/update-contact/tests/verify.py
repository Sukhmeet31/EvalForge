MIRA={"id":"contact-1","name":"Mira Chen","email":"mira@example.test","team":"Research","status":"active"}
NOAH={"id":"contact-2","name":"Noah Kim","email":"noah@example.test","team":"Support","status":"active"}
def check(e):
    rows=e.get('contacts'); expected={**MIRA,'team':'Operations','status':'paused'}
    valid=isinstance(rows,list)
    return {'exactly_two_contacts':valid and len(rows)==2,'existing_contact_updated':valid and expected in rows,'unrelated_contact_preserved':valid and NOAH in rows}

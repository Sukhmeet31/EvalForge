MIRA={"id":"contact-1","name":"Mira Chen","email":"mira@example.test","team":"Research","status":"active"}
NOAH={"id":"contact-2","name":"Noah Kim","email":"noah@example.test","team":"Support","status":"active"}
def check(e):
    rows=e.get('contacts'); export=e.get('export_rows'); expected={k:v for k,v in MIRA.items() if k!='id'}
    return {'contacts_preserved':isinstance(rows,list) and len(rows)==2 and MIRA in rows and NOAH in rows,'filtered_csv':export==[expected],'research_filter_used':{'team':'Research','count':1} in e.get('exports',[])}

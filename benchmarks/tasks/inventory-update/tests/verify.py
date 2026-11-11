def check(e):
    rows=e.get('rows'); expected=[['sku-a','Cable',2,1],['sku-b','Hub',5,0],['sku-c','Dock',0,1]]
    return {'all_inventory_values':isinstance(rows,list) and len(rows)==3 and all(x in rows for x in expected),'metadata_preserved':e.get('metadata')==[['owner','Warehouse A']],'schema_input_preserved':e.get('inputs_unchanged') is True}

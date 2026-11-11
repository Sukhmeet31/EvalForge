def check(e):
    c=e.get('config'); expected={'service':{'host':'127.0.0.1','port':8080,'debug':False},'storage':{'path':'/workspace/cache'},'logging':{'level':'info'}}
    return {'configuration':c==expected and type(c['service']['port']) is int and c['service']['debug'] is False,'unrelated_input_preserved':e.get('inputs_unchanged') is True}

def check(evidence):
    output = evidence.get('output')
    valid = isinstance(output, dict)
    ids = output.get('paid_order_ids') if valid else None
    return {
        'required_fields': valid and set(output) == {'currency', 'paid_total_cents', 'paid_order_ids'},
        'currency': valid and output.get('currency') == 'USD',
        'integer_paid_total': valid and type(output.get('paid_total_cents')) is int and output['paid_total_cents'] == 3450,
        'only_paid_orders_once': isinstance(ids, list) and len(ids) == 2 and all(isinstance(x, str) for x in ids) and set(ids) == {'o-101', 'o-104'},
        'input_preserved': evidence.get('inputs_unchanged') is True,
    }

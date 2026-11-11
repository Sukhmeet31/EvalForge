def check(evidence):
    contacts = evidence.get('contacts')
    valid = isinstance(contacts, list) and all(isinstance(x, dict) for x in contacts)
    existing = {'id': 'contact-1', 'name': 'Mira Chen', 'email': 'mira@example.test', 'team': 'Research', 'status': 'active'}
    new = [x for x in contacts if x.get('name') == 'Asha Rao'] if valid else []
    return {
        'exactly_two_records': valid and len(contacts) == 2,
        'existing_record_preserved': valid and existing in contacts,
        'new_contact_saved': len(new) == 1 and new[0].get('email') == 'asha@example.test' and new[0].get('team') == 'Research' and new[0].get('status') == 'active' and new[0].get('id') != 'contact-1',
    }

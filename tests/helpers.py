def bundle():
    group = dict(paper='P1', revision='v1', sample='X', experiment='A')
    task = dict(schema=1, task_id='R001', domain='research',
                scope=dict(paper='P1', revision='v1', sample='X'),
                group_by=['paper', 'revision', 'sample', 'experiment'],
                required=['rate', 'light', 'donor_added'], filters={'donor_added': False},
                validators={'rate': 'rate_v1', 'light': 'text_v1',
                            'donor_added': 'explicit_bool_v1'},
                allowed_tools=['read_structured'],
                budget=dict(calls=3, cost_units=6, timeout_ms=30000))
    bindings, evidence, records = [], [], []
    for i, (field, value, unit) in enumerate([
            ('rate', '10', 'umol/h'), ('light', 'visible', None),
            ('donor_added', False, None)]):
        loc = 'table1/row1/' + field
        bindings.append(dict(bid='b'+str(i), receipt_id='source', locator=loc, group=group.copy()))
        evidence.append(dict(eid='e'+str(i), receipt_id='source', locator=loc,
                             binding_ids=['b'+str(i)], field=field, raw=value,
                             normalized=value, unit=unit, status='active'))
        records.append(dict(locator=loc, sample='X', experiment='A', field=field,
                            value=value, unit=unit, status='active'))
    source = dict(paper='P1', revision='v1', source_revision='SI-v2', records=records)
    return dict(task=task, bindings=bindings, evidence=evidence), {'source': source}

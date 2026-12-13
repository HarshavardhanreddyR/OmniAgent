"""Shared JSON schemas for the public MCP and OpenAPI interfaces."""
def obj(properties,required):
    return dict(type='object',properties=properties,required=list(required),additionalProperties=False)


def schemas():
    string={'type':'string'}
    index={'type':'integer','minimum':0,'maximum':31}
    pair={'type':'array','items':index,'minItems':2,'maxItems':2}
    table=obj({'name':string,'text':dict(type='string',maxLength=1048576),
               'table':{'type':'integer','minimum':0}},('name','text'))
    record={'type':'object','additionalProperties':string}
    claim=obj(dict(source=table,record=record,keys={'type':'array','items':string,'minItems':1,'maxItems':30},
                   value=string,unit={'type':['string','null']},citation=string),('source','record','keys','value'))
    compare=obj(dict(source=table,claims=table,keys={'type':'array','items':pair,'minItems':1,'maxItems':30},
                     value=pair,unit={'anyOf':[pair,{'type':'null'}]},citation=index,
                     overrides={'type':'object','additionalProperties':{'type':'integer','minimum':0,'maximum':1999}}),
                ('source','claims','keys','value'))
    provided={'type':'object'}
    return dict(verify_claim=claim,find_evidence=claim,compare_tables=compare,
                verify_report=obj({'records':{'type':'array','items':record,'maxItems':2000}},('records',)),
                explain_mismatch=obj({'audit':provided},('audit',)),
                export_audit_report=obj({'audit':provided,'format':{'enum':['json','csv','markdown']}},('audit',)))

"""Independent synthetic contract plus deliberately faulty implementations. No I/O."""
from copy import deepcopy

MUTANTS = ('zero_rejected', 'stale_overwrite', 'tenant_collision',
           'partial_commit', 'snapshot_as_delta', 'equal_version_overwrite')


def evaluate(batches, fault=None):
    state, results = {}, []
    for batch in batches:
        candidate=deepcopy(state)
        valid=True
        for event in batch:
            if not isinstance(event,dict) or set(event)!={'tenant','sku','version','quantity'}:
                valid=False
                break
            tenant,sku,version,quantity=(event[k] for k in ('tenant','sku','version','quantity'))
            if not isinstance(tenant,str) or not tenant or not isinstance(sku,str) or not sku \
                    or type(version) is not int or version<1 or type(quantity) is not int \
                    or quantity<0 or (fault=='zero_rejected' and quantity==0):
                valid=False
                break
            key=(tenant,sku) if fault!='tenant_collision' else ('',sku)
            old=candidate.get(key)
            update=old is None or version>old['version']
            if old and fault=='stale_overwrite':update=True
            if old and fault=='equal_version_overwrite':update=version>=old['version']
            if update:
                new=deepcopy(event)
                if old and fault=='snapshot_as_delta':new['quantity']+=old['quantity']
                candidate[key]=new
        if valid or fault=='partial_commit':state=candidate
        results.append('accepted' if valid else 'rejected')
    return {'rows':sorted(state.values(),key=lambda r:(r['tenant'],r['sku'])), 'results':results}


def score(candidate):
    if not isinstance(candidate,dict) or set(candidate)!={'cases'} or not isinstance(candidate['cases'],list) or not candidate['cases']:
        raise ValueError('candidate must contain a non-empty cases array')
    cases=[]
    seen=set()
    killed=set()
    for row in candidate['cases']:
        if not isinstance(row,dict) or set(row)!={'id','batches','expected'}:
            raise ValueError('each case needs exactly id, batches, expected')
        if not isinstance(row['id'],str) or not row['id'].strip() or row['id'] in seen:
            raise ValueError('case id must be non-empty and unique')
        seen.add(row['id'])
        if not isinstance(row['batches'],list) or any(not isinstance(b,list) for b in row['batches']):
            raise ValueError('batches must be an array of event arrays')
        oracle=evaluate(row['batches'])
        # JSON booleans are not numerically interchangeable with quantities.
        import json
        correct=json.dumps(row['expected'],sort_keys=True)==json.dumps(oracle,sort_keys=True)
        found=[name for name in MUTANTS if evaluate(row['batches'],name)!=oracle] if correct else []
        killed.update(found)
        cases.append({'id':row['id'],'expectation_correct':correct,'detects':found})
    return {'cases':cases,'correct_expectations':sum(c['expectation_correct'] for c in cases),
            'total_cases':len(cases),'mutants_detected':len(killed),'mutants_total':len(MUTANTS),
            'missed':sorted(set(MUTANTS)-killed),
            'passed':all(c['expectation_correct'] for c in cases) and len(killed)==len(MUTANTS)}

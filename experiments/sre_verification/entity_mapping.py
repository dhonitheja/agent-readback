from kubectl_parser import parse
from secure_gateway import ENUMS, NUMERIC

def mapping(document):
    keys={}
    for o in parse(document):
        v=o.value
        if o.predicate in NUMERIC:
            if type(v) is not int or not 0<=v<=1000000: continue
        elif o.predicate in ENUMS:
            if type(v) is not str or v not in ENUMS[o.predicate]: continue
        else: continue
        key=(o.namespace,o.name,o.container)
        if key not in keys: keys[key]="entity_"+str(len(keys)+1)
    return {alias:key for key,alias in keys.items()}

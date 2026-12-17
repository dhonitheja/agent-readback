from claims import Claim
from secure_gateway import ENUMS, NUMERIC

def extract(report, aliases):
    rows=report["claims"]
    if not isinstance(rows,list) or len(rows)>100: raise ValueError("Invalid claims")
    result=[]
    for row in rows:
        if set(row)!={"entity","predicate","value"}: raise ValueError("Invalid claim fields")
        ns,name,container=aliases[row["entity"]]
        p,v=row["predicate"],row["value"]
        if p in NUMERIC:
            if type(v) is not int or not 0<=v<=1000000: raise ValueError("Invalid number")
        elif p in ENUMS:
            if type(v) is not str or v not in ENUMS[p]: raise ValueError("Invalid value")
        else: raise ValueError("Unknown predicate")
        result.append(Claim(namespace=ns,kind="Pod",name=name,predicate=p,expected=v,container=container))
    return result

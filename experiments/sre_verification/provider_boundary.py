"""No live transport. Pricing must be independently validated before enabling a provider."""
from dataclasses import dataclass
from budget_controller import Budget

@dataclass(frozen=True)
class Price:
    input_microdollars_per_million:int
    output_microdollars_per_million:int

def maximum_cost(input_bound,output_bound,price):
    values=(input_bound,output_bound,price.input_microdollars_per_million,price.output_microdollars_per_million)
    if any(type(v) is not int or v<=0 for v in values): raise ValueError("Positive integer bounds required")
    return max(1,(input_bound*values[2]+output_bound*values[3]+999999)//1000000)

def reserve_mock(ledger,request_id,approved_bytes,output_bound,price):
    if not isinstance(approved_bytes,bytes) or not approved_bytes: raise ValueError("Missing payload")
    # Synthetic accounting only: real provider must include prompt overhead and tokenizer bounds.
    return ledger.reserve(request_id,maximum_cost(len(approved_bytes),output_bound,price))

def send_live(*args,**kwargs):
    raise PermissionError("External model access disabled pending independent review")

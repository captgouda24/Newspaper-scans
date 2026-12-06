"""Keep only market-like candidates from locate.candidates()."""
import re
ST=re.compile(r"\b(wheat|corn|oats|rye|barley|butter|eggs|hogs|cattle|hay|potatoes|chickens|hens|lard|wool|hides|flour|steers|sheep|poultry|clover|timothy|beans|springs|roosters|ducks|geese|turkeys|calves|veal|cows)\b",re.I)
HL=re.compile(r"^\W{0,3}(the\s+)?(local|home|[A-Z][a-z]+|general|city|official|live\s*stock|grain|produce)?\s*(markets?|market\s+report|price[s]?\s+current|prices|quotations|produce|grain\s+market)\b",re.I)
COR=re.compile(r"corrected\s+(weekly|every|by)|prices\s+paid|following\s+are\s+the\s+\w+\s+markets|market\s+quotations|local\s+markets",re.I)
RETAIL=re.compile(r"\bcans?\b|per\s+yd|\byards?\b|\bfor\s+\$?\d+\s*(c|cents)?\b.*\bfor\b|sugar|coffee|calico|muslin|shoes|suits?|\bsale\b|flannel|overcoats?",re.I)
def market_like(c):
    t=c['text']; first=t.split('\n')[0]
    st=len(set(m.lower() for m in ST.findall(t)))
    head = bool(HL.search(first)) and len(first.split())<=6 and first[:1].isupper()
    cor = bool(COR.search(t[:300]))
    retail = len(RETAIL.findall(t))
    if head or cor: return True
    return st>=3 and retail<=1

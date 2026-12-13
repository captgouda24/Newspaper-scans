import csv,ast,collections
ca_ty=set((r['lccn'],int(r['year'])) for r in csv.DictReader(open('/home/user/ns-main/data/raw/ca_title_year_issues_1850_1922.csv')) if int(r['n_issues'] or 0)>0)
y=1921
rows=list(csv.DictReader(open('papers_1921.csv')))
def P(s):
    try: v=ast.literal_eval(s)
    except Exception: return s,False
    return v,True
tup=0; ST=['kansas','nebraska','iowa','ohio','michigan']; res=collections.defaultdict(lambda:[0,0,[]]); tot=[0,0]
for r in rows:
    l,ist=P(r['lccn']); tup+=ist
    ls=[x for t in l for x in t] if ist else [l]
    st=ast.literal_eval(r['state'])[0][0] if ist else r['state'].lower()
    ti=ast.literal_eval(r['title'])[0] if ist else r['title']
    inca=any((x,y) in ca_ty for x in ls)
    tot[0]+=1; tot[1]+=not inca
    res[st][0]+=1
    if not inca: res[st][1]+=1; res[st][2].append((ti,int(r['n_dates'])))
print('papers',tot,'tuple-format',tup)
for s in ST: print(s,res[s][0],res[s][1],sorted(res[s][2]))

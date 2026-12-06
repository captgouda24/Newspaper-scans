import csv,re,sys
n=lambda s: re.sub(r'[^A-Z]','',(s or '').upper())
g=list(csv.DictReader(open(sys.argv[2])))
r=list(csv.DictReader(open(sys.argv[1])))
gk={(x['column'],x['firm_name']):x for x in g}
tot=okw=oki=0; bad=[]
for x in r:
    gg=gk.get((x['column'],x['firm_name']))
    if not gg: continue
    tot+=1; gt=gg['town']; want='CRYSTALLAKE' if gt.startswith('(') else n(gt)
    okw += n(x['town'])==want or (gt.startswith('(') and x['town'].startswith('('))
    oki += n(x['town_index'])==want
    if n(x['town_index'])!=want: bad.append((x['column'],x['firm_name'],gt,x['town_index'],x['town_pos']))
print(sys.argv[1].split('/')[-1],'rows matched to gold',tot,'| worker town right',okw,'| index town right',oki, bad[:8])

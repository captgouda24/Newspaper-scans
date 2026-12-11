import sys; sys.dont_write_bytecode=True
sys.path.insert(0,'/home/user/ns-main/scripts/markets'); sys.path.insert(0,'/home/user/ns-main/scripts/ads')
import locate, screen
fp=sys.argv[1]
L=locate.lines(fp); C=locate.candidates(L)
print('lines',len(L),'candidates',len(C))
for c in C:
    t=c['text'][:150].replace('\n',' ')
    print(screen.market_like(c), c['bbox'], t)

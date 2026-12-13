import json,sys
sys.path.insert(0,'/tmp/claude-0/s/436876487249/scratchpad/flips')
from fetch import fetch
D='/tmp/claude-0/s/436876487249/scratchpad/flips/'
iss=sys.argv[1]; RS=json.load(open(D+'resolved.json'))[iss]
for seq,b in sorted(RS.items(),key=lambda x:int(x[0])):
    url="https://tile.loc.gov/storage-services/service/"+b.split("service:")[1].replace(":","/")+".xml"
    print(seq,fetch(url,D+f"alto/{iss}_s{int(seq):02d}.xml"))

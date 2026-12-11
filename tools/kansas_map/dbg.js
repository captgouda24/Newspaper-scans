const { chromium } = require('playwright');const http=require('http'),fs=require('fs'),path=require('path');
const dir='/tmp/claude-0/s/436876487249/scratchpad/ksmap/site';
const srv=http.createServer((q,r)=>{const f=path.join(dir,q.url==='/'?'index.html':q.url);fs.readFile(f,(e,b)=>{if(e){r.statusCode=404;r.end();return}r.end(b)})}).listen(8766);
(async()=>{const b=await chromium.launch();const p=await b.newPage();p.on('console',m=>console.log('C',m.type(),m.text()));p.on('pageerror',e=>console.log('E',String(e)));
await p.route(/fonts\.(googleapis|gstatic)/,r=>r.abort());
await p.goto('http://localhost:8766/');await p.waitForTimeout(4000);console.log(await p.$eval('#load',e=>e.textContent).catch(()=>'no load el'));console.log((await p.$$('#pins circle')).length);await b.close();srv.close()})();

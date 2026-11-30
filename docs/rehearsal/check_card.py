"""Serve the exact production card with rehearsal fixtures; no app lane edits."""
import json,shutil,subprocess,threading,urllib.request
from pathlib import Path
from app.contracts import validate_verdict
from app.web.serve import make_server,check
root=Path('docs/rehearsal'); card=root/'card'; fx=card/'fixtures'; fx.mkdir(parents=True,exist_ok=True)
shutil.copyfile('app/web/index.html',card/'index.html')
shutil.copyfile(root/'verdict.json',fx/'verdict-latest.json')
verdict=validate_verdict(json.loads((fx/'verdict-latest.json').read_text()))
assert check(fx)==[('verdict-latest.json',None)]
server=make_server(port=0,web=card.resolve());thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
responses=[]
try:
 for path in ['/', '/fixtures/verdict-latest.json', '/mapping.json']:
  try:
   with urllib.request.urlopen('http://127.0.0.1:'+str(server.server_port)+path) as r:
    content=r.read();responses.append({'path':path,'status':r.status,'cache':r.headers.get('Cache-Control'),'bytes':len(content)})
    assert r.headers['Cache-Control']=='no-store'
    if path.endswith('.json'): assert json.loads(content)['summary']==verdict['summary']
  except urllib.error.HTTPError as e:
   assert path=='/mapping.json' and e.code==404
   responses.append({'path':path,'status':e.code})
finally:
 server.shutdown();server.server_close();thread.join()
node=shutil.which('node');assert node,'Node unavailable: DOM rendering unproven'
raw=subprocess.check_output([node,'app/tests/web_harness.js',str(card/'index.html'),str(fx),'?fixtures/verdict-latest.json'])
(root/'evidence/card-dom.json').write_bytes(raw)
snapshot=json.loads(raw)[0];els=snapshot['els'];body=els['rows']['html']
assert all(i['id'] in body for i in verdict['items'])
assert els['method']['text']=='live'
assert els['verdict']['text']=='Not conformant'
assert 'MISSING' in body and 'LOCATED' in body
out={'fixture_validation':'pass','transport':responses,'dom_harness':'pass; fake DOM, not browser',
     'rows':10,'method':els['method']['text'],'headline':els['verdict']['text'],
     'summary':verdict['summary'],'index_matches_production':True}
(root/'evidence/card-check.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out,indent=2))

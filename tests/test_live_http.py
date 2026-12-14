"""Exercise the running HTTP adapter and background worker with a disposable database."""
import sys,tempfile,threading,time,json,urllib.request,http.cookiejar
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend import core,telemetry
from tests.auth_fixture import TEST_PASSWORD, init_test_db
from backend.standalone import Handler,ThreadingHTTPServer
with tempfile.TemporaryDirectory() as tmp:
 core.DB=Path(tmp)/'db.sqlite3';init_test_db();server=ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start();telemetry.start_worker()
 base=f'http://127.0.0.1:{server.server_port}/api/';client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
 def req(path,data=None):
  request=urllib.request.Request(base+path+'/',data=None if data is None else json.dumps(data).encode(),headers={'X-TOMS-Request':'1','Content-Type':'application/json'});return json.load(client.open(request,timeout=10))
 req('login',{'id':'40001','password':TEST_PASSWORD,'portal':'customer'});first=req('state');h1=req('history/DHK-001/Temperature/hour');time.sleep(5.6);second=req('state');h2=req('history/DHK-001/Temperature/hour');assert h2['count']>h1['count'];assert first['revision']<=second['revision'];a=lambda s:next(e for e in s['db']['equipment'] if e['id']=='EQ-01-02');assert a(first)['last']!=a(second)['last'];print('Live HTTP worker: new sample and timestamp received without mutation; count',h1['count'],'to',h2['count']);server.shutdown()

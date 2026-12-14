"""V5 local media transport and permissions, using disposable storage."""
import sys,tempfile,unittest,json,threading,urllib.request,urllib.error,http.cookiejar,base64
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend import core
from tests.auth_fixture import TEST_PASSWORD, init_test_db
from backend.standalone import Handler,ThreadingHTTPServer
PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/+iUAAAAASUVORK5CYII=')
# Test transport and range requests, not actual decoding.
VIDEO=b'\x1a\x45\xdf\xa3'+bytes(range(256))*3
class V5(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();core.DB=Path(self.tmp.name)/'db.sqlite3';init_test_db();self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=self.server.serve_forever,daemon=True).start();self.base=f'http://127.0.0.1:{self.server.server_port}';self.client,self.csrf=self.login('40001')
 def tearDown(self):self.server.shutdown();self.server.server_close();self.tmp.cleanup()
 def login(self,i):
  c=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()));r=self.req(c,'/api/login/',json.dumps({'id':i,'password':TEST_PASSWORD,'portal':'customer'}).encode(),{'Content-Type':'application/json'});return c,json.load(r)['csrf']
 def req(self,c,path,body=None,headers=None):return c.open(urllib.request.Request(self.base+path,data=body,headers={'X-TOMS-Request':'1',**(headers or {})}),timeout=10)
 def upload(self,body=VIDEO,mime='video/webm',site='DHK-001',camera='EQ-01-09',client=None,csrf=None):
  return json.load(self.req(client or self.client,f'/api/media/upload/?site={site}&camera={camera}&duration=3',body,{'Content-Type':mime,'X-CSRF-Token':self.csrf if csrf is None else csrf}))
 def deny(self,status,func):
  with self.assertRaises(urllib.error.HTTPError) as e:func()
  self.assertEqual(e.exception.code,status)
 def test_recording_roundtrip_and_range(self):
  r=self.upload();url='/api/media/file/'+r['id']+'/';self.assertEqual(self.req(self.client,url).read(),VIDEO);res=self.req(self.client,url,headers={'Range':'bytes=10-20'});self.assertEqual(res.status,206);self.assertEqual(res.read(),VIDEO[10:21]);self.assertIn('attachment',self.req(self.client,url+'?download=1').headers['Content-Disposition']);self.deny(416,lambda:self.req(self.client,url,headers={'Range':'bytes=9000-'}));init_test_db();self.assertEqual(json.load(self.req(self.client,'/api/media/list/?site=DHK-001'))['recordings'][0]['id'],r['id']);self.assertEqual(self.req(self.client,url).read(),VIDEO);self.deny(404,lambda:self.req(self.client,'/media/recordings/'+r['id']+'.webm'))
 def test_snapshot_and_site_isolation(self):
  r=self.upload(PNG,'image/png');self.assertEqual(r['kind'],'Snapshot');self.assertEqual(self.req(self.client,'/api/media/file/'+r['id']+'/').read(),PNG);self.assertEqual(json.load(self.req(self.client,'/api/media/list/?site=GAZ-002'))['recordings'],[]);other,token=self.login('40002');self.deny(403,lambda:self.req(other,'/api/media/list/?site=DHK-001'));self.deny(403,lambda:self.req(other,'/api/media/file/'+r['id']+'/'));self.deny(401,lambda:self.req(urllib.request.build_opener(),'/api/media/file/'+r['id']+'/'));self.deny(403,lambda:self.upload(client=other,csrf=token))
 def test_invalid_camera_and_access(self):
  self.deny(404,lambda:self.upload(camera='EQ-02-09'));self.deny(400,lambda:self.upload(b'not video'));self.deny(403,lambda:self.upload(csrf='bad'));tech,token=self.login('60001');self.deny(403,lambda:self.upload(client=tech,csrf=token));self.deny(403,lambda:self.req(tech,'/api/media/list/?site=DHK-001'))
 def test_geography(self):
  self.assertEqual(sum(len(x) for x in json.loads((core.ROOT/'backend/geography.json').read_text()).values()),64)
  state=json.load(self.req(self.client,'/api/state/'));change={'revision':state['revision'],'changes':[{'table':'sites','id':'DHK-001','fields':{'district':'Sylhet'}}]};self.deny(400,lambda:self.req(self.client,'/api/patch/',json.dumps(change).encode(),{'Content-Type':'application/json','X-CSRF-Token':self.csrf}));change['changes'][0]['fields']={'ward':'Ward 25','locality':'Tejgaon'};res=json.load(self.req(self.client,'/api/patch/',json.dumps(change).encode(),{'Content-Type':'application/json','X-CSRF-Token':self.csrf}));self.assertEqual(next(s for s in res['db']['sites'] if s['id']=='DHK-001')['ward'],'Ward 25')
if __name__=='__main__':unittest.main(verbosity=2)

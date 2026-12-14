"""V4 controller permissions, alarm episodes and linked maintenance workflow."""
import sys,tempfile,unittest,json,threading,urllib.request,urllib.error,http.cookiejar,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend import core,telemetry,controller
from tests.auth_fixture import TEST_PASSWORD, init_test_db
from backend.standalone import Handler,ThreadingHTTPServer
class V4(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();core.DB=Path(self.tmp.name)/'db.sqlite3';init_test_db();telemetry.tick()
  self.noc=self.login('40001');self.owner=self.login('1001','platform');self.engineer=self.login('50001')
 def tearDown(self):self.tmp.cleanup()
 def login(self,i,portal='customer'):
  data,status,token=core.login({'id':i,'password':TEST_PASSWORD,'portal':portal});self.assertEqual(status,200);return token,data['csrf']
 def control(self,scenario=None,settings=None,site='DHK-001'):
  return controller.handle('apply','POST',{'site':site,**({'scenario':scenario} if scenario else {'settings':settings})},*self.owner)
 def state(self,who):return core.handle('state','GET',{},who[0],'')[0]
 def change(self,who,table,id,**fields):
  return core.handle('patch','POST',{'revision':self.state(who)['revision'],'changes':[{'table':table,'id':id,'fields':fields}]},*who)[0]
 def alarm(self):return [a for a in self.state(self.noc)['db']['alarms'] if a['site']=='DHK-001' and a['event']=='Fire Detected'][-1]
 def equip(self,t):return next(e for e in self.state(self.noc)['db']['equipment'] if e['site']=='DHK-001' and e['type']==t)
 def test_controller_authorization_and_immediate_controls(self):
  with self.assertRaises(core.Error):controller.handle('state','GET',{},*self.noc)
  with self.assertRaises(core.Error):controller.handle('apply','POST',{'site':'DHK-001','scenario':'fire'},self.owner[0],'bad')
  with self.assertRaises(core.Error):self.control('invalid')
  with self.assertRaises(core.Error):self.control(settings={**controller.DEFAULT,'temperature':999})
  self.control('high-temperature');telemetry.tick();self.assertEqual(self.equip('Temperature Sensor')['value'],'36.0 °C');self.assertEqual(self.equip('Temperature Sensor')['condition'],'Critical')
  self.control(settings={**controller.DEFAULT,'temperature':21,'humidity':52,'ac':False,'grid':False});telemetry.tick();self.assertEqual(self.equip('Utility Grid')['status'],'Power Failure');self.assertEqual(self.equip('Air Conditioning Unit')['status'],'Off');self.assertEqual(self.equip('Generator')['status'],'On')
  self.control('normal');telemetry.tick();self.assertEqual(self.equip('Air Conditioning Unit')['status'],'On');self.assertEqual(self.equip('Utility Grid')['status'],'On')
 def test_alarm_silence_dedup_recovery_recurrence(self):
  self.control('fire');telemetry.tick();a=self.alarm();self.assertEqual(a['condition'],'Danger');self.assertEqual(a['siren'],'Active');self.assertEqual(self.equip('Alarm Siren')['value'],'Active')
  core.handle('silence-site','POST',{'site':'DHK-001'},*self.noc);self.assertEqual(self.alarm()['siren'],'Inactive');self.assertEqual(self.equip('Alarm Siren')['value'],'Inactive');self.assertEqual(self.alarm()['state'],'Active');telemetry.tick();self.assertEqual(self.alarm()['id'],a['id']);self.assertEqual(self.alarm()['siren'],'Inactive')
  self.change(self.noc,'alarms',a['id'],state='Acknowledged')
  with self.assertRaises(core.Error):self.change(self.noc,'alarms',a['id'],state='Resolved')
  self.control('normal');telemetry.tick();self.assertTrue(self.alarm()['recoveredAt']);self.change(self.noc,'alarms',a['id'],state='Resolved');self.change(self.noc,'alarms',a['id'],state='Closed')
  self.control('fire');telemetry.tick();new=self.alarm();self.assertNotEqual(new['id'],a['id']);self.assertEqual(new['siren'],'Active')
  with self.assertRaises(core.Error):core.handle('silence-site','POST',{'site':'SYL-004'},*self.noc)
 def test_alarm_linked_work(self):
  self.control('fire');telemetry.tick();a=self.alarm();id='WO-V4';self.change(self.noc,'work',id,site='DHK-001',title='Inspect smoke detector',engineer='50001',technician='60001',status='Assigned',priority='High',date=core.now(),notes='',alarm=a['id'])
  with self.assertRaises(core.Error):self.change(self.noc,'work',id,status='Completed')
  self.change(self.engineer,'work',id,status='In Progress');self.change(self.engineer,'work',id,status='Resolved',notes='Inspection complete')
  with self.assertRaises(core.Error):self.change(self.noc,'work',id,status='Completed')
  self.control('normal');telemetry.tick();self.change(self.noc,'work',id,status='Completed');self.assertEqual(next(w for w in self.state(self.noc)['db']['work'] if w['id']==id)['status'],'Completed')
 def test_two_cookie_http_flow(self):
  server=ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start()
  try:
   base=f'http://127.0.0.1:{server.server_port}';jar=http.cookiejar.CookieJar();client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar));
   def req(path,body=None,csrf=''):
    q=urllib.request.Request(base+path,data=None if body is None else json.dumps(body).encode(),headers={'X-TOMS-Request':'1','X-CSRF-Token':csrf,'Content-Type':'application/json'});return json.load(client.open(q,timeout=10))
   self.assertIn(b'Equipment Control',client.open(base+'/controller/').read());req('/api/login/',{'id':'40001','portal':'customer','password':TEST_PASSWORD});c=req('/api/controller/login/',{'id':'1001','password':TEST_PASSWORD});self.assertEqual(req('/api/state/')['user']['id'],'40001');self.assertEqual(len(req('/api/controller/state/')['sites']),6);req('/api/controller/apply/',{'site':'DHK-001','scenario':'fire'},c['csrf']);telemetry.tick();self.assertTrue(any(a['event']=='Fire Detected' for a in req('/api/state/')['db']['alarms']));req('/api/controller/logout/',{},c['csrf']);self.assertEqual(req('/api/state/')['user']['id'],'40001');
   with self.assertRaises(urllib.error.HTTPError) as e:req('/api/controller/state/')
   self.assertEqual(e.exception.code,401)
  finally:server.shutdown();server.server_close()
if __name__=='__main__':unittest.main(verbosity=2)

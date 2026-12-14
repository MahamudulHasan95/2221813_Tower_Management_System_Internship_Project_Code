import sys,tempfile,unittest,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend import core,telemetry
from tests.auth_fixture import TEST_PASSWORD, init_test_db
class Telemetry(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();core.DB=Path(self.tmp.name)/'db.sqlite3';init_test_db()
 def tearDown(self):self.tmp.cleanup()
 def scenario(self,value,site='DHK-001'):
  with core.connection() as c:c.execute('INSERT OR REPLACE INTO simulator_scenarios VALUES (?,?)',(site,value))
 def read(self):
  with core.connection() as c:return core.load(c)
 def equip(self,t,site='DHK-001'):return next(e for e in self.read()['equipment'] if e['site']==site and e['type']==t)
 def login(self,id='40001',portal='customer'):
  res,status,token=core.login({'id':id,'password':TEST_PASSWORD,'portal':portal});self.assertEqual(status,200);return token,res
 def hist(self,token,site='DHK-001',metric='Temperature',period='day'):
  return core.handle(f'history/{site}/{metric}/{period}','GET',{},token,'')[0]
 def test_history_and_persistence(self):
  for _ in range(3):telemetry.tick()
  token,_=self.login();h=self.hist(token);self.assertEqual(h['count'],3);self.assertLessEqual(h['min'],h['avg']);self.assertLessEqual(h['avg'],h['max']);self.assertTrue(h['points']);init_test_db();self.assertEqual(self.hist(token)['count'],3)
  with self.assertRaises(core.Error):self.hist(token,'SYL-004')
  token,_=self.login('1000001');self.assertRaises(core.Error,self.hist,token)
 def test_scenarios(self):
  self.scenario('grid-failure');telemetry.tick();self.assertEqual(self.equip('Utility Grid')['status'],'Power Failure');self.assertEqual(self.equip('Generator')['status'],'On')
  self.scenario('forced-entry');telemetry.tick();self.assertEqual(self.equip('Smart Door Lock')['condition'],'Danger')
  self.scenario('authorized-entry');telemetry.tick();self.assertEqual(self.equip('Door Sensor')['condition'],'Normal')
  self.scenario('fire');telemetry.tick();self.assertEqual(self.equip('Smoke Detector')['condition'],'Danger')
  self.scenario('normal');telemetry.tick();self.assertEqual(self.equip('Utility Grid')['status'],'On');self.assertEqual(self.equip('Generator')['status'],'Off');self.assertEqual(self.equip('Smoke Detector')['condition'],'Normal')
 def test_controller_disconnect(self):
  telemetry.tick();before=self.equip('Temperature Sensor')['last'];self.scenario('controller-offline');telemetry.tick();e=self.equip('Temperature Sensor');self.assertEqual(e['value'],'—');self.assertEqual(e['last'],before);self.assertEqual(e['condition'],'Not Available');self.scenario('normal');telemetry.tick();self.assertNotEqual(self.equip('Temperature Sensor')['last'],before)
 def test_lifecycle_and_concurrent_edit(self):
  token,res=self.login();e=self.equip('Temperature Sensor');telemetry.tick();res=core.handle('state','GET',{},token,'')[0];out,_,_=core.handle('patch','POST',{'revision':res['revision'],'changes':[{'table':'equipment','id':e['id'],'fields':{'min':18,'max':24}}]},token,res['csrf']);self.assertEqual(self.equip('Temperature Sensor')['max'],24)
  core.handle('patch','POST',{'revision':out['revision'],'changes':[{'table':'equipment','id':e['id'],'fields':{'status':'Off','condition':'Not Available','value':'—','lifecycle':'Deactivated','lifecycleHistory':[{'reason':'Maintenance'}]}}]},token,res['csrf']);telemetry.tick();self.assertEqual(self.equip('Temperature Sensor')['value'],'—');self.assertEqual(self.equip('Temperature Sensor')['lifecycle'],'Deactivated')
 def test_temperature_and_humidity(self):
  self.scenario('high-temperature');
  for _ in range(50):telemetry.tick()
  self.assertEqual(self.equip('Temperature Sensor')['condition'],'Critical');self.scenario('high-humidity')
  for _ in range(45):telemetry.tick()
  self.assertEqual(self.equip('Humidity Sensor')['condition'],'Critical')
if __name__=='__main__':unittest.main(verbosity=2)

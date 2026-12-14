import os,sys,tempfile,unittest,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend import core
from tests.auth_fixture import TEST_PASSWORD, init_test_db
class Integration(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory();core.DB=Path(cls.tmp.name)/'db.sqlite3';init_test_db()
 @classmethod
 def tearDownClass(cls):cls.tmp.cleanup()
 def login(self,i,portal='customer',pw=TEST_PASSWORD):
  d,status,t=core.login({'id':i,'portal':portal,'password':pw});self.assertEqual(status,200,d);return [t,d]
 def api(self,session,path='state',data=None):
  t,d=session;out,status,_=core.handle(path,'GET' if data is None else 'POST',data or {},t,d['csrf']);self.assertEqual(status,200);session[1]=out;return out
 def patch(self,s,changes):
  self.api(s);return self.api(s,'patch',{'revision':s[1]['revision'],'changes':changes})
 def row(self,t,i,**fields):return {'table':t,'id':i,'fields':fields}
 def reject(self,s,changes):
  self.api(s)
  with self.assertRaises(core.Error):self.api(s,'patch',{'revision':s[1]['revision'],'changes':changes})
 def test_01_all_roles_and_isolation(self):
  for i,p in [('1001','platform'),('2001','platform'),('1000001','customer'),('300001','customer'),('40001','customer'),('50001','customer'),('60001','customer')]:
   s=self.login(i,p);d=s[1]['db'];self.assertNotIn('password_hash',json.dumps(d));self.assertNotIn(TEST_PASSWORD,json.dumps(d));self.assertEqual(s[1]['user']['id'],i)
   if p=='customer':self.assertTrue(all(x['org']=='1000001' for x in d['sites']));self.assertEqual(len(d['organizations']),1)
  self.assertEqual(core.login({'id':'40001','portal':'platform','password':TEST_PASSWORD})[1],401)
 def test_02_owner_registration(self):
  s=self.login('1001','platform');i=s[1]['db']['nextIds']['platform'];d=self.patch(s,[self.row('users',i,id=i,name='New administrator',email='a@example.com',phone='01712345678',role='platform',org='',status='Active',last='',password='New@12345')]);self.assertTrue(any(u['id']==i for u in d['db']['users']));self.login(i,'platform','New@12345')
  i=d['db']['nextIds']['creator'];self.patch(s,[self.row('organizations',i,id=i,name='New organization',contact='Rafi',email='r@example.com',phone='01712345678',address='Dhaka',status='Active',created=core.now()),self.row('users',i,id=i,name='Rafi',email='r@example.com',phone='01712345678',role='creator',org=i,status='Active',last='',password='New@12345')]);self.login(i,pw='New@12345')
 def test_03_workspace(self):
  a=self.login('2001','platform');b=self.login('2002','platform');o=self.login('1001','platform');self.api(a,'workspace',{'org':'1000001'});self.assertEqual(len(a[1]['db']['organizations']),1)
  with self.assertRaises(core.Error):self.api(b,'workspace',{'org':'1000001'})
  self.api(o,'workspace',{'org':'1000001'});self.api(o,'workspace',{'org':''});self.api(a,'workspace',{'org':''});self.api(b,'workspace',{'org':'1000001'});self.api(b,'workspace',{'org':''})
 def test_04_permissions(self):
  c=self.login('1000001');self.reject(c,[self.row('users','50002',name='Unauthorized')]);self.reject(c,[self.row('users','60001',role='owner')]);self.patch(c,[self.row('users','60001',access={'pages':['sites','work'],'caps':['work-update']})]);t=self.login('60001');self.assertEqual(t[1]['db']['equipment'],[]);self.reject(t,[self.row('equipment','EQ-01-02',status='Off')]);self.reject(c,[self.row('assignments','50001',sites=['DHK-001'])]);self.patch(c,[self.row('assignments','50001',sites=['DHK-001','GAZ-002'])]);e=self.login('50001');self.assertEqual([x['id'] for x in e[1]['db']['sites']],['DHK-001','GAZ-002']);self.reject(e,[self.row('equipment','EQ-03-02',status='Off')]);self.reject(e,[self.row('users','50001',role='noc')])
 def test_05_equipment_and_site(self):
  s=self.login('40001');self.patch(s,[self.row('sites','DHK-NEW',name='New tower',org='1000001',division='Dhaka',district='Dhaka',upazila='Tejgaon',address='Dhaka',lat=23.75,lon=90.4,status='Active',condition='Not Available',controller='Disconnected'),self.row('assignments','40001',sites=['DHK-001','GAZ-002','CUM-003','DHK-NEW'])]);self.patch(s,[self.row('equipment','EQ-NEW',site='DHK-NEW',type='Temperature Sensor',name='Probe',status='Not Installed',condition='Not Available',lifecycle='Not Installed',value='—',last='',lifecycleHistory=[])]);hist=[{'date':core.now(),'actor':'40001','action':'Install','reason':'Mounted'}];self.patch(s,[self.row('equipment','EQ-NEW',status='Not Configured',lifecycle='Installed',installedAt=core.now(),lifecycleHistory=hist)]);self.patch(s,[self.row('equipment','EQ-NEW',status='On',min=19,max=22)]);hist.append({'date':core.now(),'actor':'40001','action':'Deactivate','reason':'Maintenance'})
  # Use canonical history from server, whose timestamp is authoritative.
  hist[0]=next(x for x in s[1]['db']['equipment'] if x['id']=='EQ-NEW')['lifecycleHistory'][0];self.patch(s,[self.row('equipment','EQ-NEW',status='Off',lifecycle='Deactivated',lifecycleHistory=hist)]);self.reject(s,[self.row('equipment','EQ-01-02',condition='Normal',value='0')]);self.patch(s,[self.row('alarms','ALM-002',siren='Inactive')]);self.reject(s,[self.row('alarms','ALM-002',state='Closed')])
 def test_06_recovery_and_password(self):
  core.handle('recover','POST',{'id':'60001','portal':'customer'},'','');c=self.login('1000001');self.assertTrue(any(x['user']=='60001' for x in c[1]['db']['recovery']));self.patch(c,[self.row('users','60001',password='New@12345')]);t=self.login('60001',pw='New@12345');self.assertTrue(t[1]['user']['must_change']);self.api(t,'password',{'current':'New@12345','password':'Fresh@12345'});self.assertFalse(t[1]['user']['must_change']);self.login('60001',pw='Fresh@12345')
 def test_07_persistence_and_csrf(self):
  init_test_db();s=self.login('40001');self.assertTrue(any(x['id']=='EQ-NEW' for x in s[1]['db']['equipment']));self.assertEqual(next(x for x in s[1]['db']['equipment'] if x['id']=='EQ-NEW')['lifecycle'],'Deactivated');
  with self.assertRaises(core.Error):core.handle('workspace','POST',{'org':'1000001'},s[0],'bad')
  with self.assertRaises(core.Error):core.handle('state','GET',{},'invalid','')
  self.api(s,'logout',{});self.assertRaises(core.Error,core.handle,'state','GET',{},s[0],'')
if __name__=='__main__':unittest.main(verbosity=2)

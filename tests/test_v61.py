"""V6.1 save and validation regression tests using the browser's patch format."""
import json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend import core,telemetry
from tests.auth_fixture import TEST_PASSWORD, init_test_db

class SaveValidation(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory();core.DB=Path(cls.tmp.name)/'db.sqlite3';init_test_db()
 @classmethod
 def tearDownClass(cls):cls.tmp.cleanup()
 def login(self,i='1001',portal='platform',pw=TEST_PASSWORD):
  d,status,t=core.login({'id':i,'portal':portal,'password':pw});self.assertEqual(status,200,d);return t,d['csrf']
 def state(self,a):return core.handle('state','GET',{},a[0],'')[0]
 def entry(self,s,k,i,fields):
  old=next((x for x in s['db'][k] if x.get(core.KEY.get(k,'id'))==i),None)
  return {'table':k,'id':i,'fields':fields,'create':old is None,'expected':{key:old.get(key) for key in fields if key!='password'} if old else {}}
 def patch(self,a,s,entries):return core.handle('patch','POST',{'revision':s['revision'],'context':{'user':s['user']['id'],'workspace':s['workspace']},'changes':entries,'sound':False},*a)[0]
 def create(self,i,**kw):return dict(id=i,name='Md. Farhan Ahmed',email='farhan@example.com',phone='01712345678',role='platform',org='',status='Active',last='',password='New@12345',**kw)
 def test_01_save_after_other_login_and_alarm_change(self):
  a=self.login();s=self.state(a);i=s['db']['nextIds']['platform'];entry=self.entry(s,'users',i,self.create(i));self.login('40001','customer');telemetry.tick();self.assertNotEqual(s['revision'],self.state(a)['revision']);out=self.patch(a,s,[entry]);self.assertTrue(any(u['id']==i for u in out['db']['users']));self.login(i,pw='New@12345');init_test_db();self.assertTrue(any(u['id']==i for u in self.state(a)['db']['users']))
 def test_02_reject_invalid_user_then_correct_same_form(self):
  a=self.login();s=self.state(a);i=s['db']['nextIds']['platform'];base=self.create(i);base['email']='another@example.com'
  for field,bad in [('phone','12345678901'),('phone','0171234567'),('phone',''),('name','12345'),('name','   '),('email','not-an-email'),('email','x@localhost'),('email','FARHAN@example.com'),('password','short')]:
   with self.subTest(field=field,bad=bad):
    with self.assertRaises(core.Error) as e:self.patch(a,s,[self.entry(s,'users',i,{**base,field:bad})]);
    self.assertFalse(any(u['id']==i for u in self.state(a)['db']['users']))
  self.patch(a,s,[self.entry(s,'users',i,base)]);self.assertTrue(any(u['id']==i for u in self.state(a)['db']['users']))
 def test_03_organization_and_creator_atomic(self):
  a=self.login();s=self.state(a);i=s['db']['nextIds']['creator'];o=dict(id=i,name='River Tower Services',contact='Rafi Hasan',email='river@example.com',phone='01812345678',address='Dhaka, Bangladesh',status='Active',created=core.now());u=dict(id=i,name='Rafi Hasan',email=o['email'],phone=o['phone'],password='River@123',role='creator',org=i,status='Active',last='')
  with self.assertRaises(core.Error):self.patch(a,s,[self.entry(s,'organizations',i,o),self.entry(s,'users',i,{**u,'name':'1234'})])
  self.assertFalse(any(x['id']==i for x in self.state(a)['db']['organizations']))
  self.patch(a,s,[self.entry(s,'organizations',i,o),self.entry(s,'users',i,u)]);self.login(i,'customer','River@123');init_test_db();self.assertTrue(any(x['id']==i for x in self.state(a)['db']['organizations']))
 def test_04_same_field_conflicts_and_different_fields_merge(self):
  a=self.login();b=self.login();s=self.state(a);t=self.state(b)
  self.patch(b,t,[self.entry(t,'users','2001',{'name':'Imran Revised'})]);self.patch(a,s,[self.entry(s,'users','2001',{'phone':'01912345678'})]);
  with self.assertRaises(core.Error) as e:self.patch(a,s,[self.entry(s,'users','2001',{'name':'Old Form Name'})]);
  self.assertEqual(e.exception.status,409);u=next(x for x in self.state(a)['db']['users'] if x['id']=='2001');self.assertEqual((u['name'],u['phone']),('Imran Revised','01912345678'))
 def test_05_site_equipment_validation(self):
  a=self.login('40001','customer');s=self.state(a)
  for k,i,f in [('sites','DHK-001',{'lat':99}),('sites','DHK-001',{'name':'  '}),('sites','DHK-001',{'district':'Sylhet'}),('equipment','EQ-01-02',{'name':'123'}),('equipment','EQ-01-03',{'max':150})]:
   with self.subTest(k=k,f=f):
    with self.assertRaises(core.Error):self.patch(a,s,[self.entry(s,k,i,f)])
  self.patch(a,s,[self.entry(s,'equipment','EQ-01-02',{'min':18,'max':24})]);self.assertEqual(next(x for x in self.state(a)['db']['equipment'] if x['id']=='EQ-01-02')['max'],24)
 def test_06_customer_account_creation(self):
  a=self.login('1000001','customer');s=self.state(a);i=s['db']['nextIds']['technician'];u=dict(id=i,name='Riya Akter',email='riya@example.com',phone='01612345678',role='technician',org='1000001',status='Active',last='',password='Riya@123');self.patch(a,s,[self.entry(s,'users',i,u),self.entry(s,'assignments',i,{'user':i,'sites':[]})]);self.login(i,'customer','Riya@123')
if __name__=='__main__':unittest.main(verbosity=2)

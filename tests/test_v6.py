"""Final integration safeguards and database upgrade verification."""
import sys, tempfile, unittest, shutil, subprocess, os, json, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend import core,media,telemetry
from tests.auth_fixture import TEST_PASSWORD, init_test_db

class FinalIntegration(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory();core.DB=Path(cls.tmp.name)/'db.sqlite3';init_test_db()
 @classmethod
 def tearDownClass(cls):cls.tmp.cleanup()
 def login(self,i,p='customer'):
  d,status,t=core.login({'id':i,'portal':p,'password':TEST_PASSWORD});self.assertEqual(status,200);return (t,d['csrf'])
 def state(self,a):return core.handle('state','GET',{},a[0],'')[0]
 def patch(self,a,t,i,**f):return core.handle('patch','POST',{'revision':self.state(a)['revision'],'changes':[{'table':t,'id':i,'fields':f}]},*a)[0]
 def test_01_organization_suspension_revokes_sessions_and_locks(self):
  owner=self.login('1001','platform');p=self.login('2001','platform');c=self.login('40001')
  core.handle('workspace','POST',{'org':'1000001'},*p)
  self.assertIn('1000001',self.state(owner)['db']['locks'])
  self.patch(owner,'organizations','1000001',status='Suspended')
  self.assertEqual(self.state(p)['workspace'],'');self.assertNotIn('1000001',self.state(owner)['db']['locks'])
  with self.assertRaises(core.Error):self.state(c)
  self.patch(owner,'organizations','1000001',status='Active')
  with self.assertRaises(core.Error):self.state(c)
  self.login('40001')
 def test_02_reject_invalid_settings(self):
  n=self.login('40001')
  for v in (float('nan'),float('inf'),'21'):
   with self.assertRaises(core.Error):self.patch(n,'equipment','EQ-01-02',min=v)
  with self.assertRaises(core.Error):self.patch(n,'equipment','EQ-01-05',setpoint=99)
  self.patch(n,'equipment','EQ-01-05',setpoint=21)
  telemetry.tick()
 def test_03_completed_work_is_readonly(self):
  n=self.login('40001');e=self.login('50001')
  self.patch(n,'work','WO-001',status='In Progress');self.patch(e,'work','WO-001',status='Resolved',notes='Inspection completed')
  with self.assertRaises(core.Error):self.patch(n,'work','WO-001',alarm='')
  # Current temperature must recover before verifying linked work.
  with core.connection() as c:
   d=core.load(c);eq=core.find(d,'equipment','EQ-02-02');eq['condition']='Normal';core.put(c,'equipment',eq)
  self.patch(n,'work','WO-001',status='Completed')
  with self.assertRaises(core.Error):self.patch(n,'work','WO-001',notes='Changed after approval')
  self.assertEqual(next(w for w in self.state(n)['db']['work'] if w['id']=='WO-001')['notes'],'Inspection completed')
 def test_04_conflicting_write_does_not_overwrite(self):
  a=self.login('1001','platform');b=self.login('1001','platform');rev=self.state(a)['revision']
  self.patch(b,'users','2001',name='Revised administrator')
  with self.assertRaises(core.Error) as e:core.handle('patch','POST',{'revision':rev,'changes':[{'table':'users','id':'2001','fields':{'name':'Stale value'}}]},*a)
  self.assertEqual(e.exception.status,409);self.assertEqual(next(u for u in self.state(a)['db']['users'] if u['id']=='2001')['name'],'Revised administrator')
if __name__=='__main__':unittest.main(verbosity=2)

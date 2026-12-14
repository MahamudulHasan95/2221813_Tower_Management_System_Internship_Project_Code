"""Site scope and assignment regression: same-organization data only, without a site count limit."""
import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend import core,controller
from tests.auth_fixture import TEST_PASSWORD, init_test_db
class SiteScope(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory();core.DB=Path(cls.tmp.name)/'db.sqlite3';init_test_db()
 @classmethod
 def tearDownClass(cls):cls.tmp.cleanup()
 def login(self,i,portal='customer'):
  d,status,t=core.login({'id':i,'portal':portal,'password':TEST_PASSWORD});self.assertEqual(status,200);return t,d
 def patch(self,t,d,changes):
  d,status,_=core.handle('patch','POST',{'revision':d['revision'],'changes':changes},t,d['csrf']);self.assertEqual(status,200);return d
 def row(self,k,i,**f):return {'table':k,'id':i,'fields':f}
 def test_01_scope(self):
  for i in ('40001','50001','60001','40002','50002','60002'):
   _,d=self.login(i);ids={s['id'] for s in d['db']['sites']};self.assertEqual(ids,{'DHK-001','GAZ-002','CUM-003'} if i.endswith('1') else {'SYL-004','BOG-005','JES-006'})
   self.assertTrue(all(e['site'] in ids for e in d['db']['equipment']))
  t,d=self.login('1001','platform');r,status,_=controller.handle('state','GET',{},t,d['csrf']);self.assertEqual(status,200);self.assertEqual(len(r['sites']),6);self.assertEqual(len(r['organizations']),2)
 def test_02_new_sites_and_assignment(self):
  t,d=self.login('40001');ids=[s['id'] for s in d['db']['sites']]
  for n in range(5):
   i=f'DHK-NEW-{n}';ids.append(i);d=self.patch(t,d,[self.row('sites',i,id=i,name='New tower',org='1000001',division='Dhaka',district='Dhaka',upazila='Tejgaon',address='Dhaka',lat=23.75+n*.01,lon=90.4,status='Active',condition='Not Available',controller='Disconnected'),self.row('assignments','40001',sites=ids.copy())])
  self.assertEqual(len(d['db']['sites']),8)
  for i in ('50001','60001'):
   t2,d2=self.login(i);self.assertEqual(len(d2['db']['sites']),3)
  t3,d3=self.login('1000001');d3=self.patch(t3,d3,[self.row('assignments','50001',sites=ids),self.row('assignments','60001',sites=ids)])
  for i in ('50001','60001'):
   _,d2=self.login(i);self.assertEqual({s['id'] for s in d2['db']['sites']},set(ids))
  with self.assertRaises(core.Error):self.patch(t3,d3,[self.row('assignments','50001',sites=ids+['SYL-004'])])
  _,other=self.login('40002');self.assertEqual(len(other['db']['sites']),3)
if __name__=='__main__':unittest.main(verbosity=2)

"""Render adapter checks using a disposable database and disposable secrets."""
import http.client
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOST = 'tower-audit.onrender.com'


class RenderDeploymentTest(unittest.TestCase):
 def setUp(self):
  self.tmp = tempfile.TemporaryDirectory()
  self.addCleanup(self.tmp.cleanup)
  self.owner = 'aA1!'+secrets.token_urlsafe(20)
  self.demo = 'bB2!'+secrets.token_urlsafe(20)
  with socket.socket() as sock:
   sock.bind(('127.0.0.1', 0));self.port = sock.getsockname()[1]
  env = os.environ.copy()
  env.update(TOMS_CLOUD_MODE='1', RENDER_EXTERNAL_HOSTNAME=HOST,
             PORT=str(self.port), TOMS_DB=str(Path(self.tmp.name)/'app.sqlite3'),
             TOMS_OWNER_PASSWORD=self.owner,
             TOMS_DEMO_CREDENTIALS=json.dumps({'40001':self.demo}))
  self.proc = subprocess.Popen([sys.executable,'-m','backend.standalone'],cwd=ROOT,env=env,
                               stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
  self.addCleanup(self.stop)
  for _ in range(100):
   if self.proc.poll() is not None:
    self.fail('Cloud server exited before becoming healthy: '+self.proc.stdout.read())
   try:
    if self.request('GET','/healthz')[0] == 200:break
   except (OSError,ConnectionError):time.sleep(.1)
  else:self.fail('Cloud server did not become healthy')

 def stop(self):
  if self.proc.poll() is None:
   self.proc.terminate()
   try:self.proc.wait(timeout=3)
   except subprocess.TimeoutExpired:self.proc.kill();self.proc.wait(timeout=3)
  output=self.proc.stdout.read()
  self.proc.stdout.close()
  self.assertNotIn(self.owner,output)
  self.assertNotIn(self.demo,output)

 def request(self,method,path,data=None,headers=None):
  conn=http.client.HTTPConnection('127.0.0.1',self.port,timeout=5)
  h={'Host':HOST}
  if method=='POST':h.update({'Origin':'https://'+HOST,'X-TOMS-Request':'1','Content-Type':'application/json'})
  if headers:h.update(headers)
  body=json.dumps(data).encode() if data is not None else None
  conn.request(method,path,body,headers=h)
  res=conn.getresponse();content=res.read();result=(res.status,dict(res.getheaders()),content)
  conn.close();return result

 def test_cloud_routes_auth_and_guards(self):
  for path in ('/','/platform/login/','/customer/login/','/controller/','/static/images/arknetics-logo.png'):
   self.assertEqual(self.request('GET',path)[0],200,path)
  for path in ('/db.sqlite3','/owner-recovery-code.txt','/initial-demo-credentials.txt','/.env','/backend/seed.json','/static/../backend/seed.json'):
   self.assertNotEqual(self.request('GET',path)[0],200,path)
  self.assertEqual(self.request('GET','/healthz')[2],b'OK')
  self.assertEqual(self.request('GET','/',headers={'Host':'attacker.example'})[0],403)
  self.assertEqual(self.request('POST','/api/login/',{'id':'1001','password':self.owner,'portal':'platform'},headers={'Origin':'https://attacker.example'})[0],403)
  self.assertEqual(self.request('POST','/api/login/',{'id':'1001','password':'wrong','portal':'platform'})[0],401)
  status,headers,body=self.request('POST','/api/login/',{'id':'1001','password':self.owner,'portal':'platform'})
  self.assertEqual(status,200)
  cookie=headers['Set-Cookie'];self.assertIn('Secure',cookie);self.assertIn('HttpOnly',cookie);self.assertIn('SameSite=Strict',cookie)
  token=cookie.split(';')[0];csrf=json.loads(body)['csrf']
  self.assertEqual(self.request('GET','/api/state/',headers={'Cookie':token})[0],200)
  self.assertEqual(self.request('POST','/api/logout/',{},headers={'Cookie':token})[0],403)
  status,logout_headers,_=self.request('POST','/api/logout/',{},headers={'Cookie':token,'X-CSRF-Token':csrf})
  self.assertEqual(status,200);self.assertIn('Secure',logout_headers['Set-Cookie'])
  self.assertEqual(self.request('GET','/api/state/',headers={'Cookie':token})[0],401)
  status,customer_headers,customer_body=self.request('POST','/api/login/',{'id':'40001','password':self.demo,'portal':'customer'})
  self.assertEqual(status,200)
  self.assertEqual(json.loads(customer_body)['user']['role'],'noc')
  customer_cookie=customer_headers['Set-Cookie'].split(';')[0]
  self.assertEqual(self.request('GET','/api/state/',headers={'Cookie':customer_cookie})[0],200)
  self.assertEqual(self.request('POST','/api/controller/login/',{'id':'40001','password':self.demo})[0],403)
  before=json.loads(self.request('GET','/api/history/DHK-001/Temperature/hour/',headers={'Cookie':customer_cookie})[2])['count']
  time.sleep(5.6)
  after=json.loads(self.request('GET','/api/history/DHK-001/Temperature/hour/',headers={'Cookie':customer_cookie})[2])['count']
  self.assertGreater(after,before)
  self.assertEqual(self.request('POST','/api/controller/login/',{'id':'1001','password':self.owner})[0],200)
  self.assertEqual(self.request('POST','/api/login/',{},headers={'Content-Length':'2000001'})[0],413)
  for _ in range(20):self.request('POST','/api/recover/',{'id':'000000','portal':'customer'})
  self.assertEqual(self.request('POST','/api/recover/',{'id':'000000','portal':'customer'})[0],429)
  self.assertFalse((Path(self.tmp.name)/'owner-recovery-code.txt').exists())
  self.assertFalse((Path(self.tmp.name)/'initial-demo-credentials.txt').exists())


class RenderConfigurationTest(unittest.TestCase):
 def test_missing_owner_secret_fails_before_database_creation(self):
  with tempfile.TemporaryDirectory() as tmp:
   db=Path(tmp)/'app.sqlite3'
   env=os.environ.copy()
   env.update(TOMS_CLOUD_MODE='1',RENDER_EXTERNAL_HOSTNAME=HOST,PORT='10000',TOMS_DB=str(db))
   env.pop('TOMS_OWNER_PASSWORD',None)
   result=subprocess.run([sys.executable,'-m','backend.standalone'],cwd=ROOT,env=env,
                         capture_output=True,text=True,timeout=10)
   self.assertNotEqual(result.returncode,0)
   self.assertFalse(db.exists())
   self.assertIn('TOMS_OWNER_PASSWORD',result.stderr)


if __name__=='__main__':unittest.main()

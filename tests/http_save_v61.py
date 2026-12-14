"""Real HTTP registration round-trip while the telemetry worker runs."""
import json,sys,tempfile,threading,urllib.request,urllib.error,http.cookiejar,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend import core,telemetry
from tests.auth_fixture import TEST_PASSWORD, init_test_db
from backend.standalone import Handler,ThreadingHTTPServer
with tempfile.TemporaryDirectory() as tmp:
 core.DB=Path(tmp)/'db.sqlite3';init_test_db();server=ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start();telemetry.start_worker();base=f'http://127.0.0.1:{server.server_port}/api/'
 c=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()));csrf=''
 def req(path,data=None):
  r=urllib.request.Request(base+path+'/',data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json','X-TOMS-Request':'1','X-CSRF-Token':csrf})
  try:
   with c.open(r,timeout=10) as res:return res.status,json.load(res)
  except urllib.error.HTTPError as e:return e.code,json.load(e)
 status,s=req('login',{'id':'1001','password':TEST_PASSWORD,'portal':'platform'});assert status==200;csrf=s['csrf'];i=s['db']['nextIds']['platform'];o=s['db']['nextIds']['creator'];basepatch={'revision':s['revision'],'context':{'user':'1001','workspace':''}}
 def entry(k,i,f):return {'table':k,'id':i,'fields':f,'create':True,'expected':{}}
 u=dict(id=i,name='Anis Rahman',email='anis@example.com',phone='invalid',role='platform',org='',status='Active',last='',password='Anis@123');assert req('patch',{**basepatch,'changes':[entry('users',i,u)]})[0]==400;u['phone']='01712345678';time.sleep(5.2);assert req('patch',{**basepatch,'changes':[entry('users',i,u)]})[0]==200
 org=dict(id=o,name='Northern Tower Services',contact='Nabila Akter',email='nabila@example.com',phone='01812345678',address='Dhaka, Bangladesh',status='Active',created=core.now());creator=dict(id=o,name='Nabila Akter',email=org['email'],phone=org['phone'],role='creator',org=o,status='Active',last='',password='Nabila@123');assert req('patch',{**basepatch,'changes':[entry('organizations',o,org),entry('users',o,creator)]})[0]==200
 status,result=req('state');assert status==200 and any(x['id']==i for x in result['db']['users']) and any(x['id']==o for x in result['db']['organizations']);server.shutdown();init_test_db();
 with core.connection() as db:assert core.find(core.load(db),'users',i) and core.find(core.load(db),'organizations',o);assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
 print('HTTP save round-trip passed: invalid rejected, both valid registrations persisted, live worker running, SQLite integrity OK.')

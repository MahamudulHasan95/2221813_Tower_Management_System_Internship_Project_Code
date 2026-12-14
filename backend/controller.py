"""Owner-only local virtual hardware console, with a separate browser session."""
import json,hmac,time,math
from . import core,telemetry
DEFAULT={'temperature':None,'humidity':None,'grid':True,'ac':True,'controller':True,'door':'Locked','smoke':'Normal','motion':False}

def handle(path,method,data,token,csrf):
 if path=='login' and method=='POST':
  core.require(str(data.get('id'))=='1001','Main Owner credentials required.',403)
  result,status,new=core.login({'id':'1001','password':data.get('password'),'portal':'platform'})
  if status!=200:return result,status,None
  return {'csrf':result['csrf']},200,new
 with core.connection() as c:
  d=core.load(c);s,u=core.session(c,token,d);core.require(u['role']=='owner' and not u.get('must_change') and not s['workspace'],'Main Owner access required.')
  if method=='POST':core.require(hmac.compare_digest(s['csrf'],csrf or ''),'Invalid request token.')
  c.execute('UPDATE sessions SET expires=? WHERE token=?',(time.time()+1800,token))
  if path=='logout' and method=='POST':
   c.execute('DELETE FROM sessions WHERE token=?',(token,));return {'ok':True},200,''
  sites=[x for x in d['sites'] if x['status']=='Active' and (core.find(d,'organizations',x['org']) or {}).get('status')=='Active']
  if path=='apply' and method=='POST':
   site=str(data.get('site',''));core.require(any(x['id']==site for x in sites),'Unknown or inactive site.',400)
   scenario=data.get('scenario'); settings=data.get('settings')
   if scenario is not None:
    core.require(scenario in telemetry.SCENARIOS,'Invalid scenario.',400);c.execute('INSERT OR REPLACE INTO simulator_scenarios VALUES (?,?)',(site,scenario));c.execute('DELETE FROM controller_settings WHERE site=?',(site,));detail=scenario
    if scenario=='normal':c.execute('INSERT OR REPLACE INTO controller_settings VALUES (?,?)',(site,json.dumps({'reset':True})))
    if scenario in ('high-temperature','high-humidity'):
     manual={**DEFAULT, **({'temperature':36} if scenario=='high-temperature' else {'humidity':88})};c.execute('INSERT OR REPLACE INTO controller_settings VALUES (?,?)',(site,json.dumps(manual)))
   else:
    core.require(isinstance(settings,dict) and set(settings)==set(DEFAULT),'Invalid settings.',400)
    for key,lo,hi in [('temperature',10,55),('humidity',5,99)]:
     v=settings[key];core.require(v is None or type(v) in (int,float) and math.isfinite(v) and lo<=v<=hi,'Reading outside allowed range.',400)
    core.require(all(type(settings[k]) is bool for k in ('grid','ac','controller','motion')) and settings['door'] in ('Locked','Maintenance Unlock','Forced Open') and settings['smoke'] in ('Normal','Smoke Detected','Fire Detected'),'Invalid equipment control.',400)
    c.execute('INSERT OR REPLACE INTO simulator_scenarios VALUES (?,?)',(site,'normal'));c.execute('INSERT OR REPLACE INTO controller_settings VALUES (?,?)',(site,json.dumps(settings)));detail='Manual settings applied'
   core.audit(c,u['id'],'Virtual controller updated',site+' · '+detail,next(x['org'] for x in sites if x['id']==site));return {'ok':True},200,None
  core.require(path=='state' and method=='GET','Unknown controller endpoint.',404)
  scenarios=dict(c.execute('SELECT site,scenario FROM simulator_scenarios'));settings={r[0]:json.loads(r[1]) for r in c.execute('SELECT site,settings FROM controller_settings')};ids={x['id'] for x in sites}
  return {'csrf':s['csrf'],'sites':sites,'organizations':[{'id':o['id'],'name':o['name']} for o in d['organizations'] if o['status']=='Active'],'scenarios':scenarios,'settings':settings,'equipment':[e for e in d['equipment'] if e['site'] in ids]},200,None

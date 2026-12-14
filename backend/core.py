"""Local persistent application service, shared by the Django and standalone HTTP adapters."""
import sqlite3, json, secrets, hashlib, hmac, time, re, os, math
from pathlib import Path
from datetime import datetime, timezone
from contextlib import contextmanager
ROOT=Path(__file__).resolve().parent.parent
DB=Path(os.environ.get('TOMS_DB',ROOT/'db.sqlite3'))
COLS=('organizations','users','sites','equipment','assignments','alarms','work','logs','recovery')
KEY={'assignments':'user','recovery':'user'}
TECH={'noc','engineer','technician'}; PLATFORM={'owner','platform'}
PAGES={'noc':{'sites','equipment','monitoring','alarms','cctv','work','reports','activity'},'engineer':{'sites','equipment','monitoring','alarms','cctv','work','activity'},'technician':{'sites','equipment','work','activity'}}
CAPS={'noc':{'site-edit','equipment-edit','alarm-control','work-assign','camera-record'},'engineer':{'equipment-edit','alarm-ack','work-update','camera-record'},'technician':{'work-update'}}
RANGES={'platform':(2001,9999),'creator':(1000001,9999999),'admin':(300001,999999),'noc':(40001,49999),'engineer':(50001,59999),'technician':(60001,69999)}
ACCOUNT={'Active','Suspended','Revoked'}
TYPES={'FSU / Controller','Temperature Sensor','Humidity Sensor','Smoke Detector','Air Conditioning Unit','PIR Motion Sensor','Door Sensor','Smart Door Lock','CCTV Camera','Alarm Siren','Utility Grid','Generator'}
class Error(Exception):
 def __init__(self,msg,status=400): super().__init__(msg); self.status=status
def require(ok,msg='Action not permitted.',status=403):
 if not ok: raise Error(msg,status)
def now():return datetime.now(timezone.utc).isoformat()
def hashpw(p):
 salt=secrets.token_hex(16); return 'pbkdf2_sha256$600000$'+salt+'$'+hashlib.pbkdf2_hmac('sha256',p.encode(),salt.encode(),600000).hex()
def checkpw(p,s):
 try:
  _,n,salt,h=s.split('$'); return hmac.compare_digest(h,hashlib.pbkdf2_hmac('sha256',p.encode(),salt.encode(),int(n)).hex())
 except (ValueError,AttributeError,TypeError):return False
def password(p): require(isinstance(p,str) and 8<=len(p)<=128,'Password must contain 8–128 characters.',400);return hashpw(p)
@contextmanager
def connection():
 c=sqlite3.connect(DB,timeout=15); c.row_factory=sqlite3.Row
 try:
  c.execute('BEGIN IMMEDIATE');yield c;c.commit()
 except: c.rollback();raise
 finally:c.close()
def init(initial_password=None, demo_password=None, demo_credentials=None, cloud_mode=False, recovery_code=None):
 if initial_password is None and not DB.exists():
  raise Error('Run python -m backend.setup before starting the server.',400)
 DB.parent.mkdir(parents=True,exist_ok=True)
 with connection() as c:
  for k in COLS:c.execute(f'CREATE TABLE IF NOT EXISTS {k} (id TEXT PRIMARY KEY, data TEXT NOT NULL)')
  c.execute('CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, user_id TEXT NOT NULL, csrf TEXT NOT NULL, workspace TEXT NOT NULL DEFAULT \'\', expires REAL NOT NULL, sound INTEGER NOT NULL DEFAULT 0)')
  c.execute('CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY,value TEXT NOT NULL)')
  c.execute('CREATE TABLE IF NOT EXISTS attempts (id TEXT PRIMARY KEY, count INTEGER NOT NULL, until REAL NOT NULL)')
  c.execute("DELETE FROM sessions WHERE expires<=?",(time.time(),))
  if not c.execute("SELECT 1 FROM meta WHERE key='initialized'").fetchone():
   require(initial_password is not None,'Run python -m backend.setup before starting the server.',400)
   password(initial_password)
   data=json.loads((ROOT/'backend/seed.json').read_text(encoding='utf-8'))
   supplied=demo_credentials or {}
   if cloud_mode:
    valid_ids={str(r['id']) for r in data['users'] if r['role']!='owner'}
    require(set(supplied)<=valid_ids,'Unknown account ID in TOMS_DEMO_CREDENTIALS.',400)
   generated_credentials=[]
   for k in COLS:
    for i,r in enumerate(data[k]):
     if k=='users':
      credential=initial_password if r['role']=='owner' else supplied.get(str(r['id'])) or demo_password or secrets.token_urlsafe(24)
      r['password_hash']=hashpw(credential)
      if r['role']!='owner' and demo_password is None and not cloud_mode:generated_credentials.append(f"{r['id']}: {credential}")
     if k=='equipment':r.update(lifecycle='Installed',lifecycleHistory=[])
     put(c,k,r,str(i) if k=='logs' else None)
   c.execute("INSERT INTO meta VALUES ('initialized','1'),('revision','0')")
   if cloud_mode and recovery_code:
    c.execute('INSERT INTO meta VALUES (?,?)',('recovery_hash',hashpw(recovery_code)))
   if not cloud_mode:
    code=secrets.token_urlsafe(24); c.execute('INSERT INTO meta VALUES (?,?)',('recovery_hash',hashpw(code)))
    path=DB.parent/'owner-recovery-code.txt';path.write_text(code+'\n',encoding='utf-8');print('Owner recovery code saved to',path)
    if generated_credentials:
     path=DB.parent/'initial-demo-credentials.txt';path.write_text('\n'.join(generated_credentials)+'\n',encoding='utf-8');print('Demo account credentials saved to',path)
  from .telemetry import init_tables
  init_tables(c)
  from .media import init_tables as init_media
  init_media(c)
def put(c,k,r,ident=None):
 ident=ident or r.get(KEY.get(k,'id')) or secrets.token_hex(12)
 c.execute(f'INSERT INTO {k} VALUES (?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data',(ident,json.dumps(r,ensure_ascii=False)))
def load(c):return {k:[json.loads(r[0]) for r in c.execute(f'SELECT data FROM {k} ORDER BY rowid')] for k in COLS}
def find(d,k,i):return next((r for r in d[k] if r.get(KEY.get(k,'id'))==i),None)
def audit(c,u,action,detail='',org=''):put(c,'logs',{'date':now(),'actor':u,'org':org,'action':action,'detail':str(detail)[:500]})
def rev(c):return int(c.execute("SELECT value FROM meta WHERE key='revision'").fetchone()[0])
def bump(c):c.execute("UPDATE meta SET value=CAST(value AS INTEGER)+1 WHERE key='revision'")
def clean(u):return {k:v for k,v in u.items() if k not in ('password_hash','password')}
def active(d,u):return u and u['status']=='Active' and (not u.get('org') or (find(d,'organizations',u['org']) or {}).get('status')=='Active')
def session(c,token,d):
 s=c.execute('SELECT * FROM sessions WHERE token=? AND expires>?',(token,time.time())).fetchone();u=find(d,'users',s['user_id']) if s else None
 require(active(d,u),'Sign in again.',401)
 if s['workspace'] and (u['role'] not in PLATFORM or (find(d,'organizations',s['workspace']) or {}).get('status')!='Active'):
  c.execute("UPDATE sessions SET workspace='' WHERE token=?",(token,));s=c.execute('SELECT * FROM sessions WHERE token=?',(token,)).fetchone()
 return s,u
def scope(s,u):return s['workspace'] or u.get('org','')
def effective(s,u):return 'creator' if s['workspace'] else u['role']
def allowed(u,page,cap=None):return page in PAGES.get(u['role'],set()) and page in u.get('access',{}).get('pages',PAGES.get(u['role'],set())) and (not cap or cap in CAPS.get(u['role'],set()) and cap in u.get('access',{}).get('caps',CAPS.get(u['role'],set())))
def can_manage(s,u,target):
 r=effective(s,u);return target and ((r=='owner' and target['role']=='platform') or (r in {'creator','admin'} and target.get('org')==scope(s,u) and (target['role'] in TECH or r=='creator' and target['role']=='admin')))
def nextids(d):
 used={x['id'] for x in d['users']+d['organizations']};return {r:next((str(i) for i in range(a,b+1) if str(i) not in used),'') for r,(a,b) in RANGES.items()}
def snapshot(c,d,s,u):
 r=effective(s,u);org=scope(s,u);wide=r in PLATFORM;own=u['id']; sid={x['id'] for x in d['sites'] if wide or x['org']==org}
 if r in TECH:sid &= set((find(d,'assignments',own) or {}).get('sites',[]))
 us=[x for x in d['users'] if x['id']==own or (wide and (x.get('org') or r=='owner' and x['role']=='platform')) or (not wide and x.get('org')==org and (r not in TECH or x['id']==own or r=='noc' and x['role'] in {'engineer','technician'}))]
 uid={x['id'] for x in us}
 evis=r not in PLATFORM and (r not in TECH or any(allowed(u,p) for p in ('equipment','monitoring')))
 avis=r not in PLATFORM and (r not in TECH or allowed(u,'alarms'));wvis=r not in PLATFORM and (r not in TECH or allowed(u,'work'))
 return {'organizations':[x for x in d['organizations'] if wide or x['id']==org], 'users':[clean(x) for x in us], 'sites':[x for x in d['sites'] if x['id'] in sid], 'equipment':[x for x in d['equipment'] if x['site'] in sid and evis], 'assignments':[({**x,'sites':[i for i in x['sites'] if i in sid]} if r in TECH else x) for x in d['assignments'] if x['user'] in uid], 'alarms':[x for x in d['alarms'] if x['site'] in sid and avis], 'work':[x for x in d['work'] if x['site'] in sid and wvis and (r not in {'engineer','technician'} or own in (x['engineer'],x['technician']))], 'logs':[x for x in d['logs'] if r=='owner' or r=='platform' and x['actor']==own or not wide and x['org']==org and (r=='creator' or x['actor']==own)], 'recovery':[x for x in d['recovery'] if x['state']=='Pending' and (can_manage(s,u,find(d,'users',x['user'])) or wide and (find(d,'users',x['user']) or {}).get('role')=='creator')], 'locks':{x['workspace']:x['user_id'] for x in c.execute("SELECT * FROM sessions WHERE workspace!='' AND expires>?",(time.time(),)) if (find(d,'users',x['user_id']) or {}).get('role')=='platform' and (wide or x['workspace']==org)}, 'settings':{'sound':bool(s['sound'])}, 'nextIds':nextids(d)}
def response(c,d,s,u):return {'db':snapshot(c,d,s,u),'user':clean(u),'workspace':s['workspace'],'csrf':s['csrf'],'revision':rev(c)}
def login(data):
 # Failed attempts must commit rather than be rolled back by an exception.
 with connection() as c:
  d=load(c);i=str(data.get('id',''))[:32];u=find(d,'users',i);a=c.execute('SELECT * FROM attempts WHERE id=?',(i,)).fetchone();t=time.time()
  if a and a['count']>=5 and a['until']>t:return {'error':'Too many attempts. Try again in five minutes.'},429,None
  ok=isinstance(data.get('password'),str) and len(data['password'])<=128 and active(d,u) and checkpw(data.get('password',''),u['password_hash']) and ((u['role'] in PLATFORM)==(data.get('portal')=='platform'))
  if not ok:
   n=a['count']+1 if a and a['until']>t else 1;c.execute('INSERT OR REPLACE INTO attempts VALUES (?,?,?)',(i,n,t+300));return {'error':'Unable to sign in. Check ID, password and portal.'},401,None
  c.execute('DELETE FROM attempts WHERE id=?',(i,));token=secrets.token_urlsafe(32);csrf=secrets.token_urlsafe(24);c.execute('INSERT INTO sessions(token,user_id,csrf,expires) VALUES (?,?,?,?)',(token,i,csrf,t+1800));u['last']=now();put(c,'users',u);audit(c,i,'Signed in',u['role'],u.get('org',''));bump(c);s=c.execute('SELECT * FROM sessions WHERE token=?',(token,)).fetchone();return response(c,load(c),s,u),200,token
def validate_access(x):
 a=x.get('access',{});r=x['role'];require(r in TECH and set(a.get('pages',[]))<=PAGES[r] and set(a.get('caps',[]))<=CAPS[r],'Invalid employee permissions.',400)
def patch(c,d,s,u,data):
 # Old clients use a global revision. New clients compare only the fields they edit.
 context=data.get('context')
 if context is None:require(data.get('revision')==rev(c),'Records changed. Refresh and retry.',409)
 else:require(context=={'user':u['id'],'workspace':s['workspace']},'Your login or workspace changed. Reopen this form.',409)
 changes=data.get('changes',[]);require(isinstance(changes,list) and len(changes)<=100,'Invalid changes.',400)
 role=effective(s,u);org=scope(s,u);own=u['id'];wide=role in PLATFORM
 original=load(c);vis=snapshot(c,d,s,u);visible={k:{x.get(KEY.get(k,'id')) for x in vis[k]} for k in COLS};siteids=visible['sites'];ids=nextids(d)
 def checksite(sid):require(sid in siteids and (find(d,'sites',sid) or {}).get('org')==org)
 def fields(diff,keys):require(set(diff)<=set(keys.split()),'Invalid fields for this action.',400)
 def staff(i,r,site):
  x=find(d,'users',i);return x and x['role']==r and x['org']==org and x['status']=='Active' and site in (find(d,'assignments',i) or {}).get('sites',[])
 for item in changes:
  require(isinstance(item,dict),'Invalid record change.',400)
  k=item.get('table');i=item.get('id');delta=item.get('fields');require(k in {'organizations','users','sites','equipment','assignments','alarms','work'} and isinstance(i,str) and isinstance(delta,dict),'Invalid record change.',400)
  old=find(d,k,i);new=old is None;require(new or i in visible[k],'Record is not available in your workspace.',403)
  if context is not None:
   require(type(item.get('create')) is bool and item['create']==new,'Record ID already exists or record was removed. Reopen the form.',409)
   expected=item.get('expected',{});require(isinstance(expected,dict),'Invalid edit information.',400)
   if not new:
    require(set(expected)==set(delta)-{'password'},'Invalid edit information.',400)
    # Lifecycle values are snapshots of dynamic telemetry, not administrative edits.
    dynamic={'value','condition','previousValue','previousCondition','previousStatus'} if k=='equipment' and 'lifecycle' in delta else set()
    require(all(old.get(key)==v for key,v in expected.items() if key not in dynamic),'This record changed while editing. Reopen the form.',409)
  x={**(old or {}),**delta};x[KEY.get(k,'id')]=i
  if k=='organizations':
   require(wide or role=='creator' and i==org and not new);fields(delta,'id name contact email phone address status created');require(x.get('status') in {'Active','Suspended'},'Invalid organization status.',400);require(x.get('name','').strip(),'Organization name required.',400)
   if new:require(wide);require(i==ids['creator'] and x['status']=='Active','Organization ID changed. Reopen the registration form.',409);x['created']=now()
   elif not wide:require(x['status']==old['status'])
   if not new and old['status']=='Active' and x['status']=='Suspended':
    c.execute("UPDATE sessions SET workspace='' WHERE workspace=?",(i,))
    c.executemany('DELETE FROM sessions WHERE user_id=?',[(v['id'],) for v in d['users'] if v.get('org')==i])
  elif k=='users':
   fields(delta,'id name email phone role org status last access password');r=x.get('role');require(r in set(RANGES)|{'owner'} and x.get('status') in ACCOUNT and x.get('name','').strip(),'Invalid account.',400)
   if new:
    require((role=='owner' and r=='platform' and not x.get('org') or wide and r=='creator' and x.get('org')==i and find(d,'organizations',i) or role in {'creator','admin'} and x.get('org')==org and (r in TECH or role=='creator' and r=='admin')))
    require(i==ids[r] and x['status']=='Active','Account ID conflict or invalid status. Reopen the registration form.',409);require('password' in delta,'Initial password required.',400);require(not any(y['role']=='creator' and y['org']==x.get('org') for y in d['users']) if r=='creator' else True,'Creator already exists.',400)
    x['last']=''
   else:
    require(i==own or can_manage(s,u,old) or wide and old['role']=='creator' and set(delta)<= {'password','id'});require(x.get('org')==old.get('org') and x.get('last')==old.get('last'))
    if i==own:fields(delta,'id name email phone');require(x['role']==old['role'] and x['status']==old['status'])
    elif r!=old['role']:
     require(r in TECH and old['role'] in TECH and role in {'creator','admin'});require(not any(w['status'] not in {'Completed','Cancelled'} and i in (w['engineer'],w['technician']) for w in d['work']),'Reassign current work first.',400)
    if 'password' in delta:require(i!=own)
   if 'access' in delta:validate_access(x)
   elif not new and r!=old['role']:x.pop('access',None)
   if 'password' in x:x['password_hash']=password(x.pop('password'));x['must_change']=not new;c.execute('DELETE FROM sessions WHERE user_id=? AND token!=?',(i,s['token']));rec=find(d,'recovery',i)
   else:rec=None
   if rec:rec['state']='Completed';put(c,'recovery',rec)
   if x['status']!='Active':c.execute('DELETE FROM sessions WHERE user_id=?',(i,))
  elif k=='assignments':
   target=find(d,'users',i);require(target and target['role'] in TECH and target['org']==org);fields(delta,'user sites');require(isinstance(x.get('sites'),list) and len(x['sites'])==len(set(x['sites'])) and all((find(d,'sites',j) or {}).get('org')==org for j in x['sites']))
   require(not any(w['status'] not in {'Completed','Cancelled'} and i in (w['engineer'],w['technician']) and w['site'] not in x['sites'] for w in d['work']),'Reassign or complete open maintenance work before removing its site.',400)
   if role=='noc':require(i==own and allowed(u,'sites','site-edit') and set(x['sites'])-set((old or {}).get('sites',[]))<= {j['id'] for j in d['sites'] if not find(original,'sites',j['id'])} and set((old or {}).get('sites',[]))<=set(x['sites']))
   else:require(role in {'creator','admin'})
  elif k=='sites':
   require(role=='noc' and allowed(u,'sites','site-edit'));fields(delta,'id name division district upazila ward locality address lat lon org condition status controller');require(x.get('org')==org and (new or i in siteids));require(all(str(x.get(a,'')).strip() for a in ('name','division','district','upazila','address')) and 20.5<=float(x['lat'])<=26.7 and 88<=float(x['lon'])<=92.8,'Invalid site location.',400)
   require(x['district'] in json.loads((ROOT/'backend/geography.json').read_text(encoding='utf-8')).get(x['division'],[]),'District must belong to the selected division.',400)
   if new:require(x['condition']=='Not Available' and x['controller']=='Disconnected' and x['status']=='Active');siteids.add(i)
   else:require(all(x[a]==old[a] for a in ('condition','status','controller')))
  elif k=='equipment':
   require(role in TECH and allowed(u,'equipment','equipment-edit'));checksite(x['site']);fields(delta,'id site type name lifecycle status condition value last lifecycleHistory previousStatus previousCondition previousValue installedAt min max setpoint identifier');require(x.get('type') in TYPES and x.get('status') in {'On','Off','Power Failure','Offline','Not Configured','Not Installed','Unknown'} and x.get('name','').strip(),'Invalid equipment.',400)
   if new:require(role=='noc' and x['lifecycle']=='Not Installed' and x['status']=='Not Installed' and x['condition']=='Not Available' and x['value']=='—')
   else:
    require(x['site']==old['site'] and x['type']==old['type'] and x.get('last')==old.get('last'));prior=old.get('lifecycle','Installed');nxt=x.get('lifecycle',prior)
    if 'status' in delta or prior!=nxt:x.pop('virtualAcOff',None)
    if prior==nxt:
     require(prior=='Installed');fields(delta,'id name status min max setpoint identifier value');require(x.get('condition')==old.get('condition') and x.get('value')==old.get('value'))
    else:
     require((prior,nxt) in {('Not Installed','Installed'),('Installed','Deactivated'),('Deactivated','Installed')});require(x.get('status')==('Off' if nxt=='Deactivated' else 'Not Configured') and x.get('condition')=='Not Available' and x.get('value')=='—');hist=x.get('lifecycleHistory',[]);prev=old.get('lifecycleHistory',[]);require(len(hist)==len(prev)+1 and hist[:-1]==prev and hist[-1].get('reason','').strip());hist[-1].update(actor=own,date=now(),action={'Deactivated':'Deactivate','Installed':'Install' if prior=='Not Installed' else 'Reactivate'}[nxt]);x['lifecycleHistory']=hist
   for key in ('min','max','setpoint'):
    if x.get(key) is not None:require(type(x[key]) in (int,float) and math.isfinite(x[key]),'Invalid numeric equipment setting.',400)
   if x.get('min') is not None and x.get('max') is not None:require(x['min']<=x['max'],'Invalid thresholds.',400)
   if x.get('setpoint') is not None:require(16<=x['setpoint']<=30,'Setpoint must be 16–30 °C.',400)
  elif k=='alarms':
   require(not new and role in TECH);checksite(old['site']);fields(delta,'id state siren');st=old['state'];ns=x['state'];require(allowed(u,'alarms','alarm-control' if role=='noc' else 'alarm-ack'))
   if st!=ns:
    require((st,ns) in {('Active','Acknowledged'),('Acknowledged','Resolved'),('Resolved','Closed')} and (role=='noc' or ns=='Acknowledged'))
    if ns=='Resolved':
     require((find(d,'equipment',old['equipment']) or {}).get('condition')=='Normal','Equipment has not recovered.',400);x['siren']='Inactive';x['resolvedAt']=now()
    if ns=='Closed':x['closedAt']=now()
    if ns=='Acknowledged':x['acknowledgedAt']=now()
   if x['siren']!=old['siren']:
    require(role=='noc' and st not in {'Closed','Resolved'} and x['siren'] in {'Active','Inactive'})
    if x['siren']=='Active':
     eq=find(d,'equipment',old['equipment']) or {};require(not old.get('recoveredAt') and (eq.get('condition')=='Danger' or eq.get('type')=='Smoke Detector' and eq.get('condition')=='Critical'),'No active audible emergency.',400)
     require(any(e['site']==old['site'] and e['type']=='Alarm Siren' and e.get('lifecycle','Installed')=='Installed' and e['status']=='On' for e in d['equipment']),'Siren is not available.',400)
    x['sirenChangedAt']=now()
  elif k=='work':
   checksite(x['site']);require(role in TECH and allowed(u,'work','work-assign' if role=='noc' else 'work-update'));fields(delta,'id site title engineer technician status priority date notes alarm');require(x['status'] in {'Pending','Assigned','In Progress','Resolved','Completed','Cancelled'} and x.get('priority') in {'Low','Medium','High'},'Invalid work status.',400)
   if role=='noc':require(staff(x['engineer'],'engineer',x['site']) and staff(x['technician'],'technician',x['site']),'Employees must be assigned to site.',400)
   else:require(not new and own in (old['engineer'],old['technician']));fields(delta,'id status notes')
   if x.get('alarm'):require((find(d,'alarms',x['alarm']) or {}).get('site')==x['site'],'Alarm must belong to the same site.',400)
   if new:
    require(role=='noc' and x['status'] in {'Pending','Assigned'},'New assignments must start as Pending or Assigned.',400);x['date']=now()
   else:
    require(old['status'] not in {'Completed','Cancelled'},'Completed or cancelled work is read-only.',400)
    require(x.get('date')==old.get('date') and x.get('alarm')==old.get('alarm'),'Work creation date and linked alarm cannot be changed.',400)
    transitions={'Pending':{'Assigned','Cancelled'},'Assigned':{'In Progress','Cancelled'},'In Progress':{'Resolved','Cancelled'},'Resolved':{'Completed','In Progress'},'Completed':set(),'Cancelled':set()}
    require(x['status']==old['status'] or x['status'] in transitions[old['status']],'Invalid work status transition.',400)
    if role!='noc':require(old['status'] in {'Assigned','In Progress','Resolved'} and x['status'] in {'Assigned','In Progress','Resolved'})
    if x['status']!=old['status']:
     if x['status'] in {'Resolved','Completed'}:require(x.get('notes','').strip(),'Add resolution notes first.',400)
     if x['status']=='Completed' and x.get('alarm'):
      alarm=find(d,'alarms',x['alarm']);require((find(d,'equipment',alarm['equipment']) or {}).get('condition')=='Normal','Verify equipment recovery before completing work.',400)
     x['updatedAt']=now()
  from .validation import record
  record(k,x,old,delta,d)
  if new:d[k].append(x)
  else:d[k][d[k].index(old)]=x
  put(c,k,x,i)
  if k=='alarms':
   for e in d['equipment']:
    if e['site']==x['site'] and e['type']=='Alarm Siren' and e.get('lifecycle','Installed')=='Installed' and e['status']=='On' and (find(d,'sites',x['site']) or {}).get('controller')=='Connected':
     e['value']='Active' if any(a['site']==x['site'] and a['siren']=='Active' and a['state'] not in {'Closed','Resolved'} and not a.get('recoveredAt') for a in d['alarms']) else 'Inactive';put(c,'equipment',e)
  audit(c,own,('Created ' if new else 'Updated ')+k,i, x.get('org') or org)
 for o in d['organizations']:
  require(sum(x['role']=='creator' and x.get('org')==o['id'] for x in d['users'])==1,'Each organization needs one creator account.',400)
 if 'sound' in data:c.execute('UPDATE sessions SET sound=? WHERE token=?',(int(bool(data['sound'])),s['token']))
 if changes:bump(c)
def handle(path,method,data,token,csrf):
 if path=='login' and method=='POST':return login(data)
 if path=='recover' and method=='POST':
  with connection() as c:
   d=load(c);u=find(d,'users',str(data.get('id','')));r=find(d,'recovery',str(data.get('id','')))
   if u and u['role']!='owner' and ((u['role'] in PLATFORM)==(data.get('portal')=='platform')) and (not r or r['state']!='Pending'):put(c,'recovery',{'user':u['id'],'state':'Pending','date':now()});bump(c)
  return {'message':'If the account is eligible, a recovery request has been submitted.'},200,None
 if path=='owner-recover' and method=='POST':
  with connection() as c:
   row=c.execute("SELECT value FROM meta WHERE key='recovery_hash'").fetchone();require(row and checkpw(data.get('code',''),row[0]),'Invalid recovery code.',403);d=load(c);u=find(d,'users','1001');u['password_hash']=password(data.get('password'));u['must_change']=False;put(c,'users',u);c.execute("DELETE FROM meta WHERE key='recovery_hash'");c.execute("DELETE FROM sessions WHERE user_id='1001'");audit(c,'1001','Owner password recovered');bump(c)
  return {'message':'Password changed. Recovery code consumed.'},200,None
 with connection() as c:
  d=load(c);s,u=session(c,token,d)
  if u.get('must_change'):require(path in {'state','password','logout'},'Change your temporary password first.')
  if method=='POST':require(hmac.compare_digest(s['csrf'],csrf or ''),'Your session changed. Refresh the page and sign in again if needed.',403)
  c.execute('UPDATE sessions SET expires=? WHERE token=?',(time.time()+1800,token))
  if path=='state' and method=='GET':pass
  elif path.startswith('history/') and method=='GET':
   from .telemetry import history
   parts=path.split('/');require(len(parts)==4,'Invalid history request.',400)
   return history(c,d,s,u,*parts[1:]),200,None
  elif path=='patch' and method=='POST':patch(c,d,s,u,data)
  elif path=='silence-site' and method=='POST':
   sid=str(data.get('site',''));require(effective(s,u)=='noc' and allowed(u,'alarms','alarm-control') and sid in {x['id'] for x in snapshot(c,d,s,u)['sites']});changed=False
   for a in d['alarms']:
    if a['site']==sid and a['state'] in {'Active','Acknowledged'} and a['siren']=='Active':a['siren']='Inactive';a['sirenChangedAt']=now();put(c,'alarms',a);audit(c,u['id'],'Siren silenced',a['id'],scope(s,u));changed=True
   if changed:
    for e in d['equipment']:
     if e['site']==sid and e['type']=='Alarm Siren' and e.get('lifecycle','Installed')=='Installed' and e['status']=='On' and (find(d,'sites',sid) or {}).get('controller')=='Connected':e['value']='Inactive';put(c,'equipment',e)
    bump(c)
  elif path=='workspace' and method=='POST':
   require(u['role'] in PLATFORM);oid=str(data.get('org',''));require(not oid or (find(d,'organizations',oid) or {}).get('status')=='Active');occupied=c.execute("SELECT user_id FROM sessions WHERE workspace=? AND expires>? AND token!=?",(oid,time.time(),token)).fetchall() if oid else [];require(not oid or u['role']=='owner' or not any((find(d,'users',x[0]) or {}).get('role')=='platform' for x in occupied),'Workspace is occupied by another Platform Administrator.',409);c.execute('UPDATE sessions SET workspace=? WHERE token=?',(oid,token));audit(c,u['id'],'Workspace entered' if oid else 'Workspace exited',oid or s['workspace'],oid or s['workspace']);bump(c)
  elif path=='password' and method=='POST':
   require(checkpw(data.get('current',''),u['password_hash']),'Current password is incorrect.',400);u['password_hash']=password(data.get('password'));u['must_change']=False;put(c,'users',u);c.execute('DELETE FROM sessions WHERE user_id=? AND token!=?',(u['id'],token));audit(c,u['id'],'Password changed',u['id'],u.get('org',''));bump(c)
  elif path=='logout' and method=='POST':
   audit(c,u['id'],'Signed out',u['role'],scope(s,u));c.execute('DELETE FROM sessions WHERE token=?',(token,));bump(c);return {'ok':True},200,''
  else:raise Error('Unknown endpoint.',404)
  d=load(c);s,u=session(c,token,d);return response(c,d,s,u),200,None

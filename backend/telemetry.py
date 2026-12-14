"""Local virtual equipment controller; no hardware or external services."""
import math, random, re, threading, time, logging, json
from datetime import datetime, timezone, timedelta
from . import core
INTERVAL=5
SCENARIOS=('normal','high-temperature','high-humidity','grid-failure','forced-entry','smoke','fire','controller-offline','authorized-entry')
LIMITS={'Temperature Sensor':(19,22,5),'Humidity Sensor':(30,65,15),'Utility Grid':(207,253,23),'Generator':(207,253,23)}
RANK={'Normal':0,'Abnormal':1,'Critical':2,'Danger':3}

def init_tables(c):
 c.execute('CREATE TABLE IF NOT EXISTS telemetry (equipment TEXT NOT NULL, site TEXT NOT NULL, ts TEXT NOT NULL, metric TEXT NOT NULL, value REAL NOT NULL, PRIMARY KEY(equipment,metric,ts))')
 c.execute('CREATE INDEX IF NOT EXISTS telemetry_site_time ON telemetry(site,metric,ts)')
 c.execute('CREATE TABLE IF NOT EXISTS simulator_scenarios (site TEXT PRIMARY KEY, scenario TEXT NOT NULL)')
 c.execute('CREATE TABLE IF NOT EXISTS controller_settings (site TEXT PRIMARY KEY, settings TEXT NOT NULL)')
 # Correct the V2 seed template's generic temperature limits on other equipment types.
 if not c.execute("SELECT 1 FROM meta WHERE key='telemetry_v3'").fetchone():
  for row in c.execute('SELECT data FROM equipment').fetchall():
   import json
   e=json.loads(row[0]);t=e['type']
   if t in ('Humidity Sensor','Utility Grid','Generator') and e.get('min')==19 and e.get('max')==22:
    e['min'],e['max']=LIMITS[t][:2];core.put(c,'equipment',e)
  c.execute("INSERT INTO meta VALUES ('telemetry_v3','1')")

def usable(e):return e.get('lifecycle','Installed')=='Installed' and e['status'] not in ('Not Installed','Not Configured','Unknown')
def on(e):return usable(e) and e['status']=='On'
def previous(e,default):
 m=re.match(r'^(-?\d+(?:\.\d+)?)',str(e.get('value','')));return float(m.group(1)) if m else default

def wander(e,target,step,default,lo,hi):
 old=previous(e,default); return round(max(lo,min(hi,old+max(-step,min(step,(target-old)*.35))+random.uniform(-step*.35,step*.35))),1)

def condition(e,v):
 lo,hi,margin=LIMITS[e['type']]
 lo=e.get('min') if e.get('min') is not None else lo;hi=e.get('max') if e.get('max') is not None else hi
 if v<lo-margin or v>hi+margin:return 'Critical'
 return 'Abnormal' if v<lo or v>hi else 'Normal'

def tick():
 with core.connection() as c:
  d=core.load(c); scenarios=dict(c.execute('SELECT site,scenario FROM simulator_scenarios')); stamp=core.now(); overrides={r[0]:json.loads(r[1]) for r in c.execute('SELECT site,settings FROM controller_settings')}; alarm_changed=False
  for s in d['sites']:
   es=[e for e in d['equipment'] if e['site']==s['id']]; scenario=scenarios.get(s['id'],'normal'); org=core.find(d,'organizations',s['org'])
   ctl=overrides.get(s['id'],{});door=ctl.get('door',{'forced-entry':'Forced Open','authorized-entry':'Maintenance Unlock'}.get(scenario,'Locked'));smoke=ctl.get('smoke',{'smoke':'Smoke Detected','fire':'Fire Detected'}.get(scenario,'Normal'));motion=ctl.get('motion',door!='Locked')
   if not org or org['status']!='Active' or s['status']!='Active':continue
   controller=any(on(e) for e in es if e['type']=='FSU / Controller') and scenario!='controller-offline' and ctl.get('controller',True)
   for e in es:
    if e['type']=='Air Conditioning Unit' and e.get('lifecycle','Installed')=='Installed' and e.get('virtualAcOff') and ctl.get('ac',True):
     if e['status']=='Off':e['status']='On'
     e.pop('virtualAcOff',None)
   ac=next((e for e in es if e['type']=='Air Conditioning Unit' and on(e)),None)
   grid=any(usable(e) and e['status'] in ('On','Power Failure') for e in es if e['type']=='Utility Grid') and scenario!='grid-failure' and ctl.get('grid',True)
   if not ctl.get('ac',True):ac=None
   for e in es:
    t=e['type']; metrics={}; status=e['status']; v='—'; cond='Not Available'; lifecycle=e.get('lifecycle','Installed')
    if not usable(e):pass
    elif t=='FSU / Controller':v='Connected' if controller and on(e) else 'Disconnected';cond='Normal' if v=='Connected' else 'Critical'
    elif not controller:pass # No fresh readings while the FSU is disconnected.
    elif t=='Utility Grid' and status in ('On','Power Failure'):
     status='On' if grid else 'Power Failure';vol=wander(e,230,1.5,230,215,245) if grid else 0;amps=round(random.uniform(10,14),1) if grid else 0;v=f'{vol:g} V / {amps:g} A';cond=condition(e,vol) if grid else 'Critical';metrics={'Voltage':vol,'Current':amps}
    elif t=='Generator' and status in ('On','Off'):
     status='Off' if grid else 'On';vol=0 if grid else round(random.uniform(227,233),1);amps=0 if grid else round(random.uniform(9,14),1);v='Standby' if grid else f'{vol:g} V / {amps:g} A';cond='Normal' if grid else condition(e,vol);metrics={'Voltage':vol,'Current':amps}
    elif status!='On':v='Off' if status=='Off' else '—';cond='Abnormal' if status=='Off' else 'Not Available'
    elif t=='Temperature Sensor':
     target=36 if scenario=='high-temperature' else 29 if not ac else float(ac.get('setpoint') or 21);n=ctl.get('temperature');n=round(n,1) if n is not None else round(target,1) if ctl.get('reset') else wander(e,target,0.6,21,10,55);v=f'{n:.1f} °C';cond=condition(e,n);metrics={'Temperature':n}
    elif t=='Humidity Sensor':
     n=ctl.get('humidity');n=round(n,1) if n is not None else 52.0 if ctl.get('reset') else wander(e,88 if scenario=='high-humidity' else 52,1.6,52,5,99);v=f'{n:.1f} %RH';cond=condition(e,n);metrics={'Humidity':n}
    elif t=='Air Conditioning Unit':
     v=f'Cooling · {float(e.get("setpoint") or 21):g} °C' if ctl.get('ac',True) else 'Off';cond='Normal' if ctl.get('ac',True) else 'Abnormal'
     if not ctl.get('ac',True):status='Off';e['virtualAcOff']=True
    elif t=='Smoke Detector':v=smoke if smoke!='Normal' else 'No Smoke';cond={'Smoke Detected':'Critical','Fire Detected':'Danger'}.get(smoke,'Normal')
    elif t=='PIR Motion Sensor':v='Motion Detected' if motion else 'No Motion';cond='Danger' if motion and door!='Maintenance Unlock' else 'Normal'
    elif t=='Door Sensor':v='Open' if door!='Locked' else 'Closed';cond='Danger' if door=='Forced Open' else 'Normal'
    elif t=='Smart Door Lock':v=door;cond='Danger' if door=='Forced Open' else 'Normal'
    elif t=='CCTV Camera':v='Available';cond='Normal'
    elif t=='Alarm Siren':v='Active' if any(a['site']==s['id'] and a['siren']=='Active' and a['state'] not in ('Resolved','Closed') for a in d['alarms']) else 'Inactive';cond='Normal'
    if lifecycle!='Installed':continue
    e.update(status=status,value=v,condition=cond)
    if controller or t=='FSU / Controller':
     if usable(e):e['last']=stamp
    core.put(c,'equipment',e)
    for metric,value in metrics.items():c.execute('INSERT OR IGNORE INTO telemetry VALUES (?,?,?,?,?)',(e['id'],s['id'],stamp,metric,value))
   valid=[e['condition'] for e in es if e['condition'] in RANK]
   s['controller']='Connected' if controller else 'Disconnected';s['condition']=max(valid,key=RANK.get) if controller and valid else 'Critical' if any(usable(e) for e in es if e['type']=='FSU / Controller') else 'Not Available';core.put(c,'sites',s)
   from .alarm_engine import evaluate
   alarm_changed=evaluate(c,d,s,es,stamp) or alarm_changed
   if ctl.get('reset'):c.execute('DELETE FROM controller_settings WHERE site=?',(s['id'],))
  if alarm_changed:core.bump(c)
  c.execute("INSERT INTO meta VALUES ('telemetry_last',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(stamp,))
 # Telemetry deliberately does not increment the administrative revision: patches merge only changed fields.
 return stamp

def history(c,d,s,u,site,metric,period):
 core.require(core.effective(s,u) in core.TECH and core.allowed(u,'monitoring'))
 core.require(site in {x['id'] for x in core.snapshot(c,d,s,u)['sites']})
 core.require(metric in ('Temperature','Humidity','Voltage','Current') and period in ('hour','day','week','month','year'),'Invalid history filter.',400)
 seconds={'hour':3600,'day':86400,'week':604800,'month':2592000,'year':31536000}[period];start=(datetime.now(timezone.utc)-timedelta(seconds=seconds)).isoformat(); bucket=max(5,seconds//120)
 # Grid voltage/current history uses utility grid only, not standby generator zeros.
 kind={'Temperature':'Temperature Sensor','Humidity':'Humidity Sensor','Voltage':'Utility Grid','Current':'Utility Grid'}[metric]
 ids=[e['id'] for e in d['equipment'] if e['site']==site and e['type']==kind]
 if not ids:return {'points':[],'count':0,'min':None,'max':None,'avg':None}
 params=[site,metric,start,*ids];where='site=? AND metric=? AND ts>=? AND equipment IN ('+','.join('?' for _ in ids)+')'
 summary=dict(c.execute('SELECT count(*) AS count,min(value) AS min,max(value) AS max,avg(value) AS avg FROM telemetry WHERE '+where,params).fetchone())
 summary['points']=[dict(r) for r in c.execute("SELECT min(ts) AS ts,avg(value) AS value FROM telemetry WHERE "+where+" GROUP BY CAST(strftime('%s',ts) AS INTEGER)/? ORDER BY min(ts)",[*params,bucket])];return summary

def start_worker():
 def run():
  while True:
   try:tick()
   except Exception:logging.exception('Equipment controller update failed')
   time.sleep(INTERVAL)
 threading.Thread(target=run,name='virtual-controller',daemon=True).start()

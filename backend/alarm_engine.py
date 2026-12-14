"""Create fault episodes and preserve acknowledgement/silencing during ongoing faults."""
import secrets
from . import core
RANK={'Abnormal':1,'Critical':2,'Danger':3}
EVENT={'Temperature Sensor':'Temperature Outside Limits','Humidity Sensor':'Humidity Outside Limits','Utility Grid':'Grid Supply Fault','Generator':'Generator Fault','FSU / Controller':'Controller Disconnected','Smoke Detector':'Smoke / Fire Detected','PIR Motion Sensor':'Unauthorized Motion','Door Sensor':'Unauthorized Door Opening','Smart Door Lock':'Forced Door Opening','Air Conditioning Unit':'Air Conditioning Off','CCTV Camera':'Camera Unavailable','Alarm Siren':'Siren Unavailable'}

def evaluate(c,d,s,es,stamp):
 changed=False
 # Each equipment fault has one open episode; recovery clears the episode, not the audit record.
 # Group correlated door/PIR/lock readings into one event where a usable lock reports the fault.
 lock=any(e['type']=='Smart Door Lock' and e.get('condition')=='Danger' for e in es)
 siren_installed=any(e['type']=='Alarm Siren' and e.get('lifecycle','Installed')=='Installed' and e.get('status')=='On' for e in es)
 for e in es:
  t=e['type'];cond=e.get('condition');fault=cond in RANK and e.get('lifecycle','Installed')=='Installed' and not (lock and t in ('Door Sensor','PIR Motion Sensor') and cond=='Danger')
  records=[a for a in d['alarms'] if a['equipment']==e['id'] and a['state'] in ('Active','Acknowledged') and not a.get('recoveredAt')]
  if cond=='Not Available':continue # Missing readings do not establish recovery.
  if not fault:
   if cond=='Normal':
    for a in records:
     a['recoveredAt']=stamp;a['siren']='Inactive';core.put(c,'alarms',a);changed=True
   continue
  event=EVENT.get(t,'Equipment Fault')
  if t=='Smoke Detector':event=e['value']
  if t=='Utility Grid' and e['status']=='Power Failure':event='Grid Power Failure'
  audible=siren_installed and (cond=='Danger' or t=='Smoke Detector' and cond=='Critical')
  if records:
   a=records[-1]
   if not siren_installed and a['siren']=='Active':a['siren']='Inactive';core.put(c,'alarms',a);changed=True
   # Escalation reopens acknowledgement and re-arms a siren only when warranted.
   if RANK[cond]>RANK.get(a['condition'],0):
    a.update(condition=cond,event=event,state='Active',siren='Active' if audible else 'Inactive');a['escalatedAt']=stamp;core.put(c,'alarms',a);core.audit(c,'SYSTEM','Alarm escalated',a['id'],s['org']);changed=True
   continue
  a={'id':'ALM-'+secrets.token_hex(5).upper(),'site':s['id'],'equipment':e['id'],'event':event,'condition':cond,'state':'Active','siren':'Active' if audible else 'Inactive','date':stamp,'notes':'','recoveredAt':None};d['alarms'].append(a);core.put(c,'alarms',a);core.audit(c,'SYSTEM','Alarm generated',a['id']+' · '+event,s['org']);changed=True
 if not siren_installed:
  for a in d['alarms']:
   if a['site']==s['id'] and a['siren']=='Active' and a['state'] in ('Active','Acknowledged'):a['siren']='Inactive';core.put(c,'alarms',a);changed=True
 for e in es:
  if e['type']=='Alarm Siren' and e.get('lifecycle','Installed')=='Installed' and e['status']=='On' and s['controller']=='Connected':
   e['value']='Active' if any(a['site']==s['id'] and a['siren']=='Active' and a['state'] in ('Active','Acknowledged') and not a.get('recoveredAt') for a in d['alarms']) else 'Inactive';core.put(c,'equipment',e)
 return changed

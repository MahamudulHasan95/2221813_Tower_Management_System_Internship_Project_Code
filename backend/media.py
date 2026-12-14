"""Local CCTV storage. All media reads and writes are authorized by site and role."""
import json, re, secrets, math, hmac
from datetime import datetime, timedelta, timezone
from pathlib import Path
from . import core
MAX_BYTES=64*1024*1024
TYPES={'video/webm':'webm','video/mp4':'mp4','image/png':'png'}

def init_tables(c):
 c.execute('CREATE TABLE IF NOT EXISTS camera_media (id TEXT PRIMARY KEY, site TEXT NOT NULL, camera TEXT NOT NULL, data TEXT NOT NULL)')

def authorize(c,token,site,camera='',write=False,csrf=''):
 d=core.load(c);s,u=core.session(c,token,d)
 core.require(not u.get('must_change') and core.allowed(u,'cctv','camera-record' if write else None))
 core.require(site in {x['id'] for x in core.snapshot(c,d,s,u)['sites']})
 if write:core.require(hmac.compare_digest(s['csrf'],csrf or ''),'Invalid request token.')
 if camera:
  e=core.find(d,'equipment',camera);core.require(e and e['site']==site and e['type']=='CCTV Camera','Camera not found.',404)
  if write:core.require(e.get('lifecycle','Installed')=='Installed' and e['status']=='On','Camera unavailable.',409)
 return s,u

def list_media(token,site):
 with core.connection() as c:
  authorize(c,token,site)
  return {'recordings':[json.loads(r[0]) for r in c.execute('SELECT data FROM camera_media WHERE site=? ORDER BY rowid DESC',(site,))]}

def store(token,csrf,params,content_type,body):
 site=params.get('site','');camera=params.get('camera','');mime=content_type.split(';')[0].strip().lower()
 core.require(camera and mime in TYPES and 0<len(body)<=MAX_BYTES,'Invalid or oversized media file.',400)
 # Accept supported browser formats, not arbitrary executable content.
 core.require((mime=='video/webm' and body.startswith(b'\x1a\x45\xdf\xa3')) or (mime=='video/mp4' and body[4:8]==b'ftyp') or (mime=='image/png' and body.startswith(b'\x89PNG\r\n\x1a\n')),'Invalid media format.',400)
 duration=float(params.get('duration','0'));core.require(math.isfinite(duration) and 0<=duration<=310,'Recording duration is invalid.',400)
 if mime=='image/png':duration=0
 ident=secrets.token_hex(16);ext=TYPES[mime];folder=core.DB.parent/'media'/'recordings';folder.mkdir(parents=True,exist_ok=True);path=folder/(ident+'.'+ext)
 try:
  with core.connection() as c:
   s,u=authorize(c,token,site,camera,True,csrf)
   saved=datetime.now(timezone.utc);ended=saved;started=ended-timedelta(seconds=duration)
   if params.get('started'):
    try:
     t=datetime.fromisoformat(params['started'].replace('Z','+00:00'));core.require(t.tzinfo is not None and saved-timedelta(hours=1)<=t<=saved+timedelta(seconds=30),'Invalid recording start time.',400);started=t.astimezone(timezone.utc);ended=started+timedelta(seconds=duration)
    except ValueError:raise core.Error('Invalid recording start time.',400)
   rec={'id':ident,'site':site,'camera':camera,'date':started.isoformat(),'endedAt':ended.isoformat(),'savedAt':saved.isoformat(),'duration':round(duration,1),'bytes':len(body),'mime':mime,'kind':'Snapshot' if ext=='png' else 'Video','actor':u['id'],'name':ident[:12]+'.'+ext}
   path.write_bytes(body);c.execute('INSERT INTO camera_media VALUES (?,?,?,?)',(ident,site,camera,json.dumps(rec)));core.audit(c,u['id'],'Camera media saved',ident,core.scope(s,u));core.bump(c)
 except Exception:
  path.unlink(missing_ok=True);raise
 return rec

def open_media(token,ident,range_header='',download=False):
 with core.connection() as c:
  row=c.execute('SELECT data FROM camera_media WHERE id=?',(ident,)).fetchone();core.require(row,'Recording not found.',404);rec=json.loads(row[0]);authorize(c,token,rec['site'],rec['camera'])
  path=core.DB.parent/'media'/'recordings'/(rec['id']+'.'+TYPES[rec['mime']]);core.require(path.is_file(),'Recording file missing.',404)
  size=path.stat().st_size;start=0;end=size-1;status=200
  headers={'Content-Type':rec['mime'],'Accept-Ranges':'bytes','Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff','Content-Disposition':('attachment' if download else 'inline')+'; filename="'+rec['name']+'"'}
  if range_header:
   m=re.fullmatch(r'bytes=(\d*)-(\d*)',range_header.strip());core.require(m and (m[1] or m[2]),'Invalid byte range.',416)
   if m[1]:start=int(m[1]);end=min(end,int(m[2])) if m[2] else end
   else:start=max(0,size-int(m[2]))
   core.require(0<=start<=end<size,'Invalid byte range.',416);status=206;headers['Content-Range']=f'bytes {start}-{end}/{size}'
  headers['Content-Length']=str(end-start+1)
  return path,start,end-start+1,status,headers

def chunks(path,start,length):
 with path.open('rb') as f:
  f.seek(start)
  while length:
   b=f.read(min(length,256*1024))
   if not b:break
   length-=len(b);yield b

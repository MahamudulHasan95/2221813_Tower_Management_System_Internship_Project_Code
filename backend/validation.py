"""Validation shared by every persisted record mutation."""
import re, unicodedata

def check(ok,msg):
 from .core import require
 require(ok,msg,400)

def text(value,label,minimum=1,maximum=200,optional=False):
 check(isinstance(value,str),f'{label} must be text.')
 value=value.strip()
 if optional and not value:return ''
 check(minimum<=len(value)<=maximum,f'{label} must contain {minimum}–{maximum} characters.')
 check(not any(unicodedata.category(c) in ('Cc','Cs') for c in value if c not in '\n\r\t'),f'{label} contains invalid characters.')
 return value

def name(value,label='Full name'):
 value=text(value,label,2,100)
 check(sum(c.isalpha() for c in value)>=2 and all(c.isalpha() or unicodedata.category(c).startswith('M') or c in " .-'’" for c in value),f'{label} must contain letters, spaces or normal name punctuation only.')
 return value

def email(value):
 value=text(value,'Email',3,254)
 local,sep,domain=value.rpartition('@')
 check(bool(sep and len(local)<=64 and re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+",local) and not local.startswith('.') and not local.endswith('.') and '..' not in local and re.fullmatch(r'(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}',domain)),'Enter a valid email address (name@example.com).')
 return value.lower()

def phone(value):
 value=text(value,'Mobile number',11,11)
 check(bool(re.fullmatch(r'01[0-9]{9}',value)),'Mobile number must contain 11 digits and start with 01.')
 return value

def label(value,field,maximum=150):
 value=text(value,field,2,maximum)
 check(any(c.isalpha() for c in value),f'{field} must contain letters.')
 return value

def record(k,x,old,delta,records):
 new=old is None
 def changed(key):return new or key in delta
 def apply(key,fn):
  if changed(key):x[key]=fn(x.get(key,''))
 if k in ('users','organizations'):
  apply('name',name if k=='users' else lambda v:label(v,'Organization name'))
  apply('email',email)
  apply('phone',phone)
  if k=='organizations':
   apply('contact',lambda v:name(v,'Contact person'));apply('address',lambda v:text(v,'Address',3,300))
   if changed('name'):check(not any(y['id']!=x['id'] and y['name'].strip().casefold()==x['name'].casefold() for y in records[k]),'Organization name already exists.')
  if k=='users' and changed('email'):check(not any(y['id']!=x['id'] and str(y.get('email','')).strip().casefold()==x['email'].casefold() for y in records[k]),'Email is already registered to another account.')
 elif k=='sites':
  apply('name',lambda v:label(v,'Site name'));apply('address',lambda v:text(v,'Address',3,300));apply('upazila',lambda v:label(v,'Upazila / Thana'));apply('ward',lambda v:text(v,'Union / Ward',maximum=100,optional=True));apply('locality',lambda v:text(v,'Area / Locality',maximum=100,optional=True))
  check(bool(re.fullmatch(r'[A-Za-z0-9-]{2,40}',x['id'])),'Site ID must contain 2–40 letters, digits or hyphens.')
  for key,lo,hi in [('lat',20.5,26.7),('lon',88,92.8)]:
   check(type(x.get(key)) in (float,int) and lo<=x[key]<=hi,'Enter valid Bangladesh coordinates.')
 elif k=='equipment':
  apply('name',lambda v:label(v,'Equipment name'));apply('identifier',lambda v:text(v,'Device identifier',maximum=100,optional=True))
  for key in ('min','max'):
   if x.get(key) is not None and type(x[key]) in (int,float):
    limits={'Temperature Sensor':(-40,100),'Humidity Sensor':(0,100),'Utility Grid':(0,1000),'Generator':(0,1000)}
    if x['type'] in limits:
     lo,hi=limits[x['type']];check(lo<=x[key]<=hi,f'{key.title()} threshold must be between {lo} and {hi}.')
  if 'lifecycleHistory' in delta and isinstance(x.get('lifecycleHistory'),list) and x['lifecycleHistory']:
   h=x['lifecycleHistory'][-1];check(isinstance(h,dict),'Invalid installation history.');h['reason']=text(h.get('reason',''),'Installation / deactivation reason',2,500)
 elif k=='work':
  apply('title',lambda v:label(v,'Task',200));apply('notes',lambda v:text(v,'Work notes',maximum=2000,optional=True))

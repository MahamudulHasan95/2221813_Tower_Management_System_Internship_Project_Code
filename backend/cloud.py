"""Render-specific configuration and HTTP request guards."""
import json
import os
import re
import threading
import time
from urllib.parse import urlsplit

CLOUD = os.environ.get('TOMS_CLOUD_MODE') == '1'
HOSTNAME = os.environ.get('RENDER_EXTERNAL_HOSTNAME', '') if CLOUD else ''
_attempts = {}
_lock = threading.Lock()


def strong_password(value):
 return (isinstance(value, str) and 12 <= len(value) <= 128
         and any(c.islower() for c in value) and any(c.isupper() for c in value)
         and any(c.isdigit() for c in value) and any(not c.isalnum() for c in value))


def configuration():
 """Validate cloud settings before opening the public listener."""
 if not CLOUD:return None
 if not re.fullmatch(r'(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}', HOSTNAME):
  raise ValueError('RENDER_EXTERNAL_HOSTNAME must be a valid DNS hostname.')
 port = os.environ.get('PORT', '')
 if not port.isdecimal() or not 1 <= int(port) <= 65535:
  raise ValueError('PORT must be a valid TCP port.')
 owner = os.environ.get('TOMS_OWNER_PASSWORD')
 if not strong_password(owner):
  raise ValueError('TOMS_OWNER_PASSWORD must be 12-128 characters with upper, lower, digit and symbol.')
 recovery = os.environ.get('TOMS_OWNER_RECOVERY_CODE')
 if recovery is not None and not strong_password(recovery):
  raise ValueError('TOMS_OWNER_RECOVERY_CODE must meet the cloud password rule.')
 try: demos = json.loads(os.environ.get('TOMS_DEMO_CREDENTIALS', '{}'))
 except ValueError: raise ValueError('TOMS_DEMO_CREDENTIALS must be a JSON object.') from None
 if not isinstance(demos, dict) or any(not re.fullmatch(r'\d{1,16}', k) or not strong_password(v) for k,v in demos.items()):
  raise ValueError('TOMS_DEMO_CREDENTIALS must map account IDs to strong passwords.')
 if len(set(demos.values())) != len(demos) or owner in demos.values() or recovery and recovery in (owner,*demos.values()):
  raise ValueError('Cloud account passwords must be distinct.')
 return int(port), owner, demos, recovery


def valid_host(host):
 return host == HOSTNAME if CLOUD else host.split(':')[0] in ('localhost', '127.0.0.1')


def valid_origin(origin):
 if not CLOUD:return True
 try:
  url = urlsplit(origin)
  return url.scheme == 'https' and url.netloc == HOSTNAME and not url.path and not url.query and not url.fragment
 except ValueError:return False


def limited(client, path):
 """Small in-memory limit in addition to the persistent per-account login limit."""
 if not CLOUD or path not in ('/api/login/', '/api/recover/', '/api/controller/login/'):
  return False
 now = time.monotonic()
 with _lock:
  for key in list(_attempts):
   _attempts[key] = [t for t in _attempts[key] if now-t < 300]
   if not _attempts[key]:del _attempts[key]
  key = (client, path)
  if len(_attempts.get(key, ())) >= 20 or len(_attempts.get(('global', path), ())) >= 100:
   return True
  _attempts.setdefault(key, []).append(now)
  _attempts.setdefault(('global', path), []).append(now)
 return False

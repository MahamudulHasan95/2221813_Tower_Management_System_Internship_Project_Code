from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from http.cookies import SimpleCookie
from urllib.parse import urlsplit,parse_qs,unquote
from pathlib import Path
import json,mimetypes,sys,threading,webbrowser,sqlite3,logging
from . import media
from . import core

def dispatch(path,method,body,cookie,headers):
 cookies=SimpleCookie();cookies.load(cookie or '');name='toms_controller' if path.startswith('/api/controller/') else 'toms_session';token=cookies[name].value if name in cookies else ''
 try:
  if method=='POST':
   core.require(headers.get('X-TOMS-Request')=='1','Invalid request origin.')
   data=json.loads(body or b'{}');core.require(isinstance(data,dict),'Invalid request.',400)
  else:data={}
  if path.startswith('/api/controller/'):
   from .controller import handle
   return handle(path.removeprefix('/api/controller/').strip('/'),method,data,token,headers.get('X-CSRF-Token',''))
  return core.handle(path.removeprefix('/api/').strip('/'),method,data,token,headers.get('X-CSRF-Token',''))
 except core.Error as e:return {'error':str(e)},e.status,None
 except (ValueError,TypeError,KeyError,AttributeError,OverflowError):return {'error':'Invalid request data. Check the form and try again.'},400,None
 except sqlite3.Error:
  logging.exception('Database operation failed');return {'error':'Database could not save the changes. Check the server terminal and try again.'},503,None

def static_file(path):
 path={'/':'/index.html','/platform/login/':'/platform/login/index.html','/customer/login/':'/customer/login/index.html','/controller/':'/controller/index.html'}.get(path,path)
 if path not in ('/index.html','/platform/login/index.html','/customer/login/index.html','/controller/index.html') and not path.startswith('/static/'):return None
 p=(core.ROOT/path.lstrip('/')).resolve()
 if not p.is_relative_to(core.ROOT) or path.startswith('/static/') and not p.is_relative_to(core.ROOT/'static') or not p.is_file():return None
 return p
class Handler(BaseHTTPRequestHandler):
 def do_GET(self):self.safe_respond('GET')
 def do_POST(self):self.safe_respond('POST')
 def safe_respond(self,method):
  try:self.respond(method)
  except (BrokenPipeError,ConnectionResetError):pass
 def respond(self,method):
  if self.headers.get('Host','').split(':')[0] not in ('localhost','127.0.0.1'):
   self.send_error(403);return
  path=urlsplit(self.path).path
  if path.startswith('/api/media/'):
   try:
    cookie=SimpleCookie();cookie.load(self.headers.get('Cookie',''));token=cookie['toms_session'].value if 'toms_session' in cookie else ''
    params={k:v[0] for k,v in parse_qs(urlsplit(self.path).query).items()};name=path.removeprefix('/api/media/').strip('/')
    if name=='list' and method=='GET':result=media.list_media(token,params.get('site',''))
    elif name=='upload' and method=='POST':
     core.require(self.headers.get('X-TOMS-Request')=='1');length=int(self.headers.get('Content-Length',0));core.require(0<length<=media.MAX_BYTES,'Media exceeds 64 MiB.',413)
     result=media.store(token,self.headers.get('X-CSRF-Token',''),params,self.headers.get('Content-Type',''),self.rfile.read(length))
    elif method=='GET' and name.startswith('file/'):
     file,start,length,status,headers=media.open_media(token,name.split('/')[1],self.headers.get('Range',''),params.get('download')=='1');self.send_response(status)
     for k,v in headers.items():self.send_header(k,v)
     self.end_headers()
     for chunk in media.chunks(file,start,length):self.wfile.write(chunk)
     return
    else:raise core.Error('Unknown media endpoint.',404)
    status=200
   except core.Error as e:result={'error':str(e)};status=e.status
   except (ValueError,TypeError,KeyError,OverflowError):result={'error':'Invalid media request.'};status=400
   except (BrokenPipeError,ConnectionResetError):return
   self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(json.dumps(result).encode());return
  if path.startswith('/api/'):
   length=int(self.headers.get('Content-Length',0));
   if length>2_000_000:self.send_error(413);return
   result,status,token=dispatch(path,method,self.rfile.read(length) if method=='POST' else b'',self.headers.get('Cookie'),self.headers)
   self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store')
   if token is not None:
    name,scope=('toms_controller','/api/controller/') if path.startswith('/api/controller/') else ('toms_session','/');self.send_header('Set-Cookie',f'{name}={token}; Path={scope}; HttpOnly; SameSite=Strict'+('; Max-Age=0' if not token else ''))
   self.end_headers();self.wfile.write(json.dumps(result).encode());return
  p=static_file(path) if method=='GET' else None
  if not p:self.send_error(404);return
  data=p.read_bytes();self.send_response(200);self.send_header('Content-Type',mimetypes.guess_type(p)[0] or 'application/octet-stream');self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store' if path in ('/','/index.html','/platform/login/','/platform/login/index.html','/customer/login/','/customer/login/index.html') else 'no-cache');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(data)
def main():
 try:server=ThreadingHTTPServer(('127.0.0.1',8000),Handler)
 except OSError as e:
  print('Cannot start TOMS on port 8000. Stop the previous server and retry. '+str(e),file=sys.stderr);return 1
 try:
  core.init();from .telemetry import start_worker
  start_worker();print('TOMS V6.2 running at http://localhost:8000',flush=True)
  print('Platform:   http://localhost:8000/platform/login/\nCustomer:   http://localhost:8000/customer/login/\nController: http://localhost:8000/controller/\nPress Ctrl+C to stop.',flush=True)
  if '--interview' in sys.argv:
   def launch():
    try:
     webbrowser.open('http://localhost:8000/customer/login/',new=2);webbrowser.open('http://localhost:8000/controller/',new=2)
    except Exception:pass
   timer=threading.Timer(0.6,launch);timer.daemon=True;timer.start()
  server.serve_forever()
 except KeyboardInterrupt:print('\nTOMS stopped. Your records are saved.',flush=True)
 finally:server.server_close()
 return 0
if __name__=='__main__':sys.exit(main())

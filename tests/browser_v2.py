"""Optional browser integration verification; needs Playwright and Chromium."""
import sys,tempfile,os,json,threading,urllib.request,urllib.error
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend import core
from tests.auth_fixture import TEST_PASSWORD, init_test_db
from backend.standalone import Handler
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright
class Quiet(Handler):
 def log_message(self,*a):pass
with tempfile.TemporaryDirectory() as tmp:
 core.DB=Path(tmp)/'db.sqlite3';init_test_db();server=ThreadingHTTPServer(('127.0.0.1',0),Quiet);threading.Thread(target=server.serve_forever,daemon=True).start();base=f'http://127.0.0.1:{server.server_port}';errors=[];count=0
 with sync_playwright() as p:
  browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox']);ctx=browser.new_context();page=ctx.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
  # Route via Python transport because this container's Chromium blocks loopback navigation.
  def route(r):
   q=r.request
   if not q.url.startswith('http://toms.local/'):r.abort();return
   h={k:v for k,v in q.all_headers().items() if k.lower() in ('cookie','content-type','x-toms-request','x-csrf-token')};req=urllib.request.Request(base+q.url.split('toms.local',1)[1],data=q.post_data_buffer if q.method=='POST' else None,headers=h,method=q.method)
   try:res=urllib.request.urlopen(req)
   except urllib.error.HTTPError as e:res=e
   headers={k:v for k,v in res.headers.items() if k.lower() in ('content-type','set-cookie','cache-control')};r.fulfill(status=res.status,headers=headers,body=res.read())
  ctx.route('**/*',route)
  def signin(i,portal):
   page.goto(f'http://toms.local/{portal}/login/');page.locator('#login-id').fill(i);page.locator('#login-password').fill(TEST_PASSWORD);page.get_by_role('button',name='Sign in').click();page.locator('.sidebar').wait_for(timeout=8000)
  def nav(n):page.locator(f'.nav a[href="#/{n}"]').click();page.wait_for_function('(n)=>document.querySelector(".nav a.active")?.getAttribute("href")==="#/"+n',arg=n)
  for i,portal in [('1001','platform'),('2001','platform'),('1000001','customer'),('300001','customer'),('40001','customer'),('50001','customer'),('60001','customer')]:
   signin(i,portal);links=page.locator('.nav a').evaluate_all('(xs)=>xs.map(x=>x.getAttribute("href").split("/")[1])');
   for n in links:nav(n);assert page.locator('#content').inner_text().strip();count+=1
   if i=='1001':
    nav('platform-admins');page.locator('[data-action="user-add:platform-admins"]').click();page.locator('#f-name').fill('New Platform Employee');page.locator('#f-email').fill('new@example.com');page.locator('#f-phone').fill('01712345678');page.locator('#f-password').fill('Sample@123');page.locator('#modal').get_by_role('button',name='Save',exact=True).click();page.get_by_text('New Platform Employee',exact=True).wait_for();count+=1
   if i=='1000001':
    nav('permissions');page.locator('[data-action="access-edit:60001"]').click();page.locator('input[name="pages"][value="equipment"]').uncheck();page.locator('#modal').get_by_role('button',name='Save',exact=True).click();page.locator('#modal').wait_for(state='hidden');count+=1
   if i=='40001':
    nav('alarms');page.locator('[data-action="alarm-view:ALM-002"]').click();page.locator('[data-action="alarm-siren:ALM-002"]').click();assert 'Inactive' in page.locator('tr').filter(has_text='ALM-002').inner_text();count+=1
   if i=='60001':assert 'equipment' not in links
   page.locator('.sidefoot [data-action="logout"]').click();page.locator('#login-id').wait_for()
  browser.close()
 server.shutdown();assert not errors,errors;print(f'{count} browser checks passed, no uncaught JS errors.')

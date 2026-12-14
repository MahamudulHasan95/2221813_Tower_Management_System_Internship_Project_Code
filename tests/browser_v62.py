"""Isolated browser checks for site filters and both separate login pages."""
import sys,tempfile,json,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend import core
from tests.auth_fixture import TEST_PASSWORD, init_test_db
from playwright.sync_api import sync_playwright
root=core.ROOT
with tempfile.TemporaryDirectory() as tmp:
 core.DB=Path(tmp)/'db.sqlite3';init_test_db();count=0;errors=[]
 # Add more than six legitimate same-organization site records, with duplicate display names.
 with core.connection() as c:
  d=core.load(c)
  for n in range(5):
   s={**d['sites'][0],'id':f'DHK-EXTRA-{n}','name':'Shared tower name','lat':23.75+n*.01};core.put(c,'sites',s)
  for i in ('40001','50001','60001'):
   a=core.find(d,'assignments',i);a['sites'] += [f'DHK-EXTRA-{n}' for n in range(5)];core.put(c,'assignments',a)
  for a in d['alarms']:
   a['recoveredAt']=core.now();core.put(c,'alarms',a)
 with sync_playwright() as p:
  b=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
  def load(snap=None,portal=None):
   page=b.new_page(viewport={'width':1440,'height':900});page.on('pageerror',lambda e:errors.append(str(e)));page.route('https://**/*',lambda r:r.abort());page.set_content('<div id="app"></div><div id="toast"></div><dialog id="modal"></dialog>');page.add_style_tag(content=(root/'static/css/app.css').read_text());data=(root/'static/js/data.js').read_text();page.add_script_tag(content=data[:data.rindex('try{refresh()}')]+('adopt('+json.dumps(snap)+');' if snap else '')+'function refresh(){};');page.add_script_tag(content=(root/'static/js/geography.js').read_text());page.add_script_tag(content=(root/'static/js/map.js').read_text());page.evaluate('location.hash="#/dashboard"');
   if portal:page.evaluate('(p)=>document.body.dataset.portal=p',portal)
   page.add_script_tag(content=(root/'static/js/app.js').read_text());return page
  def nav(page,n):page.evaluate('(n)=>{location.hash="#/"+n;render()}',n)
  def options(page,sel):return page.locator(sel+' option').evaluate_all('(xs)=>xs.map(x=>x.value)')
  for portal in ('customer','platform'):
   page=load(portal=portal);assert page.locator('#loginform').count()==1;assert page.locator('.portal-switch').count()==0;assert page.locator('a[href="/platform/login/"],a[href="/customer/login/"]').count()==0;count+=1;page.close()
  for i in ('40001','50001','60001','40002','50002','60002'):
   snap,status,_=core.login({'id':i,'portal':'customer','password':TEST_PASSWORD});assert status==200;page=load(snap);ids=[s['id'] for s in snap['db']['sites']];assert page.locator('#content').get_by_text(f'{len(ids)} assigned sites',exact=False).count()==1
   for n in ('sites','equipment','work'):
    nav(page,n);sel='[data-filter="id"]' if n=='sites' else '[data-filter="site"]';assert options(page,sel)==['']+ids;count+=1
   if i[:1]!='6':
    nav(page,'monitoring');assert options(page,'#site-select')==['']+ids;page.locator('#site-select').select_option('');assert page.get_by_text('All Assigned Site Locations',exact=True).count()==1;page.locator('#site-select').select_option(ids[-1]);assert page.get_by_text(ids[-1],exact=True).count()>=1;count+=1
    nav(page,'alarms');assert options(page,'[data-filter="site"]')==['']+ids;assert page.locator('.nav a[href="#/alarms"] .pill').count()==0;count+=1
    nav(page,'cctv');assert options(page,'#site-select')==ids;count+=1
   if i[:1]=='4':nav(page,'reports');assert options(page,'#report-site')==['']+ids;count+=1
   page.close()
  snap,status,_=core.login({'id':'1000001','portal':'customer','password':TEST_PASSWORD});page=load(snap);nav(page,'assignments');page.locator('[data-action="assign:50001"]').click();page.locator('#sites-none').click();assert page.locator('input[name=sites]:checked').count()==0;page.locator('#sites-all').click();assert page.locator('input[name=sites]:checked').count()==8;count+=1;page.close();b.close()
 assert not errors,errors;print(f'{count} isolated site-filter/login/assignment checks passed.')

"""Isolated layout checks using real scoped server snapshots, no browser networking."""
import sys,tempfile,json,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend import core
from tests.auth_fixture import TEST_PASSWORD, init_test_db
from playwright.sync_api import sync_playwright
root=core.ROOT
with tempfile.TemporaryDirectory() as t:
 core.DB=Path(t)/'db.sqlite3';init_test_db();count=0;errors=[]
 with sync_playwright() as p:
  b=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
  for i,portal in [('1001','platform'),('2001','platform'),('1000001','customer'),('300001','customer'),('40001','customer'),('50001','customer'),('60001','customer')]:
   snap,status,_=core.login({'id':i,'portal':portal,'password':TEST_PASSWORD});assert status==200
   page=b.new_page(viewport={'width':1440,'height':900});page.on('pageerror',lambda e:errors.append(str(e)));page.set_content('<div id="app"></div><div id="toast"></div><dialog id="modal"></dialog>');page.add_style_tag(content=(root/'static/css/app.css').read_text())
   data=(root/'static/js/data.js').read_text();data=data[:data.rindex('try{refresh()}')]+ 'adopt('+json.dumps(snap)+');function refresh(){};';page.add_script_tag(content=data);page.add_script_tag(content=(root/'static/js/geography.js').read_text());page.add_script_tag(content=(root/'static/js/map.js').read_text());page.evaluate('location.hash="#/dashboard"');page.add_script_tag(content=(root/'static/js/app.js').read_text());page.add_script_tag(content=(root/'static/js/alarm-audio.js').read_text());page.locator('.sidebar').wait_for(timeout=5000)
   links=page.locator('.nav a').evaluate_all('(xs)=>xs.map(x=>x.getAttribute("href").split("/")[1])')
   for n in links:
    page.evaluate('(n)=>{location.hash="#/"+n;render()}',n);assert page.locator('#content').inner_text().strip();assert page.locator('.nav a.active').count()==1;count+=1
   page.close()
  b.close()
 assert not errors,errors;print(f'{count} isolated page checks passed with server snapshots.')

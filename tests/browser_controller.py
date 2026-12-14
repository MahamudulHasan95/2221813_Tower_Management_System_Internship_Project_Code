"""Isolated controller UI check with a backend-generated state and mocked transport."""
import sys,tempfile,json,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend import core,controller,telemetry
from tests.auth_fixture import TEST_PASSWORD, init_test_db
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory() as tmp:
 core.DB=Path(tmp)/'db.sqlite3';init_test_db();telemetry.tick();snap,_,token=controller.handle('login','POST',{'id':'1001','password':TEST_PASSWORD},'','');state=controller.handle('state','GET',{},token,'')[0]
 with sync_playwright() as p:
  b=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox']);page=b.new_page(viewport={'width':1440,'height':900});errs=[];page.on('pageerror',lambda e:errs.append(str(e)));root=core.ROOT
  html=(root/'controller/index.html').read_text().replace('<script src="/static/js/controller.js"></script>','').replace('<link rel="stylesheet" href="/static/css/controller.css">','');page.set_content(html);page.add_style_tag(content=(root/'static/css/controller.css').read_text());page.evaluate('''s=>{window.sent=[];window.fetch=async (url,opts)=>{if(url.includes('/apply/'))window.sent.push(JSON.parse(opts.body));return {ok:true,json:async()=>url.includes('/state/')?s:{ok:true}}}}''',state);page.add_script_tag(content=(root/'static/js/controller.js').read_text());page.locator('#console').wait_for();assert page.locator('#site option').count()==6;page.locator('#site').select_option('DHK-001');page.get_by_role('button',name='Fire emergency',exact=True).click();page.wait_for_function('window.sent.length===1');assert page.evaluate('window.sent[0]')=={'site':'DHK-001','scenario':'fire'};page.wait_for_function('!document.querySelector("#temperature").disabled');page.locator('#temperature').fill('36');page.get_by_role('button',name='Apply equipment settings').click();page.wait_for_function('window.sent.length===2');assert page.evaluate('window.sent[1].settings.temperature')==36;page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth');assert not errs,errs;b.close();print('Controller UI: site selection, scenario click, manual control form, mobile width passed.')

"""Isolated form tests, with captured browser payload replayed into the real backend."""
import sys,tempfile,json,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend import core
from tests.auth_fixture import TEST_PASSWORD, init_test_db
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory() as tmp:
 core.DB=Path(tmp)/'db.sqlite3';init_test_db();snap,status,token=core.login({'id':'1001','portal':'platform','password':TEST_PASSWORD});assert status==200
 with sync_playwright() as p:
  b=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox']);page=b.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.set_content('<div id="app"></div><div id="toast"></div><dialog id="modal"></dialog>');root=core.ROOT
  data=(root/'static/js/data.js').read_text();page.add_script_tag(content=data[:data.rindex('try{refresh()}')]+'adopt('+json.dumps(snap)+');function refresh(){};api=(path,body)=>{window.sent=body;if(window.reply)return window.reply;const e=Error("Email already registered.");e.status=400;throw e;};');page.add_script_tag(content=(root/'static/js/geography.js').read_text());page.add_script_tag(content=(root/'static/js/map.js').read_text());page.evaluate('location.hash="#/platform-admins"');page.add_script_tag(content=(root/'static/js/app.js').read_text());page.locator('[data-action="user-add:platform-admins"]').click()
  for key,val in [('name','Md. Farhan Ahmed'),('email','farhan@example.com'),('phone','123'),('password','Farhan@123')]:page.locator('#f-'+key).fill(val)
  save=page.locator('#modal').get_by_role('button',name='Save',exact=True);save.click();assert not page.locator('#f-phone').evaluate('(e)=>e.validity.valid');assert page.evaluate('window.sent===undefined')
  page.locator('#f-phone').fill('01712345678');page.locator('#f-name').fill('12345');save.click();assert 'proper name' in page.locator('#modal-error').inner_text();assert page.evaluate('window.sent===undefined')
  page.locator('#f-name').fill('Md. Farhan Ahmed');save.click();assert page.locator('#modal').evaluate('(e)=>e.open');assert 'Email already' in page.locator('#modal-error').inner_text();assert page.evaluate('db.users.filter(u=>u.email==="farhan@example.com").length')==0
  payload=page.evaluate('window.sent');out,status,_=core.handle('patch','POST',payload,token,snap['csrf']);assert status==200;page.evaluate('(r)=>window.reply=r',out);save.click();assert not page.locator('#modal').evaluate('(e)=>e.open');assert page.get_by_text('Md. Farhan Ahmed',exact=True).count()==1;assert 'Record created successfully' in page.locator('#toast').inner_text();assert not errors,errors;b.close()
 print('4 isolated form checks passed; captured save request accepted by real backend.')

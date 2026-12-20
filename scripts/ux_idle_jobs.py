import argparse
import json
import os
from pathlib import Path
import tempfile
from threading import Event, Thread
from http.server import ThreadingHTTPServer
import time
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright
from ux_interaction_stress import HERE, start
from ux_job_resume import LocalModel, stopped

INIT = """() => {
  let hidden = false;
  Object.defineProperties(document, {
    hidden: {get:()=>hidden},
    visibilityState: {get:()=>hidden?'hidden':'visible'}
  });
  window.TEST_ONLY_visibility = v => {
    hidden = v;
    document.dispatchEvent(new Event('visibilitychange'));
  };
}"""

def run(root, work, fixture, baseline):
    launch, url = start(root,work)
    times, external, exceptions = [], [], []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv('ALS_CHROMIUM'),args=['--disable-background-networking'])
            page = browser.new_page(viewport={'width':1366,'height':768})
            page.add_init_script('('+INIT+')()')
            page.set_default_timeout(12000)
            page.on('pageerror',lambda e: exceptions.append(str(e)))
            page.on('request',lambda r: times.append(time.monotonic()) if urlparse(r.url).path=='/api/get_job' else None)

            def requests(route):
                dest=route.request.url
                if urlparse(dest).scheme in {'http','https'} and not dest.startswith(url):
                    external.append(dest)
                    route.abort()
                else:
                    route.continue_()
            page.route('**/*',requests)

            def api(action, body):
                return page.evaluate("""async ({a,b})=>{
                    const r=await fetch('/api/'+a,{method:'POST',
                      headers:{'Content-Type':'application/json','X-Studio-Session':document.querySelector('meta[name=studio-session]').content,'Accept-Language':'en'},
                      body:JSON.stringify(b)});
                    const x=await r.json();if(!r.ok||x.error)throw Error(JSON.stringify(x));return x;
                }""",{'a':action,'b':body})

            def nav(name):
                btn=page.locator('.sidebar .navbutton').filter(has_text=name).first
                btn.click()
                expect(btn).to_have_attribute('aria-current','page')

            def count_for(ms):
                last=len(times)
                page.wait_for_timeout(ms)
                return len(times)-last

            page.goto(url)
            page.get_by_role('button',name='English',exact=True).click()
            pid=api('create_project',{'title':'Quiet workbench','idea':'A real fixture.','language':'en'})['project']['id']
            api('save_provider',{'provider':{'name':'Fixture loopback','kind':'local',
                'base_url':f'http://127.0.0.1:{fixture.server_address[1]}/v1','model':'fixture','context_window':32768}})
            page.reload()
            page.locator('.bookcard').filter(has_text='Quiet workbench').click()
            nav('Mentor')
            idle = count_for(900)
            page.get_by_label('Your question or direction').fill('Return a short note for a synthetic book.')
            page.get_by_label('Connection',exact=True).select_option(label='Fixture loopback · Local')
            page.get_by_role('button',name='Inspect request',exact=True).click()
            d=page.get_by_role('dialog',name='Context inspector',exact=True)
            with page.expect_response(lambda r:urlparse(r.url).path=='/api/get_job'):
                d.get_by_role('button',name='Send request',exact=True).click()
            assert fixture.first.wait(5)
            visible=count_for(1650)
            page.evaluate("window.TEST_ONLY_visibility(true)")
            hidden=count_for(2610)
            t0=time.monotonic()
            with page.expect_response(lambda r:urlparse(r.url).path=='/api/get_job'):
                page.evaluate("window.TEST_ONLY_visibility(false)")
            resumed_ms=round((time.monotonic()-t0)*1000)
            nav('Library')
            offbook=count_for(1810)
            page.locator('.bookcard').filter(has_text='Quiet workbench').click()
            nav('AI jobs')
            expect(page.locator('.job-row').first).to_contain_text('In progress')
            handle=page.locator('#workspace').element_handle()
            page.get_by_role('button',name='Refresh',exact=True).focus()
            fixture.release.set()
            expect(page.locator('.job-row').first).to_contain_text('Proposal ready')
            kept_page=page.evaluate('(n)=>n.isConnected',handle)
            focused=page.get_by_role('button',name='Refresh',exact=True).evaluate('(n)=>n===document.activeElement')
            assert len(fixture.samples)==1
            project=api('open_project',{'id':pid})['project']
            assert len(project['proposals'])==1 and not project['notes']
            result={'idle_900ms':idle,'visible_1650ms':visible,'hidden_2610ms':hidden,
                'off_book_1810ms':offbook,'resumed_ms':resumed_ms,'workbench_node_unchanged_on_completion':kept_page,
                'refresh_stays_focused':focused,'fixture_requests':len(fixture.samples),'outside':external,'page_errors':exceptions}
            browser.close()
            print(json.dumps(result,indent=2))
            if not baseline:
                assert idle==hidden==offbook==0,result
                assert visible>=1 and resumed_ms<1500,result
                assert kept_page and focused and not external and not exceptions,result
    finally:
        if launch.poll() is None:stopped(launch)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,default=HERE)
    parser.add_argument('--baseline',action='store_true')
    opt=parser.parse_args()
    fixture=ThreadingHTTPServer(('127.0.0.1',0),LocalModel)
    fixture.first=Event()
    fixture.release=Event()
    fixture.samples=[]
    worker=Thread(target=fixture.serve_forever,daemon=True)
    worker.start()
    try:
        with tempfile.TemporaryDirectory(prefix='als-idle-ui-') as home:
            run(opt.root,home,fixture,opt.baseline)
    finally:
        fixture.release.set()
        fixture.shutdown()
        fixture.server_close()
        worker.join(timeout=3)

if __name__=='__main__':
    main()

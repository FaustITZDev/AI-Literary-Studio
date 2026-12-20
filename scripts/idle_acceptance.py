from __future__ import annotations

import argparse
import collections
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse


def stat(pid):
    p=Path('/proc')/str(pid)
    raw=(p/'stat').read_text().rsplit(')',1)[1].split()
    ticks=int(raw[11])+int(raw[12])
    rss=int((p/'statm').read_text().split()[1])*os.sysconf('SC_PAGE_SIZE')
    voluntary=0
    for task in (p/'task').iterdir():
        try:
            line=next(x for x in (task/'status').read_text().splitlines() if x.startswith('voluntary_ctxt_switches:'))
            voluntary+=int(line.split()[-1])
        except (OSError,StopIteration):
            pass
    return {'ticks':ticks, 'rss':rss, 'voluntary':voluntary}


def profile_browser(cdp):
    info=cdp.send('SystemInfo.getProcessInfo')['processInfo']
    cpu=sum(p['cpuTime'] for p in info)
    res=0
    for entry in info:
        try:
            res+=stat(entry['id'])['rss']
        except OSError:
            pass
    return cpu,res,len(info)


def run(app,seconds,windows):
    from playwright.sync_api import sync_playwright,expect
    with tempfile.TemporaryDirectory(prefix='studio-idle-qa-') as d, sync_playwright() as pw:
        work=Path(d)
        handoff=work/'address.txt'
        opener=work/'capture-url'
        opener.write_text('#!/bin/sh\nprintf "%s\\n" "$1" > "$ALS_PROBE_URL_FILE"\n',encoding='ascii')
        opener.chmod(0o700)
        env={**os.environ,'BROWSER':str(opener),'ALS_PROBE_URL_FILE':str(handoff),'PYTHONIOENCODING':'utf-8','PYTHONDONTWRITEBYTECODE':'1'}
        browser=pw.chromium.launch(executable_path=os.getenv('ALS_CHROMIUM') or os.getenv('STUDIO_BROWSER'),headless=True,args=['--disable-background-networking','--disable-sync','--no-default-browser-check','--no-first-run'])
        cdp=browser.new_browser_cdp_session()
        worker=subprocess.Popen([sys.executable,str(app),'--browser','--workspace',str(work/'Данные автора')],cwd=work,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            for i in range(125):
                if handoff.is_file() and handoff.stat().st_size>0:
                    break
                if worker.poll() is not None:
                    raise RuntimeError('Workspace did not start.')
                time.sleep(.04)
            url=handoff.read_text('ascii').strip()
            if not url.startswith('http://127.0.0.1:'):
                raise RuntimeError('No private workspace URL from the launch sequence.')
            records=[]; outside=[]; opened=[]
            context=browser.new_context(viewport={'width':1366,'height':768},locale='ru-RU')
            def route(r):
                if urlparse(r.request.url).scheme in ('http','https') and not r.request.url.startswith(url):
                    outside.append(urlparse(r.request.url).netloc);r.abort()
                else:r.continue_()
            context.route('**/*',route)
            context.on('request',lambda r:records.append((time.monotonic(),urlparse(r.url).path)))
            for i in range(windows):
                page=context.new_page();page.goto(url)
                expect(page.get_by_role('button',name='Новая книга',exact=True).first).to_be_visible(timeout=12_000)
                opened.append(page)
            opened[-1].wait_for_timeout(2000)
            start=time.monotonic(); initial=stat(worker.pid); browser_a=profile_browser(cdp)
            opened[-1].wait_for_timeout(int(seconds*1000))
            final=stat(worker.pid); browser_b=profile_browser(cdp); elapsed=time.monotonic()-start
            req=collections.Counter(path for when,path in records if when>=start)
            ticks=os.sysconf('SC_CLK_TCK')
            return {'seconds':round(elapsed,2), 'windows':windows,
                    'startup_heartbeat_requests':sum(path=='/api/shell_here' for when,path in records if when<start),
                    'idle_loopback_requests':dict(sorted(req.items())),
                    'shell_cpu_seconds':round((final['ticks']-initial['ticks'])/ticks,3),
                    'shell_voluntary_context_switch_delta':final['voluntary']-initial['voluntary'],
                    'shell_rss_mib_start_end':[round(x['rss']/1024**2,1) for x in (initial,final)],
                    'browser_cpu_seconds':round(browser_b[0]-browser_a[0],3),
                    'browser_aggregate_rss_mib_start_end':[round(x[1]/1024**2,1) for x in (browser_a,browser_b)],
                    'browser_processes_start_end':[browser_a[2],browser_b[2]],
                    'external_page_requests':len(outside)}
        finally:
            browser.close()
            worker.terminate()
            try:worker.wait(timeout=5)
            except subprocess.TimeoutExpired:worker.kill();worker.wait()


if __name__=='__main__':
    a=argparse.ArgumentParser(description='Linux QA: real Studio launcher and Chromium with a controlled idle viewport.')
    a.add_argument('--app',type=Path,default=Path(__file__).resolve().parents[1]/'app.py')
    a.add_argument('--seconds',type=int,default=65)
    a.add_argument('--windows',type=int,default=2)
    args=a.parse_args()
    print(json.dumps(run(args.app.resolve(),args.seconds,args.windows),sort_keys=True),flush=True)

from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from shell_stress import Running


SIZES=((1280,720),(1920,1080),(2560,1440),(1280,720),(960,600),(853,533),(640,540),(420,650),(1440,820))


def run(app, inspect_baseline=False):
    from playwright.sync_api import sync_playwright,expect
    with tempfile.TemporaryDirectory(prefix='studio-live-window-') as d, sync_playwright() as pw:
        worker=Running(app,Path(d)/'Черновая геометрия')
        browser=pw.chromium.launch(executable_path=os.getenv('ALS_CHROMIUM') or os.getenv('STUDIO_BROWSER'),headless=True,args=['--disable-background-networking','--disable-sync','--no-default-browser-check','--no-first-run'])
        try:
            context=browser.new_context(viewport={'width':1280,'height':720},locale='ru-RU',reduced_motion='reduce')
            foreign=[]; errors=[]
            def route(r):
                if urlparse(r.request.url).scheme in ('http','https') and not r.request.url.startswith(worker.url):
                    foreign.append(urlparse(r.request.url).netloc);r.abort()
                else:r.continue_()
            context.route('**/*',route);page=context.new_page();page.on('pageerror',lambda e: errors.append(str(e)));page.goto(worker.url)
            title='Старый букинистический каталог '+('НепрерывноесловоБезПробелов'*6)
            page.get_by_role('button',name='Новая книга',exact=True).first.click()
            dialog=page.get_by_role('dialog');dialog.get_by_placeholder('Рабочее название книги').fill(title)
            dialog.locator('textarea').fill('После дождя на лестнице осталась записка.')
            dialog.get_by_role('button',name='Создать книгу',exact=True).click()
            page.locator('#write-opening').click()
            editor=page.locator('#manuscript-text');expect(editor).to_be_visible()
            text='У окна осталась записка.\n\n'+('строка'*30)+'\n\nПоследний абзац остаётся на месте.'
            editor.fill(text);expect(page.locator('#save-badge')).to_contain_text('На диске',timeout=8000)
            editor.focus();editor.evaluate('n=>n.setSelectionRange(5,12)')
            sizes=[]
            for w,h in SIZES:
                page.set_viewport_size({'width':w,'height':h})
                page.wait_for_timeout(70)
                state=page.evaluate('''() => {
const root=document.documentElement, el=document.querySelector('#manuscript-text'), r=el.getBoundingClientRect();
const b=document.querySelector('.topbar').getBoundingClientRect();
return {width:innerWidth,height:innerHeight,horizontal_overflow:Math.max(0,root.scrollWidth-innerWidth),editor_width:Math.round(r.width),editor_left:Math.round(r.left),editor_right:Math.round(r.right),focus:document.activeElement===el,selection:[el.selectionStart,el.selectionEnd],topbar_width:Math.round(b.width)}; }''')
                sizes.append(state)
                expect(editor).to_have_value(text)
                if not inspect_baseline:
                    assert state['horizontal_overflow']<=1 and state['editor_left']>=-1 and state['editor_right']<=w+1 and state['editor_width']>=230,state
                    assert state['focus'] and state['selection']==[5,12],state
            page.keyboard.press('Control+k');expect(page.get_by_role('dialog')).to_be_visible()
            for w,h in ((1920,1080),(440,620),(1380,760)):
                page.set_viewport_size({'width':w,'height':h})
                rect=page.get_by_role('dialog').bounding_box()
                if not inspect_baseline:
                    assert rect and rect['x']>=-1 and rect['x']+rect['width']<=w+1,rect
            page.keyboard.press('Escape');expect(editor).to_have_value(text)
            assert not foreign and not errors,(foreign,errors)
            return sizes
        finally:
            browser.close();worker.stop()


if __name__=='__main__':
    a=argparse.ArgumentParser(description='Exercise live maximized/narrow/restored viewport sizes, not native window buttons.')
    a.add_argument('--app',type=Path,default=Path(__file__).resolve().parents[1]/'app.py')
    a.add_argument('--inspect-baseline',action='store_true')
    x=a.parse_args();print(json.dumps(run(x.app.resolve(),x.inspect_baseline),ensure_ascii=False),flush=True)
    if not x.inspect_baseline:
        print('PASS: controlled live Chromium maximize-size and restore-size transitions; no horizontal clipping, editor selection/focus and draft retained; command dialog remains in frame; no external page requests. Native window controls were not exercised.')

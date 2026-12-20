import argparse
import json
import os
from pathlib import Path
import tempfile
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright
from ux_interaction_stress import HERE, start

SIZES = [
    ('1440p-ultrawide',3440,1440), ('4k',3840,2160), ('maximized',1920,1080),
    ('small-laptop',1366,768), ('mid',1024,768), ('short',800,600),
    ('125-percent',1093,614), ('150-percent',853,533),
    ('200-percent',640,400), ('short-pane',800,350), ('narrow',390,600),
    ('narrow-short',320,400), ('maximize-again',1920,1080),
]

MEASURE = """() => {
  const box=e=>e.getBoundingClientRect();
  const visible=e=>e.getClientRects().length&&getComputedStyle(e).visibility==='visible';
  const big=(e,rect)=>rect.width>2&&rect.left>=-1&&rect.right<=innerWidth+1;
  const poor=[];
  const dialog=[...document.querySelectorAll('dialog[open]')].at(-1);
  const scope=dialog||document.querySelector('#workspace');
  if (document.documentElement.scrollWidth>innerWidth+1) poor.push('document width '+document.documentElement.scrollWidth);
  for (const e of document.querySelectorAll('.topbar .locale button,.topbar .mobile-nav,.topbar .command-launcher')) {
    if (visible(e)&&!big(e,box(e))) poor.push('topbar '+e.getAttribute('aria-label'));
  }
  for(const e of scope.querySelectorAll('.btn,.icon-btn,.file-input,input[type=text],textarea,.select')) {
    if(!visible(e)|| e.closest('.board,.flow,.tablewrap,.structure-outline,.editor-outline,.context-grid')) continue;
    const r=box(e);
    if(!big(e,r)) poor.push('clipped '+(e.getAttribute('aria-label')||e.value||e.textContent).trim().slice(0,55));
  }
  if(dialog) {
    const r=box(dialog),foot=dialog.querySelector('.dialog-foot'),head=dialog.querySelector('.dialog-head'),close=head?.querySelector('.icon-btn');
    if(r.top<0||r.bottom>innerHeight+1||r.width>innerWidth+1) poor.push('dialog viewport');
    if(foot&&head&&box(foot).top<box(head).bottom-2) poor.push('dialog header/footer overlap');
    if(foot&&box(foot).bottom>innerHeight+1) poor.push('unreachable dialog footer');
    if(close) {
      const c=box(close);
      if(c.top>=0&&c.bottom<=innerHeight+1&&!close.contains(document.elementFromPoint(c.x+c.width/2,c.y+c.height/2)))
        poor.push('occluded dialog close');
    }
  }
  return poor;
}"""


def run(url, capture=None, baseline=False):
    failures, external, exceptions = [], [], []
    passes = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('ALS_CHROMIUM'),args=['--disable-background-networking'])
        page = browser.new_page(viewport={'width': 1366,'height':768})
        page.set_default_timeout(12000)
        page.on('pageerror',lambda e: exceptions.append(str(e)))

        def filter_requests(route):
            dst=route.request.url
            if urlparse(dst).scheme in {'http','https'} and not dst.startswith(url):
                external.append(dst)
                route.abort()
            else:
                route.continue_()
        page.route('**/*',filter_requests)

        def save_capture(view, size):
            if capture:
                capture.mkdir(parents=True,exist_ok=True)
                page.screenshot(path=capture/f'{view}-{size}.png')

        def measure(view, picture=()):
            nonlocal passes
            initial = page.locator('#workspace').element_handle()
            for label,w,h in SIZES:
                page.set_viewport_size({'width':w,'height':h})
                page.evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
                issues=page.evaluate(MEASURE)
                passes += 1
                if label=='4k':
                    gap=page.evaluate("Math.round(document.querySelector('#workspace').getBoundingClientRect().left-document.querySelector('.sidebar').getBoundingClientRect().right)")
                    if gap>120:
                        issues.append(f'content separated from navigation by {gap}px')
                if issues:
                    failures.append([view,label,issues])
                if label in picture:
                    save_capture(view,label)
            if not page.evaluate('(e)=>e.isConnected', initial):
                failures.append([view,'identity',['workspace replaced during resize']])

        def button(name,scope=None):
            return (scope or page).get_by_role('button',name=name,exact=True).first

        def nav(name):
            nav_btn=button(name,page.locator('.sidebar'))
            nav_btn.click()
            expect(nav_btn).to_have_attribute('aria-current','page')

        page.goto(url)
        expect(page.get_by_role('heading',name='Моя библиотека',exact=True)).to_be_visible()
        button('Учебная книга').click()
        d=page.get_by_role('dialog',name='Создать учебную книгу?',exact=True)
        button('Создать',d).click()
        expect(page.get_by_role('heading',name='Атлас отливов',exact=True)).to_be_visible()
        nav('План книги')
        measure('plan-ru',('4k','maximized'))
        nav('Библиотека')
        measure('library-ru',('maximized','200-percent'))
        book=page.locator('.bookcard').filter(has_text='Атлас отливов').first
        book.click()
        page.locator('#write-opening').click()
        editor=page.get_by_label('Текст рукописи',exact=True)
        expect(editor).to_be_focused()
        editor.evaluate('(e)=>e.setSelectionRange(2,8)')
        identity=editor.element_handle()
        measure('editor-ru',('maximized','200-percent','narrow-short'))
        assert editor.evaluate('(e)=>[e.selectionStart,e.selectionEnd]') == [2,8]
        assert page.evaluate('(e)=>e===document.activeElement',identity)
        page.set_viewport_size({'width':390,'height':490})
        button('Меню').click()
        expect(page.locator('#workspace')).to_have_js_property('inert',True)
        page.set_viewport_size({'width':1920,'height':1080})
        expect(page.locator('#workspace')).to_have_js_property('inert',False)
        page.set_viewport_size({'width':390,'height':490})
        expect(button('Меню')).to_have_attribute('aria-expanded','false')
        page.set_viewport_size({'width':1920,'height':1080})
        button('Читать').click()
        measure('reader-ru',('200-percent',))
        button('Студия',page.locator('.mode-box')).click()
        nav('Оркестратор')
        measure('orchestrator-ru',('maximized','200-percent'))
        page.get_by_label('Задача для роли',exact=True).fill('Проверьте, где находится письмо. Не меняйте рукопись.')
        button('Проверить контекст').click()
        d=page.get_by_role('dialog',name='Инспектор контекста',exact=True)
        expect(d).to_be_visible()
        measure('context-ru',('short-pane','200-percent'))
        page.set_viewport_size({'width':640,'height':400})
        d.get_by_role('button',name='Показать пример',exact=True).click()
        d=page.get_by_role('dialog',name='Сравнение правок',exact=True)
        expect(d).to_be_visible()
        measure('proposal-ru',('short-pane',))
        page.keyboard.press('Escape')
        nav('Навыки ИИ')
        measure('skills-ru',('maximized','200-percent'))
        button('Новый навык').click()
        d=page.get_by_role('dialog',name='Новый навык письма',exact=True)
        expect(d).to_be_visible()
        measure('skill-modal-ru',('short-pane','200-percent'))
        page.keyboard.press('Escape')
        nav('Подключения')
        measure('connections-ru',('maximized','200-percent'))
        button('Добавить подключение').click()
        d=page.get_by_role('dialog').last
        expect(d).to_be_visible()
        measure('provider-modal-ru',('short-pane',))
        page.keyboard.press('Escape')
        button('English').click()
        expect(page.locator('html')).to_have_attribute('lang','en')
        measure('connections-en')
        nav('AI skills')
        measure('skills-en')
        nav('Library')
        measure('library-en')
        browser.close()
    print(json.dumps({'measurements':passes,'failures':failures,'outside_requests':external,'page_errors':exceptions},ensure_ascii=False,indent=2))
    if not baseline:
        assert not failures and not external and not exceptions, 'See measurements above'


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',default=HERE,type=Path)
    parser.add_argument('--capture',type=Path)
    parser.add_argument('--baseline',action='store_true')
    cfg=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='als-live-layout-') as home:
        server,url=start(cfg.root,home)
        try:
            run(url,cfg.capture,cfg.baseline)
        finally:
            server.terminate()
            server.wait(timeout=20)


if __name__=='__main__':
    main()

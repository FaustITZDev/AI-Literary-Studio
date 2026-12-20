import argparse,contextlib,os,re,shutil,subprocess,sys,tempfile,zipfile
from pathlib import Path
from urllib.parse import urlparse
ROOT=Path(__file__).resolve().parents[1]
def run(capture=None):
    from playwright.sync_api import sync_playwright,expect
    with tempfile.TemporaryDirectory(prefix='studio-browser-qa-') as tmp,sync_playwright() as pw:
        worker=subprocess.Popen([sys.executable,str(ROOT/'app.py'),'--no-browser'],cwd=tmp,env={**os.environ,'AI_LITERARY_STUDIO_HOME':str(Path(tmp)/'sandbox-book'),'PYTHONIOENCODING':'utf-8'},stdout=subprocess.PIPE,encoding='utf-8')
        try:
            url=worker.stdout.readline().strip()
            if not url.startswith('http://127.0.0.1:'):raise RuntimeError('Entry did not start.')
            browser=pw.chromium.launch(executable_path=os.getenv('STUDIO_BROWSER') or os.getenv('ALS_CHROMIUM'),headless=True,args=['--disable-background-networking','--disable-sync','--no-default-browser-check','--no-first-run'])
            try:
                c=browser.new_context(viewport={'width':1400,'height':920},locale='ru-RU',accept_downloads=True);p=c.new_page();err=[];outside=[];p.set_default_timeout(10000);p.on('pageerror',lambda e:err.append(str(e)))
                def route(r):
                    if urlparse(r.request.url).scheme in ('http','https') and not r.request.url.startswith(url):outside.append(urlparse(r.request.url).netloc);r.abort()
                    else:r.continue_()
                c.route('**/*',route);p.goto(url);btn=lambda n:p.get_by_role('button',name=n,exact=True)
                def shot(n):
                    if capture:
                        out=Path(capture);out.mkdir(parents=True,exist_ok=True);p.screenshot(path=out/n)
                new=btn('Новая книга').first;expect(new).to_be_visible(timeout=14000);shot('library-ru.png');new.click();d=p.get_by_role('dialog');d.get_by_placeholder('Рабочее название книги').fill('Архив зимы');d.locator('textarea').fill('Библиотекарь замечает дату, которой не было в календаре.');d.get_by_role('button',name='Создать книгу',exact=True).click()
                expect(p.get_by_role('heading',name='Архив зимы').first).to_be_visible();shot('book-plan-ru.png');p.locator('#write-opening').click()
                ed=p.locator('#manuscript-text');expect(ed).to_be_visible();text='На перроне пахло мокрой краской.\n\n«Ёлки», — шепнул Илья.';ed.fill(text);expect(p.locator('#save-badge')).to_contain_text('На диске',timeout=8000);shot('manuscript-ru.png')
                btn('Экспорт').click();d=p.get_by_role('dialog');d.get_by_label('Формат файла').select_option('pdf')
                with p.expect_download() as job:d.get_by_role('button',name='Скачать файл',exact=True).click()
                out=Path(tmp)/'print.pdf';job.value.save_as(out);assert out.read_bytes().startswith(b'%PDF')
                if shutil.which('pdftotext'):assert 'шепнул Илья' in subprocess.check_output(['pdftotext','-enc','UTF-8',str(out),'-']).decode()
                btn('English').click();expect(btn('Library')).to_be_visible();expect(ed).to_have_value(text);btn('Library').click();p.get_by_role('button',name=re.compile('Архив зимы')).first.click();p.locator('#write-opening').click();expect(ed).to_have_value(text)
                btn('Scene board').click();expect(p.locator('main')).to_contain_text(re.compile('scene|board',re.I));btn('Story bible').click();expect(p.locator('main')).to_contain_text(re.compile('canon|story',re.I));btn('Studio').click();btn('Orchestrator').click();expect(p.locator('main')).to_contain_text(re.compile('context|model|pipeline',re.I));shot('studio-en.png')
                btn('AI skills').click();expect(p.locator('main')).to_contain_text(re.compile('skill',re.I));btn('Versions').click();expect(p.locator('main')).to_contain_text(re.compile('snapshot|version|branch',re.I));btn('Connections').click();expect(p.locator('main')).to_contain_text(re.compile('provider|connection|endpoint',re.I));p.reload();expect(btn('Library')).to_be_visible()
                page_api=lambda act,data=None:p.evaluate('''([action,body])=>fetch('/api/'+action,{method:'POST',headers:{'X-Studio-Session':document.querySelector('meta[name=studio-session]').content,'Content-Type':'application/json'},body:JSON.stringify(body||{})}).then(r=>r.json())''',[act,data])
                original=next(x for x in page_api('bootstrap')['projects'] if x['title']=='Архив зимы')
                btn('Library').first.click();p.get_by_role('button',name=re.compile('Архив зимы')).first.click()
                p.get_by_role('button',name=re.compile('back up',re.I)).first.click();d=p.get_by_role('dialog');
                with p.expect_download() as job:d.get_by_role('button',name='Download backup',exact=True).click()
                backup=Path(tmp)/'book-backup.zip';job.value.save_as(backup)
                with zipfile.ZipFile(backup) as z:assert 'book/project.json' in z.namelist() and z.testzip() is None
                btn('Library').first.click();p.get_by_role('button',name=re.compile('import.*backup',re.I)).first.click()
                d=p.get_by_role('dialog');d.locator('input[type=file]').set_input_files(backup)
                d.get_by_role('button',name='Import as a new book',exact=True).click();expect(d).not_to_be_visible()
                ids=[x['id'] for x in page_api('bootstrap')['projects'] if x['title']=='Архив зимы'];assert len(ids)==2 and original['id'] in ids
                p.locator('#write-opening').click();expect(ed).to_have_value(text)
                assert not err,err;assert not outside,outside;print('PASS: RU plan → Cyrillic autosave → PDF readback → EN reopen → board/bible/studio/skills/history/providers → project ZIP backup/import as a separate book. No outside page requests or JS errors.')
            finally:browser.close()
        finally:
            worker.terminate()
            try:worker.wait(timeout=8)
            except subprocess.TimeoutExpired:worker.kill();worker.wait()
if __name__=='__main__':
    a=argparse.ArgumentParser(description='Optional Playwright test through the actual app.py UI. Synthetic data, no model server/keys.');a.add_argument('--capture');run(a.parse_args().capture)

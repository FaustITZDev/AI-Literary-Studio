import argparse
import json
import os
from pathlib import Path
import struct
import tempfile
from urllib.parse import urlparse
import zipfile
import zlib

from playwright.sync_api import expect, sync_playwright
from ux_interaction_stress import HERE, start

TITLES = [
    ('Ветер над картами', 'Марина Коваль', 'Соленые волны скрывают отметку на карте.'),
    ('A Clockwork Archive', 'Irina Vale', 'A letter from a vanished museum.'),
    ('Звёзды без имён', 'Аврора Лейн', 'Космос ждёт картографов.'),
    ('The Forest Between', 'Elena Birch', 'A mountain garden beyond the forest.'),
    ('На краю рассвета', 'Ким Север', 'Последний поезд вернулся пустым.'),
    ('Paper Houses', 'Sasha Moss', 'A city of impossibly small rooms.'),
]
PREVIOUS='Неназванная пристань'
TARGET='Ключ над водой / Key above water'
SECRET='ДЕТАЛЬ-БУДУЩЕГО-ТУМАН-СЕКРЕТ'
MANUSCRIPT='Ирина положила латунный ключ в жестяную коробку. Она запомнила три деления на крышке.'
SKILL='Условие «Латунная деталь»'
SKILL_TEXT='Проверь, у кого латунный ключ в начале сцены, и не исправляй неподтверждённое.'
OUTSIDE={"http","https"}

def synthetic_png(w=24,h=36):
    def chunk(key,data):
        return struct.pack('>I',len(data)) + key + data + struct.pack('>I',zlib.crc32(key+data)&0xffffffff)
    rows = b''.join(b'\0'+b''.join(bytes(((10+y*5)%256,(42+x*7)%256,94)) for x in range(w)) for y in range(h))
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))
            +chunk(b'IDAT',zlib.compress(rows))+chunk(b'IEND',b''))

INVENTORY = """() => [...document.querySelectorAll('h1,h2,h3,button,summary,[aria-label],input[placeholder],textarea[placeholder],option')].filter(e => (e.tagName==='OPTION'||e.getClientRects().length)&&!e.closest('[hidden]')).map(e=>[e.tagName,e.getAttribute('aria-label')||e.getAttribute('placeholder')||e.textContent.trim()]).filter(e=>e[1]).slice(0,350)"""

def run(url, artifacts):
    hit, pages, all_errors, outside = {}, {}, [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('ALS_CHROMIUM'),args=['--disable-background-networking'])
        page = browser.new_page(viewport={'width':1366,'height':768},accept_downloads=True)
        page.set_default_timeout(12000)
        page.on('pageerror',lambda e: all_errors.append(str(e)))
        events=[]
        page.on('request',lambda r: events.append(urlparse(r.url).path))

        def filter_requests(route):
            uri=route.request.url
            if urlparse(uri).scheme in OUTSIDE and not uri.startswith(url):
                outside.append(uri)
                route.abort()
            else:
                route.continue_()
        page.route('**/*',filter_requests)

        def data(action, body):
            return page.evaluate("""async ({action,body})=>{
                let r=await fetch('/api/'+action,{method:'POST',
                  headers:{'Content-Type':'application/json','X-Studio-Session':document.querySelector('meta[name=studio-session]').content,'Accept-Language':'en'},
                  body:JSON.stringify(body)});
                const x=await r.json();if(!r.ok||x.error)throw Error(JSON.stringify(x));return x;
              }""", {'action':action,'body':body})

        def button(name,scope=None):
            return (scope or page).get_by_role('button',name=name,exact=True).first

        def nav(name):
            item=button(name,page.locator('.sidebar'))
            item.click()
            expect(item).to_have_attribute('aria-current','page')

        def modal(name):
            d=page.get_by_role('dialog',name=name,exact=True)
            expect(d).to_be_visible()
            return d

        def locale(code):
            button('Русский' if code=='ru' else 'English').click()
            expect(page.locator('html')).to_have_attribute('lang',code)
            expect(page.locator('#skip')).to_have_text('К содержанию' if code=='ru' else 'Skip to content')

        def book(title):
            return page.locator('.bookcard').filter(has_text=title).first

        def capture(name):
            if artifacts:
                artifacts.mkdir(parents=True,exist_ok=True)
                page.screenshot(path=artifacts/(name+'.png'))

        def open_shelf():
            nav('Библиотека')
            expect(page.get_by_role('heading',name='Моя библиотека',exact=True)).to_be_visible()

        page.goto(url)
        expect(page.get_by_role('heading',name='Моя библиотека',exact=True)).to_be_visible()
        nav('Навыки ИИ')
        button('Новый навык').click()
        d=modal('Новый навык письма')
        expect(d.get_by_label('Где хранится')).to_have_value('library')
        d.get_by_label('Название',exact=True).fill('Проба библиотеки')
        d.get_by_label('Инструкция для модели',exact=True).fill('Отмечай несогласованные имена.')
        button('Сохранить',d).click()
        expect(page.get_by_role('heading',name='Проба библиотеки',exact=True)).to_be_visible()
        hit['global_skill_without_book']=True
        models=[]
        for title,author,premise in TITLES:
            data('create_project',{'title':title,'idea':premise,'author':author,'language':'ru'})
            projects=data('bootstrap',{})['projects']
            item=next(x for x in projects if x['title']==title)
            p=data('open_project',{'id':item['id']})['project']
            p=data('save_project',{'project':{'id':p['id'],'revision':p['revision'],'author':author}})['project']
            models.append(p)

        target=models[0]
        pid=target['id']
        first=target['scenes'][0]['id']
        one=data('save_scene',{'project_id':pid,'scene_id':first,'text':MANUSCRIPT,'title':PREVIOUS,'status':'draft'})
        target=data('add_scene',{'project_id':pid,'title':TARGET,'volume':'2','chapter':'1'})['project']
        current=target['scenes'][-1]['id']
        data('save_scene',{'project_id':pid,'scene_id':current,'text':'На рассвете Ирина вернулась за ключом.','status':'draft'})
        target=data('add_scene',{'project_id':pid,'title':'Будущая сцена','volume':'2','chapter':'2'})['project']
        data('save_scene',{'project_id':pid,'scene_id':target['scenes'][-1]['id'],'text':SECRET,'status':'draft'})
        target=data('open_project',{'id':pid})['project']
        data('save_preferences',{'resume':{'project_id':pid,'scene_id':current}})
        data('save_project',{'project':{'id':pid,'revision':target['revision'],'canon':[
            {'title':'Материал ключа','body':'Ключ сделан из латуни и хранится в жестяной коробке.',
             'kind':'fact','status':'approved','scene_id':first},
        ]}})
        page.reload()
        expect(page.locator('.cover-shelf .bookcard')).to_have_count(len(TITLES))
        expect(page.locator('.cover-face .cover-motif')).to_have_count(len(TITLES))
        assert not any(a=='/api/get_cover' for a in events), 'generated cover requested bytes'
        color = book(TITLES[0][0]).locator('.cover-face').evaluate("(e)=>e.style.getPropertyValue('--binding')")
        page.get_by_label('Сортировка книг').select_option('title')
        page.get_by_label('Поиск по библиотеке').fill('Коваль')
        expect(page.locator('.cover-shelf .bookcard')).to_have_count(1)
        expect(book(TITLES[0][0])).to_be_visible()
        page.get_by_label('Поиск по библиотеке').fill('')
        expect(page.locator('.cover-shelf .bookcard')).to_have_count(len(TITLES))
        assert book(TITLES[0][0]).locator('.cover-face').evaluate("(e)=>e.style.getPropertyValue('--binding')")==color
        capture('shelf-ru')
        hit['stable_generated_cover_and_author_filter']=True

        edit=button('Обложка: '+TITLES[0][0])
        edit.focus()
        page.keyboard.press('Enter')
        d=modal('Обложка книги')
        f=d.get_by_label('Файл обложки')
        f.set_input_files({'name':'test.svg','mimeType':'image/svg+xml','buffer':b'<svg/>'})
        button('Загрузить обложку',d).click()
        expect(d.get_by_role('alert')).to_contain_text('Поддерживаются только файлы PNG и JPEG.')
        f.set_input_files({'name':'book-art.png','mimeType':'image/png','buffer':synthetic_png()})
        button('Загрузить обложку',d).click()
        expect(d).to_have_count(0)
        expect(book(TITLES[0][0]).locator('.cover-face.has-upload img')).to_have_js_property('naturalWidth',24)
        page.reload()
        expect(book(TITLES[0][0]).locator('.cover-face.has-upload img')).to_have_js_property('naturalHeight',36)
        hit['local_cover_svg_rejected_png_persists']=True
        capture('shelf-assigned-ru')

        book(TITLES[0][0]).click()
        expect(page.get_by_role('heading',name=TITLES[0][0],exact=True)).to_be_visible()
        nav('Навыки ИИ')
        button('Связная книга').click()
        d=modal('Связная книга')
        button('Включить для книги',d).click()
        expect(d).to_have_count(0)
        assert data('open_project',{'id':pid})['project']['skill_presets']==['long-book']
        assert not data('open_project',{'id':models[1]['id']})['project']['skill_presets']
        button('Связная книга').click()
        d=modal('Связная книга')
        button('Отключить набор',d).click()
        expect(d).to_have_count(0)
        assert not data('open_project',{'id':pid})['project']['skill_presets']
        button('Начать с образца').click()
        d=modal('Новый навык письма')
        expect(d.get_by_label('Инструкция для модели')).to_have_value(
            'Проверь, у кого остался ключ в конце предыдущей сцены и кто открывает дверь в этой.\n\nЕсли ключ перешёл из рук в руки, найди строчку, где это произошло.\n\nЕсли такой строки нет, спроси меня, как ключ попал к герою. Сцену оставь без изменений.')
        d.get_by_label('Название',exact=True).fill(SKILL)
        d.get_by_label('Инструкция для модели').fill(SKILL_TEXT)
        d.get_by_label('Область действия').select_option('scene')
        d.get_by_label('Сцена',exact=True).select_option(current)
        button('Сохранить',d).click()
        expect(page.get_by_role('heading',name=SKILL,exact=True)).to_be_visible()
        hit['scoped_template_and_book_preset']=True
        pages['skills-ru']=page.evaluate(INVENTORY)
        capture('skills-ru')

        locale('en')
        pages['skills-en']=page.evaluate(INVENTORY)
        expect(page.get_by_role('heading',name='Skill catalog',exact=True)).to_be_visible()
        expect(page.get_by_role('heading',name=SKILL,exact=True)).to_be_visible()
        expect(page.get_by_role('heading',name='Subtext in dialogue',exact=True)).to_be_visible()
        expect(page.get_by_role('heading',name='Подтекст в диалоге',exact=True)).to_have_count(0)
        capture('skills-en')
        card=page.locator('.skill-card').filter(has_text=SKILL)
        button('Edit',card).click()
        d=modal('Edit skill')
        expect(d.get_by_label('Instruction for the model')).to_have_value(SKILL_TEXT)
        page.keyboard.press('Escape')

        locale('ru')
        expect(page.get_by_role('heading',name='Каталог навыков',exact=True)).to_be_visible()
        button('Студия',page.locator('.mode-box')).click()
        nav('Оркестратор')
        page.get_by_label('Роль',exact=True).select_option('writer')
        page.get_by_label('Сцена',exact=True).select_option(current)
        page.get_by_label('Задача для роли').fill('Продолжи историю о латунном ключе, не раскрывая будущие события.')
        button('Память книги').click()
        d=modal('Материалы памяти')
        expect(d).to_contain_text(PREVIOUS)
        page.keyboard.press('Escape')
        button('Проверить контекст').click()
        d=modal('Инспектор контекста')
        expect(d).to_contain_text('Память книги')
        d.get_by_text('Состав контекста',exact=False).first.click()
        expect(d).to_contain_text(SKILL)
        d.get_by_text('Точный текст для модели',exact=True).click()
        visible=d.locator('pre').last
        expect(visible).to_contain_text(MANUSCRIPT)
        expect(visible).to_contain_text(SKILL_TEXT)
        expect(visible).not_to_contain_text(SECRET)
        expect(d.get_by_text(TARGET,exact=True).first).to_be_visible()
        pages['context-ru']=page.evaluate(INVENTORY)
        page.keyboard.press('Escape')
        locale('en')
        expect(page.get_by_label('Task for this role')).to_have_value(
            'Продолжи историю о латунном ключе, не раскрывая будущие события.')
        button('Inspect request').click()
        d=modal('Context inspector')
        expect(d).to_contain_text('Book memory')
        expect(d).not_to_contain_text('Память книги')
        d.get_by_text('Exact text sent to the model',exact=True).click()
        expect(d.locator('pre').last).to_contain_text(SKILL_TEXT)
        expect(d.locator('pre').last).not_to_contain_text(SECRET)
        pages['context-en']=page.evaluate(INVENTORY)
        page.keyboard.press('Escape')
        hit['exact_prior_memory_and_localized_chrome']=True

        nav('Connections')
        button('Add connection').click()
        d=page.get_by_role('dialog').last
        expect(d.get_by_label('Adapter')).to_have_value('local')
        expect(d.get_by_label('Adapter').locator('option[value=custom]')).to_have_text('Custom HTTPS (OpenAI-compatible)')
        pages['connections-en']=page.evaluate(INVENTORY)
        page.keyboard.press('Escape')
        locale('ru')
        button('Добавить подключение').click()
        d=page.get_by_role('dialog').last
        expect(d.get_by_label('Адаптер').locator('option[value=custom]')).to_have_text('Другой HTTPS API (совместимый с OpenAI)')
        pages['connections-ru']=page.evaluate(INVENTORY)
        page.keyboard.press('Escape')

        nav('План книги')
        button('Экспорт',page.locator('.sidebar')).click()
        d=modal('Экспорт рукописи')
        cover=d.get_by_label('Добавить обложку в файл')
        expect(cover).to_be_checked()
        d.get_by_label('Формат файла').select_option('pdf')
        expect(cover).to_be_hidden()
        d.get_by_label('Формат файла').select_option('epub')
        expect(cover).to_be_visible()
        with page.expect_download() as downloading:
            button('Скачать файл',d).click()
        with zipfile.ZipFile(downloading.value.path()) as z:
            assert any(n.endswith('/cover.png') for n in z.namelist()),z.namelist()
        button('Экспорт',page.locator('.sidebar')).click()
        d=modal('Экспорт рукописи')
        d.get_by_label('Добавить обложку в файл').uncheck()
        with page.expect_download() as downloading:
            button('Скачать файл',d).click()
        with zipfile.ZipFile(downloading.value.path()) as z:
            assert not any(n.endswith('/cover.png') for n in z.namelist()),z.namelist()
        hit['cover_export_control']=True

        open_shelf()
        edit=button('Обложка: '+TITLES[0][0])
        edit.focus()
        page.keyboard.press('Enter')
        d=modal('Обложка книги')
        button('Вернуть стандартную',d).click()
        confirmation=modal('Убрать свою обложку?')
        button('Убрать обложку',confirmation).click()
        expect(d).to_have_count(0)
        expect(book(TITLES[0][0]).locator('.cover-face.has-upload')).to_have_count(0)
        assert book(TITLES[0][0]).locator('.cover-face').evaluate("(e)=>e.style.getPropertyValue('--binding')")==color
        hit['generated_cover_restored']=True
        pages['library-ru']=page.evaluate(INVENTORY)
        locale('en')
        expect(page.get_by_role('heading',name='My library',exact=True)).to_be_visible()
        book(TITLES[0][0]).click()
        nav('Manuscript')
        scene_text=page.get_by_label('Manuscript text',exact=True).input_value()
        locale('ru')
        russian_editor=page.get_by_label('Текст рукописи',exact=True)
        expect(russian_editor).to_have_value(scene_text)
        russian_editor.fill(scene_text + '\n\nРабочая помета.')
        saved=page.evaluate("""() => {
          const event=new KeyboardEvent('keydown',{key:'ы',code:'KeyS',ctrlKey:true,bubbles:true,cancelable:true});
          document.activeElement.dispatchEvent(event);
          return event.defaultPrevented;
        }""")
        assert saved, 'Ctrl+S did not fire with a Russian keyboard key'
        expect(page.locator('#save-badge')).to_have_text('На диске')
        scene_text=russian_editor.input_value()
        pages['editor-ru']=page.evaluate(INVENTORY)
        locale('en')
        expect(page.get_by_label('Manuscript text',exact=True)).to_have_value(scene_text)
        pages['editor-en']=page.evaluate(INVENTORY)
        capture('editor-en')
        hit['round_trip_locale_does_not_touch_manuscript']=True

        assert not outside,outside
        assert not all_errors,all_errors
        browser.close()
    if artifacts:
        (artifacts/'locale-inventory.json').write_text(json.dumps(pages,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'checks':hit,'inventory_items':{k:len(v) for k,v in pages.items()},'outside':outside,'errors':all_errors},ensure_ascii=False,indent=2))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--capture',type=Path)
    opt=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='als-stable-features-') as home:
        server,url=start(HERE,home)
        try:
            run(url,opt.capture)
        finally:
            server.terminate()
            server.wait(timeout=20)

if __name__=='__main__':
    main()

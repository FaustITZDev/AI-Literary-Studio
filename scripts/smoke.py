import base64,contextlib,io,json,os,struct,tempfile,threading,zipfile,zlib
from http.client import HTTPConnection
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree as ET
def run():
    from app import StudioServer, VERSION
    with tempfile.TemporaryDirectory(prefix='literary-studio-qa-') as d:
        old=os.environ.get('AI_LITERARY_STUDIO_HOME');os.environ['AI_LITERARY_STUDIO_HOME']=d
        try:
            with StudioServer() as server:
                th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
                try:
                    def req(method,path,b=None,h=None):
                        with contextlib.closing(HTTPConnection(*server.server_address,timeout=25)) as c:
                            c.request(method,path,b,h or {});r=c.getresponse();v=r.read()
                            if r.status!=200:raise RuntimeError('Smoke: '+path+' returned '+str(r.status))
                            return v
                    class Token(HTMLParser):
                        value=None
                        def handle_starttag(self,tag,attrs):
                            a=dict(attrs)
                            if tag=='meta' and a.get('name')=='studio-session':self.value=a.get('content')
                    t=Token();t.feed(req('GET','/').decode('utf-8'));assert t.value==server.session
                    for n in ('app.js','studio.js','tools.js','i18n.js','styles.css','cover.svg','workspace.js','workspace.css','controller.js','workbench.js','workbench.css','shell.js','quill.svg','faustitzdev.png','library.js','connections.js','manuscript.js','edition.css'):assert req('GET','/'+n)
                    def api(a,**o):return json.loads(req('POST','/api/'+a,json.dumps(o).encode(),{'Content-Type':'application/json','Origin':server.origin,'X-Studio-Session':t.value,'Accept-Language':'en'}))
                    base=api('bootstrap');assert not base['projects'] and any(p['id']=='demo' for p in base['providers'])
                    p=api('create_project',title='Тест: winter proof',idea='A day missing from a diary.',language='ru')['project'];pid=p['id'];sid=p['scenes'][0]['id'];original='Ещё один лист.\n\nThe paper kept a trace of blue.'
                    api('save_scene',project_id=pid,scene_id=sid,title='Окно',text=original,status='draft');assert api('open_project',id=pid)['project']['scenes'][0]['text']==original
                    x=api('generate',project_id=pid,scene_id=sid,provider_id='demo',role='writer',task='Draft a different opening.')['proposal'];assert x['id'];assert api('open_project',id=pid)['project']['scenes'][0]['text']==original
                    assert len(api('add_scene',project_id=pid,title='Другой берег',chapter='I',volume='2')['project']['scenes'])==2
                    def chunk(tag, payload):
                        return struct.pack('>I',len(payload))+tag+payload+struct.pack('>I',zlib.crc32(tag+payload)&0xffffffff)
                    art=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',12,18,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\x00'+bytes((41,66,95))*12)*18))+chunk(b'IEND',b'')
                    cover=api('save_cover',project_id=pid,filename='Синяя обложка.png',mime='image/png',content_b64=base64.b64encode(art).decode('ascii'))['cover']
                    assert cover['kind']=='custom' and base64.b64decode(api('get_cover',project_id=pid)['content_b64'])==art
                    for f in ('epub','fb2','docx','pdf','md','txt','bundle'):
                        o=api('export_project',project_id=pid,format=f);v=req('GET',o['download_url'],h={'X-Studio-Session':t.value});assert len(v)==o['size'] and o['cover_included']==(f in ('epub','fb2','docx'))
                        if f=='pdf':assert v.startswith(b'%PDF-') and b'/ToUnicode' in v
                        elif f in ('txt','md'):assert original in v.decode()
                        elif f=='fb2':
                            root=ET.fromstring(v);assert 'Ещё один лист.' in ''.join(root.itertext());assert base64.b64decode(root.find('{http://www.gribuser.ru/xml/fictionbook/2.0}binary').text)==art
                        else:
                            with zipfile.ZipFile(io.BytesIO(v)) as z:
                                assert z.testzip() is None
                                if f=='epub':assert z.read('EPUB/cover.png')==art
                                if f=='docx':assert z.read('word/media/cover.png')==art
                    o=api('backup_project',project_id=pid);z=req('GET',o['download_url'],h={'X-Studio-Session':t.value})
                    restored=json.loads(req('POST','/api/restore_project',z,{'Content-Type':'application/zip','Origin':server.origin,'X-Studio-Session':t.value}))['project'];assert restored['id']!=pid and restored['scenes'][0]['text']==original
                    assert base64.b64decode(api('get_cover',project_id=restored['id'])['content_b64'])==art
                    assert api('export_project',project_id=pid,format='epub',include_cover=False)['cover_included'] is False
                    status=api('shell_status');assert status['version']==VERSION and d not in json.dumps(status['diagnostics'])
                    assert any('Ещё один лист.' in f.read_text('utf-8') for f in (Path(d)/'projects').rglob('*.md'))
                finally:server.shutdown();th.join()
        finally:
            if old is None:os.environ.pop('AI_LITERARY_STUDIO_HOME',None)
            else:os.environ['AI_LITERARY_STUDIO_HOME']=old

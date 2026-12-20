from __future__ import annotations

import argparse
import concurrent.futures
import contextlib
import http.client
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse


class Running:
    def __init__(self, app, directory, isolated=False):
        options = ['--portable-data'] if isolated else ['--workspace', str(directory)]
        self.proc = subprocess.Popen([sys.executable, str(app), '--no-browser', *options],
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     env={**os.environ, 'PYTHONIOENCODING':'utf-8'}, text=True, encoding='utf-8')
        try:
            with concurrent.futures.ThreadPoolExecutor(1) as pool:
                pending = pool.submit(self.proc.stdout.readline)
                try:
                    self.url = pending.result(timeout=12).strip()
                except TimeoutError:
                    self.proc.kill()
                    raise
            if not self.url.startswith('http://127.0.0.1:'):
                if self.proc.poll() is None:
                    self.proc.terminate()
                    self.proc.wait(timeout=5)
                raise RuntimeError('The launch did not return a private workspace URL.')
            self.port = urlparse(self.url).port
            status, _, page = self.req('GET', '/')
            match = re.search(rb'name="studio-session"\s+content="([A-Za-z0-9_-]+)"', page)
            if status != 200 or match is None:
                raise RuntimeError('Studio index did not return a local session.')
            self.token = match[1].decode('ascii')
        except BaseException:
            self.stop()
            raise

    def req(self, method, path, body=None, headers=None):
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1', self.port, timeout=16)) as c:
            c.request(method,path,body,headers or {})
            r=c.getresponse()
            return r.status, dict(r.getheaders()), r.read()

    def api(self, action, body=None):
        status, _, raw = self.req('POST', '/api/' + action, json.dumps(body or {}).encode(),
                                  {'X-Studio-Session':self.token,'Content-Type':'application/json','Accept-Language':'en'})
        if status != 200:
            raise RuntimeError(f'{action}: {status} {json.loads(raw).get("code", "unknown")}')
        return json.loads(raw)

    def download(self, ticket, offset=None):
        headers={'X-Studio-Session':self.token}
        if offset is not None:
            headers['Range']=f'bytes={offset}-'
        status, meta, body=self.req('GET',ticket['download_url'],headers=headers)
        if status != (206 if offset is not None else 200):
            raise RuntimeError('Download did not complete as expected.')
        return body,meta

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        for stream in (self.proc.stdout,self.proc.stderr):
            stream.close()


def run(app):
    with tempfile.TemporaryDirectory(prefix='Студия проверка ') as d:
        data=Path(d)/'Локальная библиотека'
        worker=Running(app,data)
        follow=None
        try:
            p=worker.api('create_project',{'title':'Хрупкая линия','idea':'Тест изоляции','language':'ru'})['project']
            sid=p['scenes'][0]['id']; pid=p['id']
            text='Примерно в полночь она снова услышала лёд.\n\n' + '\n\n'.join('Запись №'+str(i)+'. Проверка транспорта.' for i in range(2300))
            p=worker.api('save_scene',{'project_id':pid,'scene_id':sid,'title':'Открытие','text':text})['project']
            ticket=worker.api('export_project',{'project_id':pid,'format':'txt'})
            headers={'X-Studio-Session':worker.token}
            with contextlib.closing(http.client.HTTPConnection('127.0.0.1',worker.port,timeout=10)) as c:
                c.request('GET',ticket['download_url'],headers=headers)
                with c.getresponse() as response:
                    assert response.status==200
                    beginning=response.read(1939)
            tail,partial=worker.download(ticket,offset=len(beginning))
            entire,_=worker.download(ticket)
            assert beginning+tail==entire and len(entire)==ticket['size'] and text in entire.decode('utf-8'), partial
            archive,_=worker.download(worker.api('backup_project',{'project_id':pid}))
            with contextlib.closing(http.client.HTTPConnection('127.0.0.1',worker.port,timeout=10)) as c:
                c.putrequest('POST','/api/restore_project')
                c.putheader('X-Studio-Session',worker.token)
                c.putheader('Content-Type','application/zip')
                c.putheader('Content-Length',str(len(archive)))
                c.endheaders(archive[:len(archive)//2]);c.close()
            assert [x['id'] for x in worker.api('bootstrap')['projects']]==[pid]
            status,_,raw=worker.req('POST','/api/restore_project',archive,headers|{'Content-Type':'application/zip'})
            assert status==200
            copy_id=json.loads(raw)['project']['id'];assert copy_id!=pid
            assert worker.api('open_project',{'id':copy_id})['project']['scenes'][0]['text']==text
            with concurrent.futures.ThreadPoolExecutor(6) as pool:
                futures=[pool.submit(worker.api,'open_project',{'id':pid}) for _ in range(24)]
                assert all(x.result()['project']['scenes'][0]['text']==text for x in futures)
            same = subprocess.run([sys.executable,str(app),'--no-browser','--workspace',str(data)],
                                  capture_output=True,text=True,timeout=9)
            assert same.returncode==0 and same.stdout.strip()==worker.url
            assert worker.api('shell_exit')['stopping']
            follow=Running(app,data)
            assert worker.proc.wait(timeout=8)==0
            assert follow.url != worker.url and follow.token != worker.token
            assert follow.api('open_project',{'id':pid})['project']['scenes'][0]['text']==text
            assert follow.api('shell_status')['workspace_mode']=='custom'
            assert follow.api('shell_exit')['stopping']
            assert follow.proc.wait(timeout=8)==0
        finally:
            worker.stop()
            if follow:
                follow.stop()
    print('PASS: actual workspace startup; 24 concurrent reads; interrupted upload left no copy; resumed authenticated Cyrillic download; independent restore; duplicate startup; immediate quit/relaunch with saved text.')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description='Exercise the author-facing process and file flows in a disposable local workspace.')
    ap.add_argument('--app',type=Path,default=Path(__file__).resolve().parents[1]/'app.py')
    run(ap.parse_args().app.resolve())

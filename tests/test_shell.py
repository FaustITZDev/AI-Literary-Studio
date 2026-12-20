import contextlib,http.client,io,json,os,tempfile,threading,time,unittest,zipfile
from unittest.mock import patch
from pathlib import Path
from app import StudioServer,InstanceLock,Tickets,VERSION
from test_exports import fixture
class Shell(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();p=Path(cls.tmp.name);(p/'index.html').write_bytes(b'<html><head><meta name="studio-session" content="__STUDIO_SESSION__"></head></html>');(p/'styles.css').write_text('body{margin:0}');cls.server=StudioServer(lambda a,d:{'project':fixture()} if a=='open_project' else {'ok':True},p);cls.th=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.th.start()
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.th.join();cls.server.server_close();cls.tmp.cleanup()
    def req(self,method,path,body=None,headers=None):
        with contextlib.closing(http.client.HTTPConnection(*self.server.server_address,timeout=10)) as c:
            c.request(method,path,body,headers or {});r=c.getresponse();return r.status,dict(r.getheaders()),r.read()
    def post(self,action,p):return self.req('POST','/api/'+action,json.dumps(p),{'Origin':self.server.origin,'Content-Type':'application/json','X-Studio-Session':self.server.session})
    def test_loopback_and_session_bootstrap(self):
        status,h,b=self.req('GET','/');self.assertEqual(status,200);self.assertIn(self.server.session.encode(),b);self.assertIn(b'/shell.js',b);self.assertEqual(h['Cache-Control'],'no-store');self.assertIn("frame-ancestors 'none'",h['Content-Security-Policy']);self.assertNotIn('Access-Control-Allow-Origin',h);self.assertEqual(self.server.server_address[0],'127.0.0.1');self.assertEqual(self.post('bootstrap',{})[0],200)
    def test_refuses_missing_token_and_unrelated_site(self):
        self.assertEqual(self.req('POST','/api/bootstrap','{}',{'Content-Type':'application/json'})[0],403);self.assertEqual(self.req('POST','/api/bootstrap','{}',{'Content-Type':'application/json','Origin':'https://example.org','X-Studio-Session':self.server.session})[0],403)
        self.assertEqual(self.req('GET','/',headers={'Host':'example.org'})[0],403);self.assertEqual(self.req('GET','/drafts.md')[0],404)
    def test_authenticated_download_retry(self):
        s,_,v=self.post('export_project',{'project_id':'testing-book','format':'epub'});self.assertEqual(s,200);o=json.loads(v)
        self.assertEqual(self.req('GET',o['download_url'])[0],403)
        auth={'X-Studio-Session':self.server.session};s,h,b=self.req('GET',o['download_url'],headers=auth)
        self.assertEqual(s,200);self.assertTrue(zipfile.is_zipfile(io.BytesIO(b)));self.assertEqual(len(b),o['size']);self.assertIn("filename*=UTF-8''",h['Content-Disposition'])
        self.assertEqual(self.req('GET',o['download_url'],headers=auth)[2],b)
        status, headers, partial=self.req('GET',o['download_url'],headers=auth|{'Range':'bytes=19-88'})
        self.assertEqual((status,partial),(206,b[19:89]));self.assertEqual(headers['Content-Range'],f'bytes 19-88/{len(b)}')
        status, headers, partial=self.req('HEAD',o['download_url'],headers=auth)
        self.assertEqual((status,headers['Accept-Ranges'],int(headers['Content-Length']),partial),(200,'bytes',len(b),b''))
    def test_validation(self):
        self.assertEqual(self.req('POST','/api/bootstrap','[]',{'Content-Type':'application/json','X-Studio-Session':self.server.session})[0],400);self.assertEqual(self.req('POST','/api/bootstrap','plain',{'Content-Type':'text/plain','X-Studio-Session':self.server.session})[0],415)
        s,_,v=self.post('export_project',{'project_id':'testing-book','format':'unavailable'});self.assertEqual(s,422);self.assertNotIn(b'PRIVATE_',v)
    def test_instance_lock(self):
        with tempfile.TemporaryDirectory() as d:
            a=InstanceLock(Path(d));self.assertTrue(a.held);a.publish(self.server.server_port,self.server.identity);b=InstanceLock(Path(d));self.assertFalse(b.held);self.assertEqual(b.existing(),self.server.origin+'/');b.close();a.close();c=InstanceLock(Path(d));self.assertTrue(c.held);c.close()
    def test_ticket_limit(self):
        t=Tickets();self.addCleanup(t.close);urls=[t.put('n','text/plain',b'x')['download_url'] for i in range(6)];self.assertIsNone(t.get(urls[0].split('/')[-1]));self.assertLessEqual(len(t.entries),5)
    def test_invalid_upload_is_private_and_not_a_project(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {'AI_LITERARY_STUDIO_HOME': d}):
            s,_,v=self.req('POST','/api/restore_project',b'ordinary unfamiliar archive',{'Content-Type':'application/zip','Origin':self.server.origin,'X-Studio-Session':self.server.session,'Accept-Language':'en'})
            self.assertEqual(s,422); self.assertEqual(json.loads(v)['code'],'backup_invalid'); self.assertNotIn(b'ordinary',v)
            self.assertFalse(list((Path(d)/'projects').glob('*')))
    def test_diagnostics_contain_no_path_session_or_port(self):
        with tempfile.TemporaryDirectory(prefix='sensitive-directory-') as d, patch.dict(os.environ, {'AI_LITERARY_STUDIO_HOME': d}):
            s,_,v=self.post('shell_status',{});self.assertEqual(s,200);data=json.loads(v);self.assertEqual(Path(data['data_location']),Path(d).resolve())
            report=json.dumps(data['diagnostics']);self.assertIn(VERSION,report);self.assertNotIn('sensitive-directory-',report); self.assertNotIn(self.server.session,report);self.assertNotIn(str(self.server.server_port),report)
    def test_lease_and_multiple_windows_prevent_automatic_or_manual_exit(self):
        with StudioServer(lambda a,d:{},busy=lambda:True) as s:
            now=time.monotonic(); s.seen=True; s.last=now-80; self.assertFalse(s.idle(now))
            from app import ShellError
            with self.assertRaisesRegex(ShellError,'exit_busy'): s.request_exit(None)
            s.busy=lambda:False
            one,two='reference-window-aaaaaaaa','reference-window-bbbbbbbb'
            s.view(one,True); s.view(two,True)
            with self.assertRaisesRegex(ShellError,'exit_windows'): s.request_exit(one)
            s.housekeeping(now+24*60); self.assertFalse(s.views); self.assertTrue(s.idle(now+24*60))
    def test_out_of_order_unload_cannot_resurrect_a_window(self):
        with StudioServer(lambda a,d:{}) as server:
            view='reference-window-aaaaaaaa'
            server.view(view,False,3)
            server.view(view,True,2)
            self.assertNotIn(view,server.views)
            server.view(view,True,4)
            self.assertIn(view,server.views)
            self.assertTrue(server.first_window.is_set())
    def test_temp_download_keeps_active_reader_during_ticket_eviction(self):
        t=Tickets();self.addCleanup(t.close)
        payload=b'unpublished synthetic manuscript' * 40_000
        key=t.put('draft.txt','text/plain',payload)['download_url'].split('/')[-1]
        with t.lease(key) as locked:
            for i in range(8):
                t.put(f'short{i}','text/plain',b'short')
            self.assertIs(t.get(key),locked)
            self.assertEqual(locked.read_at(218,37),payload[218:255])
    def test_browser_spawn_is_not_a_success_without_workspace_contact(self):
        from app import open_window
        with StudioServer(lambda a,d:{}) as server:
            with patch('app.LAUNCH_CONFIRM_SECONDS',0), patch('app.app_window',return_value=True), patch('app.default_window',return_value=True) as fallback, patch('app.startup_error') as report, patch('app.persist_diagnostic') as persist:
                open_window(server)
                fallback.assert_called_once()
                persist.assert_not_called()
                report.assert_called_once_with('startup-browser',details=server.origin+'/')
            with patch('app.app_window',side_effect=lambda url:(server.view('reference-window-aaaaaaaa',True) or True)), patch('app.default_window') as fallback, patch('app.persist_diagnostic') as persist:
                open_window(server)
                fallback.assert_not_called()
                persist.assert_called_once_with('ready','app-window')
    def test_quit_waits_for_a_write_but_not_for_status_polling(self):
        from app import ShellError
        with StudioServer(lambda a,d:{}) as server:
            server.active=2;server.work_in_flight=1
            with self.assertRaisesRegex(ShellError,'exit_busy'):
                server.request_exit(None)
            server.work_in_flight=0
            with patch('app.threading.Timer') as timer:
                self.assertEqual(server.request_exit(None),{'ok':True,'stopping':True})
                timer.return_value.start.assert_called_once()
    def test_quit_waits_for_last_response_to_finish(self):
        with StudioServer(lambda a,d:{}) as server:
            server.work_in_flight=1
            def finish():
                with server.lifecycle:
                    server.work_in_flight=0
                    server.lifecycle.notify_all()
            release=threading.Timer(.05,finish)
            release.start()
            try:
                with patch('app.threading.Timer') as timer:
                    self.assertTrue(server.request_exit(None)['stopping'])
                    timer.return_value.start.assert_called_once()
            finally:
                release.join()

    def test_core_error_class_is_preserved_without_its_text(self):
        from app import map_error, MESSAGES
        from core.errors import ProviderFailure, DraftChanged
        for err, expected in ((ProviderFailure('fixture-only marker','provider_auth'),(422,'provider_auth')),(DraftChanged('fixture-only marker'),(409,'draft_changed'))):
            self.assertEqual(map_error(err),expected)
            self.assertNotIn('fixture-only marker',' '.join(MESSAGES[expected[1]]))
    def test_detached_lifetime_quits_only_after_real_work_finishes(self):
        live=threading.Event();live.set()
        with patch('app.VIEW_GRACE',.05),patch('app.VIEWLESS_GRACE',.05),patch('app.DETACHED_JOB_POLL',.04):
            with StudioServer(lambda a,d:{},busy=live.is_set) as server:
                th=threading.Thread(target=server.serve_forever);th.start()
                lifetime=threading.Thread(target=server.lifetime);lifetime.start()
                self.assertFalse(server.loop_done.wait(.17))
                live.clear()
                self.assertTrue(server.loop_done.wait(2))
                th.join(2);lifetime.join(2)
                self.assertFalse(th.is_alive());self.assertFalse(lifetime.is_alive())
    def test_headless_idle_expires_downloads_without_shutting_listener(self):
        with StudioServer(lambda a,d:{}) as server:
            ticket=server.tickets.put('sample','text/plain',b'synthetic draft')
            key=ticket['download_url'].split('/')[-1]
            with server.tickets.lock:server.tickets.entries[key].expires=time.monotonic()+.045
            life=threading.Thread(target=server.lifetime,args=(False,));life.start()
            try:
                time.sleep(.14)
                with server.tickets.lock:self.assertNotIn(key,server.tickets.entries)
                self.assertFalse(server.closing)
            finally:
                with server.lifecycle:server.closing=True;server.lifecycle.notify_all()
                life.join(2)
                self.assertFalse(life.is_alive())
    def test_static_index_cache_is_sandboxed_per_server_session(self):
        assets=self.server.ui_dir
        with StudioServer(lambda a,d:{},assets) as other:
            a=self.server.static('index.html');b=other.static('index.html')
            self.assertIs(a,self.server.static('index.html'))
            self.assertIn(self.server.session.encode(),a)
            self.assertIn(other.session.encode(),b)
            self.assertNotIn(self.server.session.encode(),b)
if __name__=='__main__':unittest.main()

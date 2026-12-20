import json
import os
from pathlib import Path
import tempfile
from threading import Event, Thread
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import subprocess
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright
from ux_interaction_stress import HERE, start


class LocalModel(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def do_POST(self):
        if self.path != "/v1/chat/completions":
            self.send_error(404)
            return
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert body["stream"] is True
        self.server.samples.append(body)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            if len(self.server.samples) == 1:
                self.wfile.write(b'data: {"choices":[{"delta":{"content":"Only a partial result."}}]}\n\n')
                self.wfile.flush()
                self.server.first.set()
                if not self.server.release.wait(15):
                    return
            self.wfile.write(b'data: {"choices":[{"delta":{"content":"The completed local rehearsal note."}}]}\n\n')
            self.wfile.write(b'data: [DONE]\n\n')
            self.wfile.flush()
        except (ConnectionError, BrokenPipeError):
            pass
        self.close_connection = True


def stopped(p):
    p.terminate()
    try:
        p.wait(timeout=8)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()


def run(work, engine):
    launch, url = start(HERE, work)
    ext = []
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("ALS_CHROMIUM"),
                                     args=["--disable-background-networking"])
        ctx = browser.new_context(viewport={"width": 1366, "height": 850})
        page = ctx.new_page()
        page.set_default_timeout(12000)
        page.on("pageerror", lambda e: errors.append(str(e)))

        def filter_requests(route):
            uri = route.request.url
            if urlparse(uri).scheme in {"http", "https"} and not uri.startswith(url):
                ext.append(uri)
                route.abort()
            else:
                route.continue_()

        ctx.route("**/*", filter_requests)

        def data(action, body):
            return page.evaluate(
                """async ({action,body})=>{
                let r=await fetch('/api/'+action,{method:'POST',headers:{'Content-Type':'application/json','X-Studio-Session':document.querySelector('meta[name=studio-session]').content,'Accept-Language':'en'},body:JSON.stringify(body)});
                const x=await r.json();if(!r.ok||x.error)throw Error(JSON.stringify(x));return x
                }""", {"action": action, "body": body})

        def nav(name):
            page.locator(".sidebar .navbutton").get_by_text(name, exact=True).click()

        try:
            page.goto(url)
            page.get_by_role("button", name="English", exact=True).click()
            pid = data("create_project", {"title": "Synthetic harbour notes", "idea": "A late ferry.", "language": "en"})["project"]["id"]
            base=f"http://127.0.0.1:{engine.server_address[1]}/v1"
            data("save_provider", {"provider": {"name": "Slow local fixture", "kind": "local", "base_url": base, "model": "fixture-text", "context_window": 32768}})
            page.reload()
            page.locator(".bookcard").filter(has_text="Synthetic harbour notes").click()
            nav("Mentor")
            page.get_by_label("Your question or direction", exact=True).fill("Make one synthetic working note about a ferry.")
            page.get_by_label("Connection", exact=True).select_option(label="Slow local fixture · Local")
            page.get_by_role("button", name="Inspect request", exact=True).click()
            d=page.get_by_role("dialog",name="Context inspector")
            expect(d).to_contain_text(base)
            d.get_by_role("button",name="Send request",exact=True).click()
            assert engine.first.wait(8), "backend never called loopback fixture"
            nav("AI jobs")
            job=page.locator(".job-row").first
            expect(job).to_contain_text("In progress")
            assert not data("open_project",{"id":pid})["project"]["proposals"]
            stopped(launch)

            launch, url = start(HERE, work)
            page.goto(url)
            page.get_by_role("button",name="Resume manuscript",exact=True).click()
            nav("AI jobs")
            expect(page.locator(".job-row").first).to_contain_text("Interrupted")
            page.get_by_role("button",name="Inspect restart",exact=True).click()
            d=page.get_by_role("dialog", name="Context inspector")
            expect(d).to_contain_text(base)
            assert len(engine.samples)==1, "preview incorrectly sent another request"
            d.get_by_role("button",name="Restart request",exact=True).click()
            expect(page.locator(".job-row").first).to_contain_text("Proposal ready")
            expect(page.locator(".job-row").nth(1)).to_contain_text("Interrupted")
            assert len(engine.samples)==2
            page.get_by_role("button",name="Open proposal",exact=True).click()
            d=page.get_by_role("dialog", name="Review changes")
            expect(d).to_contain_text("The completed local rehearsal note.")
            expect(d.get_by_role("button",name="Accept selected",exact=True)).to_be_disabled()
            current=data("open_project",{"id":pid})["project"]
            assert current["scenes"][0]["text"]=="" and current["notes"]==""
            assert len(current["proposals"])==1
            assert not errors,errors
            assert not ext,ext
        finally:
            ctx.close()
            browser.close()
            if launch.poll() is None:stopped(launch)


def main():
    fixture=ThreadingHTTPServer(("127.0.0.1",0),LocalModel)
    fixture.first=Event()
    fixture.release=Event()
    fixture.samples=[]
    worker=Thread(target=fixture.serve_forever,daemon=True)
    worker.start()
    try:
        with tempfile.TemporaryDirectory(prefix="als-job-ui-") as work:
            run(work,fixture)
        print("PASS: live local stream interrupted by process stop; durable Jobs list; local re-inspection made no sends; explicit restart made one new request; result pending without manuscript edits.")
    finally:
        fixture.release.set()
        fixture.shutdown()
        fixture.server_close()
        worker.join(timeout=3)


if __name__=="__main__":
    main()

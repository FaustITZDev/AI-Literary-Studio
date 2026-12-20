import argparse
import asyncio
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import urlparse

from playwright.async_api import async_playwright, expect

HERE = Path(__file__).resolve().parents[1]


def start(root, home):
    server = subprocess.Popen(
        [sys.executable, str(root / "app.py"), "--no-browser"],
        env={**os.environ, "AI_LITERARY_STUDIO_HOME": home},
        stdout=subprocess.PIPE,
        text=True,
    )
    url = server.stdout.readline().strip()
    if not url.startswith("http://127.0.0.1:"):
        server.terminate()
        raise RuntimeError("The real launcher did not start.")
    return server, url


class Gate:
    def __init__(self, action, matches=lambda _json: True):
        self.action = action
        self.matches = matches
        self.started = asyncio.Event()
        self.released = asyncio.Event()
        self.completed = asyncio.Event()
        self.taken = False

    async def hold(self, route):
        self.taken = True
        response = await route.fetch()
        self.started.set()
        try:
            await asyncio.wait_for(self.released.wait(), 20)
            await route.fulfill(response=response)
        finally:
            self.completed.set()

    async def ready(self):
        await asyncio.wait_for(self.started.wait(), 7)

    async def finish(self):
        self.released.set()
        await asyncio.wait_for(self.completed.wait(), 7)


async def scenario(url, baseline=False):
    audit = {}
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            executable_path=os.getenv("ALS_CHROMIUM"),
            args=["--disable-background-networking"],
        )
        ctx = await browser.new_context(viewport={"width": 1366, "height": 850})
        primary = await ctx.new_page()
        all_errors, outside, gates = [], [], []
        primary.on("pageerror", lambda e: all_errors.append(str(e)))
        primary.set_default_timeout(12000)

        async def route_event(route):
            dst = route.request.url
            if urlparse(dst).scheme in {"http", "https"} and not dst.startswith(url):
                outside.append(dst)
                await route.abort()
                return
            action = urlparse(dst).path.split("/")[-1]
            for gate in gates:
                if not gate.taken and action == gate.action and gate.matches(route.request.post_data_json):
                    await gate.hold(route)
                    return
            await route.continue_()

        await ctx.route("**/*", route_event)
        await primary.goto(url)
        await primary.get_by_role("button", name="English", exact=True).click()

        async def api(action, args):
            return await primary.evaluate(
                """async ({action,args})=>{
                    const r=await fetch('/api/'+action,{method:'POST',
                    headers:{'Content-Type':'application/json','X-Studio-Session':document.querySelector('meta[name=studio-session]').content,'Accept-Language':'en'},
                    body:JSON.stringify(args)});
                    const x=await r.json();if(!r.ok||x.error)throw Error(JSON.stringify(x));return x;
                }""",
                {"action": action, "args": args},
            )

        a = (await api("create_project", {"title": "North Quay", "idea": "Irina finds a folded chart.", "language": "en"}))["project"]
        b = (await api("create_project", {"title": "South Quay", "idea": "Lev keeps a key.", "language": "en"}))["project"]
        first = b["scenes"][0]["id"]
        b2 = await api("add_scene", {"project_id": b["id"], "title": "South Quay second scene", "volume": "2", "chapter": "3"})
        second = b2["scene"]["id"]
        stage = await api("generate", {"project_id": b["id"], "scene_id": second, "provider_id": "demo", "role": "mentor", "task": "A test note"})

        await primary.reload()
        await expect(primary.get_by_role("heading", name="My library", exact=True)).to_be_visible()

        async def nav(name):
            await primary.locator(".sidebar").get_by_role("button", name=name, exact=True).click()

        book_a = primary.locator(".bookcard").filter(has_text="North Quay")
        book_b = primary.locator(".bookcard").filter(has_text="South Quay")
        gate = Gate("open_project", lambda d: d.get("id") == a["id"])
        gates.append(gate)
        await book_a.click()
        await gate.ready()
        await book_b.click()
        await expect(primary.get_by_role("heading", name="South Quay", exact=True)).to_be_visible()
        await gate.finish()
        await primary.wait_for_function(
            "()=>document.querySelector('main h1')?.textContent?.trim().endsWith('Quay')",
        )
        await primary.evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
        audit["latest_book_wins"] = await primary.get_by_role("heading", name="South Quay", exact=True).count() == 1
        if not baseline:
            assert audit["latest_book_wins"], "late project response overrode newer navigation"
        else:
            await nav("Library")
            await book_b.click()

        await primary.locator(".mode-box").get_by_role("button", name="Studio", exact=True).click()
        gate = Gate("list_snapshots", lambda d: d["project_id"] == b["id"])
        gates.append(gate)
        await nav("Versions")
        await gate.ready()
        await nav("Connections")
        await expect(primary.get_by_role("heading", name="Model connections", exact=True)).to_be_visible()
        await gate.finish()
        await primary.evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
        audit["latest_pane_wins"] = await primary.get_by_role("heading", name="Model connections", exact=True).count() == 1
        if not baseline:
            assert audit["latest_pane_wins"], "late history response overrode Connections"

        await nav("Orchestrator")
        await primary.get_by_role("button", name=re.compile(r"^Proposals")).click()
        gate = Gate("get_proposal", lambda d: d.get("proposal_id") == stage["proposal"]["id"])
        gates.append(gate)
        await primary.get_by_role("button", name="Compare", exact=True).first.click()
        await gate.ready()
        await nav("Library")
        await expect(primary.get_by_role("heading", name="My library", exact=True)).to_be_visible()
        await gate.finish()
        await primary.evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
        audit["no_stale_modal"] = await primary.locator("dialog[open]").count() == 0
        if not baseline:
            assert audit["no_stale_modal"], "proposal modal opened after navigating to Library"
        else:
            if await primary.locator("dialog[open]").count():
                await primary.keyboard.press("Escape")
            print(json.dumps(audit, sort_keys=True))
            await browser.close()
            return audit

        await book_b.click()
        await primary.locator("#write-opening").click()
        await expect(primary.get_by_label("Scene title", exact=True)).to_have_value("Opening scene")
        editor = primary.get_by_label("Manuscript text", exact=True)
        gate = Gate("save_scene", lambda d: d.get("scene_id") == first)
        gates.append(gate)
        await editor.fill("The first revision.\n\nFirst held line.")
        await primary.keyboard.press("Control+s")
        await gate.ready()
        await primary.locator("#editor-scene-picker").select_option(second)
        text = "The later text still belongs to the opening scene. 🌙\n\n  Deliberate indentation.\n\n"
        await editor.fill(text)
        await nav("Story bible")
        await gate.finish()
        await expect(primary.get_by_role("heading", name="Story bible", exact=True)).to_be_visible()
        disk = (await api("open_project", {"id": b["id"]}))["project"]
        assert next(s for s in disk["scenes"] if s["id"] == first)["text"] == text
        assert next(s for s in disk["scenes"] if s["id"] == second)["text"] == ""
        audit["latest_draft_on_original_scene"] = True

        await nav("Manuscript")
        await primary.get_by_label("Scene title", exact=True).fill("   ")
        await editor.fill("The unstorable revision remains in this editor.")
        await nav("Connections")
        await expect(primary.locator("#save-badge")).to_contain_text("Not saved")
        await expect(editor).to_have_value("The unstorable revision remains in this editor.")
        await primary.get_by_label("Scene title", exact=True).fill("Opening scene")
        await primary.keyboard.press("Control+s")
        await expect(primary.locator("#save-badge")).to_contain_text("Saved locally")
        audit["invalid_draft_retained_and_can_retry"] = True
        await nav("Orchestrator")
        await primary.get_by_role("button", name="Compose", exact=True).click()
        await primary.get_by_label("Task for this role", exact=True).fill("Leave the inspector pending.")
        gate = Gate("preview_context")
        gates.append(gate)
        await primary.get_by_role("button", name="Inspect request", exact=True).click()
        await gate.ready()
        await primary.locator("#command-launcher").click()
        await gate.finish()
        await expect(primary.get_by_role("dialog", name="Command palette", exact=True)).to_be_visible()
        assert await primary.get_by_role("dialog", name="Context inspector", exact=True).count() == 0
        await primary.keyboard.press("Escape")
        audit["new_overlay_wins"] = True
        assert not all_errors, all_errors
        assert not outside, outside
        print(json.dumps(audit, sort_keys=True))
        await browser.close()
        return audit


def main():
    parser = argparse.ArgumentParser(description='Inject explicit latency at authenticated UI responses; never call an outside model.')
    parser.add_argument("--root", type=Path, default=HERE)
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="als-latency-qa-") as home:
        server, url = start(args.root.resolve(), home)
        try:
            asyncio.run(scenario(url, args.baseline))
        finally:
            server.terminate()
            try:
                server.wait(timeout=8)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    main()

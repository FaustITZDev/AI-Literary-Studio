import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright
from ux_interaction_stress import HERE, start


def run(url, capture=None):
    rows = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("ALS_CHROMIUM"),
                                     args=["--disable-background-networking"])
        leak, errors = [], []
        for width, height, scale in [(1440, 900, 1.0), (1366, 768, 1.25), (1280, 800, 1.50), (1280, 800, 2.0)]:
            outer = {"width": round(width / scale), "height": round(height / scale)}
            ctx = browser.new_context(viewport=outer, device_scale_factor=scale)

            def route(r):
                dst = r.request.url
                if urlparse(dst).scheme in {"http", "https"} and not dst.startswith(url):
                    leak.append(dst)
                    r.abort()
                else:
                    r.continue_()

            ctx.route("**/*", route)
            p = ctx.new_page()
            p.on("pageerror", lambda e: errors.append(str(e)))
            p.set_default_timeout(10000)
            p.goto(url)
            p.get_by_role("button", name="English", exact=True).click()
            def cmd():
                p.keyboard.press("Alt+Shift+p")
                d = p.get_by_role("dialog", name="Command palette", exact=True)
                expect(d).to_be_visible()
                q = d.get_by_role("combobox", name="Find an action, book or scene", exact=True)
                expect(q).to_be_focused()
                return d, q

            def nav(label):
                p.locator(".sidebar").get_by_role("button", name=label, exact=True).click()

            def asset(suffix):
                if capture:
                    capture.mkdir(parents=True, exist_ok=True)
                    p.screenshot(path=capture / f"ui-{int(scale*100)}-{suffix}.png")

            if scale == 1:
                d, q = cmd()
                q.fill("new book")
                expect(d.get_by_role("option").first).to_contain_text("New book")
                p.keyboard.press("Enter")
                d = p.get_by_role("dialog", name="New book", exact=True)
                d.get_by_label("Title", exact=True).fill("The Lighthouse Letters")
                d.get_by_label("Premise", exact=True).fill("An archivist keeps a letter dry on the harbour steps.")
                d.get_by_role("button", name="Create book", exact=True).click()
                expect(p.get_by_role("heading", name="The Lighthouse Letters", exact=True)).to_be_visible()
                asset("book-paper")
                p.locator("#write-opening").click()
                editor = p.get_by_label("Manuscript text", exact=True)
                editor.fill("A letter in wax paper.\n\nThe rain was already on the stairs. The letter was dry under her sleeve.")
                p.keyboard.press("Control+s")
                expect(p.locator("#save-badge")).to_have_text("Saved locally")
                p.locator("#editor-scene-title").fill("Harbour steps")
                p.keyboard.press("Control+s")
                expect(p.locator("#save-badge")).to_have_text("Saved locally")
                p.get_by_role("button", name="New scene", exact=True).first.click()
                d = p.get_by_role("dialog", name="New scene", exact=True)
                d.get_by_label("Title", exact=True).fill("Harbour lantern")
                d.get_by_label("Volume", exact=True).fill("2")
                d.get_by_label("Chapter", exact=True).fill("1")
                d.get_by_role("button", name="Add", exact=True).click()
                expect(editor).to_be_focused()
                editor.fill("Two pulses from the lantern. A third would have meant the ferry was still running.")
                p.keyboard.press("Control+s")
                expect(p.locator("#save-badge")).to_have_text("Saved locally")
            else:
                p.get_by_role("button", name="Resume manuscript", exact=True).click()
                expect(p.get_by_label("Manuscript text",exact=True)).to_be_visible()
            d, q = cmd()
            q.fill("harbour")
            expect(d.get_by_role("option")).to_have_count(3)
            q.fill("harbour steps volume 1")
            expect(d.get_by_role("option")).to_have_count(1)
            p.keyboard.press("ArrowDown")
            expect(d.get_by_role("option").first).to_have_attribute("aria-selected", "true")
            asset("commands-paper")
            p.keyboard.press("Enter")
            expect(p.get_by_label("Scene title", exact=True)).to_have_value("Harbour steps")
            editor = p.get_by_label("Manuscript text", exact=True)
            expect(editor).to_be_focused()

            editor.evaluate("(e)=>e.setSelectionRange(2,8)")
            p.keyboard.press("Alt+Shift+f")
            expect(p.locator(".focus-view")).to_be_visible()
            expect(editor).to_be_focused()
            assert editor.evaluate("(e)=>[e.selectionStart,e.selectionEnd]") == [2,8]
            p.get_by_role("button", name="Increase manuscript font size", exact=True).click()
            assert editor.evaluate("(e)=>[e.selectionStart,e.selectionEnd]") == [2,8]
            assert editor.evaluate("(e)=>parseFloat(getComputedStyle(e).fontSize)") > 18
            p.keyboard.press("Escape")
            expect(editor).to_be_focused()
            assert editor.evaluate("(e)=>[e.selectionStart,e.selectionEnd]") == [2,8]
            p.get_by_role("button", name="Outline", exact=True).click()
            expect(p.get_by_role("complementary", name="Manuscript inspector").get_by_role("heading", name="Contents")).to_be_visible()
            p.keyboard.press("ArrowRight")
            p.keyboard.press("Enter")
            expect(p.get_by_role("button", name="Word radar", exact=True)).to_be_visible()
            p.get_by_role("button", name="Hide inspector", exact=True).click()
            expect(p.get_by_role("complementary", name="Manuscript inspector")).to_have_count(0)
            p.get_by_role("button", name="Show inspector", exact=True).click()
            expect(p.get_by_role("button", name="Word radar", exact=True)).to_be_visible()
            p.get_by_role("button", name="Scene", exact=True).click()

            d, q = cmd()
            q.fill("workspace appearance")
            p.keyboard.press("Enter")
            d = p.get_by_role("dialog", name="Workspace appearance", exact=True)
            d.get_by_label("Theme").select_option("ink")
            d.get_by_label("Manuscript font size").select_option("20")
            d.get_by_role("button", name="Apply appearance", exact=True).click()
            expect(p.locator("html")).to_have_attribute("data-als-theme", "ink")
            assert editor.evaluate("(e)=>parseFloat(getComputedStyle(e).fontSize)") == 20
            p.evaluate("window.scrollTo(0,0)")
            asset("editor-ink")
            contrast = editor.evaluate("""el=>{
              const rgb=s=>s.match(/[0-9.]+/g).map(Number);
              let n=el,bg;
              for(;n;n=n.parentElement){const v=rgb(getComputedStyle(n).backgroundColor);if(v.length===3||v[3]>0.99){bg=v;break}}
              const l=arr=>arr.slice(0,3).map(u=>u/255).map(v=>v<=.04045?v/12.92:Math.pow((v+.055)/1.055,2.4)).reduce((s,v,i)=>s+[.2126,.7152,.0722][i]*v,0);
              const a=l(rgb(getComputedStyle(el).color)),b=l(bg);
              return (Math.max(a,b)+.05)/(Math.min(a,b)+.05)
            }""")
            assert contrast >= 7, contrast
            assert p.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
            p.reload()
            expect(p.locator("html")).to_have_attribute("data-als-theme", "ink")
            p.get_by_role("button", name="Resume manuscript", exact=True).click()
            expect(p.get_by_label("Scene title", exact=True)).to_have_value("Harbour steps")
            assert editor.evaluate("(e)=>parseFloat(getComputedStyle(e).fontSize)") == 20

            d, q = cmd()
            q.fill("workspace appearance")
            p.keyboard.press("Enter")
            d = p.get_by_role("dialog", name="Workspace appearance", exact=True)
            d.get_by_label("Theme").select_option("paper")
            d.get_by_label("Manuscript font size").select_option("18")
            d.get_by_role("button", name="Apply appearance", exact=True).click()
            expect(p.locator("html")).to_have_attribute("data-als-theme", "paper")
            p.get_by_role("button", name="Русский", exact=True).click()
            p.keyboard.press("Alt+Shift+p")
            d = p.get_by_role("dialog", name="Быстрые команды", exact=True)
            q = d.get_by_role("combobox")
            q.fill("экспорт")
            expect(d.get_by_role("option").first).to_contain_text("Экспорт рукописи")
            p.keyboard.press("Escape")
            assert p.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
            rows.append({"display_equivalent": f"{width}x{height}", "scale": scale,
                         "css_viewport": outer, "night_text_ratio": round(contrast,2)})
            ctx.close()
        browser.close()
        assert not leak, leak
        assert not errors, errors
    print(json.dumps(rows, ensure_ascii=False))
    print("PASS: simulated 100/125/150/200% desktop sizes; bilingual keyboard command filtering/jump; focus/selection; inspector tabs; paper/ink; type preferences survive browser reload; no horizontal overflow or external requests.")


def main():
    parser = argparse.ArgumentParser(description='Keyboard and paper/ink workbench checks in real Chromium at simulated display scales.')
    parser.add_argument("--capture", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="als-workbench-") as work:
        server, url = start(HERE, work)
        try:
            run(url, args.capture)
        finally:
            server.terminate()
            try:
                server.wait(timeout=8)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    main()

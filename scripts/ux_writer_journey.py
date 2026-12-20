import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from time import perf_counter
from urllib.parse import urlparse
import zipfile

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PARAGRAPHS = [
    "Irina waited beside the pump house until the ferry from the western bank was only a narrow line of light. Under her thumb the paper had gone soft. The new sound was not the engine but the iron latch against the boathouse door. Someone inside was deciding whether to let the river see them.",
    "She had promised never to unfold the small chart in front of her father. She kept her hands on the railing instead and let the news travel the old way, mouth to ear. At the third step she heard her brother say her name. He did not ask why she had brought the key.",
    "On the wall behind the desk were six marks someone had made with a pin. There had been seven the winter before, when the ferry stopped running for twelve days. Irina reached for the lamp, then moved it far enough back that the clerk could believe she had not noticed the missing mark.",
    "The wind pulled a corner of the receipt out of his coat. He could let it go now and take the ordinary path home. He caught it, although doing so meant closing his hand on the only dry match he had left. Without a light they would have to wait for dawn.",
    "Instead of answering, the clerk rinsed a glass that was already clean. Outside, two children shared an orange under the awning. Irina understood the question a moment too late: the man had not been bargaining about money. He had been asking which one of them would walk back alone.",
    "The path ran out beside a grey winch set into the bank. A strip of worn tape marked its handle. She lifted the end with her nail and found a drawing underneath: three strokes for the posts and a circle where the missing bell had stood. It was the first honest map she had seen all day.",
    "Rain rose from the planks in a sound like a distant audience. Irina walked round the capstan rather than through the patch of light beneath the signal. When her brother moved after her she took his arm. There was a difference, she wanted to tell him, between a witness and a second person to blame.",
    "They did not speak again until the room was dark enough for the wall to disappear. Then the clerk put the key on the table and pushed it toward her. He said she could have it until Tuesday. There was no wind now, and the window gave back only the room behind them.",
]


def prose(idx, repeats=14):
    paragraphs = [PARAGRAPHS[(idx + k) % len(PARAGRAPHS)] for k in range(repeats)]
    paragraphs.append(f"Marker {idx:03d}. The lamp stayed lit.")
    return "\n\n".join(paragraphs)


def run(home, url, capture=None):
    measure = {}
    external = []
    errors = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.getenv("ALS_CHROMIUM"),
            args=["--disable-dev-shm-usage", "--disable-background-networking"],
        )
        ctx = browser.new_context(viewport={"width": 1360, "height": 880}, accept_downloads=True)

        def route(r):
            address = r.request.url
            if urlparse(address).scheme in {"http", "https"} and not address.startswith(url):
                external.append(address)
                r.abort()
            else:
                r.continue_()

        ctx.route("**/*", route)
        p = ctx.new_page()
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.set_default_timeout(12000)

        def shot(name):
            if capture:
                capture.mkdir(parents=True, exist_ok=True)
                p.screenshot(path=capture / name)

        def button(label, scope=p):
            return scope.get_by_role("button", name=label, exact=True).first

        def nav(label):
            button(label, p.locator(".sidebar")).click()

        def dialog(label):
            d = p.get_by_role("dialog", name=label, exact=True)
            d.wait_for()
            return d

        def data(action, body):
            return p.evaluate(
                """async ({action,body})=>{
                let r=await fetch('/api/'+action,{method:'POST',headers:{'Content-Type':'application/json','X-Studio-Session':document.querySelector('meta[name=studio-session]').content,'Accept-Language':'en'},body:JSON.stringify(body)});
                const x=await r.json();if(!r.ok||x.error)throw Error(JSON.stringify(x));return x
                }""",
                {"action": action, "body": body},
            )

        def disk():
            return data("open_project", {"id": book_id})["project"]

        def saved(page, text):
            edit = page.get_by_label("Manuscript text", exact=True)
            edit.fill(text)
            page.keyboard.press("Control+s")
            expect(page.locator("#save-badge")).to_have_text("Saved locally")

        p.goto(url)
        expect(p.get_by_role("heading", name="Моя библиотека", exact=True)).to_be_visible()
        button("English").click()
        button("New book").click()
        d = dialog("New book")
        d.get_by_label("Title", exact=True).fill("The Ferry Lantern")
        d.get_by_label("Premise", exact=True).fill("Irina must decide whether to share a map with the only witness who can disprove it.")
        started = perf_counter()
        button("Create book", d).click()
        expect(p.get_by_role("heading", name="The Ferry Lantern", exact=True)).to_be_visible()
        expect(p.locator("#next-author-step")).to_have_text("Plan the scenes")
        assert p.locator("#manuscript-text").count() == 0
        measure["create_to_book_plan_ms"] = round((perf_counter() - started) * 1000)
        shot("1-book-plan-en.png")
        book_id = data("bootstrap", {})["projects"][0]["id"]

        p.locator("#next-author-step").click()
        d = dialog("How would you like to plan?")
        button(re.compile(r"^Ask a model for a proposal"), d).click()
        d = dialog("Book outline request")
        d.get_by_label("How many volumes?", exact=True).fill("2")
        button("Inspect request", d).click()
        d = dialog("Context inspector")
        expect(d).to_contain_text("Rehearsal")
        button("Run rehearsal", d).click()
        d = dialog("Review scene plan")
        expect(button("Add selected scenes", d)).to_be_disabled()
        assert len(disk()["scenes"]) == 1
        button("Reject", d).click()
        expect(d).not_to_be_visible()

        button("Scene plan").click()
        d = dialog("How would you like to plan?")
        button(re.compile(r"^Paste an existing outline"), d).click()
        d = dialog("Paste a line-by-line outline")
        lines = []
        for i in range(72):
            v, c = 1 + i // 24, 1 + (i // 6) % 4
            lines.append(f"{v} | {c} | Crossing {i+1:02d} | Irina tests a claim about the ferry before the current changes.")
        d.get_by_label("Outline rows", exact=True).fill("\n".join(lines))
        button("Review plan", d).click()
        d = dialog("Review scene plan")
        expect(d.get_by_role("status")).to_contain_text("0 / 72")
        assert d.get_by_role("checkbox").count() == 72
        d.get_by_role("checkbox").first.check()
        shot("2-selective-outline-en.png")
        button("Add selected scenes", d).click()
        expect(d).not_to_be_visible()
        assert len(disk()["scenes"]) == 1 and disk()["scenes"][0]["title"] == "Crossing 01"
        q = data("stage_outline", {"project_id": book_id, "scenes": [
            {"volume": a.split(" | ")[0], "chapter": a.split(" | ")[1], "title": a.split(" | ")[2], "beats": a.split(" | ")[3]}
            for a in lines
        ]})
        assert q["proposal"]["changes"][0]["available"] is False
        p.reload()
        button("Resume manuscript").click()
        nav("Book plan")
        p.locator("#next-author-step").click()
        d = dialog("Review scene plan")
        assert d.get_by_role("checkbox").first.is_disabled()
        button("Select all", d).click()
        button("Add selected scenes", d).click()
        expect(d).not_to_be_visible()
        structure = disk()
        assert structure["readiness"]["counts"]["scenes"] == 72
        assert structure["readiness"]["counts"]["volumes"] == 3
        assert structure["readiness"]["counts"]["chapters"] == 12

        p.locator("#write-opening").click()
        edit = p.get_by_label("Manuscript text", exact=True)
        p.locator("#editor-scene-picker").select_option(disk()["scenes"][0]["id"])
        expect(p.get_by_label("Scene title", exact=True)).to_have_value("Crossing 01")
        started = perf_counter()
        first = prose(1, repeats=52) + "\n\n<em>Only a literal tag.</em>"
        saved(p, first)
        measure["paste_and_save_first_scene_ms"] = round((perf_counter() - started) * 1000)
        expect(p.get_by_label("Scene status", exact=True)).to_have_value("draft")
        assert disk()["scenes"][0]["text"] == first
        p.keyboard.press("Alt+Shift+f")
        expect(p.locator(".focus-view")).to_be_visible()
        expect(edit).to_be_focused()
        p.keyboard.press("Escape")
        expect(p.locator(".focus-view")).not_to_have_count(1)
        expect(edit).to_be_focused()
        for i, sf in enumerate(disk()["scenes"][1:], 2):
            data("save_scene", {
                "project_id": book_id, "scene_id": sf["id"], "expected_revision": sf["revision"],
                "base_hash": sf["hash"], "title": sf["title"], "status": "draft", "text": prose(i),
            })
        r = disk()
        measure["book_words"] = r["readiness"]["counts"]["words"]
        measure["book_scenes"] = r["readiness"]["counts"]["scenes"]
        assert measure["book_words"] > 45000
        last_id = r["scenes"][-1]["id"]
        p.reload()
        expect(button("Resume manuscript")).to_be_visible()
        button("Resume manuscript").click()
        expect(edit).to_have_value(first)

        nav("Book plan")
        button("Rename volume", p.locator("#book-structure")).click()
        d = dialog("Rename volume")
        d.get_by_label("New volume name or number", exact=True).fill("Winter crossings")
        button("Save", d).click()
        expect(d).not_to_be_visible()
        assert disk()["scenes"][0]["volume"] == "Winter crossings"
        assert disk()["scenes"][0]["text"] == first
        p.locator("#write-opening").click()
        started = perf_counter()
        p.locator("#editor-scene-picker").select_option(last_id)
        expect(p.get_by_label("Scene title", exact=True)).to_have_value("Crossing 72")
        expect(edit).to_have_value(prose(72))
        measure["jump_to_scene_72_ms"] = round((perf_counter() - started) * 1000)
        saved(p, prose(72) + "\n\nThe ferry made it home.")
        p.reload()
        button("Resume manuscript").click()
        expect(p.get_by_label("Scene title", exact=True)).to_have_value("Crossing 72")
        expect(edit).to_have_value(prose(72) + "\n\nThe ferry made it home.")

        button("Read").click()
        started = perf_counter()
        p.get_by_label("Reading scope", exact=True).select_option("book")
        expect(p.locator(".reader-scene")).to_have_count(6)
        measure["whole_book_first_page_ms"] = round((perf_counter() - started) * 1000)
        expect(p.locator(".reader-folio")).to_contain_text("<em>Only a literal tag.</em>")
        assert p.locator(".reader-folio em").count() == 0
        shot("3-whole-manuscript-en.png")
        button("Show more scenes").click()
        expect(p.locator(".reader-scene")).to_have_count(12)
        p.get_by_label("Reading scope", exact=True).select_option("volume")
        expect(p.locator(".reader-volume")).to_have_count(1)
        expect(p.locator(".reader-volume h2")).to_have_text("Volume 3")

        nav("Export")
        d = dialog("Export manuscript")
        d.get_by_label("Only scenes marked Final", exact=True).check()
        expect(button("Download file", d)).to_be_disabled()
        expect(d).to_contain_text("No nonempty finals")
        shot("4-publishing-preflight-en.png")
        d.get_by_label("Only scenes marked Final", exact=True).uncheck()
        d.get_by_label("Scope", exact=True).select_option("3")
        with p.expect_download() as job:
            button("Download file", d).click()
        with zipfile.ZipFile(job.value.path()) as z:
            xml = "".join(z.read(n).decode("utf-8") for n in z.namelist() if n.endswith(".xhtml"))
            assert "Marker 072" in xml and "Marker 001" not in xml
        expect(d).not_to_be_visible()

        button("Write").click()
        p.get_by_label("Scene status", exact=True).select_option("final")
        button("Mark final", dialog("Mark this scene final?")).click()
        expect(p.get_by_label("Scene status", exact=True)).to_have_value("final")
        saved(p, prose(72) + "\n\nChanged after approval.")
        expect(p.get_by_label("Scene status", exact=True)).to_have_value("review")

        other = ctx.new_page()
        other.on("pageerror", lambda e: errors.append(str(e)))
        other.goto(url)
        button("Resume manuscript", other).click()
        expect(other.get_by_label("Scene title", exact=True)).to_have_value("Crossing 72")
        saved(other, "The other window saved this revision.")
        edit.fill("Uncommitted copy from the original window.")
        p.keyboard.press("Control+s")
        expect(p.locator("#save-badge")).to_contain_text("Not saved")
        p.locator("#save-badge").click()
        d = dialog("Working text is not saved")
        button("Keep as a recovery copy", d).click()
        expect(d).not_to_be_visible()
        expect(p.get_by_role("heading", name="Recovery", exact=True)).to_be_visible()
        button("Review", p.locator(".recovery-panel")).click()
        d = dialog("Review working copy")
        expect(d).to_contain_text("The other window saved this revision.")
        expect(d).to_contain_text("Uncommitted copy from the original window.")
        button("Save as separate scene", d).click()
        expect(p.get_by_label("Scene title", exact=True)).to_have_value(re.compile("recovered"))
        expect(edit).to_have_value("Uncommitted copy from the original window.")
        assert next(s for s in disk()["scenes"] if s["id"] == last_id)["text"] == "The other window saved this revision."
        button("Scene details", p.locator(".scene-tools")).click()
        d = dialog("Scene details")
        button("Archive scene", d).click()
        button("Archive scene", dialog("Archive this scene?")).click()
        assert len(disk()["archived_scenes"]) == 1
        nav("Book plan")
        archive = p.locator("summary").filter(has_text=re.compile(r"^Archived scenes ·"))
        archive.click()
        with p.expect_response(lambda r:r.url.endswith("/api/unarchive_scene")) as unarchive:
            button("Restore", archive.locator("..")).click()
        assert unarchive.value.ok
        assert len(disk()["archived_scenes"]) == 0
        other.close()

        nav("Book plan")
        button("Back up book").click()
        d = dialog("Back up this book")
        with p.expect_download() as job:
            button("Download backup", d).click()
        out = Path(home) / "backup-qa.zip"
        job.value.save_as(out)
        assert zipfile.is_zipfile(out)
        nav("Library")
        button("Import backup").click()
        d = dialog("Import a book backup")
        d.get_by_label("Backup ZIP file", exact=True).set_input_files(out)
        button("Import as a new book", d).click()
        expect(d).not_to_be_visible()
        assert len(data("bootstrap", {})["projects"]) == 2

        p.set_viewport_size({"width": 390, "height": 844})
        assert p.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        expect(p.locator(".sidebar")).not_to_be_visible()
        button("Menu").click()
        expect(p.locator(".sidebar")).to_be_visible()
        nav("Keyboard")
        d = dialog("Keyboard controls")
        expect(d).to_contain_text("Alt + Shift + F")
        p.keyboard.press("Escape")
        p.keyboard.press("Escape")
        button("Русский").click()
        expect(p.get_by_role("heading", name="Тома, главы и сцены", exact=True)).to_be_visible()
        shot("5-book-plan-ru-narrow.png")
        assert not errors, errors
        assert not external, external
        ctx.close()
        browser.close()
    print(json.dumps(measure, ensure_ascii=False))
    print("PASS: structured rehearsal and manual outlines; selective and duplicate-safe planning; long manuscript; whole-book reading; export preflight; approval demotion; conflicting copy recovery; archive/restore; backup import; RU/EN narrow window; no external requests or JS errors.")


def launcher(home):
    server = subprocess.Popen(
        [sys.executable, str(ROOT / "app.py"), "--no-browser"],
        env={**os.environ, "AI_LITERARY_STUDIO_HOME": home},
        stdout=subprocess.PIPE,
        text=True,
    )
    url = server.stdout.readline().strip()
    if not url.startswith("http://127.0.0.1:"):
        server.terminate()
        raise RuntimeError("The test launcher could not start.")
    return server, url


def stop(server):
    server.terminate()
    try:
        server.wait(timeout=8)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait()


def main():
    parser = argparse.ArgumentParser(description='Writer-journey acceptance through the real app and browser; uses only synthetic text.')
    parser.add_argument("--capture", type=Path, help="directory for synthetic QA screenshots")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="als-writer-journey-") as home:
        server, url = launcher(home)
        try:
            run(home, url, args.capture)
        finally:
            stop(server)
        server, new_url = launcher(home)
        try:
            with sync_playwright() as pw:
                b = pw.chromium.launch(executable_path=os.getenv("ALS_CHROMIUM"),
                    args=["--disable-background-networking"])
                p = b.new_page()
                p.goto(new_url)
                expect(p.get_by_role("heading", name="Моя библиотека", exact=True)).to_be_visible()
                p.get_by_role("button", name="Продолжить рукопись", exact=True).click()
                expect(p.get_by_label("Текст рукописи", exact=True)).to_have_value(re.compile("Marker 001"))
                expect(p.get_by_label("Название сцены", exact=True)).to_have_value("Crossing 01")
                b.close()
            print("PASS: Russian interface and last scene persisted after a full launcher restart and fresh browser profile.")
        finally:
            stop(server)


if __name__ == "__main__":
    main()

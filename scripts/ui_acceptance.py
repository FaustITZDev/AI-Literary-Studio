import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import urlparse
import zipfile

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def run(work, url):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.getenv("ALS_CHROMIUM"),
            args=["--disable-dev-shm-usage", "--disable-background-networking"],
        )
        page = browser.new_page(viewport={"width": 1360, "height": 880}, accept_downloads=True)
        page.set_default_timeout(10000)
        errors, external = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))

        def filter_request(route):
            dst = route.request.url
            if urlparse(dst).scheme in {"http", "https"} and not dst.startswith(url):
                external.append(dst)
                route.abort()
            else:
                route.continue_()

        page.route("**/*", filter_request)

        def button(name, scope=page):
            return scope.get_by_role("button", name=name, exact=True)

        def click(name, scope=page):
            button(name, scope).first.click()

        def dialog(name):
            view = page.get_by_role("dialog", name=name, exact=True)
            view.wait_for()
            return view

        def nav(name):
            click(name, page.locator(".sidebar"))

        def fill(scope, label, content):
            scope.get_by_label(label, exact=True).fill(content)

        def pick(scope, label, token):
            scope.get_by_label(label, exact=True).select_option(token)

        def saved(text):
            fill(page, "Manuscript text", text)
            page.keyboard.press("Control+s")
            expect(button("Saved locally")).to_be_visible()

        page.goto(url)
        expect(page.get_by_role("heading", name="Моя библиотека", exact=True)).to_be_visible()
        click("Учебная книга")
        click("Создать", dialog("Создать учебную книгу?"))
        expect(page.get_by_role("heading", name="Атлас отливов", exact=True)).to_be_visible()
        click("Разобрать сцену")
        click("Проверить контекст")
        click("Показать пример", dialog("Инспектор контекста"))
        d = dialog("Сравнение правок")
        click("Выбрать всё", d)
        click("Принять выбранное", d)
        nav("Библия истории")
        click("Заметки")
        expect(page.locator("main .prose")).to_contain_text("Зерно книги")

        click("English")
        nav("Library")
        click("New book")
        d = dialog("New book")
        fill(d, "Title", "An Inland Sea")
        fill(d, "Premise", "A cartographer inherits a map whose coastline moves.")
        click("Create book", d)
        page.locator("#write-opening").click()
        saved("The salt tide still remembers.\n\n<em>Only a literal tag.</em>")
        click("Read")
        expect(page.locator(".read-text")).to_contain_text("<em>Only a literal tag.</em>")
        assert page.locator(".read-text em").count() == 0
        click("Write")
        click("New scene")
        d = dialog("New scene")
        fill(d, "Title", "The second shore")
        fill(d, "Volume", "2")
        fill(d, "Chapter", "3")
        click("Add", d)
        saved("A change of tide. Another change of tide. The tide changed before Mara could answer.")

        nav("Scene board")
        pick(page, "Move: The second shore", "review")
        lane = page.locator(".lane").filter(has=button("The second shore"))
        expect(lane.get_by_text("Review", exact=True).first).to_be_visible()
        click("Pacing")
        expect(page.get_by_role("table")).to_contain_text("Volume 2 · Chapter 3")
        click("Sequence")
        expect(page.get_by_role("heading", name="Manuscript order")).to_be_visible()

        nav("Story bible")
        click("Add")
        d = dialog("Add · Canon")
        fill(d, "Title", "Mara")
        fill(d, "What is true in this world?", "Cannot read the lighthouse log before dawn.")
        pick(d, "Status", "approved")
        click("Save", d)
        click("Knowledge")
        click("Add")
        d = dialog("Add · Knowledge")
        fill(d, "Character", "Mara")
        fill(d, "What does this character know?", "The bell is missing.")
        click("Save", d)
        expect(page.locator("main")).to_contain_text("The bell is missing.")
        click("Relationships")
        click("Add")
        d = dialog("Add · Relationships")
        fill(d, "From", "Mara")
        fill(d, "To", "The archivist")
        fill(d, "Relationship", "sibling")
        click("Save", d)
        page.get_by_role("group", name="Relationship map. The same records are listed below.").wait_for()
        click("Voice profile")
        click("Analyze a sample")
        d = dialog("Local voice analysis")
        fill(d, "Sample", "She kept each page away from salt. When someone knocked at the door, her pen stopped in the middle of a letter.")
        click("Measure rhythm", d)
        expect(d.get_by_label("Your reviewed profile")).not_to_have_value("")
        click("Use for this book", d)
        expect(page.locator("main .prose")).to_contain_text("Sample guide")

        click("Studio", page.locator(".mode-box"))
        nav("AI skills")
        click("New skill")
        d = dialog("New writing skill")
        fill(d, "Title", "Keep a promise")
        fill(d, "Instruction for the model", "Preserve the visible cost of every decision.")
        pick(d, "Scope", "scene")
        d.get_by_label("Scene", exact=True).select_option(index=2)
        click("Save", d)
        expect(page.get_by_role("heading", name="Keep a promise")).to_be_visible()
        nav("Orchestrator")
        click("Roles")
        click("New role")
        d = dialog("Book role")
        fill(d, "Title", "Tide historian")
        fill(d, "Operating instruction", "Track the tide by scene. Flag uncertainties without invention.")
        click("Save", d)
        expect(page.locator("main")).to_contain_text("Tide historian")
        click("Compose")
        pick(page, "Role", "writer")
        fill(page, "Task for this role", "Write a scene where the tide changes.")
        click("Inspect request")
        d = dialog("Context inspector")
        d.get_by_text("Context items", exact=False).first.click()
        expect(d).to_contain_text("Keep a promise")
        d.get_by_text("Exact text sent to the model", exact=True).click()
        expect(d.locator("pre").last).to_contain_text("Preserve the visible cost")
        click("Run rehearsal", d)
        d = dialog("Review changes")
        expect(button("Accept selected", d)).to_be_disabled()
        d.get_by_role("checkbox").first.check()
        click("Accept selected", d)
        nav("Manuscript")
        expect(page.get_by_label("Manuscript text", exact=True)).to_have_value(re.compile("There was a key"))
        print("PASS: RU Mentor; EN writing; literal text; volumes; board; canon; knowledge; graph; voice; scoped Skill; custom role; exact context; partial review.", flush=True)

        nav("Orchestrator")
        click("Draft arena")
        for letter, idx in (("A", 1), ("B", 2)):
            click("Prepare " + letter)
            click("Inspect this variant", dialog("Prepare a variant " + str(idx)))
            click("Run rehearsal", dialog("Context inspector"))
            d = dialog("Review changes")
            page.keyboard.press("Escape")
            d.wait_for(state="detached")
        cols = page.locator("main .card").filter(has=button("Add paragraph"))
        assert cols.count() >= 2
        click("Add paragraph", cols.nth(0))
        click("Add paragraph", cols.nth(1))
        click("Create proposal from paragraphs")
        click("Reject", dialog("Review changes"))
        click("Pipelines")
        click("Edit stages")
        d = dialog("Pipeline stages")
        pick(d, "Role", "critic")
        click("Add stage", d)
        click("Save", d)
        click("Start pipeline")
        d = dialog("New pipeline run")
        fill(d, "Shared brief for the roles", "Find the price of changing the chart.")
        click("Create", d)
        click("Inspect next stage")
        click("Run rehearsal", dialog("Context inspector"))
        d = dialog("Review changes")
        click("Select all", d)
        click("Accept selected", d)
        expect(page.locator("main")).to_contain_text("2 /")
        nav("Versions")
        click("Snapshot")
        d = dialog("Save a snapshot")
        fill(d, "Snapshot label", "Before the turn")
        click("Save", d)
        expect(page.locator("main")).to_contain_text("Before the turn")
        print("PASS: two-variant paragraph assembly; reject; workflow gate advances only after approval; snapshot.", flush=True)

        nav("Export")
        d = dialog("Export manuscript")
        pick(d, "File format", "epub")
        pick(d, "Scope", "2")
        with page.expect_download() as grab:
            click("Download file", d)
        out = Path(work) / "test.epub"
        grab.value.save_as(out)
        assert zipfile.is_zipfile(out)
        page.reload()
        expect(page.get_by_role("heading", name="My library", exact=True)).to_be_visible()
        page.get_by_role("button", name="An Inland Sea", exact=True).click()
        expect(page.get_by_role("heading", name="An Inland Sea", exact=True)).to_be_visible()
        page.set_viewport_size({"width": 390, "height": 844})
        click("Menu")
        nav("Scene board")
        expect(page.get_by_role("heading", name="Scene board", exact=True)).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        page.set_viewport_size({"width": 1360, "height": 880})

        nav("Manuscript")
        pick(page, "Scene status", "final")
        d = dialog("Mark this scene final?")
        d.get_by_role("checkbox").check()
        click("Mark final", d)
        nav("Orchestrator")
        page.get_by_role("button", name=re.compile(r"^Proposals")).first.click()
        expect(page.locator("main")).to_contain_text("Continuity analyst")
        nav("Versions")
        click("Branch")
        d = dialog("Branch this book")
        fill(d, "Title", "An Inland Sea: countercurrent")
        click("Create", d)
        page.locator("#write-opening").click()
        saved("A red wake crossed the harbour before dawn.")
        nav("Versions")
        click("Compare with original")
        d = dialog("Merge into original")
        d.get_by_role("checkbox").first.check()
        click("Merge selected scenes", d)
        expect(page.get_by_role("heading", name="An Inland Sea", exact=True)).to_be_visible()
        expect(page.get_by_label("Manuscript text", exact=True)).to_have_value("A red wake crossed the harbour before dawn.")
        nav("Story bible")
        click("Search book")
        d = dialog("Search book")
        fill(d, "Words or phrase", "wake")
        click("Search", d)
        click("Open", d)
        expect(page.get_by_label("Manuscript text", exact=True)).to_have_value("A red wake crossed the harbour before dawn.")

        nav("Connections")
        click("Add connection")
        d = dialog("New connection")
        pick(d, "Adapter", "custom")
        fill(d, "Connection name", "QA Cloud (not invoked)")
        fill(d, "Model ID", "qa-placeholder")
        fill(d, "API base URL", "https://example.invalid/v1")
        click("Save", d)
        nav("Orchestrator")
        click("Compose")
        fill(page, "Task for this role", "Test privacy guard; do not send.")
        page.get_by_label("Connection", exact=True).select_option(label="QA Cloud (not invoked) · Cloud")
        click("Inspect request")
        d = dialog("Context inspector")
        expect(d).to_contain_text("https://example.invalid/v1")
        consent = d.get_by_role("checkbox", name=re.compile("Send the reviewed text"))
        expect(consent).to_be_disabled()
        click("Send request", d)
        expect(d.get_by_role("alert")).to_contain_text("Confirm")
        d.get_by_text("Exact text sent to the model", exact=True).click()
        expect(consent).to_be_enabled()
        expect(consent).not_to_be_checked()
        page.keyboard.press("Escape")
        assert not errors, errors
        assert not external, external
        print("PASS: volume EPUB; persisted locale; responsive navigation; local rolling summary; branch merge; search jump; cloud blocked before consent; zero external browser calls or JS errors.")
        browser.close()


def main():
    with tempfile.TemporaryDirectory(prefix="studio-ui-e2e-") as work:
        env = {**os.environ, "AI_LITERARY_STUDIO_HOME": work}
        server = subprocess.Popen(
            [sys.executable, str(ROOT / "app.py"), "--no-browser"],
            stdout=subprocess.PIPE,
            text=True,
            env=env,
        )
        try:
            url = server.stdout.readline().strip()
            assert url.startswith("http://127.0.0.1:"), url
            run(work, url)
        finally:
            server.terminate()
            try:
                server.wait(timeout=8)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    main()

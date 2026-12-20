# Build, verify and release

**AI Literary Studio 1.4.0 RC1** targets Windows 10 and 11 x64. These source archives carry no assembled installer.
From an extracted source folder with Python 3.11+ (sqlite3, ssl, ctypes and standard library):

```console
python app.py
python -m unittest discover -s tests -v
python -m unittest discover -s tests_core -v
python app.py --self-test
```

The source launcher `Start Studio.cmd` uses installed Python. A separately built portable package includes its own runtime. The app binds only to `127.0.0.1` on an OS-assigned ephemeral port, not your LAN. There are no CDN assets, first-launch package installs or implicit model downloads. The browser has its own independent policies.

The self-test temporarily overrides the data root, creates synthetic text, exercises the delivered HTTP API including rehearsal, opens all seven publishing outputs and verifies backup/restore as a separate book. It does not read or modify an existing manuscript, contact a cloud provider or require a key. Optional checks:

- `python scripts/browser_smoke.py --capture ./qa-images` requires Playwright and a Chromium-family browser. Set `STUDIO_BROWSER` to an installed executable or install the corresponding Playwright browser. Outside-origin requests are blocked.
- `python scripts/ui_acceptance.py`: extended hands-on test of the actual editor, proposal review, arena, branches and consent on synthetic data. Use `ALS_CHROMIUM` or install Playwright's own browser. `python scripts/full_book_check.py` reproduces the three-volume publishing test.
- `python scripts/shell_stress.py` exercises the running local process: overlapping author reads, interrupted upload, a resumed authenticated download, independent restore, duplicate start and immediate relaunch.
- `ALS_CHROMIUM=/path/to/chromium python scripts/window_acceptance.py` resizes the real Chromium viewport after starting Studio, keeps the actual editor mounted, checks caret/selection and command palette geometry, and checks for external requests. It does not exercise the Windows maximize button.
- `ALS_CHROMIUM=/path/to/chromium python scripts/idle_acceptance.py --seconds 65 --windows 2` measures the real Studio `--browser` launcher using a local opener receipt and two headless Chromium windows. The comparable older run uses `--app /path/to/1.2.0/app.py`. Read CPU clock ticks, RSS and context switches as a local observation, not a guarantee of CPU/RAM on another machine. Browser RSS is summed per process and includes double-counted shared pages.
- `pdftotext` and `pdffonts` let the tests independently recover the Cyrillic text and inspect the embedded font. [EPUBCheck](https://github.com/w3c/epubcheck) checks the EPUB 3 manifest, spine, navigation and documents. The [original FictionBook XSD](https://github.com/gribuser/fb2) validates FB2.

## Source editions

Run `python scripts/build_source.py --both` from the commented tree to produce the GitHub source ZIP, the commented source ZIP and their SHA-256 manifest under `dist/`. The default command writes only the GitHub source ZIP. It works from either tree. Clean builds remove Python comments and docstrings with token and syntax-tree checks. Other source formats follow the comment conventions in this repository. Preserve legal notices and read the files before publishing. The same test suites run on both editions.

For an offline Windows build, use the local runtime archive as shown below. The full Windows release verifier expects four artifacts. Keep that output separate from the two source editions.

## Release artifacts

```console
python scripts/build_source.py --out ../release
python scripts/build_windows.py --runtime ../python-3.14.11-embed-amd64.zip --out ../release --installer --makensis makensis
python scripts/release_checksums.py ../release
python scripts/verify_release.py ../release
# Optional independent extraction/byte comparison of setup itself:
python scripts/verify_release.py ../release --nsis-checker /usr/bin/7z
```

The installer requires NSIS 3 with Unicode support. Pass a full path to makensis if it is not in PATH (for example `C:\Program Files (x86)\NSIS\makensis.exe`). Omit `--installer` to build just the portable ZIP. Omit `--runtime` to download the [official pinned Windows AMD64 distribution](https://www.python.org/downloads/release/python-31411/) at **build time only**. Its SHA-256 is mandatory in both paths. A clean source/portable ZIP uses a file allowlist, fixed timestamps, pinned runtime/launcher and no private working-directory state. Compression may vary with zlib builds; the **installer** links an NSIS stub and is not guaranteed bit-for-bit reproducible. Windows code signing is not configured.

`--stage path-to-empty-directory` creates a ready-to-run directory for QA. The setup wrapper ZIP contains the exact raw EXE and a bilingual readme. Hash verification and running extracted checkout files with a host interpreter do not prove that the Windows GUI/installer ran on Windows 10 or 11. Native disposable-machine gate (Windows PowerShell 7; **do not run it on a live installation**):

```powershell
./scripts/windows_acceptance.ps1 -Release ../release
# If a verified 1.0.0 setup.exe is available, also exercise real migration:
./scripts/windows_acceptance.ps1 -Release ../release -PreviousInstaller 'C:\QA\AI-Literary-Studio-1.2.0-windows-x64-setup.exe'
```

This gates the actual Windows launcher extracted to a Cyrillic path, portable and installed executable receipts, duplicate launch, immediate restart, isolated portable workspace, installed shortcut, workspace and installed-program locks, same-user DPAPI across two processes and repair, and removal without loss of the book or unrelated files. The GitHub workflow invokes it on Windows Server 2022 and 2025 runners; it is a reproducible recipe, not a prior CI success, and does not replace signed release acceptance on Windows 10/11 workstations.

The main portable EXE needs no install and shares the normal library `%LOCALAPPDATA%\AI Literary Studio`. The explicit `Open isolated portable library.cmd` keeps a separate `Studio Library` beside the full portable copy, on a writable local disk; do not unplug it during writes. It does not migrate old books. Use project ZIP bundles to move individual books. DPAPI keys cannot be used on another device/account. Linux source runs use `~/.local/share/AI Literary Studio`. To isolate author data or tests, set `AI_LITERARY_STUDIO_HOME` to a separate directory before starting Studio or use the explicit `--workspace path` option. Ordinary portable and installed starts never silently change this directory. The OS lock prevents two desktop writers for the same workspace. Close all app windows or use Quit Studio before updates/uninstallation. The setup acquires the workspace lock and an independent installed-program lock, stages under the default per-user program path, and only then switches the complete program and shortcuts. The uninstaller deletes only known program files and shortcuts, not books. A recognized 1.0 default-path install is cleaned from the old layout only after successful replacement. A custom 1.0 install is left untouched; use the new shortcut and remove a custom old installation separately before customizing its path again. Do not copy or share `credentials`; for manual backup use `projects` and optionally your customized global `skills`.

**Приёмка на Windows:** отдельно проверить чистую установку под обычным пользователем, ярлык, открытие из каталога с пробелами и кириллицей, создание книги, переключение языка, реальную локальную модель, повторное открытие, ключ DPAPI после перезапуска, семь вариантов экспорта и удаление приложения без потери проектов. Облачный тест только с разрешения владельца ключа, недорогой моделью и синтетическим отрывком. Проверки в Linux и даже Windows Server CI не заменяют эти два приёмочных прогона.

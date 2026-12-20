# Third-party notices / Лицензии

Original application code, UI and editorial instructions: MIT (`LICENSE`). This does not impose that license on your manuscript.

- **CPython 3.14.11 embeddable distribution, Windows AMD64**: [official release, SBOM and checksums](https://www.python.org/downloads/release/python-31411/). Bundles Python, SQLite, TLS libraries, Visual C++ runtimes and further components under their respective terms. Redistributed original notices in `runtime/LICENSE.txt`. Runtime archive SHA-256: `52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964`.
- **distlib 0.4.4 w64.exe**: relocatable Windows GUI entry point from pip's vendored distlib. [Launcher documentation](https://distlib.readthedocs.io/en/stable/tutorial.html#specifying-the-interpreter). Original stub SHA-256: `55b21889fd3d28799b834fba3d29482e7aa1b0519864b790e3914af7cdda666b`. See `packaging/licenses/distlib-LICENSE.txt` (portable: `licenses/distlib-LICENSE.txt`).
- **DejaVu Serif** bundled with the PDF writer. Bitstream Vera license and public-domain DejaVu additions. Original notice: `exports/fonts/LICENSE-DejaVu.txt` (portable: `licenses/DejaVu.txt`). [DejaVu](https://dejavu-fonts.github.io/).
- **NSIS**: optional per-user installer uses an NSIS stub. Full notices: `packaging/licenses/NSIS-copyright.txt` (portable: `licenses/NSIS-copyright.txt`). [NSIS](https://nsis.sourceforge.io/License).
- Windows and the existing desktop browser are not bundled. No weights, paid API subscriptions or third-party studios are redistributed. Chromium/Playwright, Poppler, Pandoc, fontTools, EPUBCheck and FictionBook schemas are optional developer tools, not runtime dependencies.

Лицензия MIT относится к коду и документации студии, а не к рукописям. Комплект не содержит весов моделей. Использование API регулируется условиями выбранного поставщика.

import argparse
from pathlib import Path

if __package__:
    from .build_windows import VERSION, ROOT, zwrite, sha
    from .source_clean import without_comments
else:
    from build_windows import VERSION, ROOT, zwrite, sha
    from source_clean import without_comments

NAME = f"AI-Literary-Studio-{VERSION}"
FILES = ("app.py", "README.md", "requirements.txt", "LICENSE", ".gitignore", "Start Studio.cmd")
ALLOWED = {
    "core": {".py", ".md", ".json"},
    "skills": {".md", ".json", ".txt"},
    "ui": {".html", ".css", ".js", ".svg", ".ico", ".woff2", ".png", ".md"},
    "exports": {".py", ".ttf", ".json", ".txt"},
    "scripts": {".py", ".ps1"},
    "tests": {".py"},
    "tests_core": {".py"},
    "docs": {".md", ".png", ".txt"},
    "packaging": {".nsi", ".ico", ".svg", ".exe", ".txt", ".md"},
    ".github": {".yml", ".yaml"},
}


def inventory():
    paths = [ROOT / item for item in FILES]
    for folder, extensions in ALLOWED.items():
        paths.extend(p for p in (ROOT / folder).rglob("*")
                     if p.is_file() and p.suffix.lower() in extensions)
    for path in sorted(paths):
        relative = path.relative_to(ROOT)
        if set(relative.parts) & {"credentials", "projects", "jobs", "__pycache__", "Studio Library"}:
            continue
        if any((ROOT / parent).is_symlink() for parent in [relative, *relative.parents]):
            raise ValueError(f"Unexpected symlink in source inventory: {relative}")
        yield relative.as_posix(), path.read_bytes()


def build(out, both=False):
    original = dict(inventory())
    clean = {}
    for name, data in original.items():
        try:
            clean[name] = without_comments(name, data)
        except Exception as exc:
            raise ValueError(f"Review source format in {name}") from exc
    if both and original["app.py"] == clean["app.py"]:
        raise ValueError("Use the commented source tree to build both editions.")
    out.mkdir(parents=True, exist_ok=True)
    products = [(NAME, "source", clean)]
    if both:
        products.append((NAME + "-commented", "commented", original))
    checks = []
    for folder, suffix, files in products:
        target = out / f"{NAME}-{suffix}.zip"
        zwrite([(folder + "/" + name, data) for name, data in files.items()], target)
        checks.append(sha(target.read_bytes()) + "  " + target.name + "\n")
    if both:
        (out / "SHA256SUMS.txt").write_text("".join(checks), encoding="ascii", newline="\n")
    return "".join(checks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    parser.add_argument("--both", action="store_true", help="Also write the original commented edition")
    args = parser.parse_args()
    print(build(args.out, args.both), end="")

import ast
import io
import re
import tokenize
from pathlib import PurePath


def clean_python(source):
    tree = ast.parse(source)
    lines = source.splitlines(keepends=True)
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.COMMENT:
            row, col = token.start
            prefix = lines[row-1][:col].rstrip()
            lines[row-1] = prefix + "\n" if prefix else ""

    description = ast.get_docstring(tree, clean=False)
    for node in ast.walk(tree):
        if isinstance(node, ast.keyword) and isinstance(node.value, ast.Name) and node.value.id == "__doc__":
            idx = node.value.lineno-1
            lines[idx] = lines[idx].replace("description=__doc__", "description="+repr(description))
            node.value = ast.Constant(description)
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if ast.get_docstring(node, clean=False) is None:
            continue
        doc = node.body.pop(0)
        first = doc.lineno-1
        indent = lines[first][:doc.col_offset]
        lines[first:doc.end_lineno] = [""] * (doc.end_lineno-first)
        if not node.body and not isinstance(node, ast.Module):
            lines[first] = indent + "pass\n"
            node.body.append(ast.Pass())
    clean = "".join(lines).lstrip("\r\n")
    if ast.dump(tree) != ast.dump(ast.parse(clean)):
        raise ValueError("Code differs after removing documentation.")
    return clean


def without_comments(name, data):
    path = PurePath(name)
    ext = path.suffix.lower()
    prefixes = {".js":"//", ".ps1":"#", ".nsi":";", ".yml":"#", ".yaml":"#"}
    if path.name == "requirements.txt":
        prefixes[".txt"] = "#"
    if ext not in {*prefixes, ".py", ".css", ".svg", ".html"}:
        return data
    text = data.decode("utf-8-sig")
    if ext == ".py":
        text = clean_python(text)
    elif ext in prefixes:
        text = "".join(line for line in text.splitlines(keepends=True)
                       if not line.lstrip().startswith(prefixes[ext]))
    elif ext == ".css":
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    else:
        text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    return text.encode("utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8")

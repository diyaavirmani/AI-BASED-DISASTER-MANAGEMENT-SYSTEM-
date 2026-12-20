#!/usr/bin/env python3
"""Find slop in DisasterAI: broken files, dead modules, duplicates, stubs, markers.

Read-only, standard library only. Run from the repository root:
    python3 .claude/skills/disasterai-audit/scripts/slop_scan.py [--json]

Every hit is a lead. Read the code before calling it slop: a module nothing
imports may still be an entry point (a script, a notebook, a Docker command).
"""
import ast
import json
import os
import re
import sys
from collections import defaultdict

ROOT = os.getcwd()
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "env", "__pycache__", ".audit", "dist", "build", ".claude"}
MARKER = re.compile(r"INSTRUCTION\s+\d+|#\s*CELL\s+\d+|#\s*\d{2,3}\.\s+[A-Z]{2,}")
WORDS = re.compile(r"\b(placeholder|stub|dummy|simplified|for now|in production|TODO|FIXME|HACK)\b", re.I)
TEXT_EXT = (".py", ".js", ".jsx", ".ts", ".tsx", ".yml", ".yaml", ".toml", ".cfg", ".ini", ".sh", ".md", ".ipynb")
TEXT_NAMES = {"Dockerfile", "Makefile", "Procfile"}


def walk(pred):
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for f in files:
            if pred(f):
                yield os.path.join(d, f)


def rel(p):
    return os.path.relpath(p, ROOT)


def modname(p):
    r = rel(p)[:-3].replace(os.sep, ".")
    return r[: -len(".__init__")] if r.endswith(".__init__") else r


def read(p):
    try:
        with open(p, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def main():
    out = defaultdict(list)
    py_files = sorted(walk(lambda f: f.endswith(".py")))
    trees = {}
    for p in py_files:
        try:
            trees[p] = ast.parse(read(p), filename=p)
        except SyntaxError as e:
            out["does_not_parse"].append(f"{rel(p)}:{e.lineno} {e.msg}")

    modules = {modname(p): p for p in py_files}

    # --- import graph -------------------------------------------------------
    importers = defaultdict(set)
    for p, tree in trees.items():
        me = modname(p)
        pkg_parts = me.split(".") if p.endswith("__init__.py") else me.split(".")[:-1]
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ""
                if node.level:
                    keep = len(pkg_parts) - (node.level - 1)
                    base = ".".join(pkg_parts[:keep] + ([base] if base else []))
                names = [base] + [f"{base}.{a.name}" if base else a.name for a in node.names]
            for n in names:
                # credit the module and its parent packages
                parts = n.split(".")
                for i in range(len(parts), 0, -1):
                    cand = ".".join(parts[:i])
                    if cand in modules and cand != me:
                        importers[cand].add(p)
                        break

    # string references (uvicorn "src.api.main:app", Dockerfiles, notebooks, docs, CI)
    corpus = ""
    for p in walk(lambda f: f.endswith(TEXT_EXT) or f in TEXT_NAMES):
        if not p.endswith(".py"):
            corpus += read(p) + "\n"

    for m, p in sorted(modules.items()):
        if p.endswith("__init__.py") or rel(p).startswith("tests" + os.sep):
            continue
        src = read(p)
        is_entry = '__name__ == "__main__"' in src or "__name__ == '__main__'" in src
        code_users = {u for u in importers[m] if not rel(u).startswith("tests" + os.sep)
                      and not u.endswith("__init__.py")}
        init_users = {u for u in importers[m] if u.endswith("__init__.py")}
        test_users = {u for u in importers[m] if rel(u).startswith("tests" + os.sep)}
        referenced = m in corpus or rel(p) in corpus or os.path.basename(p)[:-3] in corpus.replace("-", "_")
        if f"{m}:app" in corpus:
            continue  # started by uvicorn/Docker, an entry point
        if not code_users:
            why = []
            if init_users:
                why.append("only re-exported by a package __init__")
            if test_users:
                why.append(f"only used by {len(test_users)} test file(s)")
            if is_entry:
                why.append("has a __main__ block (may be a script)")
            if referenced:
                why.append("named in docs/notebooks/config (check)")
            loc = src.count("\n")
            out["not_imported_by_app_code"].append(f"{rel(p)} ({loc} lines){': ' + '; '.join(why) if why else ''}")

    # --- duplicates ----------------------------------------------------------
    where_class = defaultdict(list)
    for p, tree in trees.items():
        seen = defaultdict(list)
        for node in tree.body:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                seen[node.name].append(node.lineno)
                if isinstance(node, ast.ClassDef) and not rel(p).startswith("tests"):
                    where_class[node.name].append(f"{rel(p)}:{node.lineno}")
        for name, lines in seen.items():
            if len(lines) > 1:
                out["defined_twice_in_one_file"].append(f"{rel(p)}: {name} at lines {', '.join(map(str, lines))}")
    for name, places in sorted(where_class.items()):
        if len(places) > 1:
            out["same_class_name_in_several_files"].append(f"{name}: {', '.join(places)}")

    # near-identical file names (typos such as lossess.py / losses.py)
    stems = defaultdict(list)
    for p in py_files:
        if p.endswith("__init__.py"):
            continue
        stem = re.sub(r"(.)\1+", r"\1", os.path.basename(p)[:-3]).replace("_", "")
        stems[stem].append(rel(p))
    for stem, ps in stems.items():
        if len(ps) > 1:
            out["near_identical_file_names"].append(", ".join(sorted(ps)))
    names = {os.path.basename(p)[:-3]: rel(p) for p in py_files if not p.endswith("__init__.py")}
    for a in names:
        for b in names:
            if a < b and len(a) > 4 and sorted(a) == sorted(b) and a != b:
                out["near_identical_file_names"].append(f"{names[a]}, {names[b]} (same letters)")

    # --- stubs ---------------------------------------------------------------
    for p, tree in trees.items():
        if rel(p).startswith("tests"):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            body = [s for s in node.body
                    if not (isinstance(s, ast.Expr) and isinstance(getattr(s, "value", None), ast.Constant))
                    and not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Call)
                             and "log" in ast.unparse(s.value.func).lower())]
            params = {a.arg for a in node.args.args}
            if len(body) != 1:
                continue
            s = body[0]
            reason = None
            if isinstance(s, ast.Pass):
                reason = "body is only `pass`"
            elif isinstance(s, ast.Return) and s.value is not None:
                v = s.value
                if isinstance(v, ast.Name) and v.id in params:
                    reason = f"returns its input `{v.id}` unchanged"
                elif isinstance(v, (ast.List, ast.Dict, ast.Tuple)) and not getattr(v, "elts", getattr(v, "keys", [1])):
                    reason = f"returns an empty {type(v).__name__.lower()}"
                elif isinstance(v, ast.BinOp) and all(isinstance(x, ast.Name) and x.id in params for x in (v.left, v.right)):
                    reason = f"returns `{ast.unparse(v)}`"
            if reason:
                out["stub_functions"].append(f"{rel(p)}:{node.lineno} {node.name}(): {reason}")
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and ast.unparse(node).startswith(("np.random.", "numpy.random.", "random.")):
                if "train" not in rel(p) and "augment" not in rel(p):
                    out["random_values_outside_training"].append(f"{rel(p)}:{node.lineno} {ast.unparse(node)}")

    # eager package imports
    for p, tree in trees.items():
        if p.endswith("__init__.py"):
            for node in tree.body:
                if isinstance(node, ast.ImportFrom) and node.level == 1 and len(node.names) >= 3:
                    out["eager_package_imports"].append(
                        f"{rel(p)}:{node.lineno} imports {len(node.names)} modules at package import")

    # --- markers and words ---------------------------------------------------
    for p in walk(lambda f: f.endswith((".py", ".js", ".jsx", ".ts", ".tsx"))):
        if "frontend" in rel(p) and "src" not in rel(p):
            continue
        for i, line in enumerate(read(p).splitlines(), 1):
            if MARKER.search(line):
                out["ai_instruction_markers"].append(f"{rel(p)}:{i} {line.strip()[:90]}")
            elif WORDS.search(line):
                out["placeholder_words"].append(f"{rel(p)}:{i} {line.strip()[:90]}")

    # --- notebooks and tiny files ---------------------------------------------
    for p in walk(lambda f: f.endswith(".ipynb")):
        try:
            cells = json.loads(read(p) or "{}").get("cells", [])
        except json.JSONDecodeError:
            cells = None
        if not cells:
            out["empty_notebooks"].append(f"{rel(p)} ({os.path.getsize(p)} bytes)")
    for p in py_files:
        if not p.endswith("__init__.py") and len(read(p).strip().splitlines()) <= 3:
            out["tiny_files"].append(f"{rel(p)} ({len(read(p).strip().splitlines())} lines)")

    if "--json" in sys.argv:
        print(json.dumps(out, indent=2))
        return
    order = ["does_not_parse", "near_identical_file_names", "defined_twice_in_one_file",
             "same_class_name_in_several_files", "stub_functions", "random_values_outside_training",
             "eager_package_imports", "not_imported_by_app_code", "empty_notebooks", "tiny_files",
             "ai_instruction_markers", "placeholder_words"]
    for key in order:
        items = out.get(key, [])
        print(f"\n== {key.replace('_', ' ')} ({len(items)})")
        for it in items[:60]:
            print(f"  {it}")
        if len(items) > 60:
            print(f"  ... {len(items) - 60} more (use --json)")


if __name__ == "__main__":
    main()

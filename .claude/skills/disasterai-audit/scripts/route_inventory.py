#!/usr/bin/env python3
"""List every FastAPI route in DisasterAI with its full path, method and auth.

Read-only, standard library only. Run from the repository root:
    python3 .claude/skills/disasterai-audit/scripts/route_inventory.py [--json]

How it works: it parses src/api/main.py for app.include_router(<module>.router,
prefix=...) and @app.<method>(...) routes, and each module in src/api/routes/
for APIRouter(prefix=..., dependencies=...) and @router.<method>(...) routes.
A route counts as authenticated when the router, the decorator or a function
parameter uses Depends/Security on a name that looks like an auth check
(auth, user, token, key, verify, login, role, admin, permission). Treat the
result as a lead and read the code to confirm.
"""
import ast
import json
import os
import sys

ROOT = os.getcwd()
MAIN = os.path.join(ROOT, "src", "api", "main.py")
ROUTES_DIR = os.path.join(ROOT, "src", "api", "routes")
METHODS = {"get", "post", "put", "patch", "delete", "head", "options", "websocket", "api_route"}
WRITE = {"POST", "PUT", "PATCH", "DELETE"}
AUTH_WORDS = ("auth", "user", "token", "key", "verify", "login", "role", "admin", "permission", "security")


def parse(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return ast.parse(fh.read(), filename=path), None
    except (OSError, SyntaxError) as exc:
        return None, f"{os.path.relpath(path, ROOT)}: cannot parse ({exc.__class__.__name__}: {exc})"


def const_str(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def kw(call, name):
    for k in call.keywords:
        if k.arg == name:
            return k.value
    return None


def looks_like_auth(node):
    """True if node contains Depends(x)/Security(x) where x's name looks like auth."""
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call) and getattr(sub.func, "id", getattr(sub.func, "attr", "")) in ("Depends", "Security"):
            target = sub.args[0] if sub.args else None
            name = ast.unparse(target).lower() if target is not None else ""
            if any(w in name for w in AUTH_WORDS):
                return True
    return False


def router_info(tree):
    """Return {router_var: (prefix, has_auth)} for APIRouter(...) assignments."""
    info = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            func = node.value.func
            if getattr(func, "id", getattr(func, "attr", "")) == "APIRouter":
                prefix = const_str(kw(node.value, "prefix")) or ""
                deps = kw(node.value, "dependencies")
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        info[t.id] = (prefix, bool(deps is not None and looks_like_auth(deps)))
    return info


def routes_in(tree, owner_names):
    """Yield (owner, method, path, lineno, func_name, has_auth) for decorated routes."""
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in node.decorator_list:
            if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)):
                continue
            owner = getattr(dec.func.value, "id", None)
            method = dec.func.attr
            if owner not in owner_names or method not in METHODS:
                continue
            path = const_str(dec.args[0]) if dec.args else const_str(kw(dec, "path"))
            if method == "api_route":
                methods_node = kw(dec, "methods")
                methods = [const_str(e) for e in getattr(methods_node, "elts", [])] or ["GET"]
            else:
                methods = ["WS" if method == "websocket" else method.upper()]
            has_auth = looks_like_auth(dec) or any(
                d is not None and looks_like_auth(d) for d in node.args.defaults + node.args.kw_defaults
            )
            for m in methods:
                yield owner, (m or "?").upper(), path or "", node.lineno, node.name, has_auth


def main():
    rows, problems = [], []
    main_tree, err = parse(MAIN)
    if err:
        problems.append(err)
    include = {}  # module name -> (include prefix, include has auth)
    app_auth = False
    if main_tree:
        for node in ast.walk(main_tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr == "include_router" and node.args:
                    target = node.args[0]
                    mod = getattr(getattr(target, "value", None), "id", None) or getattr(target, "id", None)
                    include[mod] = (const_str(kw(node, "prefix")) or "", looks_like_auth(node))
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "FastAPI":
                deps = kw(node, "dependencies")
                app_auth = bool(deps is not None and looks_like_auth(deps))
        for owner, m, path, line, fn, auth in routes_in(main_tree, {"app"}):
            rows.append(dict(method=m, path=path, where=f"src/api/main.py:{line}", func=fn,
                             auth=auth or app_auth, doubled=False))

    if os.path.isdir(ROUTES_DIR):
        for fname in sorted(os.listdir(ROUTES_DIR)):
            if not fname.endswith(".py") or fname == "__init__.py":
                continue
            mod = fname[:-3]
            path = os.path.join(ROUTES_DIR, fname)
            tree, err = parse(path)
            if err:
                problems.append(err)
                continue
            routers = router_info(tree)
            inc_prefix, inc_auth = include.get(mod, (None, False))
            if inc_prefix is None:
                problems.append(f"src/api/routes/{fname}: router is never included in main.py (routes unreachable)")
                inc_prefix = ""
            for owner, m, sub, line, fn, auth in routes_in(tree, set(routers)):
                r_prefix, r_auth = routers.get(owner, ("", False))
                full = (inc_prefix + r_prefix + sub) or "/"
                doubled = bool(inc_prefix and r_prefix and inc_prefix.rstrip("/") == r_prefix.rstrip("/"))
                rows.append(dict(method=m, path=full, where=f"src/api/routes/{fname}:{line}", func=fn,
                                 auth=auth or r_auth or inc_auth or app_auth, doubled=doubled))

    if "--json" in sys.argv:
        print(json.dumps({"routes": rows, "problems": problems}, indent=2))
        return

    print(f"{'METHOD':7} {'AUTH':5} {'PATH':55} WHERE")
    for r in sorted(rows, key=lambda r: (r["path"], r["method"])):
        flag = " [doubled prefix]" if r["doubled"] else ""
        print(f"{r['method']:7} {'yes' if r['auth'] else 'NO':5} {r['path']:55} {r['where']} ({r['func']}){flag}")
    open_writes = [r for r in rows if r["method"] in WRITE and not r["auth"]]
    print(f"\n{len(rows)} routes; {sum(not r['auth'] for r in rows)} without auth; "
          f"{len(open_writes)} change data without auth; {sum(r['doubled'] for r in rows)} with a doubled prefix.")
    for p in problems:
        print(f"PROBLEM: {p}")


if __name__ == "__main__":
    main()

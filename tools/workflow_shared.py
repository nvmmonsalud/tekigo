"""Find shared implementation functions and retain evidence per business and caller."""
import ast
from collections import defaultdict


def business_roots(catalog):
    roots = defaultdict(set)
    for flow in catalog["flows"]:
        for branch in flow["branches"]:
            for step in branch["steps"]:
                for ref in step.get("refs", []):
                    roots[ref].add(flow["id"])
    businesses = {flow["id"] for flow in catalog["flows"]}
    for feature in catalog.get("features") or []:
        if feature.get("business") in businesses:
            for ref in feature["refs"]:
                if ref["symbol"]:
                    roots[ref["symbol"]].add(feature["business"])
    return roots


def import_names(tree, module, package):
    aliases = {}
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            prefix = module.split(".")[:-node.level] if node.level else []
            path = prefix + (node.module or "").split(".")
            for alias in node.names:
                aliases[alias.asname or alias.name] = ".".join(filter(None, [*path, alias.name]))
        elif isinstance(node, ast.Import):
            for alias in node.names:
                local = alias.asname or alias.name.split(".")[0]
                aliases[local] = alias.name if alias.asname else local
    return {key: ("" if val == package else val.removeprefix(package + "."))
            for key, val in aliases.items()}


def body_nodes(node):
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        yield child
        yield from body_nodes(child)


def static_calls(package, root, functions):
    files = defaultdict(dict)
    for symbol, fn in functions.items():
        files[fn["path"]][fn["line"]] = symbol
    edges = defaultdict(set)
    for relative, lines in files.items():
        path = root / relative
        module = ".".join(path.relative_to(package).with_suffix("").parts)
        tree = ast.parse(path.read_text(encoding="utf-8"))
        aliases = import_names(tree, module, package.name)
        for node in ast.walk(tree):
            caller = lines.get(getattr(node, "lineno", None))
            if not caller or not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            nodes = list(body_nodes(ast.Module(body=node.body, type_ignores=[])))
            local = {n.id for n in nodes if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
            local.update(n.arg for n in ast.walk(node.args) if isinstance(n, ast.arg))
            for call in nodes:
                if not isinstance(call, ast.Call):
                    continue
                expr, attrs = call.func, []
                while isinstance(expr, ast.Attribute):
                    attrs.insert(0, expr.attr)
                    expr = expr.value
                if not isinstance(expr, ast.Name):
                    continue
                name = expr.id
                if name in {"self", "cls"} and attrs and caller.count(".") > module.count(".")+1:
                    prefix = caller.rsplit(".", 1)[0]
                elif name in local:
                    continue
                else:
                    prefix = aliases.get(name, module + "." + name)
                target = ".".join(filter(None, [prefix, *attrs]))
                if target in functions:
                    edges[caller].add(target)
    return edges


def report(catalog, package, root, observed=None):
    """Static paths originate at mapped business functions. Runtime edges use the active business stack."""
    functions = catalog["functions"]
    edges = static_calls(package, root, functions)
    roots = business_roots(catalog)
    usage = defaultdict(dict)
    def edge(target, business, caller):
        return usage[target].setdefault((business, caller), {"business": business, "caller": caller,
                                                              "static": False, "tests": []})
    for flow in catalog["flows"]:
        business = flow["id"]
        pending = [key for key, ids in roots.items() if business in ids]
        seen = set()
        while pending:
            caller = pending.pop()
            if caller in seen:
                continue
            seen.add(caller)
            for target in edges.get(caller, ()):
                edge(target, business, caller)["static"] = True
                pending.append(target)
    indexes = {name: i for i, name in enumerate(catalog["tests"])}
    for (business, caller, target), tests in (observed or {}).items():
        edge(target, business, caller)["tests"] = sorted(indexes[t] for t in tests)
    declared = defaultdict(list)
    for feature in catalog.get("features") or []:
        if feature.get("business") == "0":
            for ref in feature["refs"]:
                if ref["symbol"]:
                    declared[ref["symbol"]].append(feature["id"])
    rows = []
    for target in sorted(usage.keys() | declared.keys()):
        sites = usage[target]
        if target in declared or len({business for business, caller in sites}) >= 2:
            rows.append({"symbol": target, "ids": sorted(declared.get(target, [])),
                         "calls": [sites[key] for key in sorted(sites)]})
    return {"measured": observed is not None, "functions": rows}

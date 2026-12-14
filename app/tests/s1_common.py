"""Shared helpers for the S1 tests. Python 3 stdlib only. Run everything with `python3 -I`: the script folder is NOT on sys.path,
so every module is loaded by explicit path (same approach as rulepacks/_contracts/ICI_0_1/test_pack.py)."""
import importlib.util, json, os, pathlib, re, shutil, subprocess, sys, tempfile

sys.dont_write_bytecode = True
TESTS = pathlib.Path(__file__).resolve().parent
APP = TESTS.parent
ROOT = APP.parent
METHODS = ("get", "put", "post", "delete", "patch")


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


class DuplicateKey(ValueError):
    pass


def _no_dups(pairs):
    seen = {}
    for k, v in pairs:
        if k in seen:
            raise DuplicateKey(k)
        seen[k] = v
    return seen


def _no_constants(name):
    raise ValueError("non-finite number literal " + name)


def load_json_strict(path):
    return json.loads(pathlib.Path(path).read_text(encoding="utf-8"), object_pairs_hook=_no_dups, parse_constant=_no_constants)


def spec():
    return load_json_strict(APP / "api" / "openapi.json")


def perms():
    return load_json_strict(APP / "api" / "permissions.json")


def params():
    return load_json_strict(APP / "config" / "params.json")


def operations(doc):
    for path, item in doc["paths"].items():
        for method, op in item.items():
            if method in METHODS:
                yield path, method, op


def resolve(doc, ref):
    assert ref.startswith("#/"), ref
    node = doc
    for part in ref[2:].split("/"):
        node = node[part]
    return node


def walk(node):
    yield node
    if isinstance(node, dict):
        for v in node.values():
            yield from walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from walk(v)


def deref(doc, node):
    while isinstance(node, dict) and "$ref" in node:
        node = resolve(doc, node["$ref"])
    return node


def schema_property_names(doc, schema, _seen=None):
    """All property names reachable from a schema, following $ref. Opaque (x-opaque) subtrees are not entered."""
    seen = _seen if _seen is not None else set()
    names = set()
    if isinstance(schema, dict) and "$ref" in schema:
        if schema["$ref"] in seen:
            return names
        seen.add(schema["$ref"])
        return schema_property_names(doc, resolve(doc, schema["$ref"]), seen)
    if not isinstance(schema, dict) or schema.get("x-opaque"):
        return names
    for k, v in schema.get("properties", {}).items():
        names.add(k)
        names |= schema_property_names(doc, v, seen)
    if isinstance(schema.get("items"), dict):
        names |= schema_property_names(doc, schema["items"], seen)
    return names


def read_text(path):
    return pathlib.Path(path).read_text(encoding="utf-8")


def all_files(*roots, suffixes=None):
    out = []
    for r in roots:
        for p in sorted(pathlib.Path(r).rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts and (suffixes is None or p.suffix in suffixes):
                out.append(p)
    return out


_JAVA_CACHE = {}


def java_classes():
    """Compile src/main + src/test once per process with the JDK's own compiler. Returns (class_dir, None) or (None, reason)."""
    if "r" in _JAVA_CACHE:
        return _JAVA_CACHE["r"]
    java = shutil.which("java")
    if not java:
        _JAVA_CACHE["r"] = (None, "SKIPPED_NO_JDK: no java on PATH")
        return _JAVA_CACHE["r"]
    out = tempfile.mkdtemp(prefix="s1_cls_")
    r = subprocess.run([java, str(APP / "tools" / "JavaBuild.java"), out, str(APP / "src" / "main" / "java"), str(APP / "src" / "test" / "java")],
                       capture_output=True, text=True, timeout=240)
    if r.returncode != 0:
        _JAVA_CACHE["r"] = (None, "COMPILE_FAILED: " + (r.stdout + r.stderr)[-600:])
    else:
        _JAVA_CACHE["r"] = (out, None)
    return _JAVA_CACHE["r"]

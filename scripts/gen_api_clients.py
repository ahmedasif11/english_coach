#!/usr/bin/env python3
"""Generate minimal TypeScript and Dart API v1 clients from contracts/openapi.v1.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

_REPO = Path(__file__).resolve().parents[1]
_OPENAPI = _REPO / "contracts" / "openapi.v1.json"
_TS_OUT = _REPO / "clients" / "ts" / "api_v1.ts"
_DART_OUT = _REPO / "clients" / "dart" / "api_v1.dart"
_DART_LIB_OUT = _REPO / "clients" / "dart" / "lib" / "api_v1.dart"


def _load_openapi() -> dict[str, Any]:
    return json.loads(_OPENAPI.read_text(encoding="utf-8"))


def _path_constants(spec: dict[str, Any]) -> list[str]:
    paths = spec.get("paths", {})
    return sorted(p for p in paths if p.startswith("/api/v1"))


def _schema_name(ref: str) -> str:
    return ref.rsplit("/", 1)[-1]


def _response_schema_names(spec: dict[str, Any]) -> list[str]:
    names: set[str] = set()
    schemas = spec.get("components", {}).get("schemas", {})
    for path_item in spec.get("paths", {}).values():
        if not isinstance(path_item, dict):
            continue
        for operation in path_item.values():
            if not isinstance(operation, dict):
                continue
            for response in operation.get("responses", {}).values():
                if not isinstance(response, dict):
                    continue
                content = response.get("content", {}).get("application/json", {})
                ref = content.get("schema", {}).get("$ref")
                if isinstance(ref, str):
                    names.add(_schema_name(ref))
    return sorted(n for n in names if n in schemas)


def _collect_ref_schemas(spec: dict[str, Any], roots: list[str]) -> list[str]:
    schemas = spec.get("components", {}).get("schemas", {})
    seen: set[str] = set()
    queue = list(roots)

    def enqueue_ref(ref: str) -> None:
        name = _schema_name(ref)
        if name in schemas and name not in seen:
            seen.add(name)
            queue.append(name)

    while queue:
        name = queue.pop(0)
        schema = schemas.get(name)
        if not isinstance(schema, dict):
            continue
        for prop in schema.get("properties", {}).values():
            if not isinstance(prop, dict):
                continue
            if "$ref" in prop:
                enqueue_ref(prop["$ref"])
            items = prop.get("items")
            if isinstance(items, dict) and "$ref" in items:
                enqueue_ref(items["$ref"])
    return sorted(seen)


def _ts_type(prop: dict[str, Any], required: bool) -> str:
    if "$ref" in prop:
        return _schema_name(prop["$ref"])
    kind = prop.get("type")
    if kind == "string":
        return "string"
    if kind == "integer":
        return "number"
    if kind == "number":
        return "number"
    if kind == "boolean":
        return "boolean"
    if kind == "array":
        item = prop.get("items", {})
        inner = _ts_type(item, True)
        return f"{inner}[]"
    if kind == "object":
        return "Record<string, unknown>"
    return "unknown"


def _emit_ts(spec: dict[str, Any]) -> str:
    lines = ["// Generated from contracts/openapi.v1.json — do not edit.", ""]
    for path in _path_constants(spec):
        slug = path.strip("/").replace("/api/v1/", "").replace("/", "_")
        slug = slug.replace("{", "").replace("}", "").upper()
        const = ("PATH_" + slug).replace("-", "_")
        lines.append(f'export const {const} = "{path}";')
    lines.append("")

    schemas = spec.get("components", {}).get("schemas", {})
    for name in _collect_ref_schemas(spec, _response_schema_names(spec)):
        schema = schemas[name]
        props = schema.get("properties", {})
        required = set(schema.get("required", []))
        lines.append(f"export type {name} = {{")
        for key, prop in props.items():
            optional = "" if key in required else "?"
            lines.append(f"  {key}{optional}: {_ts_type(prop, key in required)};")
        lines.append("};")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _dart_type(prop: dict[str, Any]) -> str:
    if "$ref" in prop:
        return _schema_name(prop["$ref"])
    kind = prop.get("type")
    if kind == "string":
        return "String"
    if kind == "integer":
        return "int"
    if kind == "number":
        return "double"
    if kind == "boolean":
        return "bool"
    if kind == "array":
        item = prop.get("items", {})
        return f"List<{_dart_type(item)}>"
    if kind == "object":
        return "Map<String, dynamic>"
    return "dynamic"


def _emit_dart(spec: dict[str, Any]) -> str:
    lines = ["// Generated from contracts/openapi.v1.json — do not edit.", ""]
    for path in _path_constants(spec):
        parts = path.strip("/").replace("api/v1/", "").replace("{", "").replace("}", "").split("/")
        const = "path" + "".join(
            "".join(word.capitalize() for word in part.split("-")) for part in parts
        )
        lines.append(f"const String {const} = '{path}';")
    lines.append("")

    schemas = spec.get("components", {}).get("schemas", {})
    for name in _collect_ref_schemas(spec, _response_schema_names(spec)):
        schema = schemas[name]
        props = schema.get("properties", {})
        required = set(schema.get("required", []))
        lines.append(f"class {name} {{")
        def optional_field_type(dart_t: str) -> str:
            return dart_t if dart_t == "dynamic" else f"{dart_t}?"

        for key, prop in props.items():
            dart_t = _dart_type(prop)
            if key in required:
                lines.append(f"  final {dart_t} {key};")
            else:
                lines.append(f"  final {optional_field_type(dart_t)} {key};")
        if props:
            ctor_args = ", ".join(
                (f"required this.{k}" if k in required else f"this.{k}")
                for k in props
            )
            lines.append(f"  const {name}({{{ctor_args}}});")
        else:
            lines.append(f"  const {name}();")
        lines.append("}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    if not _OPENAPI.is_file():
        print(f"missing {_OPENAPI}", file=sys.stderr)
        return 1
    spec = _load_openapi()
    _TS_OUT.parent.mkdir(parents=True, exist_ok=True)
    _DART_OUT.parent.mkdir(parents=True, exist_ok=True)
    _DART_LIB_OUT.parent.mkdir(parents=True, exist_ok=True)
    _TS_OUT.write_text(_emit_ts(spec), encoding="utf-8")
    dart_src = _emit_dart(spec)
    if _DART_LIB_OUT.exists() and _DART_LIB_OUT.samefile(_DART_OUT):
        _DART_LIB_OUT.unlink()
    _DART_OUT.write_text(dart_src, encoding="utf-8")
    _DART_LIB_OUT.write_text(dart_src, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
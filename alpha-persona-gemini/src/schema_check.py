"""작은 JSON Schema 검사기(외부 패키지 없이). data/config/debate_api.schema.json이 쓰는 기능만 지원한다:
type, required, properties, additionalProperties(false), items, enum, pattern, minLength, minItems, maxItems, $ref(#/$defs/..).
백엔드는 같은 스키마 파일을 표준 검사기(jsonschema, ajv 등)로 쓰면 된다."""
from __future__ import annotations

import json
import re
from pathlib import Path

_TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


def _is(v, t: str) -> bool:
    if t == "integer":
        return isinstance(v, int) and not isinstance(v, bool)
    if t == "number":
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    return isinstance(v, _TYPES[t])


def errors(value, schema: dict, root: dict | None = None, path: str = "$") -> list[str]:
    root = root or schema
    if "$ref" in schema:
        ref = schema["$ref"]
        assert ref.startswith("#/$defs/"), ref
        schema = root["$defs"][ref.split("/")[-1]]
    out: list[str] = []
    t = schema.get("type")
    if t is not None:
        ts = t if isinstance(t, list) else [t]
        if not any(_is(value, x) for x in ts):
            return [f"{path}: {'/'.join(ts)} 이어야 함(받은 값 {type(value).__name__})"]
    if "enum" in schema and value not in schema["enum"]:
        out.append(f"{path}: {schema['enum']} 중 하나여야 함(받은 값 {value!r})")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            out.append(f"{path}: 비어 있으면 안 됨")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            out.append(f"{path}: 형식 {schema['pattern']}에 맞지 않음({value[:30]!r})")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            out.append(f"{path}: 항목이 {schema['minItems']}개 이상이어야 함")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            out.append(f"{path}: 항목이 {schema['maxItems']}개 이하여야 함")
        if "items" in schema:
            for i, v in enumerate(value):
                out += errors(v, schema["items"], root, f"{path}[{i}]")
    if isinstance(value, dict):
        for k in schema.get("required", []):
            if k not in value:
                out.append(f"{path}.{k}: 필수 필드가 없음")
        props = schema.get("properties", {})
        for k, v in value.items():
            if k in props:
                out += errors(v, props[k], root, f"{path}.{k}")
            elif schema.get("additionalProperties") is False:
                out.append(f"{path}.{k}: 약속에 없는 필드")
    return out


def load(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))

import base64
import json
import re
import time
from dataclasses import dataclass, field
from datetime import datetime

from core.models import InspectionError, RequestDraft
from core.parsers.curl import parse_curl

LIMIT = 1 << 20
TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|[^\s\[\]{},:]+|[\[\]{},:]')


@dataclass(frozen=True)
class Result:
    kind: str
    output: str = field(default="", repr=False)
    status: str = ""
    request: RequestDraft | None = field(default=None, repr=False)
    raw_token: str = field(default="", repr=False)
    header: str = field(default="", repr=False)
    payload: str = field(default="", repr=False)
    valid: bool = True


def reject_constant(value):
    raise InspectionError("Invalid JSON constant.")


def format_json(text, indent):
    # Validate with the decoder, then format lexemes to retain numeric precision,
    # duplicate keys, and escape sequences verbatim.
    json.loads(text, parse_constant=reject_constant, parse_float=str, parse_int=str)
    chunks = []
    depth = size = 0
    previous = ""
    for match in TOKEN.finditer(text):
        token = match[0]
        if token in ("}", "]"):
            depth -= 1
        line = previous and (previous == "," or previous in ("[", "{") or token in ("}", "]"))
        empty = (previous, token) in (("[", "]"), ("{", "}"))
        prefix = ""
        if indent and line and not empty:
            prefix = "\n" + " " * (indent * depth)
        elif indent and previous == ":":
            prefix = " "
        size += len(prefix) + len(token)
        if size > LIMIT:
            raise InspectionError("Formatted output exceeds the display limit.")
        chunks.extend((prefix, token))
        depth += token in ("[", "{")
        previous = token
    return "".join(chunks)


def segment(value):
    if not re.fullmatch("[A-Za-z0-9_-]+", value):
        raise InspectionError("Invalid JWT segment.")
    return base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)


def jwt(token, now):
    pieces = token.split(".")
    if len(pieces) != 3:
        raise InspectionError("Expected three JWT segments.")
    header, payload = [json.loads(segment(p).decode("utf8"), parse_constant=reject_constant) for p in pieces[:2]]
    if pieces[2]:
        segment(pieces[2])
    if not isinstance(header, dict) or not isinstance(payload, dict):
        raise InspectionError("JWT header and payload must be objects.")
    expiry = "Unknown"
    dates = []
    for name in ("iat", "exp", "nbf"):
        if name not in payload:
            continue
        value = payload[name]
        try:
            if type(value) not in (int, float):
                raise ValueError
            date = datetime.fromtimestamp(value).astimezone().isoformat()
            if name == "exp":
                expiry = "Expired" if value <= now else "Not expired"
        except (ValueError, OverflowError, OSError):
            date = "Unknown"
        dates.append(f"{name}: {date}")
    h, p = (format_json(segment(part).decode("utf8"), 2) for part in pieces[:2])
    return Result("JWT", "\n".join(dates), expiry + " · Signature not verified", raw_token=token, header=h, payload=p)


def inspect(source: str, mode: str = "Pretty 2", now: float | None = None) -> Result:
    kind = "Text"
    try:
        if len(source) > LIMIT or len(source.encode()) > LIMIT:
            raise InspectionError("Input exceeds 1 MiB.")
        text = source.strip()
        if not text:
            return Result("Empty")
        if re.match(r"^curl(?:\s|$)", text):
            kind = "cURL"
            draft = parse_curl(text)
            return Result(kind, f"{draft.method} {draft.url}\n{len(draft.headers)} headers", "Ready to import", request=draft)
        bearer = re.match(r"(?i)^bearer\s+", text)
        compact = re.fullmatch(r"([\w-]+)\.[\w-]+\.[\w-]*", text, re.ASCII)
        jwt_header = False
        if compact:
            try:
                jwt_header = segment(compact[1]).lstrip().startswith((b"{", b"["))
            except ValueError:
                pass
        if bearer or jwt_header:
            kind = "JWT"
            return jwt(text[bearer.end():] if bearer else text, time.time() if now is None else now)
        if text[0] in '{["' or text in ("true", "false", "null") or re.fullmatch(r"-?\d[\d.eE+-]*", text):
            kind = "JSON"
            if text.startswith('"'):
                inner = json.loads(text)
                try:
                    json.loads(inner, parse_constant=reject_constant, parse_float=str, parse_int=str)
                    nested = True
                except (ValueError, RecursionError):
                    nested = inner.lstrip().startswith(("{", "["))
                if nested:
                    kind = "Escaped JSON"
                    if mode == "Unescape":
                        text = inner
                    else:
                        format_json(inner, 0)
            return Result(kind, format_json(text, {"Minify": 0, "Pretty 4": 4}.get(mode, 2)), "Valid JSON")
        return Result(kind, source)
    except json.JSONDecodeError as exc:
        message = f"Invalid {kind} at line {exc.lineno}, column {exc.colno}: {exc.msg}"
    except InspectionError as exc:
        message = str(exc)
    except (ValueError, UnicodeError, RecursionError, OverflowError):
        message = f"Invalid or excessively nested {kind}."
    return Result(kind, status=message, valid=False)

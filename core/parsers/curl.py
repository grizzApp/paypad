"""Parse a conservative subset of curl's literal command-line syntax."""
import re
import shlex
from urllib.parse import urlsplit

from core.models import InspectionError, RequestDraft


def _literal_command(text: str) -> str:
    quote = ""
    result = []
    it = iter(text)
    for char in it:
        if char == "\\" and quote != "'":
            nxt = next(it, "")
            if nxt != "\n":
                result.extend((char, nxt))
            continue
        if char in "'\"" and (not quote or quote == char):
            quote = "" if quote else char
        elif ((not quote and char in ";&|<>*?[]{}()~#\n\r") or
              (quote != "'" and char in "$`")):
            raise InspectionError("Shell syntax is unsupported. Quote literal arguments.")
        result.append(char)
    return "".join(result)


def parse_curl(text: str) -> RequestDraft:
    command = _literal_command(text.strip())
    try:
        args = iter(shlex.split(command))
    except ValueError as exc:
        raise InspectionError("Unclosed quote or incomplete escape.") from exc
    if next(args, None) != "curl":
        raise InspectionError("Expected a curl command.")
    aliases = {"-X": "--request", "-H": "--header", "-d": "--data", "-u": "--user"}
    options = {*aliases.values(), "--data-raw", "--data-binary", "--json", "--url"}
    url = method = auth = body = None
    headers = []
    redirects = json_body = False
    for arg in args:
        if arg in ("-L", "--location"):
            redirects = True
            continue
        if not arg.startswith("-"):
            key, value = "--url", arg
        else:
            if arg.startswith("--"):
                key, separator, value = arg.partition("=")
            else:
                key = aliases.get(arg[:2], arg[:2])
                value = arg[2:]
                separator = bool(value)
            if key not in options:
                raise InspectionError("Unsupported cURL option or multiple transfers. Import blocked.")
            if not separator:
                value = next(args, None)
                if value is None:
                    raise InspectionError("Missing cURL option argument.")
        if key == "--url":
            if url is not None:
                raise InspectionError("Multiple URLs are unsupported.")
            url = value
        elif key == "--request":
            method = value
            if method not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                raise InspectionError("Unsupported request method.")
        elif key == "--header":
            name, colon, content = value.partition(":")
            if not colon or not re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", name) or not content.strip() or any(c in value for c in "\r\n"):
                raise InspectionError("Unsupported header or file reference.")
            headers.append((name, content.strip()))
        elif key == "--user":
            user, colon, password = value.partition(":")
            if not colon or auth is not None:
                raise InspectionError("Use one explicit user:password pair.")
            auth = (user, password)
        else:
            if body is not None or (value.startswith("@") and key != "--data-raw"):
                raise InspectionError("Repeated body options and file references are unsupported.")
            body, json_body = value, key == "--json"
    try:
        parts = urlsplit(url or "")
        if (not parts.hostname or parts.scheme not in {"http", "https"}
                or parts.username is not None or any(c.isspace() or ord(c) < 32 for c in url)
                or any(c in "{}" for c in url)
                or any(c in "[]" for c in parts.path + parts.query + parts.fragment)):
            raise ValueError
        _ = parts.port
    except ValueError:
        raise InspectionError("Expected one literal HTTP(S) URL without credentials or globbing.") from None
    defaults = [("Content-Type", "application/json"), ("Accept", "application/json")] if json_body else [("Content-Type", "application/x-www-form-urlencoded")]
    if body is not None:
        for name, value in defaults:
            if not any(h.lower() == name.lower() for h, _ in headers):
                headers.append((name, value))
    return RequestDraft(url, method or ("POST" if body is not None else "GET"), tuple(headers), body, auth, redirects)

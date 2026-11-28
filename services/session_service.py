"""Memory-only request preparation, credential scope and portable export."""
import base64
from dataclasses import dataclass
import hashlib
import json
import re
import shlex
from urllib.parse import parse_qsl, urlsplit

from core.models import RequestDraft

VARIABLE = re.compile(r"\{\{([A-Za-z_][A-Za-z_0-9]*)\}\}")
HEADER = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")


def origin(url: str) -> tuple[str, str, int]:
    try:
        p = urlsplit(url)
        if (p.scheme not in ("http", "https") or not p.hostname or p.username is not None
                or p.fragment or any(ord(c) < 33 or c == "\\" for c in url)):
            raise ValueError
        port = p.port
        return p.scheme, p.hostname.lower(), port if port is not None else (443 if p.scheme == "https" else 80)
    except ValueError:
        raise ValueError("Enter an absolute HTTP(S) URL without credentials or fragments.") from None


@dataclass(frozen=True, repr=False)
class Prepared:
    draft: RequestDraft
    destination: tuple
    fingerprints: frozenset[bytes]


class Session:
    def __init__(self):
        self.values: dict[str, str] = {}
        self.scopes: dict[bytes, set[tuple]] = {}

    def prepare(self, draft: RequestDraft, body_type: str) -> Prepared:
        sensitive = set()

        def resolve(text):
            def replace(match):
                key = match[1]
                if not self.values.get(key):
                    raise ValueError("A session variable is unresolved.")
                value = self.values[key]
                if key != "BASE_URL":
                    sensitive.add(value)
                return value
            value = VARIABLE.sub(replace, text)
            if "{{" in value:
                raise ValueError("Invalid variable template.")
            return value

        url = resolve(draft.url)
        destination = origin(url)
        if draft.method not in METHODS:
            raise ValueError("Unsupported HTTP method.")
        headers = []
        for name, value in draft.headers:
            name, value = resolve(name), resolve(value)
            if (not HEADER.fullmatch(name) or not value.isascii() or any(ord(c)<32 or ord(c)==127 for c in value)
                    or name.lower() in {"host","content-length","transfer-encoding","connection","proxy-authorization"}):
                raise ValueError("Invalid or transport-managed header.")
            headers.append((name, value))
            if name.lower() not in {"accept","content-type","accept-encoding"}:
                sensitive.add(value)
        if draft.basic_auth:
            if any(k.lower()=="authorization" for k,_ in headers):
                raise ValueError("Choose one authorization source.")
            login, password = map(resolve, draft.basic_auth)
            if ":" in login:
                raise ValueError("Basic username cannot contain a colon.")
            sensitive.add(password)
            encoded = base64.b64encode(f"{login}:{password}".encode()).decode()
            headers.append(("Authorization", "Basic " + encoded))
        for name,value in headers:
            if name.lower()=="authorization":
                sensitive.add(value.partition(" ")[2])
        body = None if body_type=="None" or draft.body is None else resolve(draft.body)
        if body_type == "JSON" and body is not None:
            try:
                json_value = json.loads(body, parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
            except (ValueError,RecursionError):
                raise ValueError("Invalid JSON request body.") from None
            # Track scalar values as well as the complete body so editing a
            # sibling field cannot silently broaden a credential's origin.
            stack = [json_value]
            while stack:
                node = stack.pop()
                if isinstance(node, dict):
                    stack.extend(node.values())
                elif isinstance(node, list):
                    stack.extend(node)
                elif isinstance(node, str):
                    sensitive.add(node)
            if not any(k.lower()=="content-type" for k,_ in headers):
                headers.append(("Content-Type","application/json"))
        sensitive.update(value for _,value in parse_qsl(urlsplit(url).query))
        if body:
            sensitive.add(body)
        hashes = frozenset(self.fingerprint(v) for v in sensitive if v)
        return Prepared(RequestDraft(url,draft.method,tuple(headers),body,None,draft.follow_redirects),destination,hashes)

    @staticmethod
    def fingerprint(value):
        return hashlib.sha256(value.encode()).digest()

    def needs_confirmation(self, prepared):
        return any(k in self.scopes and prepared.destination not in self.scopes[k] for k in prepared.fingerprints)

    def remember(self, prepared):
        for key in prepared.fingerprints:
            self.scopes.setdefault(key,set()).add(prepared.destination)

    def clear(self):
        self.values.clear()
        self.scopes.clear()


def export_curl(draft: RequestDraft) -> str:
    """Export templates, withholding opaque values on the clipboard."""
    def safe(value):
        return value if VARIABLE.fullmatch(value) else "REDACTED"
    url = draft.url
    prefix, _, query = url.partition("?")
    # Literal URLs may embed credentials even in path segments.
    if not prefix.startswith("{{BASE_URL}}"):
        scheme,host,port = origin(prefix)
        host = f"[{host}]" if ":" in host else host
        prefix = f"{scheme}://{host}:{port}" + ("/REDACTED" if urlsplit(prefix).path.strip("/") else "/")
    elif prefix != "{{BASE_URL}}":
        prefix = "{{BASE_URL}}/REDACTED"
    args = ["curl","-X",draft.method]
    if draft.follow_redirects:
        args.append("-L")
    for name,value in draft.headers:
        if not HEADER.fullmatch(name):
            raise ValueError("Invalid header name.")
        args.extend(["-H", f"{name}: {safe(value)}"])
    if draft.basic_auth:
        args.extend(["-u","REDACTED:REDACTED"])
    if draft.body is not None:
        args.extend(["--data-raw",safe(draft.body)])
    args.extend(["--url",prefix + ("?REDACTED" if query else "")])
    return shlex.join(args)

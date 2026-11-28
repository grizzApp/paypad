"""HTTPX transport. Accessed only on the worker event loop."""
import asyncio
from dataclasses import dataclass
import json
import time
from urllib.parse import urljoin

from services.session_service import origin

LIMIT = 1024 * 1024


@dataclass(frozen=True, repr=False)
class Response:
    state: str
    message: str = ""
    status: int | None = None
    elapsed_ms: int = 0
    observed: int = 0
    truncated: bool = False
    body: str = ""
    headers: str = ""
    token: str = ""
    json_body: bool = False


class HttpService:
    def __init__(self, transport=None, deadline=30):
        import httpx
        self.httpx = httpx
        self.deadline = deadline
        self.client = httpx.AsyncClient(transport=transport, trust_env=False, verify=True,
            follow_redirects=False, headers={"Accept-Encoding":"identity"}, timeout=httpx.Timeout(15,connect=5,pool=5))

    async def execute(self, draft):
        started = time.monotonic()
        try:
            async with asyncio.timeout(self.deadline):
                method, url, body = draft.method, draft.url, draft.body
                headers = list(draft.headers)
                for hop in range(11):
                    self.client.cookies.clear()
                    async with self.client.stream(method,url,headers=headers,content=body.encode() if body is not None else None) as r:
                        if draft.follow_redirects and r.is_redirect and r.headers.get("location"):
                            target = urljoin(str(r.url),r.headers["location"])
                            if origin(target) != origin(url):
                                return Response("Failed","Cross-origin redirect blocked.")
                            if hop == 10:
                                return Response("Failed","Redirect limit exceeded.")
                            if r.status_code == 303 or (method=="POST" and r.status_code in (301,302)):
                                method,body = "GET",None
                                headers = [(k,v) for k,v in headers if k.lower()!="content-type"]
                            url = target
                            continue
                        preview = bytearray()
                        observed = 0
                        truncated = False
                        # Request identity encoding and stream raw bytes. Never inflate
                        # an untrusted compressed body into an unbounded allocation.
                        if r.is_stream_consumed:
                            chunks = _buffered(r.content)
                        else:
                            chunks = r.aiter_raw(16384)
                        async for chunk in chunks:
                            observed += len(chunk)
                            preview.extend(chunk[:LIMIT-len(preview)])
                            if observed > LIMIT:
                                truncated = True
                                break
                        mime = r.headers.get("content-type","").split(";")[0].lower()
                        is_json = mime.endswith(("/json","+json"))
                        try:
                            if r.headers.get("content-encoding","identity").lower() != "identity" or (mime and not (is_json or mime.startswith("text/") or mime.endswith("xml"))):
                                raise ValueError
                            text = preview.decode(r.encoding or "utf-8",errors="replace" if truncated else "strict")
                            if "\x00" in text:
                                raise ValueError
                        except (ValueError,LookupError):
                            text,is_json = "Binary or encoded payload. Preview unavailable.",False
                        token = ""
                        if not truncated:
                            try:
                                obj = json.loads(text)
                                if isinstance(obj,dict):
                                    is_json = True
                                    token = next((obj[k] for k in ("token","access_token") if isinstance(obj.get(k),str) and obj[k]),"")
                            except (ValueError,RecursionError):
                                pass
                        return Response("Completed",status=r.status_code,elapsed_ms=round((time.monotonic()-started)*1000),
                            observed=observed,truncated=truncated,body=text,headers="\n".join(f"{k}: {v}" for k,v in r.headers.multi_items()),token=token,json_body=is_json)
        except (TimeoutError,self.httpx.TimeoutException):
            return Response("Failed","Request timed out.")
        except self.httpx.ConnectError:
            return Response("Failed","Connection, DNS or TLS handshake failed.")
        except (self.httpx.HTTPError,ValueError,UnicodeError):
            return Response("Failed","Invalid request or transport failure.")
        finally:
            self.client.cookies.clear()

    async def close(self):
        await self.client.aclose()


async def _buffered(data):
    for i in range(0,len(data),16384):
        yield data[i:i+16384]

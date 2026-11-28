"""Real HTTPX client exercised against an offline synthetic API."""
import asyncio
import unittest
from core.models import RequestDraft
from services.http_service import LIMIT,HttpService

try:
    import httpx
except ImportError:
    httpx = None


@unittest.skipUnless(httpx,"HTTPX required for mock transport integration")
class MockApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.requests = []
        async def api(request):
            self.requests.append(request)
            route = request.url.path
            if route=="/wait":
                await asyncio.sleep(2)
            if route=="/redirect":
                return httpx.Response(302,headers={"Location":"https://other.test/"})
            if route=="/large":
                class Stream(httpx.AsyncByteStream):
                    async def __aiter__(self):
                        for _ in range(80):
                            yield b"a" * 16384
                return httpx.Response(200,stream=Stream())
            if route=="/binary":
                return httpx.Response(200,content=b"\xff\x00",headers={"Content-Type":"application/octet-stream"})
            if route=="/same":
                return httpx.Response(303,headers={"Location":"/final"})
            if route=="/error":
                raise httpx.ConnectError("fixture")
            return httpx.Response(404 if route=="/404" else 200,json={"access_token":"fixture"},
                                  headers={"Set-Cookie":"private=fixture"})
        self.service = HttpService(httpx.MockTransport(api),deadline=0.5)

    async def asyncTearDown(self):
        await self.service.close()

    def call(self,path="/",method="GET",redirects=False):
        return self.service.execute(RequestDraft("https://example.test"+path,method,(),None,None,redirects))

    async def test_methods_status_token_cookie(self):
        for method in ("GET","POST","PATCH","PUT","DELETE"):
            result = await self.call("/404",method)
            self.assertEqual((result.state,result.status,result.token),("Completed",404,"fixture"))
            self.assertEqual(self.requests[-1].method,method)
            self.assertNotIn("cookie",self.requests[-1].headers)
            self.assertGreater(result.observed,0)

    async def test_deadline_cancel_and_error(self):
        task = asyncio.create_task(self.call("/wait"))
        await asyncio.sleep(0)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual((await self.call("/wait")).state,"Failed")
        self.assertEqual((await self.call("/error")).state,"Failed")

    async def test_limit_and_redirect(self):
        result = await self.call("/large")
        self.assertTrue(result.truncated)
        self.assertEqual(len(result.body),LIMIT)
        self.assertEqual((await self.call("/redirect",redirects=True)).state,"Failed")
        self.assertEqual(len(self.requests),2)

    async def test_same_origin_redirect_and_binary(self):
        result = await self.call("/same","POST",True)
        self.assertEqual(result.state,"Completed")
        self.assertEqual(self.requests[-1].method,"GET")
        result = await self.call("/binary")
        self.assertEqual(result.observed,2)
        self.assertIn("unavailable",result.body)
        self.assertEqual(result.token,"")

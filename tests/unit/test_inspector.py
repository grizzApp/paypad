import base64
import json
import unittest

from core.parsers.inspector import LIMIT, inspect


def token(header, payload):
    def encode(obj):
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).decode().rstrip("=")
    return encode(header) + "." + encode(payload) + ".AA"


class InspectorTests(unittest.TestCase):
    def test_formats_preserve_lexemes(self):
        text = '{"a":1234567890.0000000001,"a":["a,b",{},[]]}'
        self.assertEqual(inspect(text, "Minify").output, text)
        self.assertIn('\n    "a"', inspect(text, "Pretty 4").output)
        self.assertIn('\n  "a"', inspect(text).output)
        self.assertEqual(inspect(json.dumps(text), "Unescape").output, inspect(text).output)

    def test_invalid_and_bounded(self):
        for text in ('{"a":}', '[NaN]', '"unfinished', "[" * 2000, "é" * LIMIT):
            self.assertFalse(inspect(text).valid)
        self.assertIn("column", inspect("[1,]").status)
        self.assertEqual(inspect("hello world").kind, "Text")
        self.assertEqual(inspect("www.example.test").kind, "Text")
        self.assertEqual(inspect("true").kind, "JSON")

    def test_dates_and_signature(self):
        for expiry, expected in ((10, "Expired"), (11, "Not expired"), ("later", "Unknown"), (True, "Unknown")):
            raw = token({"alg": "none"}, {"exp": expiry, "iat": 0, "nbf": None})
            result = inspect("Bearer " + raw, now=10)
            self.assertEqual(result.raw_token, raw)
            self.assertEqual(result.status, expected + " · Signature not verified")
            self.assertIn("nbf: Unknown", result.output)
            self.assertIn("iat: ", result.output)
            self.assertEqual(json.loads(result.payload)["exp"], expiry)
        self.assertTrue(inspect(token({}, {})).status.startswith("Unknown"))

    def test_invalid_jwt(self):
        for text in ("Bearer broken", "Bearer a.b.c", token([], {}), token({}, [])):
            self.assertFalse(inspect(text).valid)

    def test_request_model(self):
        result = inspect("""curl -L -XPATCH -H 'X-Test: a b' --json '{"a":1}' -u 'test:fixture' --url=https://example.test""")
        draft = result.request
        self.assertEqual((draft.method, draft.basic_auth, draft.follow_redirects), ("PATCH", ("test", "fixture"), True))
        self.assertIn(("X-Test", "a b"), draft.headers)
        self.assertIn(("Accept", "application/json"), draft.headers)
        self.assertEqual(draft.body, '{"a":1}')
        for flag in ("--data", "-d", "--data-raw", "--data-binary"):
            self.assertEqual(inspect(f"curl https://example.test {flag} 'example'").request.method, "POST")
        self.assertEqual(inspect("curl https://example.test").request.method, "GET")

    def test_unsafe_or_ambiguous_import_blocked(self):
        for addition in ("--compressed", "-d @file", "--json @file", "-H @file",
                         "-d a -d b", "-X", "--next", "https://second.test", "| example",
                         "; example", "-d \"$VARIABLE\"", "-H 'missing colon'", "-u user",
                         "--data 'unfinished"):
            with self.subTest(addition=addition):
                result = inspect("curl https://example.test " + addition)
                self.assertFalse(result.valid)
                self.assertIsNone(result.request)
        self.assertEqual(inspect("curl https://example.test --data-raw '@literal'").request.body, "@literal")

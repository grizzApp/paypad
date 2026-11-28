import unittest
from dataclasses import replace
from core.models import RequestDraft
from services.session_service import Session,export_curl


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.session = Session()
        self.session.values.update(BASE_URL="https://example.test",TOKEN="fixture-token",CUSTOM="hello")
        self.draft = RequestDraft("{{BASE_URL}}/path","POST",(("Authorization","Bearer {{TOKEN}}"),),
                                  '{"v":"{{CUSTOM}}"}',None)

    def test_prepare_and_scope(self):
        prepared = self.session.prepare(self.draft,"JSON")
        self.assertEqual(prepared.draft.body,'{"v":"hello"}')
        self.assertIn(("Content-Type","application/json"),prepared.draft.headers)
        self.assertIn(("Authorization","Bearer fixture-token"),prepared.draft.headers)
        self.assertFalse(self.session.needs_confirmation(prepared))
        self.session.remember(prepared)
        self.assertTrue(self.session.needs_confirmation(self.session.prepare(replace(self.draft,url="https://other.test"),"JSON")))
        self.session.clear()
        self.assertFalse(self.session.scopes)
        self.assertFalse(self.session.values)

    def test_block_invalid(self):
        for draft in (replace(self.draft,url="file:///tmp/x"),replace(self.draft,url="https://u:p@example.test"),
                      replace(self.draft,headers=(("A","v\r\nX: no"),)),replace(self.draft,body="{{MISSING}}"),
                      replace(self.draft,body="{bad"),replace(self.draft,basic_auth=("fixture","test"))):
            with self.assertRaises(ValueError):
                self.session.prepare(draft,"JSON")

    def test_export_omits_credentials(self):
        draft = RequestDraft("https://example.test/fixture-secret?q=fixture-secret","POST",
            (("X-Api-Key","fixture-secret"),),"fixture-secret",("user","fixture-secret"))
        exported = export_curl(draft)
        self.assertNotIn("fixture-secret",exported)
        self.assertIn("REDACTED",exported)

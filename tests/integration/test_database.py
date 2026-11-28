from dataclasses import replace
import os
from pathlib import Path
import tempfile
import unittest

from core.models import RequestDraft
from data.database import Database,record
from services.http_service import Response


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/"paypad/paypad.db"
        self.db=Database(self.path)
        self.db.open()
        self.secret="synthetic-private-value"
        self.draft=RequestDraft("http://localhost/api?q="+self.secret,"POST",(("Authorization","Bearer "+self.secret),),
                                '{"password":"'+self.secret+'"}',None)
        self.result=Response("Completed",status=200,body='{"access_token":"'+self.secret+'"}',json_body=True)
    def tearDown(self):
        self.db.close()
        self.temp.cleanup()

    def test_restart_privacy(self):
        self.db.save(record(self.draft,self.result,"Private",()))
        self.assertEqual(self.db.search(),[])
        self.db.save(record(self.draft,self.result,"Redacted",()))
        self.db.variable("TOKEN",self.secret,True)
        self.db.variable("COLOR","blue",False)
        self.db.snippet("Sample","JSON","{}")
        for path in self.path.parent.iterdir():
            self.assertNotIn(self.secret.encode(),path.read_bytes())
            self.assertEqual(path.stat().st_mode & 0o077,0)
        self.db.close()
        self.db.open()
        self.assertEqual(self.db.variables(),{"COLOR":"blue"})
        self.assertEqual(len(self.db.search()),2)
        self.assertEqual(len(self.db.search(pinned=True)),1)
        row=self.db.search("localhost")[0]
        self.db.change("request",row["id"],False)
        self.assertEqual(len(self.db.search(pinned=True)),2)
        self.db.change("request",row["id"],True)
        self.assertEqual(len(self.db.search()),1)

    def test_retention_and_completion(self):
        row=record(replace(self.draft,url="http://localhost/api"),self.result,"Metadata only",())
        self.db.save(row)
        self.db.change("request",1,False)
        self.db.db.execute("UPDATE request_history SET created_at=0")
        for _ in range(1002): self.db.save(row)
        self.assertEqual(self.db.db.execute("SELECT count(*) FROM request_history").fetchone()[0],1001)
        self.assertEqual(len(self.db.search()),100)
        self.assertEqual(self.db.urls(),["http://localhost/api"])
        self.assertIsNone(self.db.detail("request",1)["response_body"])

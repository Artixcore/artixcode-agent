import tempfile, sqlite3, unittest, base64
from pathlib import Path
from unittest.mock import patch, MagicMock
from contextlib import closing
from cryptography.exceptions import InvalidTag
from secure_vault import Vault, initialize, FIELDS
import provider_inference as gateway

class Store:
    value=None
    def get_password(self,*args): return self.value
    def set_password(self,service,name,value): self.value=value

class VaultTests(unittest.TestCase):
    def test_roundtrip_tamper_scope(self):
        v=Vault(b"a"*32)
        a=v.seal("synthetic","messages.content")
        self.assertNotEqual(a,v.seal("synthetic","messages.content"))
        self.assertEqual(v.open(a,"messages.content"),"synthetic")
        raw=bytearray(base64.b64decode(a[4:])); raw[-1]^=1
        with self.assertRaises(InvalidTag): v.open("av1:"+base64.b64encode(raw).decode(),"messages.content")
        with self.assertRaises(InvalidTag): v.open(a,"notes.message")
    def test_migration_restart_missing_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"test.sqlite3"
            def db():
                c=sqlite3.connect(path)
                for table,fields in FIELDS.items():
                    c.execute("CREATE TABLE IF NOT EXISTS "+table+"("+",".join(f+" TEXT" for f in fields)+")")
                return c
            with closing(db()) as c,c:
                c.execute("INSERT INTO messages VALUES (?)",("synthetic",))
            store=Store()
            with patch("provider_settings.vault",return_value=store):
                v=initialize(db)
                with closing(db()) as c:
                    encrypted=c.execute("SELECT content FROM messages").fetchone()[0]
                self.assertNotEqual(encrypted,"synthetic")
                self.assertEqual(initialize(db).open(encrypted,"messages.content"),"synthetic")
                store.value=None
                with self.assertRaises(RuntimeError): initialize(db)

class StreamTests(unittest.TestCase):
    def run_stream(self,complete):
        with tempfile.TemporaryDirectory() as tmp:
            response=MagicMock()
            response.status_code=200
            response.__enter__.return_value=response
            lines=[b'data: {"choices":[{"delta":{"content":"hello"}}]}',b'data: {"choices":[],"usage":{"prompt_tokens":5,"completion_tokens":1}}']
            if complete: lines.append(b'data: [DONE]')
            response.iter_lines.return_value=iter(lines)
            deltas=[]
            with patch.object(gateway,"STATE",Path(tmp)),patch.object(gateway,"connection",return_value=("https://example.invalid",{})),patch.object(gateway,"reserve"),patch.object(gateway.requests,"post",return_value=response):
                def invoke(): return gateway.infer("openai","test",[{"role":"user","content":"synthetic"}],(1,1,4096),lambda _:True,on_delta=deltas.append)
                if complete:
                    result=invoke()
                    self.assertEqual(result["answer"],"hello")
                    self.assertEqual(result["input_tokens"],5)
                    self.assertEqual(deltas,["hello"])
                else:
                    with self.assertRaisesRegex(ValueError,"Incomplete"): invoke()
    def test_complete(self): self.run_stream(True)
    def test_incomplete(self): self.run_stream(False)

if __name__=="__main__": unittest.main()

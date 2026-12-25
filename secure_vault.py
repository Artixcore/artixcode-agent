"""Windows-backed field encryption. No plaintext fallback."""
import base64, os
from contextlib import closing
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

PREFIX="av1:"
SERVICE="Artixcode Secure Vault"
FIELDS={"messages":("content",),"conversations":("title",),"notes":("message",),"history":("task","log")}

class Vault:
    def __init__(self,key):
        if len(key)!=32: raise ValueError("Invalid vault key")
        self.cipher=AESGCM(key)
    def seal(self,value,scope):
        nonce=os.urandom(12)
        return PREFIX+base64.b64encode(nonce+self.cipher.encrypt(nonce,value.encode(),scope.encode())).decode("ascii")
    def open(self,value,scope):
        if not isinstance(value,str) or not value.startswith(PREFIX): raise ValueError("Unencrypted field")
        raw=base64.b64decode(value[len(PREFIX):],validate=True)
        return self.cipher.decrypt(raw[:12],raw[12:],scope.encode()).decode()

def initialize(db):
    from provider_settings import vault
    with closing(db()) as c:
        c.execute("PRAGMA secure_delete=ON")
        c.execute("BEGIN IMMEDIATE")
        c.execute("CREATE TABLE IF NOT EXISTS vault_meta(version INTEGER NOT NULL)")
        version=c.execute("SELECT version FROM vault_meta").fetchone()
        store=vault()
        raw=store.get_password(SERVICE,"master-v1")
        if raw is None:
            if version or any(c.execute(f"SELECT 1 FROM {table} WHERE {field} LIKE ? LIMIT 1",(PREFIX+"%",)).fetchone() for table,fields in FIELDS.items() for field in fields):
                raise RuntimeError("Existing vault key missing; restore original credential")
            raw=base64.b64encode(os.urandom(32)).decode("ascii")
            store.set_password(SERVICE,"master-v1",raw)
            if store.get_password(SERVICE,"master-v1")!=raw: raise RuntimeError("Vault key persistence failed")
        v=Vault(base64.b64decode(raw,validate=True))
        if version:
            if version[0]!=1: raise RuntimeError("Unsupported vault version")
            v.open(c.execute("SELECT value FROM vault_check").fetchone()[0],"vault-check")
        else:
            for table,fields in FIELDS.items():
                for field in fields:
                    for rowid,value in c.execute(f"SELECT rowid,{field} FROM {table}").fetchall():
                        if value is not None:
                            c.execute(f"UPDATE {table} SET {field}=? WHERE rowid=?",(v.seal(value,table+"."+field),rowid))
            c.execute("CREATE TABLE vault_check(value TEXT NOT NULL)")
            c.execute("INSERT INTO vault_check VALUES (?)",(v.seal("artixcode","vault-check"),))
            c.execute("INSERT INTO vault_meta VALUES (1)")
        c.commit()
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    return v

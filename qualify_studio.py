"""Offline qualification preflight. No API calls, production access or deployment."""
import ast, json, subprocess, sys, unittest
from pathlib import Path
from unittest.mock import patch
import tempfile

BASE=Path(__file__).resolve().parent

class LocalChecks(unittest.TestCase):
    def test_python_syntax(self):
        for name in ("artixcode_agent.py","studio.py","team_engine.py","model_gateway.py","proposal_engine.py","execution_engine.py"):
            ast.parse((BASE/name).read_text(encoding="utf-8"),filename=name)
    def test_path_guard(self):
        from artixcode_agent import safe
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            for name in ("../escape.php",".env","storage/private.php","a\\b.php","C:/escape.php",".github/test.py","credentials/key.py"):
                with self.subTest(name=name),self.assertRaises(ValueError):
                    safe(root,name)
            self.assertEqual(safe(root,"app/Example.php"),root/"app/Example.php")
    def test_model_routing(self):
        from model_gateway import choose_model
        self.assertEqual(choose_model("plan"),"coder")
        self.assertEqual(choose_model("plan",True),"economy")
        self.assertEqual(choose_model("code",True),"coder")
    def test_gateway_rejects_invalid_account(self):
        from model_gateway import infer
        with patch("model_gateway.dotenv_values",return_value={}),patch.dict("os.environ",{"CF_ACCOUNT_ID":"invalid","CF_API_TOKEN":"synthetic"}),patch("model_gateway.requests.post") as post:
            with self.assertRaises(ValueError):
                infer("plan",{},lambda _:True)
            post.assert_not_called()
    def test_studio_auth(self):
        from fastapi.testclient import TestClient
        from studio import app
        with TestClient(app,base_url="http://127.0.0.1:8765") as client:
            self.assertEqual(client.get("/api/state").status_code,403)
            self.assertEqual(client.get("/api/state",headers={"host":"evil.example"}).status_code,403)

def inspect_repo(path):
    root=Path(path).resolve()
    def git(*args):
        return subprocess.check_output(["git","-C",str(root),*args],encoding="utf-8",timeout=15).strip()
    root=Path(git("rev-parse","--show-toplevel"))
    files=set(git("ls-files","-z").split("\0"))
    report={"root":str(root),"head":git("rev-parse","HEAD"),"clean":not bool(git("status","--porcelain")),"tracked_files":len(files-{""}),"laravel":False,"nextjs":False,"test_manifests":[]}
    for name in ("composer.json","package.json","phpunit.xml","phpunit.xml.dist","composer.lock","package-lock.json"):
        if name in files: report["test_manifests"].append(name)
    for name,key,dependency in (("composer.json","laravel","laravel/framework"),("package.json","nextjs","next")):
        if name in files:
            p=root/name
            if p.is_symlink() or p.stat().st_size>1000000: raise ValueError("Unsafe manifest")
            manifest=json.loads(p.read_text(encoding="utf-8"))
            report[key]=any(dependency in manifest.get(section,{}) for section in ("require","dependencies","devDependencies"))
    report["release_qualified"]=False
    return report

if __name__=="__main__":
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(LocalChecks)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful(): sys.exit(1)
    if len(sys.argv)>1: print(json.dumps(inspect_repo(sys.argv[1]),indent=2))
    print("Preflight only. No application tests, Docker execution, or release qualification performed.")

"""Offline gateway adapter contract tests; no real credentials or requests."""
import unittest
from unittest.mock import patch, MagicMock
import tempfile
from pathlib import Path
import provider_inference as p

class GatewayTests(unittest.TestCase):
    def check_provider(self,provider,model,response,expected_path):
        with tempfile.TemporaryDirectory() as tmp, patch.object(p,"STATE",Path(tmp)),patch.object(p,"reserve") as reserve,patch.object(p,"connection",return_value=("https://example.invalid",{"Authorization":"synthetic"})),patch.object(p.requests,"post") as post:
            r=post.return_value.__enter__.return_value
            r.status_code=200
            r.json.return_value=response
            result=p.infer(provider,model,[{"role":"user","content":"synthetic test"}],(.1,.2,8192),lambda _:True)
            self.assertEqual(result["answer"],"ok")
            self.assertEqual(result["input_tokens"],12)
            self.assertEqual(result["output_tokens"],3)
            self.assertTrue(post.call_args.args[0].endswith(expected_path))
            self.assertFalse(post.call_args.kwargs["allow_redirects"])
            reserve.assert_called_once()
    def test_compatible(self):
        for provider in ("openai","qwen","gemini","deepseek","mistral","groq","openrouter"):
            with self.subTest(provider=provider):
                self.check_provider(provider,"synthetic-model",{"choices":[{"message":{"content":"ok"}}],"usage":{"prompt_tokens":12,"completion_tokens":3}},"/chat/completions")
    def test_anthropic(self):
        self.check_provider("anthropic","synthetic-model",{"content":[{"type":"text","text":"ok"}],"usage":{"input_tokens":12,"output_tokens":3}},"/messages")
    def test_cloudflare(self):
        self.check_provider("cloudflare","@cf/test/model",{"success":True,"result":{"response":"ok","usage":{"prompt_tokens":12,"completion_tokens":3}}},"/run/@cf/test/model")
    def test_decline(self):
        with patch.object(p,"connection",return_value=("https://example.invalid",{})),patch.object(p,"reserve") as reserve,patch.object(p.requests,"post") as post:
            self.assertIsNone(p.infer("openai","synthetic",[{"role":"user","content":"test"}],(.1,.2,8192),lambda _:False))
            reserve.assert_not_called()
            post.assert_not_called()

if __name__=="__main__": unittest.main(verbosity=2)

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import errors, providers, vault
from core.api import handle


class Catalog(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(os.environ, {"AI_LITERARY_STUDIO_HOME":tmp.name})
        env.start()
        self.addCleanup(env.stop)
        self.secret = "temporary-fixture-credential"

    def discover(self, kind="openai", **data):
        return handle("discover_models", {"kind":kind,"cloud_confirmed":True,**data})

    def test_temporary_token_header_only_no_saved_settings(self):
        results = {"data":[{"id":"zeta"},{"id":"A"},{"id":"A"},{"id":None},{"id":self.secret},"junk"]}
        with patch("core.providers.fetch",return_value=results) as mock:
            catalog = self.discover(api_key=self.secret,task="private",project_id="unused")
        self.assertEqual(["A","zeta"],catalog["models"])
        self.assertNotIn(self.secret,json.dumps(catalog))
        self.assertEqual(1,mock.call_count)
        profile,(method,path,headers,body) = mock.call_args.args
        self.assertEqual(set(profile),{"kind","base_url"})
        self.assertEqual(("GET","/models",None),(method,path,body))
        self.assertEqual("Bearer "+self.secret,headers["Authorization"])
        self.assertFalse(any(f.is_file() for f in self.root.rglob("*")))

    def test_no_consent_or_invalid_credentials_or_endpoint(self):
        with patch("core.providers.fetch",side_effect=AssertionError("unexpected network")):
            for flag in (1,"yes",False,None):
                with self.assertRaises(PermissionError):
                    self.discover(api_key=self.secret,cloud_confirmed=flag)
            with self.assertRaises(errors.ProviderFailure): self.discover()
            with self.assertRaises(ValueError): self.discover(api_key="abc\r\nheader")
            with self.assertRaises(ValueError): self.discover(api_key=self.secret,base_url="https://example.test")
            with self.assertRaises(ValueError): self.discover("yandex",api_key=self.secret)
            with self.assertRaises(ValueError): self.discover("local",base_url="http://example.test")

    def test_saved_key_is_scoped_and_explicit_key_is_transient(self):
        saved = handle("save_provider",{"provider":{"kind":"custom","base_url":"https://first.test/v1","model":"author"},"api_key":self.secret,"session_only":True})["provider"]
        self.addCleanup(vault.remove,saved)
        def auth(base, **kw):
            with patch("core.providers.fetch",return_value={"data":[]}) as mock:
                self.discover("custom",id=saved["id"],base_url=base,**kw)
                return mock.call_args.args[1][2].get("Authorization")
        self.assertEqual("Bearer "+self.secret,auth(saved["base_url"]+"/"))
        self.assertIsNone(auth("https://other.test/v1"))
        self.assertIsNone(auth(saved["base_url"]+"/other"))
        self.assertIsNone(auth(saved["base_url"],clear_key=True))
        self.assertEqual("Bearer test-override",auth(saved["base_url"],api_key="test-override"))
        newer = handle("save_provider",{"provider":{"id":saved["id"],"model":"writer"}})["provider"]
        self.assertTrue(newer["has_key"])
        self.assertEqual(self.secret,vault.get(newer))
        self.assertEqual("writer",providers.get(saved["id"])["model"])

    def test_gemini_filters_and_pages(self):
        pages = [{"models":[{"name":"models/chat","supportedGenerationMethods":["generateContent"]},
                           {"name":"models/vector","supportedGenerationMethods":["embedContent"]}],"nextPageToken":"a?x=3"},
                 {"models":[{"name":"models/prose"}]}]
        with patch("core.providers.fetch",side_effect=pages) as mock:
            self.assertEqual(["chat","prose"],self.discover("gemini",api_key=self.secret)["models"])
            _,path,headers,_ = mock.call_args.args[1]
            self.assertEqual("/models?pageToken=a%3Fx%3D3",path)
            self.assertEqual(self.secret,headers["x-goog-api-key"])

    def test_pagination_loop_is_bounded(self):
        with patch("core.providers.fetch",return_value={"data":[{"id":"story"}],"has_more":True,"last_id":"repeat"}) as mock:
            data = self.discover("anthropic",api_key=self.secret)
            self.assertEqual(["story"],data["models"])
            self.assertTrue(data["partial"])
            self.assertEqual(2,mock.call_count)
            self.assertEqual(self.secret,mock.call_args.args[1][2]["x-api-key"])

    def test_local_ollama_and_invalid_catalog(self):
        with patch("core.providers.fetch",return_value={"models":[{"name":"local"},{"model":"host:cloud"}]}) as mock:
            self.assertEqual(["local"],self.discover("ollama",cloud_confirmed=False)["models"])
            self.assertEqual("/api/tags",mock.call_args.args[1][1])
        with patch("core.providers.fetch",return_value={"invalid":"format"}):
            with self.assertRaises(errors.ProviderFailure): self.discover("local")

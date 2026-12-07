import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch, MagicMock

ROOT = Path(__file__).resolve().parents[1]
for component in ("geminid", "installer"):
    sys.path.insert(0, str(ROOT / "src" / component))

from backends import HybridBackend
from install_checks import GIB, rejection, swap_size, validate_user
from languages import STRINGS


class Aurora(unittest.TestCase):
    def test_custom_swap_and_password(self):
        dev = dict(type="disk", path="/dev/vda", diskseq="42", ro=False,
                   size=25 * GIB, mountpoints=[None])
        self.assertFalse(rejection(dev, swap_size("13")))
        self.assertTrue(rejection(dev, 14))
        self.assertFalse(rejection(dev, 0))
        for bad in ("-1", "3.5", "2147483648"):
            with self.assertRaises(ValueError):
                swap_size(bad)
        validate_user("alice","pc","123456","UTC","")
        for password in ("12345", "123456\n"):
            with self.assertRaises(ValueError):
                validate_user("alice","pc",password,"UTC","")

    def test_translations(self):
        for translations in STRINGS.values():
            self.assertEqual(len(translations), 3)
            self.assertTrue(all(translations))
            self.assertEqual(len({t.count("{}") for t in translations}), 1)

    def test_explicit_models(self):
        b = HybridBackend({"gemini":{"api_key":"fixture"}, "fallback":{"enabled":True,"user_consented":True}})
        with patch("urllib.request.urlopen") as urlopen:
            urlopen.return_value.__enter__.return_value.read.return_value = b'{"response":"ok"}'
            b.generate("hello",prefer="local",model="gemma3:1b")
            req = urlopen.call_args.args[0]
            self.assertTrue(req.full_url.startswith("http://127.0.0.1:11434/"))
            self.assertEqual(json.loads(req.data)["model"], "gemma3:1b")
            b.generate("hello",prefer="cloud",model="gemini-example")
            self.assertTrue(urlopen.call_args.args[0].full_url.endswith("/models/gemini-example:generateContent"))
            for prefer,model in [("local","../other"), ("auto","gemini-test"), ("cloud","gemini-a?key=test"),
                                 ("cloud","gemma3:4b"), ("local",42)]:
                with self.assertRaises(ValueError):
                    b.generate("x",prefer=prefer,model=model)
            self.assertEqual(urlopen.call_count,2)

    def test_catalog_consent_and_filter(self):
        b = HybridBackend({"gemini":{"api_key":"test"},"fallback":{"enabled":True,"user_consented":False}})
        response = MagicMock()
        response.read.return_value = json.dumps({"models":[
            {"name":"models/gemini-text","supportedGenerationMethods":["generateContent"]},
            {"name":"models/gemini-other","supportedGenerationMethods":["embedContent"]}]}).encode()
        with patch("urllib.request.urlopen") as urlopen:
            urlopen.return_value.__enter__.return_value = response
            self.assertEqual(b.list_models(),{"cloud":["gemini-text"],"local":[],"failed":[]})
            self.assertEqual(urlopen.call_count,1)

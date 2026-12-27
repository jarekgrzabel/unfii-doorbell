"""Check the tree as installed by HACS, including bundled resources."""

import ast
import json
from pathlib import Path
import struct
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "unifi_doorbell"


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


class PackageTests(unittest.TestCase):
    def test_metadata(self):
        manifest = load_json(COMPONENT / "manifest.json")
        hacs = load_json(ROOT / "hacs.json")
        self.assertEqual(list(COMPONENT.parent.glob("*/manifest.json")), [COMPONENT / "manifest.json"])
        self.assertEqual(manifest["domain"], COMPONENT.name)
        self.assertTrue(manifest["config_flow"] and manifest["single_config_entry"])
        self.assertEqual(hacs["name"], manifest["name"])
        self.assertEqual(hacs["homeassistant"], "2026.12.0")
        self.assertTrue({"camera", "media_player", "web_rtc", "unifiprotect"} <= set(manifest["dependencies"]))
        self.assertNotIn("go2rtc", manifest["dependencies"])
        self.assertEqual(manifest["requirements"], [])
        self.assertFalse(hacs.get("content_in_root"))
        self.assertFalse(hacs.get("zip_release"))
        for key in ("codeowners", "documentation", "issue_tracker", "version"):
            self.assertTrue(manifest[key])
        constants = ast.parse((COMPONENT / "const.py").read_text())
        data = {n.targets[0].id: ast.literal_eval(n.value) for n in constants.body if isinstance(n, ast.Assign)}
        self.assertEqual(data["VERSION"], manifest["version"])
        self.assertEqual(data["DOMAIN"], manifest["domain"])
        for path in COMPONENT.rglob("*.py"):
            compile(path.read_text(), str(path), "exec")

    def test_translations(self):
        def keys(obj):
            return {k: keys(v) for k, v in obj.items()} if isinstance(obj, dict) else bool(obj.strip())

        en = load_json(COMPONENT / "translations/en.json")
        pl = load_json(COMPONENT / "translations/pl.json")
        self.assertEqual(keys(en), keys(pl))
        self.assertEqual(set(en["config"]["step"]["stream"]["data"]), {"allow_preview"})
        errors = set(en["config"]["error"])
        self.assertTrue({"invalid_pair", "device_unavailable", "protect_unavailable"} <= errors)
        self.assertTrue(errors | {"protect_missing", "entities_missing"}
                        <= set(en["config"]["abort"]))
        for step in ("user", "reconfigure"):
            self.assertEqual(set(en["config"]["step"][step]["data"]), {"camera"})
        for language in (en, pl):
            step = language["config"]["step"]["speaker"]
            self.assertEqual(set(step["data"]), {"speaker", "preload_stream"})
            options = language["options"]["step"]["init"]
            self.assertEqual(options["data"]["preload_stream"], step["data"]["preload_stream"])
            for form in (step, options):
                self.assertTrue(form["data_description"]["preload_stream"])
            self.assertTrue(language["config"]["step"]["preload_failed"]["description"])
            self.assertTrue(language["options"]["error"]["preload_failed"])
            for name in ("webrtc", "ring", "microphone", "talkback"):
                self.assertIn("{" + name + "}", step["description"])
            self.assertNotIn("G4 Doorbell", str(language["config"]))

    def test_resources(self):
        card = (COMPONENT / "frontend/unifi-doorbell-live.js").read_text()
        self.assertIn('const TAG = "unifi-doorbell"', card)
        self.assertIn('const LIVE_TAG = "unifi-doorbell-live"', card)
        self.assertIn("unifi_doorbell/", card)
        shim = (COMPONENT / "frontend/unifi-doorbell.js").read_text()
        version = load_json(COMPONENT / "manifest.json")["version"]
        self.assertIn(f'import "./unifi-doorbell-live.js?v={version}"', shim)
        for name, size in (("icon", 256), ("icon@2x", 512)):
            png = (COMPONENT / f"brand/{name}.png").read_bytes()
            self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(struct.unpack_from(">II", png, 16), (size, size))

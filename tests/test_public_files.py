"""Check staged files before publication. Never print matched credentials."""

from pathlib import Path
import re
import shutil
import struct
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
PRIVATE_FILES = re.compile(
    r"(?:^|/)(?:\.storage/|\.cloud/|\.env(?:\..*)?$|home-assistant(?:\.log|_v2\.db)"
    r"|(?:secrets|configuration|automations|scripts|scenes|ui-lovelace|known_devices)\.ya?ml$)"
    r"|\.(?:tar(?:\.gz)?|zip|pem|key)$",
    re.I,
)
CREDENTIALS = re.compile(
    rb"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----"
    rb"|eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{8,}"
    rb"|(?:gh[pousr]_|github_pat_)[a-zA-Z0-9_]{28,}"
    rb"|(?:[?&](?:authSig|access_token|token)=|Bearer\s+)[\w.~+/-]{16,}",
    re.I,
)


def staged(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


@unittest.skipUnless((ROOT / ".git").exists() and shutil.which("git"), "Needs a Git checkout")
class PublicFilesTests(unittest.TestCase):
    def test_index(self):
        for name in staged("ls-files", "-z").decode().split("\0"):
            if not name:
                continue
            with self.subTest(path=name):
                self.assertIsNone(PRIVATE_FILES.search(name), "Check for a private HA export")
                data = staged("show", ":" + name)
                if name.startswith("docs/images/"):
                    self.check_screenshot(data)
                elif b"\0" not in data:
                    self.assertFalse(bool(CREDENTIALS.search(data)), "Possible credential in staged text")

    def check_screenshot(self, data):
        """Publish only browser PNGs without embedded metadata or trailing data."""
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        offset = 8
        chunks = []
        while offset < len(data):
            size, kind = struct.unpack_from(">I4s", data, offset)
            self.assertIn(kind, (b"IHDR", b"IDAT", b"IEND"), "Unexpected PNG chunk")
            chunks.append(kind)
            offset += size + 12
            if kind == b"IEND":
                break
        self.assertEqual(offset, len(data))
        self.assertEqual(chunks[:1], [b"IHDR"])
        self.assertIn(b"IDAT", chunks)
        self.assertEqual(chunks[-1:], [b"IEND"])


if __name__ == "__main__":
    unittest.main()

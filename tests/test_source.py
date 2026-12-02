import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from main import build

class TestSource(unittest.TestCase):
    def record(self, **changes):
        return {"title": "Jogo fictício", "fileSize": "100 MB",
                "uploadDate": "2026-01-01", "uris": "magnet:?xt=urn:btih:" + "a"*40,
                "authorized": "sim", "permission_ref": "Teste fictício", **changes}

    def test_valid(self):
        data, errors = build([(2, self.record())])
        self.assertFalse(errors)
        self.assertEqual(data["downloads"][0]["uploadDate"], "2026-01-01T00:00:00.000Z")
        self.assertEqual(set(data["downloads"][0]), {"title", "fileSize", "uris", "uploadDate"})

    def test_duplicate(self):
        data, errors = build([(2, self.record()), (3, self.record())])
        self.assertEqual(len(data["downloads"]), 1)
        self.assertFalse(errors)

    def test_permission(self):
        data, errors = build([(2, self.record(authorized="não"))])
        self.assertEqual(len(errors), 1)
        self.assertFalse(data["downloads"])

    def test_missing_permission_reference(self):
        self.assertTrue(build([(2, self.record(permission_ref=""))])[1])

    def test_bad_uri(self):
        self.assertTrue(build([(2, self.record(uris="https://example.com/game.zip"))])[1])
        self.assertTrue(build([(2, self.record(uris="magnet:?xt=urn:btih:123"))])[1])

    def test_archive(self):
        self.assertFalse(build([(2, self.record(uris="https://archive.org/download/test/test.zip"))])[1])
        self.assertTrue(build([(2, self.record(uris="https://archive.org/details/test"))])[1])

    def test_multipart(self):
        data, errors = build([(2, self.record(uris="https://pixeldrain.com/u/test1|https://pixeldrain.com/u/test2"))])
        self.assertFalse(errors)
        self.assertEqual(len(data["downloads"][0]["uris"]), 2)

    def test_two_separate_releases(self):
        a = self.record()
        b = self.record(uris="https://pixeldrain.com/u/test", uploadDate="2026-02-02")
        self.assertEqual(len(build([(2, a), (3, b)])[0]["downloads"]), 2)

if __name__ == "__main__":
    unittest.main()

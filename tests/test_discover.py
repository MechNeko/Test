import json
import tempfile
import unittest
from pathlib import Path
from discover import from_rss, from_index, game_key, discover, RSS, INDEX
from reviewed_games import reviewed_specs, collect_reviewed
from sync import synchronize
from main import initialize

XML=b'''<rss><channel><item><title>A</title><link>https://fosstorrents.com/games/example/</link></item>
<item><link>https://fosstorrents.com/files/download.php?file=example.zip.torrent</link></item>
<item><link>https://example.org/games/wrong/</link></item>
<item><link>https://fosstorrents.com/games/supertux/</link></item></channel></rss>'''
HTML=b'<a href="/games/another/">Another</a><a href="/games/example/">A</a><a href="/games/">All</a>'
SPEC={"approved":True,"key":"example","title":"Example","official_repo":"owner/project",
      "steam_appid":123456,"asset_template":"example-{version}-win64.zip",
      "permission_ref":"https://github.com/owner/project/blob/main/LICENSE"}

class TestDiscovery(unittest.TestCase):
    def test_rss_filters_links(self):
        self.assertEqual(from_rss(XML),{"example","supertux"})
    def test_atom(self):
        self.assertEqual(from_rss(b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><link href="https://fosstorrents.com/games/game/"/></entry></feed>'),{"game"})
    def test_index(self):
        self.assertEqual(from_index(HTML),{"example","another"})
    def test_reject_entity(self):
        with self.assertRaises(ValueError):
            from_rss(b'<!DOCTYPE rss [<!ENTITY a "abc">]><rss>&a;</rss>')
    def test_reject_invalid_url(self):
        for url in ["https://fosstorrents.com.evil.org/games/test/", "https://fosstorrents.com:bad/games/test/", "https://user@fosstorrents.com/games/test/", "https://fosstorrents.com/games/test/extra", "magnet:?xt=x"]:
            self.assertIsNone(game_key(url))
    def test_queue_not_catalog(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); out=root/"candidates.json"; cfg=root/"feeds.json"; catalog=root/"catalogo.csv"; source=root/"source.json"
            config={"discovery_enabled":True,"feeds":[],"reviewed_games":[{**SPEC,"approved":False}]}
            cfg.write_text(json.dumps(config)); initialize(catalog)
            get=lambda url,*_: {RSS:XML, INDEX:HTML}[url]
            self.assertTrue(discover(config,out,get))
            self.assertEqual([x["key"] for x in json.loads(out.read_text())["candidates"]],["another","example"])
            self.assertFalse(discover(config,out,get))
            self.assertFalse(synchronize(cfg,catalog,source))
            self.assertFalse(source.exists())
    def test_approved_removed_from_queue(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/"candidates.json"
            self.assertTrue(discover({"discovery_enabled":True,"reviewed_games":[SPEC]},out,lambda u,*_:{RSS:XML,INDEX:HTML}[u]))
            self.assertEqual([x["key"] for x in json.loads(out.read_text())["candidates"]],["another"])
    def test_failure_does_not_erase(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/"candidates.json"
            out.write_text('{"candidates":[]}')
            def broken(*_):
                raise OSError("offline")
            with self.assertRaises(ValueError):
                discover({"discovery_enabled":True},out,broken)
            self.assertEqual(out.read_text(),'{"candidates":[]}')

class TestReview(unittest.TestCase):
    def test_valid_approval(self):
        self.assertEqual(reviewed_specs([SPEC])["example"][0],("Example","owner/project","example-{version}-win64.zip",123456))
    def test_not_approved(self):
        self.assertEqual(reviewed_specs([{**SPEC,"approved":False}]),{})
        self.assertEqual(collect_reviewed([{**SPEC,"approved":False}],[],collect=lambda *_:self.fail("unapproved")),[])
    def test_reject_bad_approval(self):
        for bad in [{"permission_ref":"https://example.com/license"},{"asset_template":"../../x-{version}-win64.zip"},{"asset_template":"x-{version}-linux.zip"},{"official_repo":"owner/../project"},{"steam_appid":404410},{"key":"teeworlds"}]:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    reviewed_specs([{**SPEC,**bad}])
    def test_authorized_row_integrated(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); cfg=root/"feeds.json"; catalog=root/"catalogo.csv"; source=root/"source.json"
            cfg.write_text(json.dumps({"feeds":[],"reviewed_games":[SPEC]})); initialize(catalog)
            row={"title":"Example","fileSize":"1 MB","uploadDate":"2026-01-01","uris":"magnet:?xt=urn:btih:"+"a"*40,"authorized":"sim","permission_ref":SPEC["permission_ref"]}
            def collect(key,prior, games):
                self.assertEqual(key,"example")
                self.assertEqual(games[key][1],"owner/project")
                return row
            self.assertTrue(synchronize(cfg,catalog,source,fetch_reviewed=lambda a,b:collect_reviewed(a,b,collect)))
            self.assertEqual(json.loads(source.read_text())["downloads"][0]["title"],"Example")
    def test_invalid_entries_cannot_publish(self):
        with self.assertRaises(ValueError):
            collect_reviewed([{**SPEC,"permission_ref":""}],[],collect=lambda *_:self.fail("invalid"))

if __name__=="__main__":
    unittest.main()

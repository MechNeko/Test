import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs,urlsplit
from main import initialize
from sync import synchronize,manifest_rows
from torrent import magnet_from_bytes

class TestSync(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root=Path(self.directory.name)
        self.catalog=self.root/"catalogo.csv"
        self.output=self.root/"source.json"
        self.config=self.root/"feeds.json"
        initialize(self.catalog)
        self.feed={"enabled":True,"authorized":True,"permission_ref":"Licença fictícia","name":"Teste","url":"https://example.com/feed.json"}
        self.config.write_text(json.dumps({"name":"Teste","feeds":[self.feed]}))
        self.data={"downloads":[{"title":"Jogo fictício","fileSize":"10 MB","uploadDate":"2026-01-01","uris":["magnet:?xt=urn:btih:"+"a"*40]}]}
    def test_update_then_unchanged(self):
        fetch=lambda f:manifest_rows(self.data,f)
        self.assertTrue(synchronize(self.config,self.catalog,self.output,fetch=fetch))
        self.assertFalse(synchronize(self.config,self.catalog,self.output,fetch=fetch))
        self.assertEqual(len(json.loads(self.output.read_text())["downloads"]),1)
    def test_failure_preserves(self):
        self.output.write_text("anterior")
        with self.assertRaises(ValueError):
            synchronize(self.config,self.catalog,self.output,fetch=lambda f:manifest_rows({"downloads":[]},f))
        self.assertEqual(self.output.read_text(),"anterior")
    def test_dry_run(self):
        self.assertFalse(synchronize(self.config,self.catalog,self.output,True,fetch=lambda f:manifest_rows(self.data,f)))
        self.assertFalse(self.output.exists())
    def test_disabled(self):
        self.feed["enabled"]=False
        self.config.write_text(json.dumps({"feeds":[self.feed]}))
        self.assertFalse(synchronize(self.config,self.catalog,self.output,fetch=lambda f:self.fail("Feed desativado foi consultado")))
    def test_no_rights(self):
        self.feed["authorized"]=False
        self.config.write_text(json.dumps({"feeds":[self.feed]}))
        with self.assertRaises(ValueError):
            synchronize(self.config,self.catalog,self.output,fetch=lambda f:self.fail("Feed sem autorização foi consultado"))
    def test_official_failure_preserves_and_allows_other_updates(self):
        self.config.write_text(json.dumps({"name":"Teste","feeds":[],"official_wz2100":True,"foss_games":["teeworlds"]}))
        entry={"title":"Warzone 2100","fileSize":"10 MB","uploadDate":"2026-01-01T00:00:00.000Z",
               "uris":["magnet:?xt=urn:btih:"+"a"*40]}
        self.output.write_text(json.dumps({"name":"Teste","downloads":[entry]}))
        def unavailable():
            raise OSError("rate limit")
        new={"title":"Teeworlds","fileSize":"10 MB","uploadDate":"2020-04-19",
             "uris":"magnet:?xt=urn:btih:"+"b"*40,"authorized":"sim","permission_ref":"https://github.com/teeworlds/teeworlds"}
        self.assertTrue(synchronize(self.config,self.catalog,self.output,fetch_wz2100=unavailable,
                                    fetch_foss=lambda *_:[("Teeworlds",new)]))
        entries=json.loads(self.output.read_text())["downloads"]
        self.assertEqual(entries[0],entry)
        self.assertEqual(entries[1]["title"],"Teeworlds")
    def test_foss_game_integration(self):
        self.config.write_text(json.dumps({"name":"Teste","feeds":[],"foss_games":["teeworlds"]}))
        row={"title":"Teeworlds","fileSize":"10 MB","uploadDate":"2020-04-19",
             "uris":"magnet:?xt=urn:btih:"+"b"*40,"authorized":"sim","permission_ref":"https://github.com/teeworlds/teeworlds"}
        def collect(keys, previous):
            self.assertEqual(keys,["teeworlds"])
            return [("Teeworlds",row)]
        self.assertTrue(synchronize(self.config,self.catalog,self.output,fetch_foss=collect))
        self.assertEqual(json.loads(self.output.read_text())["downloads"][0]["title"],"Teeworlds")
    def test_torrent(self):
        info=b"d6:lengthi100e4:name4:Test6:pieces20:abcdefghijklmnopqrste"
        data=b"d4:info"+info+b"e"
        magnet=magnet_from_bytes(data)
        self.assertEqual(parse_qs(urlsplit(magnet).query)["xt"],["urn:btih:"+hashlib.sha1(info).hexdigest()])
    def test_private_torrent(self):
        info=b"d6:lengthi100e4:name4:Test6:pieces20:abcdefghijklmnopqrst7:privatei1ee"
        with self.assertRaises(ValueError):
            magnet_from_bytes(b"d4:info"+info+b"e")

if __name__=="__main__":
    unittest.main()

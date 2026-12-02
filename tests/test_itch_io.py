import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from itch_io import rss_items, ProjectLinks, discover_itch, approved_row, collect_itch, page_url, FEEDS
from sync import synchronize
from main import initialize

PAGE="https://example.itch.io/example"
RSS=b'<rss><channel><item><title>Example</title><link>https://example.itch.io/example</link></item><item><title>Bad</title><link>https://example.itch.io/example?key=secret</link></item></channel></rss>'
HTML=b'''<div class="game_description"><a href="https://store.steampowered.com/app/12345/Example/">Steam</a><a href="https://pixeldrain.com/u/Abcd1234">Windows</a><a href="https://pixeldrain.com/u/ijkl5678">Mac</a></div>
<div class="game_comments"><div class="formatted_description"><a href="https://gofile.io/d/comment">Bad</a><a href="https://store.steampowered.com/app/54321/">Bad</a></div></div>'''
SPEC={"approved":True,"title":"Example","page":PAGE,"steam_appid":12345,
      "filename_template":"Example-{version}-win64.zip","permission_ref":"https://example.com/license"}

def mock_get(url,*args):
    if url in FEEDS:
        return RSS
    if url=="https://pixeldrain.com/api/file/Abcd1234/info":
        meta={"success":True,"id":"Abcd1234","name":"Example-1.2.3-win64.zip","size":1234567,
              "date_upload":"2026-11-30T01:00:00Z","can_download":True,"availability":"","abuse_type":""}
        return json.dumps(meta).encode()
    if url=="https://pixeldrain.com/api/file/ijkl5678/info":
        return json.dumps({"success":True,"id":"ijkl5678","name":"Example-9.0-mac.zip","size":99999999,"date_upload":"2026-12-01T00:00:00Z","can_download":True}).encode()
    return HTML

class ItchTests(unittest.TestCase):
    def test_rss(self):
        self.assertEqual(rss_items(RSS),{PAGE:"Example"})
        for bad in ("https://evil.itch.io.example.com/game",PAGE+"/comments",PAGE+"#key",PAGE+"?key=secret"):
            self.assertIsNone(page_url(bad))
        with self.assertRaises(ValueError):
            rss_items(b'<!DOCTYPE rss [<!ENTITY x "test">]><rss>&x;</rss>')
    def test_description_only(self):
        links=ProjectLinks(HTML)
        self.assertEqual(links.steam,{12345})
        self.assertEqual(links.mirrors,{"https://pixeldrain.com/u/Abcd1234","https://pixeldrain.com/u/ijkl5678"})
    def test_discovery_no_download_links(self):
        report=discover_itch({},mock_get,"2026-12-02")
        item=next(i for i in report["candidates"] if i["reference"]==PAGE)
        self.assertEqual(item["status"],"pending_review")
        self.assertEqual(item["steam_appids"],[12345])
        self.assertEqual(item["mirror_hosts"],["pixeldrain.com"])
        self.assertNotIn("uri",item)
        self.assertNotIn("Abcd1234",json.dumps(report))
    def test_metadata_match(self):
        row=approved_row(SPEC,mock_get)
        self.assertEqual(row["uris"],"https://pixeldrain.com/u/Abcd1234")
        self.assertEqual(row["fileSize"],"1.23 MB")
        self.assertEqual(row["uploadDate"],"2026-11-30T01:00:00.000Z")
        with self.assertRaises(ValueError):
            approved_row({**SPEC,"steam_appid":123},mock_get)
    def test_wrong_platform_rejected(self):
        with self.assertRaises(ValueError):
            approved_row({**SPEC,"filename_template":"Example-{version}-mac.zip"},mock_get)
    def test_unapproved_never_fetched(self):
        self.assertEqual(collect_itch([{**SPEC,"approved":False}],[],lambda *_:self.fail("unapproved")),[])
    def test_sync(self):
        with TemporaryDirectory() as d:
            p=Path(d); cfg=p/"feeds.json"; csv=p/"catalogo.csv"; out=p/"source.json"
            initialize(csv)
            cfg.write_text(json.dumps({"feeds":[],"itch_mirrors":[SPEC]}))
            self.assertTrue(synchronize(cfg,csv,out,fetch_itch=lambda a,b:collect_itch(a,b,lambda x:approved_row(x,mock_get))))
            self.assertEqual(json.loads(out.read_text())["downloads"][0]["title"],"Example")
            before=out.read_text()
            def offline(_):
                raise OSError("offline")
            with self.assertRaises(ValueError):
                synchronize(cfg,csv,out,fetch_itch=lambda a,b:collect_itch(a,b,offline))
            self.assertEqual(out.read_text(),before)

if __name__=="__main__":
    unittest.main()

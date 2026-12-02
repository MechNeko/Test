import json
import unittest
import tempfile
from pathlib import Path
from official_wz2100 import HOME, RELEASES, INSTALLER, TORRENT_PATH, torrent_link, warzone_row
from sync import synchronize
from main import initialize

SIZE=100_000_000
HTML=f'<a href="{TORRENT_PATH}">Torrent</a>'.encode()
URL=HOME.rstrip("/")+TORRENT_PATH
def torrent(length=SIZE, name=b'warzone2100_4.7.0_win_installer.exe'):
    info=b"d6:lengthi"+str(length).encode()+b"e4:name"+str(len(name)).encode()+b":"+name+b"6:pieces20:abcdefghijklmnopqrste"
    return b"d4:info"+info+b"e"
def resources(size=SIZE):
    rel={"tag_name":"4.7.0","draft":False,"prerelease":False,"published_at":"2026-04-07T15:47:00Z","assets":[{"name":INSTALLER,"size":size}]}
    return {RELEASES:json.dumps(rel).encode(),HOME:HTML,URL:torrent()}
class TestWarzone(unittest.TestCase):
    def test_link(self):
        self.assertEqual(torrent_link(HTML.decode()),URL)
    def test_foreign_link(self):
        with self.assertRaises(ValueError):
            torrent_link(f'<a href="https://example.com{TORRENT_PATH}">Torrent</a>')
    def test_row(self):
        data=resources()
        row=warzone_row(lambda u,h,l:data[u])
        self.assertEqual(row["title"],"Warzone 2100")
        self.assertEqual(row["fileSize"],"100.00 MB")
        self.assertTrue(row["uris"].startswith("magnet:?xt=urn:btih:"))
    def test_old_version_name_rejected(self):
        data=resources()
        data[URL]=torrent(name=b'warzone2100_4.6.0_win_installer.exe')
        with self.assertRaises(ValueError):
            warzone_row(lambda u,h,l:data[u])
    def test_mismatch(self):
        data=resources(SIZE+1)
        with self.assertRaises(ValueError):
            warzone_row(lambda u,h,l:data[u])
    def test_sync(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);config=root/"feeds.json";catalog=root/"catalogo.csv";out=root/"source.json"
            initialize(catalog)
            config.write_text(json.dumps({"name":"Dan Source","official_wz2100":True,"feeds":[]}))
            data=resources()
            self.assertTrue(synchronize(config,catalog,out,fetch_wz2100=lambda:warzone_row(lambda u,h,l:data[u])))
            self.assertEqual(json.loads(out.read_text())["downloads"][0]["title"],"Warzone 2100")
if __name__=="__main__":
    unittest.main()

import unittest
from unittest.mock import patch
from official_0ad import extract_release, extract_torrent, official_row, official_request, DOWNLOAD, WINDOWS

HOME=b"<main><p>Release 28: Boiorix, released <time>February 18, 2026</time>.</p></main>"
WIN=b'<a href="https://releases.wildfiregames.com/0ad-0.28.0-win64.exe.torrent">64-bit</a><a href="https://releases.wildfiregames.com/0ad-0.28.0-win32.exe.torrent">32-bit</a>'
URL="https://releases.wildfiregames.com/0ad-0.28.0-win64.exe.torrent"
def torrent():
    name=b"0ad-0.28.0-win64.exe"
    info=b"d6:lengthi1542000000e4:name"+str(len(name)).encode()+b":"+name+b"6:pieces20:abcdefghijklmnopqrste"
    return b"d4:info"+info+b"e"
class TestOfficial(unittest.TestCase):
    def test_token_only_github_api(self):
        with patch.dict("os.environ", {"DAN_SOURCE_GITHUB_TOKEN":"test-value"}):
            req=official_request("https://api.github.com/repos/example/project/releases/latest","api.github.com")
            self.assertEqual(req.get_header("Authorization"),"Bearer test-value")
            self.assertNotIn("Authorization",req.headers)
            self.assertIsNone(official_request(DOWNLOAD,"play0ad.com").get_header("Authorization"))
            with self.assertRaises(ValueError):
                official_request("https://api.github.com.example.net/path","api.github.com")
    def test_release(self):
        self.assertEqual(extract_release(HOME.decode()),("28","2026-02-18"))
    def test_torrent_link(self):
        self.assertEqual(extract_torrent(WIN.decode()),URL)
    def test_reject_other_host(self):
        with self.assertRaises(ValueError):
            extract_torrent(WIN.decode().replace("releases.wildfiregames.com","example.com"))
    def test_full_row(self):
        resources={DOWNLOAD:HOME,WINDOWS:WIN,URL:torrent()}
        row=official_row(lambda url,host,limit:resources[url])
        self.assertEqual(row["title"],"0 A.D.")
        self.assertEqual(row["fileSize"],"1.542 GB")
        self.assertTrue(row["uris"].startswith("magnet:?xt=urn:btih:"))
    def test_reject_inconsistent_release(self):
        resources={DOWNLOAD:HOME.replace(b"28",b"29"),WINDOWS:WIN,URL:torrent()}
        with self.assertRaises(ValueError):
            official_row(lambda url,host,limit:resources[url])
if __name__=="__main__":
    unittest.main()

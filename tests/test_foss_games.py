import hashlib
import io
import json
import unittest
from foss_games import collect_game, collect_games

def bencode(x):
    if isinstance(x, int):
        return b"i"+str(x).encode()+b"e"
    if isinstance(x, bytes):
        return str(len(x)).encode()+b":"+x
    if isinstance(x, dict):
        return b"d"+b"".join(bencode(k)+bencode(v) for k,v in sorted(x.items()))+b"e"
    raise TypeError(x)

class TestFoss(unittest.TestCase):
    def setUp(self):
        self.file = b"data for a test"
        self.asset = {"name":"teeworlds-0.7.5-win64.zip", "size":len(self.file),
                      "browser_download_url":"https://github.com/teeworlds/teeworlds/releases/download/0.7.5/teeworlds-0.7.5-win64.zip",
                      "digest":"sha256:"+hashlib.sha256(self.file).hexdigest()}
        self.release = {"tag_name":"0.7.5","published_at":"2020-04-19T21:44:41Z","assets":[self.asset]}
        self.info = {b"name":self.asset["name"].encode(),b"length":len(self.file),b"piece length":4,
                     b"pieces":b"".join(hashlib.sha1(self.file[i:i+4]).digest() for i in range(0,len(self.file),4))}
    def run_collect(self, **kwargs):
        return collect_game("teeworlds",get=lambda *_:json.dumps(self.release),
            get_torrent=lambda _:bencode({b"info":self.info}),**kwargs)
    def test_release_verified(self):
        row=self.run_collect(asset_open=lambda _:io.BytesIO(self.file))
        self.assertEqual(row["title"],"Teeworlds")
        self.assertTrue(row["uris"].startswith("magnet:?xt=urn:btih:"))
        previous={k:row[k] for k in ("title","fileSize","uploadDate")}
        previous["uris"]=[row["uris"]]
        self.assertEqual(row,self.run_collect(previous=previous, asset_open=lambda _:self.fail("Already verified")))
    def test_bad_piece_rejected(self):
        with self.assertRaises(ValueError):
            self.run_collect(asset_open=lambda _:io.BytesIO(b"X"+self.file[1:]))
    def test_reject_wrong_filename(self):
        self.info[b"name"]=b"wrong.zip"
        with self.assertRaises(ValueError):
            self.run_collect(asset_open=lambda _:self.fail("Invalid torrent"))
    def test_reject_bad_sha256(self):
        self.asset["digest"]="sha256:"+"a"*64
        with self.assertRaises(ValueError):
            self.run_collect(asset_open=lambda _:io.BytesIO(self.file))
    def test_preserve_previous(self):
        row=self.run_collect(asset_open=lambda _:io.BytesIO(self.file))
        prior={k:row[k] for k in ("title","fileSize","uploadDate")}
        prior["uris"]=[row["uris"]]
        def fail(*_):
            raise OSError("Temporary failure")
        self.assertEqual(collect_games(["teeworlds"],[prior],collect=fail),[("Teeworlds",row)])
        self.assertEqual(collect_games(["teeworlds"],[],collect=fail),[])
    def test_reject_unknown_game(self):
        with self.assertRaises(ValueError):
            collect_games(["unknown"],[])

if __name__=="__main__":
    unittest.main()

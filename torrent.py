"""Converte metadados BitTorrent v1 (incluindo torrents híbridos) em link magnet."""
import hashlib
from pathlib import Path
from urllib.parse import urlencode

LIMIT = 10 * 1024 * 1024

def decode(data):
    """Retorna dados e os limites do dicionário info, preservando os bytes originais."""
    info_span = None
    def parse(i, depth=0):
        nonlocal info_span
        if depth > 80 or i >= len(data):
            raise ValueError("Torrent inválido ou complexo demais.")
        token = data[i:i+1]
        if token == b"i":
            end = data.index(b"e", i + 1)
            return int(data[i+1:end]), end + 1
        if token == b"l":
            out = []
            i += 1
            while data[i:i+1] != b"e":
                v, i = parse(i, depth+1)
                out.append(v)
            return out, i+1
        if token == b"d":
            out = {}
            i += 1
            while data[i:i+1] != b"e":
                key, i = parse(i, depth+1)
                if not isinstance(key, bytes) or key in out:
                    raise ValueError("Chave bencode inválida ou repetida.")
                start = i
                out[key], i = parse(i, depth+1)
                if depth == 0 and key == b"info":
                    info_span = (start, i)
            return out, i+1
        if token.isdigit():
            end = data.index(b":", i)
            n = int(data[i:end])
            if n < 0 or end+1+n > len(data):
                raise ValueError("Tamanho bencode inválido.")
            return data[end+1:end+1+n], end+1+n
        raise ValueError("Token bencode inválido.")
    root, end = parse(0)
    if not isinstance(root, dict) or end != len(data) or not info_span:
        raise ValueError("Arquivo .torrent inválido.")
    return root, info_span

def magnet_from_bytes(data):
    if len(data) > LIMIT:
        raise ValueError("Metadados .torrent maiores que 10 MB.")
    root, (a, b) = decode(data)
    info = root[b"info"]
    if not isinstance(info, dict) or b"pieces" not in info:
        raise ValueError("Somente torrents v1 ou híbridos com infohash v1 são aceitos.")
    if info.get(b"private") == 1:
        raise ValueError("Torrent privado: não será convertido para compartilhamento.")
    digest = hashlib.sha1(data[a:b]).hexdigest()
    name = info.get(b"name.utf-8", info.get(b"name", b""))
    params = [("xt", "urn:btih:" + digest)]
    if isinstance(name, bytes) and name:
        params.append(("dn",name.decode("utf-8", "replace")))
    trackers=[]
    if isinstance(root.get(b"announce"),bytes):
        trackers.append(root[b"announce"])
    if isinstance(root.get(b"announce-list"),list):
        for tier in root[b"announce-list"]:
            if isinstance(tier,list):
                trackers.extend(x for x in tier if isinstance(x,bytes))
    for tracker in dict.fromkeys(trackers):
        # Evita incluir credenciais e URLs de trackers com parâmetros privados.
        from urllib.parse import urlsplit
        value=tracker.decode("utf-8","replace")
        parsed=urlsplit(value)
        if parsed.scheme in {"http","https","udp"} and parsed.hostname and not parsed.username and not parsed.password and not parsed.query and not parsed.fragment:
            params.append(("tr",value))
    return "magnet:?" + urlencode(params, safe=":")

def magnet_from_file(path):
    with Path(path).open("rb") as f:
        return magnet_from_bytes(f.read(LIMIT+1))

if __name__ == "__main__":
    import argparse
    p=argparse.ArgumentParser(description="Converter um arquivo .torrent autorizado em magnet.")
    p.add_argument("file", type=Path)
    args=p.parse_args()
    print(magnet_from_file(args.file))

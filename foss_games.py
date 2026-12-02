"""Integração restrita a jogos livres cujas releases oficiais são conhecidas."""
import hashlib
import json
import re
from urllib.parse import urlencode, urlsplit, parse_qs
from urllib.request import Request, HTTPRedirectHandler, build_opener
from official_0ad import fetch
from torrent import LIMIT, decode, magnet_from_bytes
from validator import normalize_date

# Não aceita URLs ou projetos arbitrários do catálogo externo.
GAMES = {
    "teeworlds": ("Teeworlds", "teeworlds/teeworlds", "teeworlds-{version}-win64.zip", 380840),
    "endless-sky": ("Endless Sky", "endless-sky/endless-sky", "EndlessSky-win64-v{version}.zip", 404410),
    "supertux": ("SuperTux", "SuperTux/supertux", "SuperTux-v{version}-win64.msi", 1572920),
}
MAX_FILE = 1024**3
UA = "DanSource/0.5 (open-source release verifier)"

def safe_url(url, hosts):
    p = urlsplit(url)
    return p.scheme == "https" and p.hostname in hosts and not p.username and not p.password and not p.fragment and p.port in (None, 443)

class Redirect(HTTPRedirectHandler):
    def __init__(self, hosts):
        self.hosts = hosts
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not safe_url(newurl, self.hosts):
            raise ValueError("Redirecionamento fora da origem permitida.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def open_safe(url, hosts):
    if not safe_url(url, hosts):
        raise ValueError("Origem não autorizada.")
    return build_opener(Redirect(hosts)).open(Request(url, headers={"User-Agent": UA}), timeout=35)

def fetch_torrent(filename):
    url = "https://fosstorrents.com/files/download.php?" + urlencode({"file": filename + ".torrent"})
    with open_safe(url, {"fosstorrents.com", "www.fosstorrents.com"}) as response:
        data = response.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("Metadados excedem o limite.")
    return data

def open_asset(url):
    return open_safe(url, {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"})

def match_metadata(data, asset):
    metadata, _ = decode(data)
    info = metadata[b"info"]
    size = asset["size"]
    piece_length = info.get(b"piece length")
    pieces = info.get(b"pieces")
    if (not isinstance(size, int) or not 0 < size <= MAX_FILE
        or info.get(b"length") != size or b"files" in info
        or info.get(b"name") != asset["name"].encode()
        or info.get(b"name.utf-8", info.get(b"name")) != asset["name"].encode()
        or not isinstance(piece_length, int) or not 0 < piece_length <= 16*1024*1024
        or not isinstance(pieces, bytes) or len(pieces) != ((size+piece_length-1)//piece_length)*20):
        raise ValueError("Metadados não correspondem à release oficial.")
    return info

def verify_pieces(stream, info, asset):
    """Confere todo o conteúdo oficial, sem salvar o executável nem executá-lo."""
    length, pieces = info[b"piece length"], info[b"pieces"]
    remaining = asset["size"]
    digest = hashlib.sha256()
    for offset in range(0, len(pieces), 20):
        expected_length = min(remaining, length)
        chunk = stream.read(expected_length)
        if len(chunk) != expected_length or hashlib.sha1(chunk).digest() != pieces[offset:offset+20]:
            raise ValueError("Hash de uma parte não corresponde à release oficial.")
        digest.update(chunk)
        remaining -= len(chunk)
    if remaining or stream.read(1):
        raise ValueError("Tamanho do arquivo oficial não corresponde.")
    expected = asset.get("digest")
    if expected is not None and expected != "sha256:" + digest.hexdigest():
        raise ValueError("SHA-256 da release não corresponde.")

def old_row(entry, repo):
    return {**entry, "uris": "|".join(entry["uris"]), "authorized": "sim",
            "permission_ref": "https://github.com/" + repo}

def collect_game(key, previous=None, get=fetch, get_torrent=fetch_torrent, asset_open=open_asset, games=GAMES):
    title, repo, template, _appid = games[key]
    release = json.loads(get(f"https://api.github.com/repos/{repo}/releases/latest", "api.github.com", 2*1024*1024))
    tag = release["tag_name"]
    version = tag.removeprefix("v")
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", version) or release.get("draft") or release.get("prerelease"):
        raise ValueError("Release estável não encontrada.")
    filename = template.format(version=version)
    assets = [a for a in release["assets"] if a.get("name") == filename]
    if len(assets) != 1:
        raise ValueError("Instalador Windows x64 não encontrado.")
    asset = assets[0]
    url = f"https://github.com/{repo}/releases/download/{tag}/{filename}"
    if asset.get("browser_download_url") != url:
        raise ValueError("URL do instalador não corresponde à release.")
    size = asset["size"]
    if not isinstance(size, int) or not 0 < size <= MAX_FILE:
        raise ValueError("Tamanho da release inválido.")
    date = normalize_date(release["published_at"])
    size_label = f"{size/1_000_000_000:.3f} GB" if size >= 1_000_000_000 else f"{size/1_000_000:.2f} MB"
    data = get_torrent(filename)
    info = match_metadata(data, asset)
    magnet = magnet_from_bytes(data)
    # Um magnet idêntico já publicado passou pela verificação integral.
    candidate = {"title": title, "fileSize": size_label, "uploadDate": date, "uris": [magnet]}
    if candidate != previous:
        with asset_open(url) as stream:
            verify_pieces(stream, info, asset)
        print(f"{title}: arquivo oficial conferido por hashes de peças.")
    else:
        print(f"{title}: release já verificada, sem alteração.")
    return old_row(candidate, repo)

def collect_games(keys, previous_downloads, collect=collect_game):
    """Uma origem indisponível não remove registros já publicados."""
    if not isinstance(keys, list) or any(key not in GAMES for key in keys) or len(keys) != len(set(keys)):
        raise ValueError("Lista de jogos livres não autorizada ou duplicada.")
    previous = {d["title"]: d for d in previous_downloads}
    rows = []
    for key in keys:
        title, repo, _, _ = GAMES[key]
        prior = previous.get(title)
        try:
            rows.append((title, collect(key, prior)))
        except Exception as exc:
            print(f"::warning::{title}: atualização adiada: {exc}")
            if prior is not None:
                rows.append((title, old_row(prior, repo)))
    return rows

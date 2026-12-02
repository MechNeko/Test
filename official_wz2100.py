"""Coletor do instalador Windows oficial de Warzone 2100 (software livre)."""
import json
import re
from urllib.parse import urljoin, urlsplit
from official_0ad import Document, allowed, fetch
from torrent import LIMIT, decode, magnet_from_bytes
from validator import normalize_date

HOME="https://wz2100.net/"
RELEASES="https://api.github.com/repos/Warzone2100/warzone2100/releases/latest"
INSTALLER="warzone2100_win_installer.exe"
TORRENT_PATH="/download/wz/"+INSTALLER+".torrent"

def torrent_link(html):
    links={urljoin(HOME,href) for href in Document(html).links}
    choices=[url for url in links if allowed(url,"wz2100.net") and urlsplit(url).path==TORRENT_PATH]
    if len(choices)!=1:
        raise ValueError("Torrent oficial do instalador Windows não encontrado.")
    return choices[0]

def warzone_row(get=fetch):
    release=json.loads(get(RELEASES,"api.github.com",2*1024*1024))
    version=release["tag_name"]
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+",version):
        raise ValueError("Tag de versão não reconhecida.")
    if release.get("draft") or release.get("prerelease"):
        raise ValueError("A versão consultada não é estável.")
    assets=[a for a in release["assets"] if a.get("name")==INSTALLER]
    if len(assets)!=1 or not isinstance(assets[0].get("size"),int):
        raise ValueError("Instalador da release oficial não encontrado.")
    url=torrent_link(get(HOME,"wz2100.net",2*1024*1024).decode("utf-8"))
    data=get(url,"wz2100.net",LIMIT)
    metadata,_=decode(data)
    info=metadata["info".encode()]
    size=info.get(b"length")
    name=info.get(b"name.utf-8",info.get(b"name"))
    if (not isinstance(size,int) or size<=0 or size!=assets[0]["size"]
        or name not in (INSTALLER.encode(), f"warzone2100_{version}_win_installer.exe".encode())):
        raise ValueError(f"Torrent e instalador publicado não correspondem: nome={name!r}, tamanho={size!r}, tamanho oficial={assets[0]['size']}.")
    webseeds=metadata.get(b"url-list",[])
    if isinstance(webseeds,bytes):
        webseeds=[webseeds]
    expected_url=f"https://github.com/Warzone2100/warzone2100/releases/download/{version}/{INSTALLER}".encode()
    if webseeds and expected_url not in webseeds:
        raise ValueError("Webseed não corresponde à release oficial.")
    size_label=f"{size/1_000_000_000:.3f} GB" if size>=1_000_000_000 else f"{size/1_000_000:.2f} MB"
    return {"title":"Warzone 2100","version":version,"fileSize":size_label,
            "uploadDate":normalize_date(release["published_at"]),"uris":magnet_from_bytes(data),
            "authorized":"sim","permission_ref":HOME}

if __name__=="__main__":
    print(json.dumps(warzone_row(),ensure_ascii=False,indent=2))

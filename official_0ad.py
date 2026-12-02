"""Coletor exclusivo da distribuição oficial de 0 A.D. para Windows x64."""
import re
import os
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen, HTTPRedirectHandler, build_opener
from torrent import LIMIT, decode, magnet_from_bytes

DOWNLOAD = "https://play0ad.com/download/"
WINDOWS = "https://play0ad.com/download/win/"
PERMISSION = "https://play0ad.com/download/bittorrent-faq/"
RELEASE_HOST = "releases.wildfiregames.com"

def allowed(url, host):
    p = urlsplit(url)
    return p.scheme == "https" and p.hostname == host and not p.username and not p.password and not p.query and not p.fragment and p.port in (None,443)

class RestrictedRedirect(HTTPRedirectHandler):
    def __init__(self, host):
        self.host=host
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl,self.host):
            raise ValueError("Redirecionamento fora da origem oficial.")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def official_request(url, host):
    if not allowed(url,host):
        raise ValueError("URL fora da origem oficial.")
    req=Request(url,headers={"User-Agent":"DanSource/0.5.1 (catalog of official free software)"})
    if host == "api.github.com":
        req.add_header("Accept","application/vnd.github+json")
        token=os.environ.get("DAN_SOURCE_GITHUB_TOKEN")
        if token:
            # Não encaminhar credenciais em redirecionamentos.
            req.add_unredirected_header("Authorization","Bearer "+token)
    return req

def fetch(url, host, limit):
    if not allowed(url,host):
        raise ValueError("URL fora da origem oficial.")
    req=official_request(url,host)
    with build_opener(RestrictedRedirect(host)).open(req,timeout=30) as resp:
        content=resp.read(limit+1)
    if len(content)>limit:
        raise ValueError("Resposta maior que o limite.")
    return content

class Document(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.parts=[]
        self.links=[]
        self.feed(html)
    def handle_data(self,data):
        self.parts.append(data)
    def handle_starttag(self,tag,attrs):
        if tag=="a":
            href=dict(attrs).get("href")
            if href:
                self.links.append(href)

def extract_release(html):
    doc=Document(html)
    plain=" ".join(" ".join(doc.parts).split())
    match=re.search(r"Release\s+(\d+):\s*[^.]{0,150}?\breleased\s+([A-Za-z]+\s+\d{1,2},\s+\d{4})",plain,re.I)
    if not match:
        raise ValueError("Data da versão oficial não encontrada.")
    return match.group(1),datetime.strptime(match.group(2),"%B %d, %Y").date().isoformat()

def extract_torrent(html):
    doc=Document(html)
    links=set()
    for href in doc.links:
        url=urljoin(WINDOWS,href)
        if allowed(url,RELEASE_HOST) and re.fullmatch(r"/0ad-[0-9]+(?:\.[0-9]+)+-win64\.exe\.torrent",urlsplit(url).path):
            links.add(url)
    if len(links)!=1:
        raise ValueError("Não foi encontrada exatamente uma opção Windows x64 oficial.")
    return links.pop()

def official_row(get=fetch):
    version,date=extract_release(get(DOWNLOAD,"play0ad.com",2*1024*1024).decode("utf-8"))
    url=extract_torrent(get(WINDOWS,"play0ad.com",2*1024*1024).decode("utf-8"))
    # Detecção de inconsistências caso as páginas estejam em migração de release.
    parts=re.search(r"/0ad-(\d+)\.(\d+)\.",urlsplit(url).path)
    if not parts or version not in parts.groups():
        raise ValueError("A versão da página de download não corresponde ao torrent.")
    data=get(url,RELEASE_HOST,LIMIT)
    metadata,_=decode(data)
    info=metadata[b"info"]
    size=info.get(b"length")
    expected=urlsplit(url).path.rsplit("/",1)[-1].removesuffix(".torrent")
    name=info.get(b"name.utf-8",info.get(b"name"))
    if not isinstance(size,int) or size<=0 or name!=expected.encode():
        raise ValueError("Torrent não corresponde ao instalador oficial ou tamanho inválido.")
    file_size=f"{size/1_000_000_000:.3f} GB" if size>=1_000_000_000 else f"{size/1_000_000:.2f} MB"
    return {"title":"0 A.D.","version":version,"fileSize":file_size,"uploadDate":date,
            "uris":magnet_from_bytes(data),"authorized":"sim","permission_ref":PERMISSION}

if __name__=="__main__":
    import json
    print(json.dumps(official_row(),ensure_ascii=False,indent=2))

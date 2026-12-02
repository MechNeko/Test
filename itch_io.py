"""Descoberta por RSS oficial do itch.io e espelhos públicos verificados.
O feed nunca autoriza por si só a inclusão de um jogo.
"""
import json
import re
from datetime import date
from html.parser import HTMLParser
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
from official_0ad import fetch
from validator import normalize_date, validate_uri

FEEDS = (
    "https://itch.io/games/newest/free/platform-windows.xml",
    "https://itch.io/games/free/platform-windows/tag-open-source.xml",
)
SEEDS = {
    "https://play0ad.itch.io/0ad": "0 A.D.: Empires Ascendant",
    "https://wesnoth.itch.io/battle-for-wesnoth": "Battle for Wesnoth",
    "https://anuke.itch.io/mindustry": "Mindustry",
}
LIMIT = 2 * 1024 * 1024
MAX_CANDIDATES = 240
PAGE_BUDGET = 8

def page_url(value):
    if not isinstance(value, str):
        return None
    try:
        p = urlsplit(value)
        if (p.scheme != "https" or p.username or p.password or p.port not in (None,443)
            or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}\.itch\.io", p.hostname or "")
            or not re.fullmatch(r"/[a-zA-Z0-9][a-zA-Z0-9_-]{0,119}/?", p.path)):
            return None
        # Não publica parâmetros, fragmentos ou chaves privadas.
        if p.query or p.fragment:
            return None
        return "https://" + p.hostname + p.path.rstrip("/")
    except ValueError:
        return None

def local(tag):
    return tag.rsplit("}", 1)[-1]

def rss_items(data):
    if len(data) > LIMIT:
        raise ValueError("RSS grande demais.")
    xml = data.decode("utf-8-sig")
    if re.search(r"<!\s*(DOCTYPE|ENTITY)\b", xml, re.I):
        raise ValueError("Declaração XML não permitida.")
    root = ET.fromstring(xml)
    if local(root.tag) not in ("rss","feed","RDF"):
        raise ValueError("Resposta não é RSS/Atom.")
    out = {}
    for item in root.iter():
        if local(item.tag) not in ("item","entry"):
            continue
        title = next((" ".join((e.text or "").split())[:160] for e in item if local(e.tag)=="title"), "")
        for e in item:
            if local(e.tag) == "link":
                p = page_url(e.get("href") or (e.text or "").strip())
                if p and title:
                    out[p] = title
    return out

class ProjectLinks(HTMLParser):
    """Somente a descrição do criador e informações do projeto; nunca comentários."""
    VOID = {"area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"}
    BODY = {"game_description", "formatted_description"}
    INFO = {"game_info_panel_widget","game_info_panel"}
    BLOCK = {"community_topic","game_comments","comments","comment","community_post"}
    def __init__(self, data):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.steam = set()
        self.mirrors = set()
        self.feed(data.decode("utf-8"))
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = set((attrs.get("class") or "").split())
        if tag not in self.VOID:
            self.stack.append((tag, classes))
        scope = set().union(*(c for _, c in self.stack))
        if tag != "a" or scope & self.BLOCK:
            return
        link = attrs.get("href") or ""
        if scope & (self.BODY | self.INFO):
            try:
                p = urlsplit(link)
                if (p.scheme=="https" and p.hostname=="store.steampowered.com"
                    and not p.username and not p.password and p.port in (None,443)):
                    m = re.match(r"^/app/([0-9]+)(?:/|$)", p.path)
                    if m:
                        self.steam.add(int(m.group(1)))
            except ValueError:
                pass
        if scope & self.BODY:
            try:
                p = urlsplit(validate_uri(link))
                if (p.scheme == "https" and (p.query or p.fragment or p.port not in (None,443))):
                    return
                self.mirrors.add(link.strip())
            except (ValueError, TypeError):
                pass
    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID:
            self.handle_endtag(tag)
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                del self.stack[i:]
                break

def inspect_project(page, get=fetch):
    url = page_url(page)
    if not url:
        raise ValueError("Página itch.io inválida.")
    return ProjectLinks(get(url, urlsplit(url).hostname, LIMIT))

def mirror_host(link):
    p = urlsplit(link)
    return "magnet" if p.scheme == "magnet" else p.hostname

def discover_itch(previous, get=fetch, today=None):
    today = today or date.today().isoformat()
    old = {item["reference"]: item for item in previous.get("candidates",[])
           if isinstance(item,dict) and page_url(item.get("reference"))}
    titles = {}
    for url in FEEDS:
        try:
            titles.update(rss_items(get(url,"itch.io",LIMIT)))
        except Exception as exc:
            print(f"::warning::RSS itch.io indisponível: {type(exc).__name__}")
    # Sementes verificadas em páginas oficiais; demais entradas vêm do RSS.
    titles = {**SEEDS, **titles}
    for page, item in old.items():
        if len(titles) >= MAX_CANDIDATES:
            break
        titles.setdefault(page,item["title"])
    candidates = []
    for page,title in list(titles.items())[:MAX_CANDIDATES]:
        item = dict(old.get(page,{}))
        item.update(title=title,reference=page)
        item.setdefault("status","pending_scan")
        candidates.append(item)
    # Prioriza ainda não consultados e depois as consultas mais antigas.
    todo = sorted(candidates,key=lambda i:i.get("checked",""))[:PAGE_BUDGET]
    for item in todo:
        if item.get("checked")==today:
            continue
        try:
            links = inspect_project(item["reference"],get)
            item["steam_appids"] = sorted(links.steam)
            item["mirror_hosts"] = sorted({mirror_host(x) for x in links.mirrors})
            item["status"] = ("pending_review" if links.steam and links.mirrors else
                              "no_compatible_mirror" if links.steam else "steam_unconfirmed")
        except Exception as exc:
            # Falha na rede não vira um resultado negativo falso.
            print(f"::warning::Página itch.io indisponível: {type(exc).__name__}")
            if item["status"] == "pending_scan":
                item["status"] = "retry"
        item["checked"] = today
    print(f"Itch.io: {len(candidates)} candidatos; {sum(i['status']=='pending_review' for i in candidates)} com Steam e espelho detectados.")
    return {"feeds":list(FEEDS),"candidates":sorted(candidates,key=lambda i:i["reference"])}

def pixel_id(link):
    try:
        p = urlsplit(link)
        if (p.scheme=="https" and p.hostname=="pixeldrain.com" and not p.username
            and not p.password and p.port in (None,443) and not p.query and not p.fragment):
            m = re.fullmatch(r"/u/([A-Za-z0-9_-]{6,32})/?",p.path)
            if m:
                return m.group(1)
    except ValueError:
        pass
    return None

def approved_row(spec, get=fetch):
    """Importa apenas espelhos PixelDrain publicados na descrição de criador aprovado.
    Metadados são obtidos da API oficial, nunca inventados. Não baixa o jogo.
    """
    page = page_url(spec.get("page"))
    title = spec.get("title")
    appid = spec.get("steam_appid")
    template = spec.get("filename_template")
    ref = spec.get("permission_ref")
    if not (page and isinstance(title,str) and title.strip()==title and 0<len(title)<=150
            and type(appid) is int and appid>0 and isinstance(template,str)
            and template.count("{version}")==1 and re.fullmatch(r"[a-zA-Z0-9_.{}-]+",template)
            and template.lower().endswith((".zip",".7z",".rar",".exe",".msi"))
            and re.search(r"(?:win(?:dows)?[-_.]?(?:64|x64|x86_64))",template,re.I)
            and isinstance(ref,str) and ref.startswith("https://")):
        raise ValueError("Configuração itch.io aprovada inválida.")
    pattern = re.compile(re.escape(template).replace(re.escape("{version}"),r"[0-9]+(?:\.[0-9]+){1,5}"),re.I)
    links = inspect_project(page,get)
    if links.steam != {appid}:
        raise ValueError("Identidade Steam não confirmada ou ambígua.")
    ids = sorted({i for x in links.mirrors if (i:=pixel_id(x))})
    if not ids or len(ids)>12:
        raise ValueError("Nenhum espelho PixelDrain individual inequívoco.")
    rows = []
    for i in ids:
        try:
            meta = json.loads(get(f"https://pixeldrain.com/api/file/{i}/info","pixeldrain.com",LIMIT))
        except (OSError, ValueError):
            # Um espelho removido não impede verificar os outros.
            continue
        if not isinstance(meta,dict):
            continue
        if (meta.get("success") is not True or meta.get("id")!=i
            or meta.get("can_download") is not True or meta.get("availability") or meta.get("abuse_type")):
            continue
        name = meta.get("name")
        size = meta.get("size")
        if not isinstance(name,str) or not pattern.fullmatch(name) or type(size) is not int or size<=0:
            continue
        uploaded = normalize_date(meta["date_upload"])
        label = f"{size/1e9:.3f} GB" if size>=1e9 else (f"{size/1e6:.2f} MB" if size>=1e6 else f"{size} B")
        rows.append({"title":title,"fileSize":label,"uploadDate":uploaded,
                     "uris":"https://pixeldrain.com/u/"+i,"authorized":"sim","permission_ref":ref})
    if not rows:
        raise ValueError("Nenhum arquivo Windows aprovado disponível.")
    return max(rows,key=lambda r:r["uploadDate"])

def collect_itch(entries, previous, collect=approved_row):
    if not isinstance(entries,list) or len(entries)>20:
        raise ValueError("Lista itch_mirrors inválida.")
    prior = {x["title"]:x for x in previous}
    rows = []
    seen = set()
    for entry in entries:
        if not isinstance(entry,dict) or entry.get("approved") is not True:
            continue
        title = entry.get("title")
        if not isinstance(title,str) or title.casefold() in seen:
            raise ValueError("Título itch.io inválido ou duplicado.")
        seen.add(title.casefold())
        try:
            rows.append((title,collect(entry)))
        except Exception as exc:
            # Não mantém links de terceiros que o criador pode ter removido.
            # Se a consulta falhar, preserva a source inteira no sync.py.
            if title in prior:
                raise ValueError(f"Itch.io: {title}: atualização adiada.") from exc
            print(f"::warning::Itch.io: atualização adiada ({type(exc).__name__})")
    return rows

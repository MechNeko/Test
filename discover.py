"""Descobre projetos no RSS público; não extrai nem publica links de download."""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit, urljoin
from xml.etree import ElementTree as ET
from official_0ad import Document, fetch
from itch_io import discover_itch

ROOT = Path(__file__).resolve().parent
BASE = "https://fosstorrents.com"
RSS = BASE + "/feed/game.xml"
INDEX = BASE + "/games/"
MAX = 2 * 1024 * 1024
MAX_CANDIDATES = 1000
KNOWN = {"0ad", "warzone-2100", "warzone2100", "teeworlds", "endless-sky", "supertux"}

def game_key(link):
    if not isinstance(link, str):
        return None
    try:
        url = urlsplit(urljoin(BASE, link))
        port = url.port
    except ValueError:
        return None
    if (url.scheme != "https" or url.hostname not in {"fosstorrents.com", "www.fosstorrents.com"}
        or url.username or url.password or port not in (None,443) or url.query):
        return None
    match = re.fullmatch(r"/games/([a-z0-9][a-z0-9-]{0,79})/?", url.path)
    if not match:
        return None
    return match.group(1)

def local_name(tag):
    return tag.rsplit("}", 1)[-1]

def from_rss(data):
    if len(data) > MAX:
        raise ValueError("RSS muito grande.")
    xml = data.decode("utf-8-sig")
    if re.search(r"<\s*!(DOCTYPE|ENTITY)\b",xml,re.I):
        raise ValueError("RSS com declaração XML não permitida.")
    root = ET.fromstring(xml)
    if local_name(root.tag) not in {"rss", "feed", "RDF"}:
        raise ValueError("Formato de feed não reconhecido.")
    keys = set()
    for item in root.iter():
        if local_name(item.tag) not in {"item", "entry"}:
            continue
        for element in item:
            if local_name(element.tag) == "link":
                key = game_key(element.get("href") or (element.text or "").strip())
                if key:
                    keys.add(key)
    return keys

def from_index(data):
    if len(data) > MAX:
        raise ValueError("Catálogo muito grande.")
    return {key for link in Document(data.decode("utf-8")).links
            if (key := game_key(link))}

def discover(config, output_path, get=fetch):
    """Guarda candidatos acumulados. O arquivo de descoberta nunca alimenta source.json."""
    if config.get("discovery_enabled") is not True:
        return False
    keys = set()
    try:
        keys.update(from_rss(get(RSS, "fosstorrents.com", MAX)))
    except Exception as exc:
        print(f"::warning::RSS de jogos indisponível: {exc}")
    try:
        keys.update(from_index(get(INDEX, "fosstorrents.com", MAX)))
    except Exception as exc:
        print(f"::warning::Índice de jogos indisponível: {exc}")
    if not keys:
        raise ValueError("Nenhum projeto identificado; fila anterior preservada.")
    old = {}
    if output_path.exists():
        old = json.loads(output_path.read_text(encoding="utf-8"))
        keys.update(k for item in old["candidates"] if (k := game_key(item["reference"])))
    excluded = KNOWN | set(config.get("foss_games", [])) | {
        g["key"] for g in config.get("reviewed_games", []) if g.get("approved") is True}
    keys -= excluded
    if len(keys) > MAX_CANDIDATES:
        raise ValueError("Fila muito grande; revisão necessária.")
    report = {"origin":RSS,"candidates":[
        {"key": k, "reference": f"{BASE}/games/{k}/", "status": "pending_review"}
        for k in sorted(keys)]}
    if "itch_io" in old:
        report["itch_io"] = old["itch_io"]
    content = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if output_path.exists() and output_path.read_text(encoding="utf-8") == content:
        print(f"Fila de descoberta sem mudanças: {len(keys)} candidatos.")
        return False
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = output_path.with_name(output_path.name + ".tmp")
    tmp.write_text(content,encoding="utf-8")
    tmp.replace(output_path)
    print(f"Fila de descoberta atualizada: {len(keys)} candidatos para revisão.")
    return True

if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config",type=Path,default=ROOT/"feeds.json")
    p.add_argument("--output",type=Path,default=ROOT/"candidates.json")
    a=p.parse_args()
    config = json.loads(a.config.read_text(encoding="utf-8"))
    failed = False
    try:
        discover(config,a.output)
    except Exception as exc:
        print(f"Falha de descoberta FOSS: {exc}")
        failed = True
    if config.get("itch_discovery_enabled") is True:
        try:
            report = json.loads(a.output.read_text(encoding="utf-8")) if a.output.exists() else {"origin":RSS,"candidates":[]}
            report["itch_io"] = discover_itch(report.get("itch_io",{}))
            content = json.dumps(report,indent=2,ensure_ascii=False)+"\n"
            if not a.output.exists() or a.output.read_text(encoding="utf-8") != content:
                a.output.parent.mkdir(parents=True, exist_ok=True)
                tmp = a.output.with_name(a.output.name+".tmp")
                tmp.write_text(content,encoding="utf-8")
                tmp.replace(a.output)
        except Exception as exc:
            print(f"Falha de descoberta itch.io: {exc}")
            failed = True
    if failed:
        raise SystemExit(1)

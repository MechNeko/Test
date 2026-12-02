"""Atualização de catálogos autorizados; credencial temporária apenas para API oficial."""
import argparse
import json
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
from main import build, load_rows, CSV_PATH, OUT_PATH
from official_0ad import official_row
from official_wz2100 import warzone_row
from foss_games import collect_games
from reviewed_games import collect_reviewed
from itch_io import collect_itch

ROOT = Path(__file__).resolve().parent
MAX_BYTES = 8 * 1024 * 1024

def fetch_manifest(feed):
    if feed.get("enabled") is not True:
        return []
    if feed.get("authorized") is not True or not str(feed.get("permission_ref","")).strip():
        raise ValueError("Feed habilitado sem confirmação de autorização.")
    url = feed["url"]
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
        raise ValueError("Use endereço HTTPS público e sem credenciais.")
    request = Request(url, headers={"User-Agent":"DanSource/0.2 (authorized catalog client)", "Accept":"application/json"})
    with urlopen(request, timeout=25) as response:
        if urlsplit(response.geturl()).hostname != parts.hostname:
            raise ValueError("Redirecionamento para outro domínio não permitido.")
        content=response.read(MAX_BYTES+1)
    if len(content)>MAX_BYTES:
        raise ValueError("Feed maior que 8 MB.")
    data=json.loads(content)
    return manifest_rows(data, feed)

def manifest_rows(data, feed):
    if not isinstance(data,dict) or not isinstance(data.get("downloads"),list):
        raise ValueError("Feed precisa de objeto com lista downloads.")
    if not data["downloads"]:
        raise ValueError("Feed habilitado retornou catálogo vazio; preservando a source anterior.")
    rows=[]
    for item in data["downloads"]:
        if not isinstance(item,dict) or not isinstance(item.get("uris"),list) or not all(isinstance(x,str) for x in item["uris"]):
            raise ValueError("Registro do feed inválido.")
        if not all(isinstance(item.get(k),str) for k in ("title","fileSize","uploadDate")):
            raise ValueError("Campos do feed precisam ser textos.")
        rows.append({"title":item["title"],"fileSize":item["fileSize"],"uploadDate":item["uploadDate"],"uris":"|".join(item["uris"]),
                     "authorized":"sim","permission_ref":feed["permission_ref"]})
    return rows

def official_or_previous(title, permission_ref, fetcher, previous):
    try:
        return fetcher()
    except Exception as exc:
        prior = next((d for d in previous if d.get("title") == title), None)
        if prior is None:
            raise
        print(f"::warning::{title}: atualização adiada: {exc}")
        return {**prior, "uris":"|".join(prior["uris"]), "authorized":"sim", "permission_ref":permission_ref}

def synchronize(config_path, catalog_path, output_path, dry_run=False, fetch=fetch_manifest, fetch_0ad=official_row, fetch_wz2100=warzone_row, fetch_foss=collect_games, fetch_reviewed=collect_reviewed, fetch_itch=collect_itch):
    config=json.loads(config_path.read_text(encoding="utf-8"))
    rows=load_rows(catalog_path)
    previous = []
    if output_path.exists() and (config.get("official_0ad") is True or config.get("official_wz2100") is True or config.get("foss_games") or config.get("reviewed_games") or config.get("itch_mirrors")):
        previous = json.loads(output_path.read_text(encoding="utf-8"))["downloads"]
    if config.get('official_0ad') is True:
        rows.append(('origem oficial 0 A.D.',official_or_previous("0 A.D.","https://play0ad.com/download/bittorrent-faq/",fetch_0ad,previous)))
    if config.get('official_wz2100') is True:
        rows.append(('origem oficial Warzone 2100',official_or_previous("Warzone 2100","https://wz2100.net/",fetch_wz2100,previous)))
    if config.get("foss_games"):
        rows.extend(fetch_foss(config["foss_games"], previous))
    if config.get("reviewed_games"):
        rows.extend(fetch_reviewed(config["reviewed_games"], previous))
    if config.get("itch_mirrors"):
        rows.extend(fetch_itch(config["itch_mirrors"], previous))
    for feed in config["feeds"]:
        if feed.get("enabled") is not True:
            continue
        if feed.get("authorized") is not True or not str(feed.get("permission_ref","")).strip():
            raise ValueError("Feed habilitado sem autorização confirmada.")
        for item in fetch(feed):
            rows.append((f"feed {feed.get('name','sem nome')}",item))
    result,errors=build(rows,config.get("name","Dan Source"))
    if errors:
        # Não publique registros parciais se um feed apresentar problemas.
        raise ValueError("\n".join(errors))
    if not result["downloads"]:
        print("Nenhum registro autorizado. Source existente preservada.")
        return False
    content=json.dumps(result,ensure_ascii=False,indent=2)+"\n"
    if output_path.exists() and output_path.read_text(encoding="utf-8")==content:
        print("Sem alterações.")
        return False
    if dry_run:
        print(f"Simulação: {len(result['downloads'])} registros válidos. Nenhum arquivo atualizado.")
        return False
    output_path.parent.mkdir(parents=True,exist_ok=True)
    temp=output_path.with_name(output_path.name+".tmp")
    temp.write_text(content,encoding="utf-8")
    temp.replace(output_path)
    print(f"Source atualizada: {len(result['downloads'])} registros.")
    return True

if __name__=="__main__":
    p=argparse.ArgumentParser(description="Atualizar source a partir de feeds JSON autorizados.")
    p.add_argument("--config",type=Path,default=ROOT/"feeds.json")
    p.add_argument("--catalog",type=Path,default=CSV_PATH)
    p.add_argument("--output",type=Path,default=OUT_PATH)
    p.add_argument("--dry-run",action="store_true")
    a=p.parse_args()
    try:
        synchronize(a.config,a.catalog,a.output,a.dry_run)
    except Exception as exc:
        print(f"Falha de atualização: {exc}")
        raise SystemExit(1)

"""Registro de aprovações manuais; jamais usa uma licença inferida do RSS."""
import re
from urllib.parse import urlsplit
from foss_games import GAMES, collect_game, old_row

def reviewed_specs(entries):
    if not isinstance(entries,list) or len(entries)>50:
        raise ValueError("Lista revisada inválida.")
    result={}
    used_titles={x[0].casefold() for x in GAMES.values()} | {"0 a.d.","warzone 2100"}
    used_apps={x[3] for x in GAMES.values()} | {1241950}
    for entry in entries:
        if not isinstance(entry,dict):
            raise ValueError("Aprovação inválida.")
        if entry.get("approved") is not True:
            continue
        key=entry.get("key")
        title=entry.get("title")
        repo=entry.get("official_repo")
        template=entry.get("asset_template")
        app=entry.get("steam_appid")
        ref=entry.get("permission_ref")
        if not all(isinstance(x,str) for x in (key,title,repo,template,ref)):
            raise ValueError("Aprovação precisa indicar jogo, repositório, arquivo e licença.")
        if (not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,79}",key)
            or key in result or key in GAMES or key in {"0ad","warzone2100","warzone-2100"}
            or not 1<=len(title.strip())<=150 or title!=title.strip()
            or any(ord(c)<32 for c in title) or title.casefold() in used_titles
            or type(app) is not int or not 0<app<2**32 or app in used_apps
            or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",repo)
            or any(part in {".",".."} for part in repo.split("/"))
            or template.count("{version}")!=1
            or not re.fullmatch(r"[A-Za-z0-9_.{}-]+",template)
            or "{" in template.replace("{version}","") or "}" in template.replace("{version}","")
            or not template.lower().endswith((".zip",".exe",".msi",".7z"))
            or not re.search(r"(?:win64|windows[-_.]?x64|windows[-_.]?64|win[-_.]?x86_64|windows[-_.]?x86_64)",template,re.I)):
            raise ValueError("Dados da aprovação inválidos ou duplicados.")
        p=urlsplit(ref)
        if (p.scheme!="https" or p.hostname!="github.com" or p.username or p.password
            or p.port not in (None,443) or p.query or p.fragment
            or not p.path.startswith("/"+repo+"/blob/")):
            raise ValueError("Forneça a referência à licença no repositório oficial.")
        result[key] = ((title,repo,template,app),ref)
        used_titles.add(title.casefold())
        used_apps.add(app)
    return result

def collect_reviewed(entries, previous_downloads, collect=collect_game):
    """Só executa coletores de projetos expressamente aprovados na configuração."""
    approved=reviewed_specs(entries)
    previous={d["title"]:d for d in previous_downloads}
    rows=[]
    for key,(spec,ref) in approved.items():
        title, repo, _, _=spec
        prior=previous.get(title)
        try:
            row=collect(key,prior,games={key:spec})
        except Exception as exc:
            print(f"::warning::{title}: atualização adiada: {exc}")
            if prior is None:
                continue
            row=old_row(prior,repo)
        rows.append((title,{**row,"permission_ref":ref}))
    return rows

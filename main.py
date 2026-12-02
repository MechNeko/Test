"""Hydra Source v0.3 — catálogo local, sem dependências externas."""
import argparse
import csv
import json
import sys
from datetime import date
from pathlib import Path

from validator import validate_record
from torrent import magnet_from_file

ROOT = Path(__file__).resolve().parent
CSV_PATH = ROOT / "catalogo.csv"
OUT_PATH = ROOT / "source.json"
FIELDS = ["title", "version", "fileSize", "uploadDate", "uris", "origin", "authorized", "permission_ref"]
SOURCE_NAME = "Dan Source"

def initialize(path=CSV_PATH):
    if not path.exists():
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            csv.DictWriter(f, fieldnames=FIELDS, delimiter=";").writeheader()

def load_rows(path):
    initialize(path)
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter=";")
        if not reader.fieldnames or not set(FIELDS).issubset(reader.fieldnames):
            raise ValueError("Cabeçalhos do CSV inválidos. Confira o catálogo original.")
        rows = []
        for row in reader:
            if None in row or any(row.get(field) is None for field in FIELDS):
                raise ValueError(f"CSV malformado na linha {reader.line_num}.")
            if any(str(row[field]).strip() for field in FIELDS):
                rows.append((reader.line_num, row))
        return rows

def build(rows, name=SOURCE_NAME):
    downloads, errors, seen = [], [], set()
    if not name.strip():
        raise ValueError("Nome da source vazio.")
    for line, row in rows:
        try:
            entry = validate_record(row)
            key = (entry["title"].casefold(), tuple(sorted(entry["uris"])))
            if key in seen:
                continue
            seen.add(key)
            downloads.append(entry)
        except (TypeError, ValueError) as exc:
            errors.append(f"Linha {line}: {exc}")
    downloads.sort(key=lambda x: x["uploadDate"], reverse=True)
    return {"name": name.strip(), "downloads": downloads}, errors

def export_source(path=CSV_PATH, output=OUT_PATH, name=SOURCE_NAME, check_only=False):
    source, errors = build(load_rows(path), name)
    for error in errors:
        print(error)
    if errors:
        print("Corrija os erros. Arquivo anterior preservado.")
        return 1
    if not source["downloads"]:
        print("Nenhum jogo válido. Adicione pelo menos um registro antes de exportar.")
        return 1
    if not check_only:
        output.parent.mkdir(parents=True, exist_ok=True)
        temp = output.with_name(output.name + ".tmp")
        temp.write_text(json.dumps(source, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temp.replace(output)
        print(f"Source exportada: {output}")
    print(f"{len(source['downloads'])} opções válidas (validação de formato).")
    return 0

def add_interactive(path=CSV_PATH):
    initialize(path)
    print("\nInforme somente conteúdo que você tem autorização de distribuir.")
    row = {}
    row["title"] = input("Título exato do jogo: ").strip()
    row["version"] = input("Versão (opcional): ").strip()
    row["fileSize"] = input("Tamanho (ex. 2.5 GB): ").strip()
    row["uploadDate"] = input(f"Data [{date.today()}]: ").strip() or date.today().isoformat()
    raw_link = input("Link magnet, hospedagem compatível ou caminho do arquivo .torrent: ").strip()
    candidate = raw_link.strip('"')
    if candidate.lower().endswith(".torrent") and "://" not in candidate:
        row["uris"] = magnet_from_file(candidate)
        print("Arquivo .torrent convertido em magnet.")
    else:
        row["uris"] = raw_link
    row["origin"] = input("Origem ou página de referência: ").strip()
    row["authorized"] = input("A distribuição está autorizada? [sim/não]: ").strip()
    row["permission_ref"] = input("Referência da licença ou autorização: ").strip()
    validate_record(row)
    with path.open("a", encoding="utf-8", newline="") as f:
        csv.DictWriter(f, fieldnames=FIELDS, delimiter=";").writerow(row)
    print("Registro adicionado.")

def list_records(path=CSV_PATH):
    rows = load_rows(path)
    if not rows:
        print("Catálogo vazio.")
    for _, row in rows:
        print(f"{row['title']} | {row['version']} | {row['fileSize']} | {row['uploadDate']}")

def menu(path=CSV_PATH, output=OUT_PATH, name=SOURCE_NAME):
    initialize(path)
    while True:
        print("\n=== DAN SOURCE v0.3 ===\n1. Adicionar jogo\n2. Listar jogos\n3. Validar catálogo\n4. Gerar source.json\n0. Sair")
        try:
            choice = input("Escolha: ").strip()
            if choice == "0":
                return 0
            if choice == "1":
                add_interactive(path)
            elif choice == "2":
                list_records(path)
            elif choice == "3":
                export_source(path, output, name, True)
            elif choice == "4":
                export_source(path, output, name)
            else:
                print("Opção inválida.")
        except (EOFError, KeyboardInterrupt):
            return 0
        except (ValueError, OSError) as exc:
            print(f"Erro: {exc}")

def main():
    parser = argparse.ArgumentParser(description="Gerador de sources do Hydra.")
    parser.add_argument("command", choices=["menu", "add", "list", "check", "build"], nargs="?", default="menu")
    parser.add_argument("--catalog", type=Path, default=CSV_PATH)
    parser.add_argument("--output", type=Path, default=OUT_PATH)
    parser.add_argument("--name", default=SOURCE_NAME)
    args = parser.parse_args()
    try:
        if args.command == "menu":
            return menu(args.catalog, args.output, args.name)
        if args.command == "add":
            add_interactive(args.catalog)
        elif args.command == "list":
            list_records(args.catalog)
        else:
            return export_source(args.catalog, args.output, args.name, args.command == "check")
        return 0
    except (ValueError, OSError) as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())

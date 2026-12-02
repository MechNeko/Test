"""Validação estrutural do formato de downloads do Hydra."""
import re
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

HOSTS = {
    "gofile.io", "pixeldrain.com", "www.mediafire.com",
    "fuckingfast.co", "www.rootz.so", "archive.org",
    "datanodes.to", "vikingfile.com", "vik1ngfile.site", "1fichier.com",
    "fuckingfast.net", "filekeeper.net", "mediafire.com"
}
SIZE_PATTERN = re.compile(r"^\d+(?:[.,]\d+)?\s*(?:B|KB|MB|GB|TB|KiB|MiB|GiB|TiB)$", re.I)
HASH_PATTERN = re.compile(r"(?:[0-9a-fA-F]{40}|[A-Z2-7a-z2-7]{32})\Z")

def validate_uri(uri):
    uri = uri.strip()
    try:
        parts = urlsplit(uri)
        if parts.scheme == "magnet":
            values = parse_qs(parts.query).get("xt", [])
            if any(x.startswith("urn:btih:") and HASH_PATTERN.fullmatch(x[9:]) for x in values):
                return uri
            raise ValueError("Magnet sem infohash BTIH válido.")
        if parts.scheme != "https" or parts.hostname not in HOSTS or parts.username or parts.password or parts.port not in (None, 443):
            raise ValueError("Hospedagem ou protocolo não compatível.")
        if not parts.path or parts.path == "/":
            raise ValueError("Informe o endereço de um arquivo, não a página inicial.")
        if parts.hostname == "archive.org" and not parts.path.startswith("/download/"):
            raise ValueError("Archive.org exige um link /download/.")
        return uri
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Link inválido ({exc}): {uri}") from exc

def normalize_date(value):
    try:
        date = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)
        return date.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    except (ValueError, TypeError) as exc:
        raise ValueError("Data inválida. Use AAAA-MM-DD ou ISO 8601.") from exc

def validate_record(row):
    title = row.get("title", "").strip()
    size = row.get("fileSize", "").strip().replace(",", ".")
    if not title:
        raise ValueError("Título vazio.")
    if not SIZE_PATTERN.fullmatch(size):
        raise ValueError("Tamanho inválido. Exemplo: 1.5 GB.")
    if row.get("authorized", "").strip().casefold() not in {"sim", "yes", "true", "1"}:
        raise ValueError("Distribuição não confirmada.")
    if not row.get("permission_ref", "").strip():
        raise ValueError("Informe a referência da autorização ou licença.")
    raw = row.get("uris", "")
    uris = list(dict.fromkeys(validate_uri(x) for x in raw.split("|") if x.strip()))
    if not uris:
        raise ValueError("Informe pelo menos um link.")
    return {"title": title, "fileSize": size, "uris": uris,
            "uploadDate": normalize_date(row.get("uploadDate", ""))}

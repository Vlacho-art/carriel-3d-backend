"""Cliente de SearchApi con caché en disco (PLAN D-42). Solo lo usa la carga, nunca una visita."""

import hashlib
import json
import re

import requests
from django.conf import settings

URL = "https://www.searchapi.io/api/v1/search"
CACHE_DIR = settings.BASE_DIR / "data" / "cache" / "searchapi"


def api_key():
    """De la variable de entorno o de backend/.env."""
    if settings.SEARCHAPI_API_KEY:
        return settings.SEARCHAPI_API_KEY
    env = settings.BASE_DIR / ".env"
    text = env.read_text(encoding="utf-8-sig") if env.exists() else ""
    found = re.search(r"^\s*SEARCHAPI_API_KEY\s*[=:]\s*[\"']?([\w-]+)", text, re.MULTILINE)
    return found.group(1) if found else ""


def cache_path(params):
    digest = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()[:16]
    return CACHE_DIR / f"{params['engine']}-{digest}.json"


class Client:
    """Cuenta las consultas nuevas y se detiene al llegar al tope."""

    def __init__(self, limit):
        self.limit = limit
        self.used = 0

    def search(self, params):
        path = cache_path(params)
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        key = api_key()
        if not key:
            raise RuntimeError("Falta SEARCHAPI_API_KEY en backend/.env")
        if self.used >= self.limit:
            raise RuntimeError(f"Se alcanzó el tope de {self.limit} consultas nuevas")
        self.used += 1
        try:
            # La clave va en la cabecera, no en la URL.
            headers = {"Authorization": f"Bearer {key}"}
            response = requests.get(URL, params=params, headers=headers, timeout=90)
            data = response.json()
        except (requests.RequestException, ValueError) as error:
            raise RuntimeError(f"SearchApi no respondió ({type(error).__name__})") from None
        if response.status_code != 200 or data.get("error"):
            raise RuntimeError(f"SearchApi: {data.get('error') or response.status_code}")
        data.pop("search_parameters", None)
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False).replace(key, ""), encoding="utf-8")
        return data

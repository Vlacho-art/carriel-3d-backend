"""Cliente de SerpApi con caché en disco (PLAN D-34). Solo lo usa la carga, nunca una visita."""

import hashlib
import json
import re

import requests
from django.conf import settings

URL = "https://serpapi.com/search.json"
CACHE_DIR = settings.BASE_DIR / "data" / "cache" / "serpapi"


def api_key():
    """De la variable de entorno o de backend/.env (admite `=` o `:`)."""
    if settings.SERPAPI_API_KEY:
        return settings.SERPAPI_API_KEY
    env = settings.BASE_DIR / ".env"
    text = env.read_text(encoding="utf-8-sig") if env.exists() else ""
    found = re.search(r"^\s*SERPAPI_API_KEY\s*[=:]\s*[\"']?(\w+)", text, re.MULTILINE)
    return found.group(1) if found else ""


class Client:
    """Cuenta las consultas nuevas y se detiene al llegar al tope."""

    def __init__(self, limit):
        self.limit = limit
        self.used = 0

    def search(self, params):
        digest = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()[:16]
        path = CACHE_DIR / f"{params['engine']}-{digest}.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        key = api_key()
        if not key:
            raise RuntimeError("Falta SERPAPI_API_KEY en backend/.env")
        if self.used >= self.limit:
            raise RuntimeError(f"Se alcanzó el tope de {self.limit} consultas nuevas")
        self.used += 1
        try:
            response = requests.get(URL, params={**params, "api_key": key}, timeout=90)
            data = response.json()
        except (requests.RequestException, ValueError) as error:
            # El mensaje original incluye la URL con la clave.
            raise RuntimeError(f"SerpApi no respondió ({type(error).__name__})") from None
        if response.status_code != 200 or data.get("error"):
            raise RuntimeError(f"SerpApi: {data.get('error') or response.status_code}")
        data.pop("search_parameters", None)
        text = json.dumps(data, ensure_ascii=False)
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(text.replace(key, ""), encoding="utf-8")
        return data

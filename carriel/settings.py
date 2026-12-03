"""Configuración de Django. Sin base de datos, cuentas ni sesiones (NN-01, NN-08)."""

import os
import sys
from pathlib import Path

from django.core.management.utils import get_random_secret_key

BASE_DIR = Path(__file__).resolve().parent.parent


def env_list(name, default=""):
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


APP_VERSION = "0.1.0"
DEBUG = os.environ.get("DJANGO_DEBUG", "false").lower() == "true"
# No hay sesiones ni firmas persistentes: una clave aleatoria por arranque es suficiente.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY") or get_random_secret_key()

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
if os.environ.get("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])

INSTALLED_APPS = [
    "django.contrib.staticfiles",
    "corsheaders",
    "apps.core",
    "apps.geodata",
    "apps.places",
    "apps.culture",
    "apps.recommender",
    "apps.reviews",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.middleware.ThrottleMiddleware",
    "apps.core.middleware.ApiErrorMiddleware",
]

ROOT_URLCONF = "carriel.urls"
WSGI_APPLICATION = "carriel.wsgi.application"
ASGI_APPLICATION = "carriel.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": False,
        "OPTIONS": {"context_processors": []},
    }
]

DATABASES = {}
# El refresco guarda hasta 125 municipios; el límite por defecto (300 claves) se queda corto.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "OPTIONS": {"MAX_ENTRIES": 3000},
    }
}

LANGUAGE_CODE = "es-co"
TIME_ZONE = "America/Bogota"
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STORAGES = {"staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"}}

CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:3000")
CORS_ALLOW_METHODS = ["GET", "OPTIONS"]
CORS_URLS_REGEX = r"^/api/"

THROTTLE_REQUESTS_PER_MINUTE = 120

# Solo para la carga offline de destacados (PLAN D-34).
SERPAPI_API_KEY = os.environ.get("SERPAPI_API_KEY", "")
SEARCHAPI_API_KEY = os.environ.get("SEARCHAPI_API_KEY", "")
HTTP_USER_AGENT = os.environ.get("HTTP_USER_AGENT", "Carriel3D/0.1 (proyecto academico)")
# Las pruebas nunca consultan Overpass.
LIVE_REFRESH = os.environ.get("LIVE_REFRESH", "true") == "true" and "test" not in sys.argv
HTTP_TIMEOUT_SECONDS = 8
HTTP_RETRIES = 2
OVERPASS_URL = os.environ.get("OVERPASS_URL", "https://overpass-api.de/api/interpreter")

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = os.environ.get("DJANGO_SSL_REDIRECT", "false").lower() == "true"
SECURE_HSTS_SECONDS = 3600 if SECURE_SSL_REDIRECT else 0

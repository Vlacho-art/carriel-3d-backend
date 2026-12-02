# Carriel 3D · backend

Frontend y documentos SDD: [carriel-3d](https://github.com/Vlacho-art/carriel-3d), carpeta `sdd/`.

Django (MVT) sin base de datos. Requiere Python 3.12.

```bash
py -3.12 -m venv .venv
.venv/Scripts/activate            # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
DJANGO_DEBUG=true python manage.py runserver
python manage.py test
ruff check . && ruff format --check .
```

## Contratos de las APIs (T03)

`CONTRACT_TESTS=1 python manage.py test apps.core.tests.ApiContractTests` consulta las cuatro APIs
y guarda una muestra en `data/seed/api_samples.json`. No corre en CI para respetar el uso justo.

| API | Límites | Licencia y atribución |
|---|---|---|
| Overpass (OpenStreetMap) | Uso justo: caché 24 h, máximo 100 consultas en vivo al día | ODbL, © colaboradores de OpenStreetMap |
| Wikipedia REST (es) | User-Agent identificado | CC BY-SA |
| Open-Meteo | No comercial, menos de 10 000 llamadas al día | CC BY 4.0 |
| AWS Terrain Tiles | Sin clave | Atribución requerida |

Observación para T06: el área de Antioquia en Overpass devuelve más de 125 relaciones
`admin_level=6` (131 en la verificación), así que hay que filtrar las de departamentos vecinos.

Antes de producción conviene definir `HTTP_USER_AGENT` con un contacto del proyecto, como piden
Wikimedia y Overpass.

## Despliegue en Render

1. Crear un Blueprint desde el repositorio con el `render.yaml` de la raíz.
2. Definir `CORS_ALLOWED_ORIGINS` con la URL de Vercel.
3. Tras comprobar HTTPS, poner `DJANGO_SSL_REDIRECT=true`.

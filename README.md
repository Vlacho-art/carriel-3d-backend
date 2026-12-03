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

## Tarifas de referencia (T14)

`data/seed/tariffs_reference.csv` está vacío a propósito: cada fila debe ser una tarifa real que
alguien consultó. Se necesitan al menos 100 filas (CA-10), la mayoría de alojamiento.

| Columna | Valores |
|---|---|
| `rubro` | `alojamiento`, `comida`, `actividades` o `transporte` |
| `tipo` | Clase concreta: `hotel`, `hostal`, `finca`, `almuerzo`, `entrada`, `bus`… |
| `nombre` | Establecimiento, actividad o ruta |
| `municipio_id` | Identificador de `municipalities/`, por ejemplo `guatape` |
| `subregion_id` | Identificador de `data/seed/subregions.json`, por ejemplo `oriente` |
| `estrellas` | 1 a 5 si es alojamiento y se conoce; si no, vacío |
| `temporada` | `alta` o `baja` |
| `unidad` | `noche_persona`, `noche_habitacion`, `plato`, `entrada` o `trayecto` |
| `precio_cop` | Número entero, sin puntos ni símbolo |
| `fuente` | Quién publica el precio (sitio del establecimiento, alcaldía, cartelera…) |
| `fuente_url` | Enlace; vacío si la consulta fue presencial o por teléfono (explicar en `notas`) |
| `fecha_consulta` | `AAAA-MM-DD` |
| `notas` | Opcional. Sin nombres ni teléfonos de personas (NN-08) |

Se registran precios publicados por el establecimiento u otras fuentes abiertas, no copiados de
plataformas que exijan clave o registro.

## Generación de datos en GitHub Actions

Algunos equipos con Windows bloquean las librerías de pandas y scikit-learn (Control de
aplicaciones). El flujo `Generar datos` las ejecuta en Linux:

```bash
git push -f origin HEAD:data-build          # lanza el flujo
git fetch origin data-build                 # al terminar
git checkout origin/data-build -- data/processed/places.json
```

El registro de la ejecución queda en `data/processed/build_report.txt`, solo en `data-build`.

## Muestra comparable de alojamiento (CA-10)

`data/seed/lodging_comparable.csv`: 30 establecimientos distintos para medir si el error baja.

- Misma `fecha_estadia` (AAAA-MM-DD), dos adultos, impuestos incluidos y una sola `fuente`.
- `tipo`: hotel, hostal, finca, cabaña, hostería o casa rural (el más preciso).
- `estrellas` y `capacidad`: solo si la fuente las indica; si no, vacías.
- `servicios`: separados por `;` (por ejemplo `piscina;parqueadero;desayuno`).

## Reseñas y presupuesto

- `GET /api/v1/places/{id}/reviews/`: reseñas de `data/seed/reviews_seed.json` (hoy vacío). Cada una
  exige `source`; las de ejemplo llevan `is_demo: true` y no entran en el promedio.
- `GET /api/v1/budget/estimate/?municipality&days&people&level`: estimado sin alojamiento (D-30).

## Destacados y fotos

- `python manage.py build_featured` usa SerpApi (`SERPAPI_API_KEY` en `.env`) y guarda
  `data/processed/featured.json`. Cada respuesta queda en `data/cache/serpapi/`; repetir la carga con
  las mismas fechas (`--check-in`) no gasta cuota. Tope: `--max-new` (20).
- `python manage.py build_photos` guarda en `data/processed/photos.json` las fotos libres enlazadas
  desde OpenStreetMap.
- `GET /api/v1/featured/?subregion=<id>` y `GET /api/v1/photos/<clave>/`.
- De Google solo se publican hechos (nombre, calificación, reseñas, precio); sin textos, fotos ni enlaces.
- Render no necesita la clave: usa los JSON ya generados.
- `python manage.py build_ratings` usa SearchApi (`SEARCHAPI_API_KEY`) y guarda en
  `data/processed/ratings.json` calificación, reseñas y precio de hospedajes del catálogo.
  Respuestas en `data/cache/searchapi/`; tope `--max-new` (25). Render no necesita la clave.
- `python manage.py build_reviews` guarda en `data/processed/google_extras.json` hasta 3 opiniones
  (4 y 5 estrellas, autor abreviado) de hoteles y sitios, y fotos de hoteles. Es contenido de
  terceros: borrar el archivo lo retira del sitio.
- `GET /api/v1/budget/lodging-options/?municipality=<id>` y `budget/estimate/?…&lodging=<id>`.

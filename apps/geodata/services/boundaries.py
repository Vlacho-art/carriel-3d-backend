"""Límites de Antioquia: descarga (API-01), armado, simplificación y lectura del snapshot."""

import json
import unicodedata
from dataclasses import asdict
from functools import lru_cache

import shapely
from django.conf import settings
from shapely.geometry import LineString, mapping
from shapely.ops import polygonize, unary_union

from apps.core import http_client
from apps.core.models import ApiError
from apps.geodata.models import Municipality, Subregion

SEED_PATH = settings.BASE_DIR / "data" / "seed" / "subregions.json"
SNAPSHOT_PATH = settings.BASE_DIR / "data" / "processed" / "boundaries.geojson"
EXPECTED_MUNICIPALITIES = 125
SIMPLIFY_TOLERANCE = 0.001  # grados, unos 110 m
QUERY = (
    '[out:json][timeout:240];area["ISO3166-2"="CO-ANT"]->.a;'
    'rel(area.a)["boundary"="administrative"]["admin_level"~"^(5|6)$"];out geom;'
)


def slugify(name):
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return "-".join("".join(c if c.isalnum() else " " for c in plain.lower()).split())


def fetch_relations():
    response = http_client.request("POST", settings.OVERPASS_URL, data={"data": QUERY}, timeout=300)
    return response.json()["elements"]


def relation_polygon(relation):
    """Arma el polígono a partir de las vías de la relación, restando los huecos."""
    rings = {"outer": [], "inner": []}
    for member in relation.get("members", []):
        points = [(p["lon"], p["lat"]) for p in member.get("geometry", [])]
        if member.get("type") == "way" and len(points) > 1:
            role = "inner" if member.get("role") == "inner" else "outer"
            rings[role].append(LineString(points))
    outer = unary_union(list(polygonize(unary_union(rings["outer"]))))
    inner = unary_union(list(polygonize(unary_union(rings["inner"]))))
    polygon = outer.difference(inner)
    if polygon.is_empty:
        name = relation.get("tags", {}).get("name", relation.get("id"))
        raise ValueError(f"No se pudo armar el límite de {name}")
    return polygon


def assign_subregions(relations, seed, excluded=frozenset()):
    """Devuelve [(nombre, polígono, subregion_id)] solo para municipios dentro de Antioquia.

    Overpass incluye municipios vecinos que tocan el borde (RN-01): se descartan porque su
    punto representativo no cae en ninguna subregión.
    """
    by_id = {r["id"]: r for r in relations}
    areas = {s["id"]: relation_polygon(by_id[s["osm_relation"]]) for s in seed}
    found = []
    for relation in relations:
        level = relation.get("tags", {}).get("admin_level")
        if level != "6" or relation["id"] in excluded:
            continue
        polygon = relation_polygon(relation)
        point = polygon.representative_point()
        for subregion_id, area in areas.items():
            if area.contains(point):
                found.append((relation["tags"]["name"], polygon, subregion_id))
                break
    return found


def feature(geometry, properties):
    rounded = shapely.set_precision(geometry, 0.00001)
    return {"type": "Feature", "properties": properties, "geometry": mapping(rounded)}


def build_collection(relations, seed, as_of, excluded=frozenset(), overrides=None):
    overrides = overrides or {}
    found = [
        (name, polygon, overrides.get(slugify(name), subregion_id))
        for name, polygon, subregion_id in assign_subregions(relations, seed, excluded)
    ]
    entries = sorted(found, key=lambda e: slugify(e[0]))
    # La simplificación por cobertura mantiene iguales los bordes compartidos (sin huecos).
    shapes = shapely.coverage_simplify([e[1] for e in entries], SIMPLIFY_TOLERANCE)
    features, members = [], {s["id"]: [] for s in seed}
    grouped = {s["id"]: [] for s in seed}
    for (name, original, subregion_id), shape in zip(entries, shapes, strict=True):
        point = original.representative_point()
        centroid = {"lat": round(point.y, 5), "lon": round(point.x, 5)}
        item = Municipality(slugify(name), name, subregion_id, centroid)
        members[subregion_id].append(item.id)
        grouped[subregion_id].append(shape)
        features.append(feature(shape, {"kind": "municipality", **asdict(item)}))
    for s in seed:
        item = Subregion(s["id"], s["name"], members[s["id"]])
        merged = unary_union(grouped[s["id"]])
        features.append(feature(merged, {"kind": "subregion", **asdict(item)}))
    return {
        "type": "FeatureCollection",
        "source": "OpenStreetMap",
        "license": "ODbL",
        "attribution": "© colaboradores de OpenStreetMap",
        "as_of": as_of,
        "features": features,
    }


def validate(collection):
    municipalities = [
        f["properties"] for f in collection["features"] if f["properties"]["kind"] == "municipality"
    ]
    ids = {m["id"] for m in municipalities}
    if len(municipalities) != EXPECTED_MUNICIPALITIES or len(ids) != EXPECTED_MUNICIPALITIES:
        raise ValueError(
            f"Se esperaban {EXPECTED_MUNICIPALITIES} municipios únicos; "
            f"hay {len(municipalities)} ({len(ids)} identificadores)"
        )


def read_seed():
    return json.loads(SEED_PATH.read_text(encoding="utf-8"))["subregions"]


def read_excluded():
    """Relaciones de OSM mal clasificadas como municipio (motivo en el archivo semilla)."""
    data = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    return frozenset(item["osm_relation"] for item in data["excluded_relations"])


@lru_cache(maxsize=1)
def load_snapshot():
    if not SNAPSHOT_PATH.exists():
        raise ApiError("data_unavailable", "Los límites todavía no están disponibles.", 503)
    return json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))


def find_municipality(municipality_id):
    for item in list_municipalities():
        if item["id"] == municipality_id:
            return item
    raise ApiError("not_found", "El municipio no existe.", 404)


def read_overrides():
    """Correcciones documentadas donde el límite de OSM difiere de la división oficial."""
    data = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    return {item["municipality_id"]: item["subregion_id"] for item in data["overrides"]}


def list_municipalities(subregion_id=None):
    """Lista ligera (sin geometría), opcionalmente de una sola subregión."""
    if subregion_id and subregion_id not in {s["id"] for s in read_seed()}:
        raise ApiError("invalid_parameter", "La subregión no existe.", 400)
    items = []
    for f in load_snapshot()["features"]:
        props = f["properties"]
        if props["kind"] == "municipality" and subregion_id in (None, props["subregion_id"]):
            items.append({k: v for k, v in props.items() if k != "kind"})
    return items

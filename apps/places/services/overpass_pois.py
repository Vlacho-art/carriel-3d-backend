"""ETL de lugares (API-01): consulta por subregión, limpieza y deduplicado."""

from dataclasses import asdict

from django.conf import settings
from shapely import STRtree
from shapely.geometry import Point, shape

from apps.core import http_client
from apps.places.models import Place
from apps.places.services import freshness as fresh

# (clave, valor) de OSM -> (tipo de lugar, categoría visible, intereses)
CATEGORIES = {
    ("tourism", "hotel"): ("lodging", "Hotel", ["relax"]),
    ("tourism", "hostel"): ("lodging", "Hostal", []),
    ("tourism", "guest_house"): ("lodging", "Casa de huéspedes", ["relax"]),
    ("tourism", "apartment"): ("lodging", "Apartamento turístico", []),
    ("tourism", "chalet"): ("lodging", "Cabaña", ["relax", "nature"]),
    ("tourism", "motel"): ("lodging", "Motel", []),
    ("tourism", "camp_site"): ("lodging", "Camping", ["nature", "adventure"]),
    ("tourism", "museum"): ("attraction", "Museo", ["culture"]),
    ("tourism", "gallery"): ("attraction", "Galería", ["culture"]),
    ("tourism", "viewpoint"): ("attraction", "Mirador", ["nature"]),
    ("tourism", "attraction"): ("attraction", "Atractivo", []),
    ("natural", "waterfall"): ("attraction", "Cascada", ["nature", "adventure"]),
    ("waterway", "waterfall"): ("attraction", "Cascada", ["nature", "adventure"]),
    ("natural", "cave_entrance"): ("attraction", "Cueva", ["nature", "adventure"]),
    ("historic", "monument"): ("attraction", "Monumento", ["culture"]),
    ("historic", "archaeological_site"): ("attraction", "Sitio arqueológico", ["culture"]),
    ("historic", "church"): ("attraction", "Iglesia histórica", ["culture"]),
    ("tourism", "theme_park"): ("activity", "Parque temático", ["adventure"]),
    ("tourism", "zoo"): ("activity", "Zoológico", ["nature"]),
    ("leisure", "water_park"): ("activity", "Parque acuático", ["relax", "adventure"]),
    ("leisure", "nature_reserve"): ("activity", "Reserva natural", ["nature"]),
    ("leisure", "park"): ("activity", "Parque", ["nature", "relax"]),
    ("sport", "free_flying"): ("activity", "Parapente", ["adventure"]),
    ("sport", "climbing"): ("activity", "Escalada", ["adventure"]),
    ("amenity", "restaurant"): ("restaurant", "Restaurante", ["gastronomy"]),
    ("amenity", "cafe"): ("restaurant", "Café", ["gastronomy"]),
}


def build_query(area, timeout=180):
    """`area`: id de relación (int) o caja (sur, oeste, norte, este)."""
    values = {}
    for key, value in CATEGORIES:
        values.setdefault(key, []).append(value)
    if isinstance(area, int):
        setup, where = f"area(id:{3_600_000_000 + area})->.a;", "area.a"
    else:
        setup, where = "", ",".join(f"{value:.5f}" for value in area)
    clauses = "".join(
        f'nwr({where})["name"]["{key}"~"^({"|".join(found)})$"];' for key, found in values.items()
    )
    return f"[out:json][timeout:{timeout}];{setup}({clauses});out center meta;"


def fetch(area, server_timeout=180, **options):
    query = build_query(area, server_timeout)
    response = http_client.request("POST", settings.OVERPASS_URL, data={"data": query}, **options)
    payload = response.json()
    if "remark" in payload:  # Overpass informa así los resultados truncados
        raise ValueError(payload["remark"])
    return payload["elements"]


def fetch_subregion(relation_id):
    return fetch(relation_id, timeout=240)


class MunicipalityIndex:
    """Ubica un punto en su municipio; fuera de Antioquia devuelve None (RN-01)."""

    def __init__(self, collection):
        features = [f for f in collection["features"] if f["properties"]["kind"] == "municipality"]
        self.ids = [f["properties"]["id"] for f in features]
        self.tree = STRtree([shape(f["geometry"]) for f in features])

    def find(self, lat, lon):
        hits = self.tree.query(Point(lon, lat), predicate="intersects")
        return self.ids[hits[0]] if len(hits) else None


def to_place(element, index, today):
    """Convierte un elemento de OSM en Place, o None si debe descartarse."""
    tags = element.get("tags", {})
    position = element if "lat" in element else element.get("center", {})
    name = tags.get("name", "").strip()
    category = next((CATEGORIES[i] for i in CATEGORIES if tags.get(i[0]) == i[1]), None)
    if not name or "lat" not in position or category is None or fresh.is_closed(tags):
        return None  # RN-05 y RN-09
    municipality = index.find(position["lat"], position["lon"])
    if municipality is None:
        return None
    checked = fresh.last_check(tags, element.get("timestamp", ""), today)
    place_type, label, interests = category
    return Place(
        id=f"osm:{element['type']}/{element['id']}",
        name=name[:200],
        place_type=place_type,
        category=label,
        municipality_id=municipality,
        lat=round(position["lat"], 6),
        lon=round(position["lon"], 6),
        tags=list(interests),
        score=fresh.score(tags, checked, today),
        freshness=fresh.freshness(checked, today),
        last_check=checked.isoformat() if checked else "",
        description=(tags.get("description:es") or tags.get("description") or "")[:300] or None,
    )


def clean(elements, index, today):
    """Descarta inválidos y deduplica: mismo elemento, o mismo nombre y tipo a ~100 m."""
    import pandas  # solo en el comando offline (PLAN §13: memoria de Render)

    places = [p for p in (to_place(e, index, today) for e in elements) if p]
    if not places:
        return []
    frame = pandas.DataFrame([asdict(p) for p in places])
    frame["key"] = frame["name"].str.casefold()
    frame["cell_lat"], frame["cell_lon"] = frame["lat"].round(3), frame["lon"].round(3)
    frame = frame.sort_values(["score", "id"], ascending=[False, True])
    frame = frame.drop_duplicates("id")
    frame = frame.drop_duplicates(["key", "place_type", "cell_lat", "cell_lon"])
    kept = set(frame["id"])
    unique = {p.id: p for p in places if p.id in kept}
    return sorted(unique.values(), key=lambda p: (p.municipality_id, p.name.casefold(), p.id))

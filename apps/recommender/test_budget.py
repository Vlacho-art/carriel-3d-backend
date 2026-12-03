from django.test import SimpleTestCase

from apps.recommender.services import budget

TOWN = {"id": "jardin", "subregion_id": "suroeste"}


def row(rubro, price, municipality="jardin", notes=""):
    return {
        "rubro": rubro,
        "municipio_id": municipality,
        "subregion_id": "suroeste",
        "precio_cop": str(price),
        "fecha_consulta": "2026-12-02",
        "notas": notes,
    }


ROWS = [row(r, p) for r in ("comida", "actividades", "transporte") for p in (10000, 20000, 30000)]


class BudgetTests(SimpleTestCase):
    def test_breakdown_adds_up_and_leaves_lodging_out(self):
        result = budget.estimate(TOWN, 3, 2, "standard", ROWS)
        parts = [p for p in result["breakdown"].values() if p["status"] == "estimated"]
        for key in ("min", "mid", "max"):
            self.assertEqual(result[f"total_{key}"], sum(p[key] for p in parts))
        self.assertEqual(result["breakdown"]["food"]["mid"], 20000 * 18)
        self.assertEqual(result["breakdown"]["transport"]["mid"], 20000 * 4)
        self.assertEqual(result["excluded"], ["lodging"])

    def test_skips_children_and_member_fares(self):
        self.assertFalse(budget.adult_fare(row("actividades", 1, notes="no afiliado niño")))
        self.assertFalse(budget.adult_fare(row("actividades", 1, notes="afiliado adulto")))
        self.assertTrue(budget.adult_fare(row("actividades", 1, notes="no afiliado adulto")))

    def test_falls_back_to_wider_area(self):
        other = {"id": "andes", "subregion_id": "suroeste"}
        self.assertEqual(budget.references(ROWS, "comida", other)[0], "subregion")
        far = {"id": "turbo", "subregion_id": "uraba"}
        self.assertEqual(budget.references(ROWS, "comida", far)[0], "department")

    def test_no_transport_from_medellin_and_validates(self):
        medellin = {"id": "medellin", "subregion_id": "valle-de-aburra"}
        result = budget.estimate(medellin, 1, 1, "standard", ROWS)
        self.assertEqual(result["breakdown"]["transport"]["status"], "not_applicable")
        for query in ("", "?municipality=jardin&days=0&people=2", "?municipality=jardin&days=2"):
            self.assertEqual(self.client.get(f"/api/v1/budget/estimate/{query}").status_code, 400)

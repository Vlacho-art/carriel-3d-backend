from django.test import SimpleTestCase

from apps.places.services import filters


def place(name, score):
    return {key: None for key in filters.MAP_FIELDS} | {"id": name, "name": name, "score": score}


class OrderTests(SimpleTestCase):
    def test_cards_put_the_most_complete_first(self):
        items = [place("b", 10), place("c", 80), place("a", 10)]
        cards = filters.paginate(items, {"view": "card", "page": 1, "page_size": 20})
        self.assertEqual([p["name"] for p in cards], ["c", "a", "b"])

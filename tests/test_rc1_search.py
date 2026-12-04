import os
import unittest
from unittest.mock import patch

from app.catalog_search import SearchRequest, catalog_rows, search
from app.pilot_db import open_database


@unittest.skipUnless(os.getenv("REMI_RUN_DB_TESTS") == "1" and os.getenv("PGDATABASE", "").endswith("_demo"),
                     "Нужна отдельная база с допущенными разделами и локальной моделью")
class CatalogSearchAcceptance(unittest.TestCase):
    def test_relevance_and_abstention(self):
        with open_database() as db:
            rows = catalog_rows(db)
        cases = {
            "как восстановить пароль": None, "погода на Марсе": None, "zzyyqq": None,
            "как выбрать": None, "почему падает цена нефти": None, "как приготовить обед": None,
            "values[-1]": "Списки", "append(item)": "Списки", "шаг цикла": "Цикл for",
            "знак ошибки r − y": "1.2.3. Принцип обратной связи",
        }
        for mode, data in [("semantic", rows), ("lexical", [dict(r, encoder=None) for r in rows])]:
            with patch("app.catalog_search.catalog_rows", return_value=data):
                for query, title in cases.items():
                    with self.subTest(query=query, mode=mode):
                        result = search(SearchRequest(query=query), None)
                        self.assertEqual(result["mode"], mode)
                        if title:
                            self.assertTrue(result["items"][0]["title"].startswith(title))
                        else:
                            self.assertEqual(result["items"], [])

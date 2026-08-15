import csv
import sqlite3
import tempfile
import unittest
from pathlib import Path

import sales_analyzer as sales


class SalesAnalyzerTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        sales.create_schema(self.connection)

    def tearDown(self):
        self.connection.close()
        self.temporary.cleanup()

    def write_csv(self, rows):
        source = self.root / "sales.csv"
        with source.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=[
                "sale_id", "date", "customer", "product", "category", "quantity", "unit_price"
            ])
            writer.writeheader()
            writer.writerows(rows)
        return source

    def test_import_validation_and_duplicate_control(self):
        source = self.write_csv([
            {"sale_id": "V001", "date": "2026-08-01", "customer": "Ana", "product": "Mouse",
             "category": "Acessórios", "quantity": "2", "unit_price": "80.00"},
            {"sale_id": "V002", "date": "data-errada", "customer": "Bia", "product": "Teclado",
             "category": "Acessórios", "quantity": "1", "unit_price": "150.00"},
            {"sale_id": "V003", "date": "2026-08-02", "customer": "Caio", "product": "Monitor",
             "category": "Monitores", "quantity": "0", "unit_price": "900.00"},
        ])
        errors = self.root / "errors.csv"

        result = sales.import_csv(self.connection, source, errors)
        self.assertEqual(1, result.imported)
        self.assertEqual(2, result.invalid)
        self.assertTrue(errors.exists())

        duplicate = sales.import_csv(self.connection, source, errors)
        self.assertEqual(0, duplicate.imported)
        self.assertEqual(1, duplicate.duplicated)

    def test_summary_filters_and_top_products(self):
        source = self.write_csv([
            {"sale_id": "V001", "date": "2026-07-10", "customer": "Ana", "product": "Mouse",
             "category": "Acessórios", "quantity": "2", "unit_price": "80.00"},
            {"sale_id": "V002", "date": "2026-08-01", "customer": "Bia", "product": "Monitor",
             "category": "Monitores", "quantity": "1", "unit_price": "900.00"},
            {"sale_id": "V003", "date": "2026-08-02", "customer": "Ana", "product": "Mouse",
             "category": "Acessórios", "quantity": "1", "unit_price": "80.00"},
        ])
        sales.import_csv(self.connection, source)

        values = sales.summary(self.connection)
        self.assertEqual(3, values["sale_lines"])
        self.assertEqual(2, values["customers"])
        self.assertEqual(1140.0, values["revenue"])

        august = sales.summary(self.connection, start="2026-08-01", end="2026-08-31")
        self.assertEqual(980.0, august["revenue"])

        accessories = sales.summary(self.connection, category="acessórios")
        self.assertEqual(240.0, accessories["revenue"])
        self.assertEqual("Monitor", sales.top_products(self.connection, 1)[0]["product"])

    def test_category_export(self):
        source = self.write_csv([
            {"sale_id": "V001", "date": "2026-08-01", "customer": "Ana", "product": "Mouse",
             "category": "Acessórios", "quantity": "2", "unit_price": "80.00"}
        ])
        sales.import_csv(self.connection, source)
        output = self.root / "report.csv"
        total = sales.export_csv(sales.category_report(self.connection), output)
        self.assertEqual(1, total)
        self.assertIn("Acessórios", output.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

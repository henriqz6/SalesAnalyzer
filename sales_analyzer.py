#!/usr/bin/env python3
"""Importa vendas de CSV, valida dados e gera análises em SQLite."""

from __future__ import annotations

import argparse
import csv
import sqlite3
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Iterable

REQUIRED_COLUMNS = {
    "sale_id", "date", "customer", "product", "category", "quantity", "unit_price"
}


@dataclass(frozen=True)
class Sale:
    sale_id: str
    sale_date: str
    customer: str
    product: str
    category: str
    quantity: int
    unit_price_cents: int


@dataclass(frozen=True)
class ImportResult:
    imported: int
    duplicated: int
    invalid: int
    errors_file: Path | None


def connect(database: Path | str) -> sqlite3.Connection:
    connection = sqlite3.connect(database)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def create_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS sales (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sale_id TEXT NOT NULL UNIQUE,
            sale_date TEXT NOT NULL,
            customer TEXT NOT NULL,
            product TEXT NOT NULL,
            category TEXT NOT NULL,
            quantity INTEGER NOT NULL CHECK (quantity > 0),
            unit_price_cents INTEGER NOT NULL CHECK (unit_price_cents > 0),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_sales_date ON sales (sale_date);
        CREATE INDEX IF NOT EXISTS idx_sales_category ON sales (category);
        CREATE INDEX IF NOT EXISTS idx_sales_product ON sales (product);
        """
    )
    connection.commit()


def validate_row(row: dict[str, str], line_number: int) -> tuple[Sale | None, str | None]:
    try:
        sale_id = required(row, "sale_id")
        sale_date = date.fromisoformat(required(row, "date")).isoformat()
        customer = required(row, "customer")
        product = required(row, "product")
        category = required(row, "category")

        quantity = int(required(row, "quantity"))
        if quantity <= 0:
            raise ValueError("quantity deve ser maior que zero")

        price = Decimal(required(row, "unit_price").replace(",", "."))
        if price <= 0:
            raise ValueError("unit_price deve ser maior que zero")
        cents = int((price * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

        return Sale(sale_id, sale_date, customer, product, category, quantity, cents), None
    except (ValueError, InvalidOperation) as error:
        return None, f"Linha {line_number}: {error}"


def required(row: dict[str, str], field: str) -> str:
    value = (row.get(field) or "").strip()
    if not value:
        raise ValueError(f"{field} é obrigatório")
    return value


def import_csv(
    connection: sqlite3.Connection,
    csv_file: Path,
    errors_file: Path | None = None,
) -> ImportResult:
    create_schema(connection)
    invalid_rows: list[dict[str, str]] = []
    imported = 0
    duplicated = 0

    with csv_file.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        missing = REQUIRED_COLUMNS - set(reader.fieldnames or [])
        if missing:
            raise ValueError("Colunas ausentes: " + ", ".join(sorted(missing)))

        for line_number, row in enumerate(reader, start=2):
            sale, error = validate_row(row, line_number)
            if error:
                invalid_rows.append({**row, "error": error})
                continue
            assert sale is not None
            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO sales
                    (sale_id, sale_date, customer, product, category, quantity, unit_price_cents)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sale.sale_id, sale.sale_date, sale.customer, sale.product,
                    sale.category, sale.quantity, sale.unit_price_cents,
                ),
            )
            if cursor.rowcount == 1:
                imported += 1
            else:
                duplicated += 1

    connection.commit()
    written_errors = None
    if invalid_rows and errors_file:
        errors_file.parent.mkdir(parents=True, exist_ok=True)
        columns = list(next(iter(invalid_rows)).keys())
        with errors_file.open("w", encoding="utf-8", newline="") as target:
            writer = csv.DictWriter(target, fieldnames=columns)
            writer.writeheader()
            writer.writerows(invalid_rows)
        written_errors = errors_file

    return ImportResult(imported, duplicated, len(invalid_rows), written_errors)


def filters(start: str | None, end: str | None, category: str | None) -> tuple[str, list[str]]:
    clauses: list[str] = []
    parameters: list[str] = []
    if start:
        date.fromisoformat(start)
        clauses.append("sale_date >= ?")
        parameters.append(start)
    if end:
        date.fromisoformat(end)
        clauses.append("sale_date <= ?")
        parameters.append(end)
    if category:
        clauses.append("LOWER(category) = LOWER(?)")
        parameters.append(category.strip())
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", parameters


def summary(
    connection: sqlite3.Connection,
    start: str | None = None,
    end: str | None = None,
    category: str | None = None,
) -> dict[str, int | float]:
    where, parameters = filters(start, end, category)
    row = connection.execute(
        f"""
        SELECT
            COUNT(*) AS sale_lines,
            COUNT(DISTINCT customer) AS customers,
            COALESCE(SUM(quantity), 0) AS units,
            COALESCE(SUM(quantity * unit_price_cents), 0) AS revenue_cents,
            COALESCE(AVG(quantity * unit_price_cents), 0) AS average_ticket_cents
        FROM sales
        {where}
        """,
        parameters,
    ).fetchone()
    return {
        "sale_lines": int(row["sale_lines"]),
        "customers": int(row["customers"]),
        "units": int(row["units"]),
        "revenue": round(int(row["revenue_cents"]) / 100, 2),
        "average_ticket": round(float(row["average_ticket_cents"]) / 100, 2),
    }


def top_products(connection: sqlite3.Connection, limit: int = 5) -> list[dict[str, int | float | str]]:
    if limit < 1 or limit > 100:
        raise ValueError("limit deve estar entre 1 e 100")
    rows = connection.execute(
        """
        SELECT
            product,
            SUM(quantity) AS units,
            SUM(quantity * unit_price_cents) AS revenue_cents
        FROM sales
        GROUP BY product
        ORDER BY revenue_cents DESC, units DESC, product
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [
        {
            "product": row["product"],
            "units": int(row["units"]),
            "revenue": round(int(row["revenue_cents"]) / 100, 2),
        }
        for row in rows
    ]


def monthly_revenue(connection: sqlite3.Connection) -> list[dict[str, int | float | str]]:
    rows = connection.execute(
        """
        SELECT
            SUBSTR(sale_date, 1, 7) AS month,
            COUNT(*) AS sale_lines,
            SUM(quantity * unit_price_cents) AS revenue_cents
        FROM sales
        GROUP BY SUBSTR(sale_date, 1, 7)
        ORDER BY month
        """
    ).fetchall()
    return [
        {
            "month": row["month"],
            "sale_lines": int(row["sale_lines"]),
            "revenue": round(int(row["revenue_cents"]) / 100, 2),
        }
        for row in rows
    ]


def category_report(connection: sqlite3.Connection) -> list[dict[str, int | float | str]]:
    rows = connection.execute(
        """
        SELECT
            category,
            COUNT(*) AS sale_lines,
            SUM(quantity) AS units,
            SUM(quantity * unit_price_cents) AS revenue_cents
        FROM sales
        GROUP BY category
        ORDER BY revenue_cents DESC, category
        """
    ).fetchall()
    return [
        {
            "category": row["category"],
            "sale_lines": int(row["sale_lines"]),
            "units": int(row["units"]),
            "revenue": round(int(row["revenue_cents"]) / 100, 2),
        }
        for row in rows
    ]


def export_csv(rows: Iterable[dict], output: Path) -> int:
    items = list(rows)
    output.parent.mkdir(parents=True, exist_ok=True)
    if not items:
        output.write_text("", encoding="utf-8")
        return 0
    with output.open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=list(items[0].keys()))
        writer.writeheader()
        writer.writerows(items)
    return len(items)


def money(value: float) -> str:
    formatted = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return "R$ " + formatted


def print_summary(values: dict[str, int | float]) -> None:
    print("\nRESUMO DE VENDAS")
    print("-" * 34)
    print(f"Linhas de venda: {values['sale_lines']}")
    print(f"Clientes únicos: {values['customers']}")
    print(f"Unidades vendidas: {values['units']}")
    print(f"Faturamento: {money(float(values['revenue']))}")
    print(f"Ticket médio: {money(float(values['average_ticket']))}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="SalesAnalyzer — importação e análise simples de vendas"
    )
    parser.add_argument("--db", type=Path, default=Path("data/sales.db"), help="arquivo SQLite")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("init", help="cria o banco")

    importer = commands.add_parser("import", help="importa um CSV")
    importer.add_argument("file", type=Path)
    importer.add_argument("--errors", type=Path, default=Path("reports/invalid_rows.csv"))

    report = commands.add_parser("summary", help="exibe indicadores")
    report.add_argument("--start")
    report.add_argument("--end")
    report.add_argument("--category")

    top = commands.add_parser("top-products", help="lista produtos por faturamento")
    top.add_argument("--limit", type=int, default=5)

    commands.add_parser("monthly", help="exibe faturamento mensal")

    export = commands.add_parser("export", help="exporta relatório por categoria")
    export.add_argument("--output", type=Path, default=Path("reports/categories.csv"))

    demo = commands.add_parser("demo", help="importa o exemplo e mostra resultados")
    demo.add_argument("--file", type=Path, default=Path("data/sample_sales.csv"))
    return parser


def main() -> None:
    args = build_parser().parse_args()
    args.db.parent.mkdir(parents=True, exist_ok=True)
    with connect(args.db) as connection:
        create_schema(connection)
        if args.command == "init":
            print(f"Banco preparado em {args.db}")
        elif args.command == "import":
            result = import_csv(connection, args.file, args.errors)
            print(f"Importadas: {result.imported} | Duplicadas: {result.duplicated} | Inválidas: {result.invalid}")
            if result.errors_file:
                print(f"Erros salvos em {result.errors_file}")
        elif args.command == "summary":
            print_summary(summary(connection, args.start, args.end, args.category))
        elif args.command == "top-products":
            print("\nPRODUTOS POR FATURAMENTO")
            print("-" * 50)
            for index, item in enumerate(top_products(connection, args.limit), start=1):
                print(f"{index}. {item['product']:<25} {item['units']:>3} un.  {money(float(item['revenue']))}")
        elif args.command == "monthly":
            print("\nFATURAMENTO MENSAL")
            print("-" * 40)
            for item in monthly_revenue(connection):
                print(f"{item['month']}  {item['sale_lines']:>3} vendas  {money(float(item['revenue']))}")
        elif args.command == "export":
            total = export_csv(category_report(connection), args.output)
            print(f"{total} categorias exportadas para {args.output}")
        elif args.command == "demo":
            result = import_csv(connection, args.file, Path("reports/invalid_rows.csv"))
            print(f"Importadas: {result.imported} | Duplicadas: {result.duplicated} | Inválidas: {result.invalid}")
            print_summary(summary(connection))
            print("\nTOP 5 PRODUTOS")
            for item in top_products(connection):
                print(f"- {item['product']}: {money(float(item['revenue']))}")


if __name__ == "__main__":
    main()

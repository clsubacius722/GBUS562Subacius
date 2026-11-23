"""supply_mcp_server.py - MCP server with supply-data tools for one company.

The company is a folder (--org) laid out like week-05/brookfield-bikes: parts.csv, inbound.csv,
bill-of-materials.csv, orders.csv, suppliers.csv, prompts/ and supplier-emails/. Without --org
it uses week-05/brookfield-bikes. The CSV column names are not assumed: supply_data.py works out
from each header row which column holds the product, the quantity, the parts per unit, the
ship day and so on, so companies with differently named columns (such as Copperline) work too.

Tools:
  get_part(part_id)                  stock on hand, scheduled shipments, and the products that use it
  get_orders_for_part(part_id)       open orders that need the part, with units needed
                                     (products ordered x parts per unit), ship day and late penalty
  check_coverage(part_id, arrivals)  replaces the part's scheduled shipments with new arrivals and
                                     fills orders complete, in ship-day order; returns covered, or
                                     units short and the first day each order can ship

All days are counted from today (day 0). Stock on hand is available on day 0.
The files are read fresh on every call. The server never calls Claude and needs no API key.

Usage (from the repository folder):
    .venv\\Scripts\\python.exe week-05\\supply_mcp_server.py
    .venv\\Scripts\\python.exe week-05\\supply_mcp_server.py --org week-05\\copperline-coffee

It talks to the AI app over standard input/output (stdio), so it never prints to stdout;
messages go to stderr.
"""

import argparse
import sys
from typing import TypedDict

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from supply_data import DEFAULT_ORG, Company, DataError


def log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


# ---------------------------------------------------------------------------
# Reading the data
# ---------------------------------------------------------------------------

def find_part(company: Company, part_id: str) -> dict:
    wanted = part_id.strip().upper()
    parts = company.parts()
    for part in parts:
        if part["part_id"].upper() == wanted:
            return part
    raise ToolError(f"No part '{part_id}'. Known parts: {', '.join(p['part_id'] for p in parts)}.")


def scheduled_shipments(company: Company, part_id: str) -> list[dict]:
    return [{"po_number": s["po_number"], "supplier": s["supplier"], "qty": s["qty"],
             "arrives_day": s["arrives_day"]}
            for s in company.inbound() if s["part_id"].upper() == part_id.upper()]


def products_using(company: Company, part_id: str) -> dict[str, int]:
    """product -> parts per unit, for every product that uses the part."""
    return {b["product"]: b["per_unit"] for b in company.bill_of_materials()
            if b["part_id"].upper() == part_id.upper()}


def orders_needing(company: Company, part_id: str) -> list[dict]:
    """Open orders that need the part, in ship-day order (ties by order ID)."""
    per_unit = {p.lower(): n for p, n in products_using(company, part_id).items()}
    orders = []
    for o in company.orders():
        n = per_unit.get(o["product"].lower())
        if n:
            orders.append({
                "order_id": o["order_id"], "customer": o["customer"], "product": o["product"],
                "quantity": o["quantity"], "parts_per_unit": n, "units_needed": o["quantity"] * n,
                "ship_day": o["ship_day"], "late_penalty": o["late_penalty"],
            })
    return sorted(orders, key=lambda o: (o["ship_day"], o["order_id"]))


# ---------------------------------------------------------------------------
# Coverage
# ---------------------------------------------------------------------------

class Arrival(TypedDict):
    qty: int
    day: int


def coverage(on_hand: int, arrivals: list[Arrival], orders: list[dict]) -> list[dict]:
    """Fill orders complete, in ship-day order, from stock on hand plus arrivals.

    An order ships only when everything ahead of it has shipped and the cumulative supply
    covers it too, so a short order holds up the ones after it. For each order the result is
    covered (enough units by its ship day), or units short on its ship day and the first day
    it can ship (None if the arrivals never cover it).
    """
    timeline = sorted(arrivals, key=lambda a: a["day"])

    def supply_by(day: int) -> int:
        return on_hand + sum(a["qty"] for a in timeline if a["day"] <= day)

    def first_day_with(units: int) -> int | None:
        if on_hand >= units:
            return 0
        for a in timeline:
            if supply_by(a["day"]) >= units:
                return a["day"]
        return None

    results = []
    needed_so_far = 0
    for o in orders:
        needed_so_far += o["units_needed"]
        short = min(o["units_needed"], max(0, needed_so_far - supply_by(o["ship_day"])))
        result = {"order_id": o["order_id"], "customer": o["customer"], "product": o["product"],
                  "units_needed": o["units_needed"], "ship_day": o["ship_day"],
                  "late_penalty": o["late_penalty"]}
        if short == 0:
            result["status"] = "covered"
        else:
            supply_day = first_day_with(needed_so_far)
            ready = None if supply_day is None else max(o["ship_day"], supply_day)
            result.update(status="short", units_short=short, ready_day=ready,
                          days_late=None if ready is None else ready - o["ship_day"])
        results.append(result)
    return results


# ---------------------------------------------------------------------------
# MCP server
# ---------------------------------------------------------------------------

def build_server(company: Company) -> MCPServer:
    server = MCPServer(
        name=f"{company.folder.name}-supply",
        instructions=(
            f"{company.name} supply data. Days are counted from today (day 0). Use get_part and "
            "get_orders_for_part to look things up, and check_coverage to work out which orders a "
            "new delivery schedule puts at risk. Never work out coverage yourself."
        ),
    )

    @server.tool()
    def get_part(part_id: str) -> dict:
        """Get a part's description, supplier, stock on hand, scheduled shipments and the products that use it.

        Scheduled shipments give each purchase order's quantity and the day it arrives, counted
        in days from today. Products give how many of the part each unit of the product uses.
        """
        part = find_part(company, part_id)
        pid = part["part_id"]
        return {
            "part_id": pid,
            "description": part["description"],
            "supplier": part["supplier"],
            "on_hand": part["on_hand"],
            "scheduled_shipments": scheduled_shipments(company, pid),
            "products": [{"product": p, "parts_per_unit": n} for p, n in products_using(company, pid).items()],
        }

    @server.tool()
    def get_orders_for_part(part_id: str) -> dict:
        """Get the open customer orders that need a part, in ship-day order.

        For each order: order ID, customer, product, quantity ordered, parts per unit, units of
        the part needed (quantity x parts per unit), ship day (days from today) and whether it
        carries a late penalty.
        """
        pid = find_part(company, part_id)["part_id"]
        orders = orders_needing(company, pid)
        return {"part_id": pid, "orders": orders,
                "total_units_needed": sum(o["units_needed"] for o in orders)}

    @server.tool()
    def check_coverage(part_id: str, arrivals: list[Arrival]) -> dict:
        """Check which orders a new delivery schedule for a part covers.

        arrivals is the complete new list of shipments for the part, each with qty and day
        (days from today). It replaces the part's scheduled shipments. Orders are filled
        complete, in ship-day order, from stock on hand plus these arrivals, so a short order
        holds up the ones after it. For each order the result is covered, or units_short on its
        ship day, ready_day (the first day it can ship; null if these arrivals never cover it)
        and days_late.
        """
        part = find_part(company, part_id)
        for a in arrivals:
            if a["qty"] < 0 or a["day"] < 0:
                raise ToolError("Each arrival needs a quantity of 0 or more and a day of 0 or more "
                                "(days from today).")
        results = coverage(part["on_hand"], arrivals, orders_needing(company, part["part_id"]))
        return {
            "part_id": part["part_id"],
            "on_hand": part["on_hand"],
            "arrivals": sorted(arrivals, key=lambda a: a["day"]),
            "orders": results,
            "orders_at_risk": [r["order_id"] for r in results if r["status"] == "short"],
        }

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="MCP server with one company's supply-data tools (stdio).")
    parser.add_argument("--org", metavar="FOLDER", default=str(DEFAULT_ORG),
                        help="company folder laid out like week-05/brookfield-bikes (default: week-05/brookfield-bikes)")
    args = parser.parse_args()
    try:
        company = Company(args.org)
        report = company.columns_report()  # fail now, not on the first tool call, if columns can't be worked out
    except DataError as e:
        raise SystemExit(str(e))
    log(f"Supply data: {company.name} ({company.folder})\n{report}")
    build_server(company).run()  # stdio transport


if __name__ == "__main__":
    main()

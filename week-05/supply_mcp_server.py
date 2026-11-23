"""supply_mcp_server.py - MCP server with supply-data tools for Brookfield Bicycle Company.

Reads the CSV files in week-05/brookfield-bikes:
    parts.csv               part_id, description, on_hand, supplier
    inbound.csv             scheduled shipments: po_number, part_id, supplier, qty, arrives_in_days
    bill-of-materials.csv   model, part_id, qty_per_bike
    orders.csv              open customer orders: order_id, customer, contact_email, model, qty,
                            ship_in_days, late_penalty
    suppliers.csv           supplier contacts (not used by these tools)

Tools:
  get_part(part_id)                  stock on hand, scheduled shipments, and the models that use it
  get_orders_for_part(part_id)       open orders that need the part, with units needed
                                     (bikes x parts per bike), ship day and late penalty
  check_coverage(part_id, arrivals)  replaces the part's scheduled shipments with new arrivals and
                                     fills orders complete, in ship-day order; returns covered, or
                                     units short and the first day each order can ship

All days are counted from today (day 0). Stock on hand is available on day 0.
The files are read fresh on every call. The server never calls Claude and needs no API key.

Usage (from the repository folder):
    .venv\\Scripts\\python.exe week-05\\supply_mcp_server.py

It talks to the AI app over standard input/output (stdio), so it never prints to stdout;
messages go to stderr.
"""

import argparse
import csv
import sys
from pathlib import Path
from typing import TypedDict

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

WEEK_DIR = Path(__file__).resolve().parent
DATA_DIR = WEEK_DIR / "brookfield-bikes"
COMPANY = "Brookfield Bicycle Company"


def log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


# ---------------------------------------------------------------------------
# Reading the data
# ---------------------------------------------------------------------------

def read_csv(name: str) -> list[dict]:
    path = DATA_DIR / name
    with path.open(encoding="utf-8-sig", newline="") as f:
        return [{k.strip(): (v or "").strip() for k, v in row.items() if k} for row in csv.DictReader(f)]


def to_int(value: str) -> int:
    return int(float(value.replace(",", "")))


def find_part(part_id: str) -> dict:
    wanted = part_id.strip().upper()
    for row in read_csv("parts.csv"):
        if row["part_id"].upper() == wanted:
            return row
    known = ", ".join(r["part_id"] for r in read_csv("parts.csv"))
    raise ToolError(f"No part '{part_id}'. Known parts: {known}.")


def scheduled_shipments(part_id: str) -> list[dict]:
    return [
        {"po_number": r["po_number"], "supplier": r["supplier"], "qty": to_int(r["qty"]),
         "arrives_day": to_int(r["arrives_in_days"])}
        for r in read_csv("inbound.csv") if r["part_id"].upper() == part_id.upper()
    ]


def models_using(part_id: str) -> dict[str, int]:
    """model -> parts per bike, for every model that uses the part."""
    return {r["model"]: to_int(r["qty_per_bike"])
            for r in read_csv("bill-of-materials.csv") if r["part_id"].upper() == part_id.upper()}


def orders_needing(part_id: str) -> list[dict]:
    """Open orders that need the part, in ship-day order (ties by order ID)."""
    per_bike = models_using(part_id)
    orders = []
    for r in read_csv("orders.csv"):
        if r["model"] in per_bike:
            bikes = to_int(r["qty"])
            orders.append({
                "order_id": r["order_id"], "customer": r["customer"], "model": r["model"],
                "bikes": bikes, "parts_per_bike": per_bike[r["model"]],
                "units_needed": bikes * per_bike[r["model"]],
                "ship_day": to_int(r["ship_in_days"]),
                "late_penalty": r["late_penalty"].lower() in ("yes", "y", "true", "1"),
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
        available_on_ship_day = supply_by(o["ship_day"])
        short = min(o["units_needed"], max(0, needed_so_far - available_on_ship_day))
        result = {"order_id": o["order_id"], "customer": o["customer"], "model": o["model"],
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

def build_server() -> MCPServer:
    server = MCPServer(
        name="brookfield-supply",
        instructions=(
            f"{COMPANY} supply data. Days are counted from today (day 0). Use get_part and "
            "get_orders_for_part to look things up, and check_coverage to work out which orders a "
            "new delivery schedule puts at risk. Never work out coverage yourself."
        ),
    )

    @server.tool()
    def get_part(part_id: str) -> dict:
        """Get a part's description, supplier, stock on hand, scheduled shipments and the models that use it.

        Scheduled shipments give each purchase order's quantity and the day it arrives, counted
        in days from today. Models give how many of the part each bike uses.
        """
        part = find_part(part_id)
        pid = part["part_id"]
        return {
            "part_id": pid,
            "description": part["description"],
            "supplier": part["supplier"],
            "on_hand": to_int(part["on_hand"]),
            "scheduled_shipments": scheduled_shipments(pid),
            "models": [{"model": m, "parts_per_bike": n} for m, n in models_using(pid).items()],
        }

    @server.tool()
    def get_orders_for_part(part_id: str) -> dict:
        """Get the open customer orders that need a part, in ship-day order.

        For each order: order ID, customer, model, bikes ordered, parts per bike, units of the
        part needed (bikes x parts per bike), ship day (days from today) and whether it carries
        a late penalty.
        """
        pid = find_part(part_id)["part_id"]
        orders = orders_needing(pid)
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
        part = find_part(part_id)
        for a in arrivals:
            if a["qty"] < 0 or a["day"] < 0:
                raise ToolError("Each arrival needs a quantity of 0 or more and a day of 0 or more "
                                "(days from today).")
        on_hand = to_int(part["on_hand"])
        results = coverage(on_hand, arrivals, orders_needing(part["part_id"]))
        return {
            "part_id": part["part_id"],
            "on_hand": on_hand,
            "arrivals": sorted(arrivals, key=lambda a: a["day"]),
            "orders": results,
            "orders_at_risk": [r["order_id"] for r in results if r["status"] == "short"],
        }

    return server


def main() -> None:
    argparse.ArgumentParser(description=f"MCP server with {COMPANY}'s supply-data tools (stdio).").parse_args()
    for name in ("parts.csv", "inbound.csv", "bill-of-materials.csv", "orders.csv"):
        if not (DATA_DIR / name).exists():
            raise SystemExit(f"{DATA_DIR} is missing {name}")
    log(f"Supply data: {DATA_DIR}")
    build_server().run()  # stdio transport


if __name__ == "__main__":
    main()

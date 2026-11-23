"""supply_data.py - reads one company's supply data, whatever its CSV column names.

A company folder (--org) is laid out like week-05/brookfield-bikes:
    parts.csv               one row per part: part, stock on hand, supplier
    inbound.csv             scheduled shipments: PO, part, supplier, quantity, arrival day
    bill-of-materials.csv   which parts each product uses, and how many per unit
    orders.csv              open customer orders: order, customer, email, product, quantity,
                            ship day, late penalty
    suppliers.csv           supplier contacts
    prompts/                the specialists' system prompts
    supplier-emails/        supplier emails to answer

Column names are not assumed. For each file, detect_columns() works out from the header row,
checked against the values, which column plays each role: for example the product (model,
product, ...), the quantity (qty, units, ...), the parts per unit (qty_per_bike, per_unit, ...)
and the ship day (ship_in_days, ship_by_day, ...). Rows come back with the same keys for every
company, so the server and the specialists never see a company's own column names.

Used by supply_mcp_server.py and specialists.py. It never calls Claude.
"""

import csv
import re
from pathlib import Path

WEEK_DIR = Path(__file__).resolve().parent
DEFAULT_ORG = WEEK_DIR / "brookfield-bikes"
FILES = ("parts.csv", "inbound.csv", "bill-of-materials.csv", "orders.csv", "suppliers.csv")


class DataError(Exception):
    """A problem with a company folder, reported in one line."""


# ---------------------------------------------------------------------------
# Value checks
# ---------------------------------------------------------------------------

def is_number(value: str) -> bool:
    try:
        float(value.replace(",", ""))
        return True
    except ValueError:
        return False


def numeric(values: list[str]) -> bool:
    filled = [v for v in values if v]
    return bool(filled) and all(is_number(v) for v in filled)


def text(values: list[str]) -> bool:
    return any(values)


def emails(values: list[str]) -> bool:
    filled = [v for v in values if v]
    return bool(filled) and sum("@" in v for v in filled) > len(filled) / 2


YES = {"yes", "y", "true", "1"}
NO = {"no", "n", "false", "0", ""}


def yes_no(values: list[str]) -> bool:
    return all(v.lower() in YES | NO for v in values)


# ---------------------------------------------------------------------------
# Column roles
# ---------------------------------------------------------------------------
# For each file: (role, header patterns in order of preference, value check, required).
# Roles are matched in this order, and each column is used once, so a more specific role
# (parts per unit) claims its column before a looser one (part ID) can.

PART = [r"^part(_?(id|no|num|number|code))?$", r"part_?(id|no|num|number|code)", r"^sku$", r"component", r"^part"]
SUPPLIER = [r"supplier", r"vendor", r"manufacturer", r"maker"]
PRODUCT = [r"product", r"model", r"item", r"machine", r"^sku$", r"finished", r"^name$"]
QUANTITY = [r"(^|_)qty($|_)", r"quantit", r"(^|_)units?($|_)", r"count", r"amount", r"volume", r"ordered"]

ROLES = {
    "parts.csv": [
        ("on_hand", [r"on_?hand", r"stock", r"inventory", r"available", r"balance"], numeric, True),
        ("supplier", SUPPLIER, text, False),
        ("part_id", PART, text, True),
        ("description", [r"desc", r"name", r"title", r"label"], text, False),
    ],
    "inbound.csv": [
        ("arrives_day", [r"arriv", r"eta", r"(^|_)due", r"deliver", r"day"], numeric, True),
        ("qty", QUANTITY, numeric, True),
        ("supplier", SUPPLIER, text, False),
        ("part_id", PART, text, True),
        ("po_number", [r"(^|_)po($|_)", r"purchase", r"order"], text, False),
    ],
    "bill-of-materials.csv": [
        ("per_unit", [r"per", r"each"] + QUANTITY, numeric, True),
        ("part_id", PART, text, True),
        ("product", PRODUCT, text, True),
    ],
    "orders.csv": [
        ("contact_email", [r"mail"], emails, False),
        ("late_penalty", [r"penalt", r"late", r"liquidated"], yes_no, False),
        ("ship_day", [r"ship", r"(^|_)due", r"deliver", r"need", r"day"], numeric, True),
        ("quantity", QUANTITY, numeric, True),
        ("order_id", [r"order_?(id|no|num|number)", r"^order$", r"^id$"], text, True),
        ("product", PRODUCT, text, True),
        ("customer", [r"customer", r"client", r"account", r"buyer", r"company", r"name"], text, True),
    ],
    "suppliers.csv": [
        ("contact_email", [r"mail"], emails, False),
        ("supplier", SUPPLIER + [r"company"], text, True),
        ("contact_name", [r"contact", r"name", r"person", r"rep"], text, False),
        ("part_id", PART, text, False),
    ],
}

LABELS = {
    "on_hand": "stock on hand", "supplier": "supplier", "part_id": "part ID", "description": "description",
    "arrives_day": "arrival day", "qty": "quantity", "po_number": "PO number", "per_unit": "parts per unit",
    "product": "product", "contact_email": "contact email", "late_penalty": "late penalty",
    "ship_day": "ship day", "quantity": "quantity", "order_id": "order ID", "customer": "customer",
    "contact_name": "contact name",
}


def norm(header: str) -> str:
    """'Ship By Day' -> 'ship_by_day'"""
    return re.sub(r"[^a-z0-9]+", "_", header.strip().lower()).strip("_")


def detect_columns(name: str, header: list[str], rows: list[dict]) -> dict[str, str]:
    """role -> column name, worked out from the header row and checked against the values."""
    def values(h: str) -> list[str]:
        return [(r.get(h) or "").strip() for r in rows]

    found: dict[str, str] = {}
    for role, patterns, check, required in ROLES[name]:
        free = [h for h in header if h not in found.values()]
        column = next((h for pattern in patterns for h in free
                       if re.search(pattern, norm(h)) and check(values(h))), None)
        if column is None and required:
            # No header matched: accept the only remaining column whose values fit, if there is one.
            fits = [h for h in free if check(values(h))]
            column = fits[0] if len(fits) == 1 else None
        if column is None and required:
            raise DataError(f"{name}: could not tell which column holds the {LABELS[role]}. "
                            f"Columns: {', '.join(header)}")
        if column is not None:
            found[role] = column
    return found


def to_int(value: str) -> int:
    return int(float(value.replace(",", "")))


# ---------------------------------------------------------------------------
# One company's data
# ---------------------------------------------------------------------------

class Company:
    """One company folder. Every read goes back to the files, so edits show up at once."""

    def __init__(self, folder: str | Path = DEFAULT_ORG):
        self.folder = Path(folder).resolve()
        missing = [f for f in FILES if not (self.folder / f).is_file()]
        if not (self.folder / "prompts").is_dir():
            missing.append("prompts/")
        if missing:
            raise DataError(f"{self.folder} is not a company folder: missing {', '.join(missing)}")
        self.prompts_dir = self.folder / "prompts"
        self.name = self._company_name()

    def _company_name(self) -> str:
        """From the analyst's prompt ('You are the supply analyst for Copperline Coffee Machines.'),
        or else from the folder name."""
        try:
            prompt = (self.prompts_dir / "analyst.txt").read_text(encoding="utf-8-sig")
            m = re.search(r"supply analyst for ([A-Z][^.\n]*?)\.", " ".join(prompt.split()))
            if m:
                return m.group(1).strip()
        except OSError:
            pass
        return " ".join(w.capitalize() for w in re.split(r"[-_ ]+", self.folder.name) if w)

    def read(self, name: str) -> tuple[list[dict], dict[str, str]]:
        """(rows keyed by role, role -> the file's own column name)"""
        with (self.folder / name).open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            raw = [{(k or "").strip(): (v or "").strip() for k, v in row.items() if k} for row in reader]
            header = [h.strip() for h in (reader.fieldnames or []) if h]
        columns = detect_columns(name, header, raw)
        rows = [{role: row.get(col, "") for role, col in columns.items()} for row in raw]
        return [r for r in rows if any(r.values())], columns

    def columns_report(self) -> str:
        """One line per file: which column plays each role."""
        lines = []
        for name in FILES:
            _, columns = self.read(name)
            lines.append(f"  {name}: " + ", ".join(f"{LABELS[r]}={c}" for r, c in columns.items()))
        return "\n".join(lines)

    # --- tables, with numbers converted -----------------------------------

    def parts(self) -> list[dict]:
        rows, _ = self.read("parts.csv")
        return [{"part_id": r["part_id"], "description": r.get("description", ""),
                 "supplier": r.get("supplier", ""), "on_hand": to_int(r["on_hand"] or "0")} for r in rows]

    def inbound(self) -> list[dict]:
        rows, _ = self.read("inbound.csv")
        return [{"po_number": r.get("po_number", ""), "part_id": r["part_id"], "supplier": r.get("supplier", ""),
                 "qty": to_int(r["qty"] or "0"), "arrives_day": to_int(r["arrives_day"] or "0")} for r in rows]

    def bill_of_materials(self) -> list[dict]:
        rows, _ = self.read("bill-of-materials.csv")
        return [{"product": r["product"], "part_id": r["part_id"], "per_unit": to_int(r["per_unit"] or "0")}
                for r in rows]

    def orders(self) -> list[dict]:
        rows, _ = self.read("orders.csv")
        return [{"order_id": r["order_id"], "customer": r["customer"],
                 "contact_email": r.get("contact_email", ""), "product": r["product"],
                 "quantity": to_int(r["quantity"] or "0"), "ship_day": to_int(r["ship_day"] or "0"),
                 "late_penalty": r.get("late_penalty", "").lower() in YES} for r in rows]

    def suppliers(self) -> list[dict]:
        rows, _ = self.read("suppliers.csv")
        return [{"supplier": r["supplier"], "contact_name": r.get("contact_name", ""),
                 "contact_email": r.get("contact_email", ""), "part_id": r.get("part_id", "")} for r in rows]

    # --- lookups ------------------------------------------------------------

    def customer_names(self) -> list[str]:
        return sorted({o["customer"] for o in self.orders() if o["customer"]})

    def supplier_names(self) -> list[str]:
        names = {s["supplier"] for s in self.suppliers()} | {p["supplier"] for p in self.parts()}
        return sorted(n for n in names if n)

    def find_order(self, order_id: str) -> dict | None:
        wanted = str(order_id).strip().upper()
        return next((o for o in self.orders() if o["order_id"].upper() == wanted), None)

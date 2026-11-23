"""schedule.py - Saguaro Family Health & Massage's calendar: open slots, holds and approvals.

Pure Python, no Claude. Every scheduling rule is enforced here, in code, so the agent can't
book something the practice doesn't allow:
  - Office hours: Monday-Thursday 8:00-5:00 (medical, telehealth, massage); Friday 9:00-5:00
    massage only; lunch 12:00-1:00 every day. Closed on weekends, on U.S. federal holidays
    (observed days), and for the winter break, December 26-31.
  - Each service's length, the staff who provide it, and its patient rules (new or established
    patients, ages, prenatal weeks, cupping consent) come from data/services.csv.
  - Busy times are the practice's typical week (data/weekly-bookings.csv) plus the holds and
    confirmed bookings this tool has made (state/holds.json).

A hold is tentative: the front desk approves it (booked) or releases it (freed).

Data files are made up for a class project. state/ is created at runtime and kept out of Git.
"""

import csv
import datetime as dt
import json
import os
from pathlib import Path

CAPSTONE = Path(__file__).resolve().parent
DATA = CAPSTONE / "data"
STATE_DIR = Path(os.environ.get("FRONTDESK_STATE", CAPSTONE / "state"))
HOLDS_FILE = STATE_DIR / "holds.json"

ARIZONA = dt.timezone(dt.timedelta(hours=-7), "MST")  # Arizona does not observe daylight saving time
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
HOURS = {0: ("08:00", "17:00"), 1: ("08:00", "17:00"), 2: ("08:00", "17:00"), 3: ("08:00", "17:00"),
         4: ("09:00", "17:00")}  # Friday: massage only
CATEGORY_DAYS = {"medical": {0, 1, 2, 3}, "telehealth": {0, 1, 2, 3}, "massage": {0, 1, 2, 3, 4}}
LUNCH = ("12:00", "13:00")
STEP_MIN = 30          # appointment start times are on the hour or half hour
HORIZON_DAYS = 42      # how far ahead the calendar goes
MIN_LEAD_MIN = 60      # same-day slots must start at least an hour from now
MAX_SLOTS = 6


class ScheduleError(Exception):
    """A booking the practice's rules don't allow. The message says why, for the agent."""


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------

def _read_csv(name: str) -> list[dict]:
    with (DATA / name).open(encoding="utf-8-sig", newline="") as f:
        return [{k: (v or "").strip() for k, v in row.items()} for row in csv.DictReader(f)]


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def _hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def ampm(hhmm: str) -> str:
    """'13:30' -> '1:30 PM'"""
    t = dt.datetime.strptime(hhmm, "%H:%M")
    return t.strftime("%I:%M %p").lstrip("0")


def services() -> dict[str, dict]:
    out = {}
    for r in _read_csv("services.csv"):
        out[r["service_id"]] = {
            **r,
            "duration_min": int(r["duration_min"]),
            "self_pay_price": int(r["self_pay_price"]),
            "staff_ids": r["staff_ids"].split(";"),
            "min_age": int(r["min_age"]) if r["min_age"] else None,
            "max_age": int(r["max_age"]) if r["max_age"] else None,
        }
    return out


def staff() -> dict[str, dict]:
    return {r["staff_id"]: {**r, "days": {WEEKDAYS.index(d) for d in r["days"].split(";")}}
            for r in _read_csv("staff.csv")}


def staff_label(staff_id: str) -> str:
    s = staff()[staff_id]
    return f"{s['name']}, {s['title']}"


def weekly_bookings() -> list[dict]:
    return _read_csv("weekly-bookings.csv")


def now_arizona() -> dt.datetime:
    return dt.datetime.now(ARIZONA)


# ---------------------------------------------------------------------------
# Closures: U.S. federal holidays (on the observed weekday when one falls on a weekend)
# and the winter break between Christmas and New Year's (December 26-31)
# ---------------------------------------------------------------------------

def _nth_weekday(year: int, month: int, weekday: int, n: int) -> dt.date:
    d = dt.date(year, month, 1)
    d += dt.timedelta(days=(weekday - d.weekday()) % 7)
    return d + dt.timedelta(weeks=n - 1)


def _last_weekday(year: int, month: int, weekday: int) -> dt.date:
    d = dt.date(year, month + 1, 1) - dt.timedelta(days=1)
    return d - dt.timedelta(days=(d.weekday() - weekday) % 7)


def _observed(day: dt.date) -> dt.date:
    """Federal rule: a Saturday holiday is observed on Friday, a Sunday holiday on Monday."""
    if day.weekday() == 5:
        return day - dt.timedelta(days=1)
    if day.weekday() == 6:
        return day + dt.timedelta(days=1)
    return day


def holidays(year: int) -> dict[dt.date, str]:
    """The eleven U.S. federal holidays in a year, on the days they are observed."""
    fixed = {
        dt.date(year, 1, 1): "New Year's Day",
        dt.date(year, 6, 19): "Juneteenth",
        dt.date(year, 7, 4): "Independence Day",
        dt.date(year, 11, 11): "Veterans Day",
        dt.date(year, 12, 25): "Christmas Day",
    }
    moving = {
        _nth_weekday(year, 1, 0, 3): "Martin Luther King Jr. Day",
        _nth_weekday(year, 2, 0, 3): "Presidents' Day",
        _last_weekday(year, 5, 0): "Memorial Day",
        _nth_weekday(year, 9, 0, 1): "Labor Day",
        _nth_weekday(year, 10, 0, 2): "Columbus Day / Indigenous Peoples' Day",
        _nth_weekday(year, 11, 3, 4): "Thanksgiving Day",
    }
    out = {_observed(d): name for d, name in fixed.items()}
    out.update(moving)
    return out


def closed_reason(day: dt.date, category: str) -> str | None:
    """Why this service category can't be booked on this day, or None if it can."""
    if day.month == 12 and day.day >= 26:
        return "closed for the winter break (December 26 to 31)"
    # holidays(day.year + 1) catches a New Year's Day observed on December 31
    name = holidays(day.year).get(day) or holidays(day.year + 1).get(day)
    if name:
        return f"closed for {name}"
    if day.weekday() >= 5:
        return "closed on weekends"
    if day.weekday() not in CATEGORY_DAYS[category]:
        return "Friday is massage only (the medical office is closed to patients)"
    return None


# ---------------------------------------------------------------------------
# Holds (runtime state)
# ---------------------------------------------------------------------------

def load_holds() -> list[dict]:
    try:
        return json.loads(HOLDS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []


def _save_holds(holds: list[dict]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    HOLDS_FILE.write_text(json.dumps(holds, indent=2), encoding="utf-8")


def busy(day: dt.date, staff_id: str) -> list[tuple[int, int]]:
    """Busy intervals (minutes from midnight) for one staff member on one day."""
    intervals = [(_minutes(b["start"]), _minutes(b["start"]) + int(b["duration_min"]))
                 for b in weekly_bookings()
                 if b["staff_id"] == staff_id and b["weekday"] == WEEKDAYS[day.weekday()]]
    intervals += [(_minutes(h["start"]), _minutes(h["end"]))
                  for h in load_holds()
                  if h["staff_id"] == staff_id and h["date"] == day.isoformat() and h["status"] in ("held", "booked")]
    return intervals


def _free(day: dt.date, staff_id: str, start: int, duration: int, category: str, now: dt.datetime) -> str | None:
    """None if the slot is free and allowed, else the reason it isn't."""
    reason = closed_reason(day, category)
    if reason:
        return reason
    if day.weekday() not in staff()[staff_id]["days"]:
        return f"{staff_label(staff_id)} does not work on {WEEKDAYS[day.weekday()]}"
    open_, close = (_minutes(t) for t in HOURS[day.weekday()])
    end = start + duration
    if start < open_ or end > close:
        return f"outside office hours ({ampm(HOURS[day.weekday()][0])} to {ampm(HOURS[day.weekday()][1])})"
    lunch_start, lunch_end = (_minutes(t) for t in LUNCH)
    if start < lunch_end and end > lunch_start:
        return "overlaps the 12:00-1:00 lunch closure"
    if start % STEP_MIN:
        return "appointments start on the hour or half hour"
    if dt.datetime.combine(day, dt.time(start // 60, start % 60), ARIZONA) < now + dt.timedelta(minutes=MIN_LEAD_MIN):
        return "that time has passed or is less than an hour away"
    if any(start < b_end and end > b_start for b_start, b_end in busy(day, staff_id)):
        return "that time is already taken"
    return None


# ---------------------------------------------------------------------------
# Finding open slots
# ---------------------------------------------------------------------------

def _parse_date(value: str | None, default: dt.date) -> dt.date:
    if not value:
        return default
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        raise ScheduleError(f"'{value}' is not a date in YYYY-MM-DD format.")


def find_open_slots(service_id: str, earliest_date: str | None = None, latest_date: str | None = None,
                    time_of_day: str = "any", staff_id: str | None = None,
                    now: dt.datetime | None = None) -> dict:
    """Up to MAX_SLOTS open times for a service, earliest first, at most two per day."""
    svcs = services()
    if service_id not in svcs:
        raise ScheduleError(f"No service '{service_id}'. Use one of: {', '.join(svcs)}.")
    svc = svcs[service_id]
    now = now or now_arizona()
    today = now.date()
    start_day = max(_parse_date(earliest_date, today), today)
    end_day = min(_parse_date(latest_date, start_day + dt.timedelta(days=13)), today + dt.timedelta(days=HORIZON_DAYS))
    if end_day < start_day:
        raise ScheduleError("latest_date is before earliest_date (or beyond the six-week calendar).")
    if staff_id and staff_id not in svc["staff_ids"]:
        names = ", ".join(staff_label(s) for s in svc["staff_ids"])
        raise ScheduleError(f"{staff_label(staff_id) if staff_id in staff() else staff_id} does not provide "
                            f"{svc['name']}. It is provided by: {names}.")
    window = {"morning": (0, 12 * 60), "afternoon": (12 * 60, 24 * 60)}.get(time_of_day, (0, 24 * 60))

    slots, closed = [], []
    day = start_day
    while day <= end_day and len(slots) < MAX_SLOTS:
        reason = closed_reason(day, svc["category"])
        if reason:
            if day.weekday() < 5:  # weekends go without saying
                closed.append(f"{day:%a %b} {day.day}: {reason}")
        else:
            per_day = 0
            open_, close = (_minutes(t) for t in HOURS[day.weekday()])
            for t in range(open_, close, STEP_MIN):
                if per_day >= 2 or len(slots) >= MAX_SLOTS:
                    break
                if not (window[0] <= t < window[1]):
                    continue
                for sid in ([staff_id] if staff_id else svc["staff_ids"]):
                    if _free(day, sid, t, svc["duration_min"], svc["category"], now) is None:
                        slots.append({
                            "slot_id": f"{day.isoformat()}|{_hhmm(t)}|{sid}",
                            "date": day.isoformat(),
                            "day": f"{day:%A, %B} {day.day}",
                            "start": ampm(_hhmm(t)),
                            "end": ampm(_hhmm(t + svc["duration_min"])),
                            "staff": staff_label(sid),
                        })
                        per_day += 1
                        break
        day += dt.timedelta(days=1)

    result = {"service_id": service_id, "service": svc["name"], "duration_min": svc["duration_min"],
              "searched": f"{start_day.isoformat()} to {end_day.isoformat()}, {time_of_day}", "slots": slots}
    if closed:
        result["closed_days_in_range"] = closed
    if not slots:
        result["note"] = "No open slots in this range. Try a wider date range or a different time of day."
    return result


# ---------------------------------------------------------------------------
# Holding, approving and releasing
# ---------------------------------------------------------------------------

def check_rules(svc: dict, patient_status: str, patient_age: int | None,
                weeks_pregnant: int | None) -> tuple[list[str], list[str]]:
    """(errors that block the hold, notes the front desk must act on)"""
    errors, notes = [], []
    if svc["patient_type"] == "established" and patient_status != "established":
        errors.append(f"{svc['name']} is for established patients only (people who have had an in-office "
                      f"visit here). Patient status is '{patient_status}'. A new patient needs an in-office "
                      "new patient visit first; if you're unsure, ask the patient.")
    if svc["patient_type"] == "new" and patient_status == "established":
        errors.append(f"{svc['name']} is for new patients; this patient is established.")
    if patient_age is not None:
        if svc["min_age"] is not None and patient_age < svc["min_age"]:
            errors.append(f"{svc['name']} is for ages {svc['min_age']} and older; the patient is {patient_age}.")
        if svc["max_age"] is not None and patient_age > svc["max_age"]:
            errors.append(f"{svc['name']} is for ages {svc['max_age']} and under; the patient is {patient_age}.")
    if svc["service_id"] == "prenatal-massage":
        if weeks_pregnant is None:
            errors.append("Prenatal massage needs the number of weeks of pregnancy (offered from 13 weeks). "
                          "Ask the patient how many weeks along she is before holding a time.")
        elif weeks_pregnant < 13:
            errors.append(f"Prenatal massage is offered only from 13 weeks of pregnancy (after the first "
                          f"trimester); the patient is at {weeks_pregnant} weeks.")
    if svc["service_id"] == "cupping":
        notes.append("Send the Cupping Therapy Consent form; a nurse practitioner must sign it off before the session.")
    if svc["service_id"] == "well-child" and (patient_age is None or patient_age < 18):
        notes.append("A parent or guardian must attend; bring the immunization record.")
    if patient_status == "new" and svc["category"] != "massage":
        notes.append("New patient: send the online registration form (due one day before the visit).")
    if svc["service_id"] == "weight-loss-first":
        notes.append("After the first visit, set up the patient's weekly 15-minute check-ins.")
    if svc["service_id"] == "weight-loss-weekly":
        notes.append("Weekly check-in: confirm the patient has had the weight-loss first visit and set up the series.")
    return errors, notes


def hold_slot(slot_id: str, service_id: str, patient_name: str, patient_contact: str,
              patient_status: str = "unknown", patient_age: int | None = None,
              weeks_pregnant: int | None = None, request_id: str = "",
              now: dt.datetime | None = None) -> dict:
    """Place a tentative hold on one slot. Raises ScheduleError if the rules don't allow it."""
    svcs = services()
    if service_id not in svcs:
        raise ScheduleError(f"No service '{service_id}'.")
    svc = svcs[service_id]
    try:
        date_s, start_s, staff_id = slot_id.split("|")
        day = dt.date.fromisoformat(date_s)
        start = _minutes(start_s)
    except ValueError:
        raise ScheduleError(f"'{slot_id}' is not a slot_id from find_open_slots.")
    if staff_id not in svc["staff_ids"]:
        raise ScheduleError(f"{staff_label(staff_id) if staff_id in staff() else staff_id} does not provide {svc['name']}.")
    if not patient_name.strip():
        raise ScheduleError("A hold needs the patient's name. Ask the patient for it.")
    errors, notes = check_rules(svc, patient_status, patient_age, weeks_pregnant)
    if errors:
        raise ScheduleError(" ".join(errors))
    reason = _free(day, staff_id, start, svc["duration_min"], svc["category"], now or now_arizona())
    if reason:
        raise ScheduleError(f"That slot can't be held: {reason}. Call find_open_slots again.")

    holds = load_holds()
    hold = {
        "hold_id": f"H-{len(holds) + 1:04d}",
        "request_id": request_id,
        "status": "held",
        "service_id": service_id,
        "service": svc["name"],
        "mode": svc["mode"],
        "date": day.isoformat(),
        "start": _hhmm(start),
        "end": _hhmm(start + svc["duration_min"]),
        "staff_id": staff_id,
        "staff": staff_label(staff_id),
        "patient_name": patient_name.strip(),
        "patient_contact": patient_contact.strip(),
        "patient_status": patient_status,
        "front_desk_notes": notes,
        "created": (now or now_arizona()).isoformat(timespec="seconds"),
    }
    holds.append(hold)
    _save_holds(holds)
    return hold


def describe(hold: dict) -> str:
    day = dt.date.fromisoformat(hold["date"])
    how = " (video visit)" if hold["mode"] == "video" else ""
    return (f"{hold['service']}{how}, {day:%A, %B} {day.day}, {ampm(hold['start'])}-{ampm(hold['end'])} "
            f"with {hold['staff']} [{hold['hold_id']}, {hold['status']}]")


def set_status(hold_id: str, status: str) -> dict:
    """Front desk decision: 'booked' (approve) or 'released' (free the slot)."""
    holds = load_holds()
    for h in holds:
        if h["hold_id"] == hold_id:
            h["status"] = status
            _save_holds(holds)
            return h
    raise ScheduleError(f"No hold {hold_id}.")

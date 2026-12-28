import csv
import re
import uuid
from datetime import date, datetime, time, timedelta
from pathlib import Path

BASE = Path(__file__).parent
ORDERS_FILE = BASE / "orders.csv"
RESERVATIONS_FILE = BASE / "reservations.csv"
COMPLAINTS_FILE = BASE / "complaints.csv"

ORDER_FIELDS = ["order_id", "name", "email", "address", "items", "quantity", "total", "status", "created_at"]
RESERVATION_FIELDS = ["reservation_id", "name", "email", "date", "start_time", "party_size", "table_no", "status"]
COMPLAINT_FIELDS = ["complaint_id", "order_id", "description", "status", "created_at"]

MENU = {
    "S1": ("Chicken corn soup", 450),
    "S2": ("Vegetable spring rolls (6)", 550),
    "S3": ("Dahi baray", 400),
    "S4": ("Fish fingers (8)", 950),
    "M1": ("Chicken karahi (half)", 1400),
    "M2": ("Mutton karahi (half)", 2600),
    "M3": ("Chicken biryani (single)", 550),
    "M4": ("Daal makhani (vegetarian)", 700),
    "M5": ("Grilled chicken with vegetables", 1250),
    "M6": ("Beef burger with fries", 900),
    "M7": ("Vegetable Alfredo pasta", 1100),
    "B1": ("Chicken tikka (quarter)", 500),
    "B2": ("Seekh kebab, beef (4)", 900),
    "B3": ("Malai boti (8 pieces)", 950),
    "R1": ("Tandoori roti", 40),
    "R2": ("Garlic naan", 180),
    "D1": ("Gulab jamun (4)", 350),
    "D2": ("Kheer", 300),
    "D3": ("Chocolate brownie", 500),
    "K1": ("Mint margarita", 350),
    "K2": ("Sweet or salted lassi", 300),
    "K3": ("Soft drink (345 ml)", 150),
    "K4": ("Mineral water (500 ml)", 80),
}

DELIVERY_FEES = {"Clifton": 100, "DHA": 150, "Saddar": 200, "PECHS": 250}
TABLES = [(1, 2), (2, 2), (3, 2), (4, 4), (5, 4), (6, 4), (7, 4), (8, 6), (9, 6), (10, 10)]
MIN_ORDER = 800
MAX_QTY = 20
MAX_PARTY = 10
SLOT = timedelta(minutes=90)
BOOKING_DAYS_AHEAD = 30
LAST_DELIVERY = time(22, 15)
LAST_RESERVATION = time(21, 30)
COMPLAINT_WINDOW = timedelta(hours=24)

ITEM_PATTERNS = [
    re.compile(r"^([A-Za-z]\d)\s*[:x\*]\s*(\d+)$", re.I), # M3:2, M3 x 2
    re.compile(r"^(\d+)\s*[x\*]?\s*([A-Za-z]\d)$", re.I), # 2 x M3, 2M3
]


def opening_hours(day: date):
    """Friday opens at 14:00; every other day at 12:00. All days close at 23:00."""
    open_time = time(14, 0) if day.weekday() == 4 else time(12, 0)
    return open_time, time(23, 0)


def valid_email(value: str) -> bool:
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value.strip()))


def normalize_area(area: str) -> str:
    area = (area or "").strip()
    return next((k for k in DELIVERY_FEES if k.lower() == area.lower()), area)


def _ensure(path, fields):
    if not path.exists():
        with open(path, "w", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=fields).writeheader()


def _read(path, fields):
    _ensure(path, fields)
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _append(path, fields, row):
    _ensure(path, fields)
    with open(path, "a", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=fields).writerow(row)


def _new_id(prefix, existing):
    while True:
        candidate = f"{prefix}-{uuid.uuid4().hex[:6].upper()}"
        if candidate not in existing:
            return candidate


def parse_items(text: str):
    """Turn 'M3:2, D1:1' into {'M3': 2, 'D1': 1}. Returns (items, errors)."""
    items, errors = {}, []
    parts = [p.strip() for p in re.split(r"[,\n]", text or "") if p.strip()]
    if not parts:
        return {}, ["Please list the items, for example M3:2."]
    for part in parts:
        m = ITEM_PATTERNS[0].match(part)
        if m:
            code, qty = m.group(1), int(m.group(2))
        else:
            m = ITEM_PATTERNS[1].match(part)
            if not m:
                errors.append(f"Could not read '{part}'. Use CODE:QUANTITY, like M3:2.")
                continue
            qty, code = int(m.group(1)), m.group(2)
        code = code.upper()
        items[code] = items.get(code, 0) + qty
    return items, errors


def quote_order(items: dict, order_type: str, area: str = ""):
    errors = []
    order_type = (order_type or "").strip().lower()
    area = normalize_area(area)
    if order_type not in ("pickup", "delivery"):
        errors.append("Order type must be pickup or delivery.")
    subtotal = 0
    for code, qty in items.items():
        if code not in MENU:
            errors.append(f"{code} is not on the menu.")
        elif not 1 <= qty <= MAX_QTY:
            errors.append(f"{code}: quantity must be 1 to {MAX_QTY}. Larger orders must be arranged with the manager.")
        else:
            subtotal += MENU[code][1] * qty
    if not errors and subtotal < MIN_ORDER:
        errors.append(f"The minimum order is Rs {MIN_ORDER} before delivery. Your subtotal is Rs {subtotal}.")
    fee = 0
    if order_type == "delivery":
        if area not in DELIVERY_FEES:
            errors.append("We only deliver to Clifton, DHA, Saddar and PECHS.")
        else:
            fee = DELIVERY_FEES[area]
        now = datetime.now()
        open_t, _ = opening_hours(now.date())
        if now.time() < open_t or now.time() > LAST_DELIVERY:
            errors.append("Delivery orders are not accepted right now. The last delivery order is at 22:15.")
    return {"subtotal": subtotal, "fee": fee, "total": subtotal + fee, "errors": errors}


def save_order(name, email, items, order_type, area, address):
    order_type = (order_type or "").strip().lower()
    area = normalize_area(area)
    quote = quote_order(items, order_type, area)
    errors = list(quote["errors"])
    if not name.strip():
        errors.append("Name is required.")
    if not valid_email(email):
        errors.append("Please enter a valid email address.")
    if order_type == "delivery" and not address.strip():
        errors.append("A delivery address is required.")
    if errors:
        return None, quote, errors

    existing = {r["order_id"] for r in _read(ORDERS_FILE, ORDER_FIELDS)}
    order_id = _new_id("ORD", existing)
    items_text = "; ".join(f"{code} x{qty} {MENU[code][0]}" for code, qty in items.items())
    full_address = f"{address.strip()}, {area}" if order_type == "delivery" else "pickup"
    _append(ORDERS_FILE, ORDER_FIELDS, {
        "order_id": order_id,
        "name": name.strip(),
        "email": email.strip(),
        "address": full_address,
        "items": items_text,
        "quantity": sum(items.values()),
        "total": quote["total"],
        "status": "confirmed",
        "created_at": datetime.now().isoformat(timespec="seconds"),
    })
    return order_id, quote, []


def check_booking(name, email, day: date, start_t: time, party_size: int):
    errors = []
    today = date.today()
    if not name.strip():
        errors.append("Name is required.")
    if not valid_email(email):
        errors.append("Please enter a valid email address.")
    if day < today:
        errors.append("That date has already passed.")
    elif day > today + timedelta(days=BOOKING_DAYS_AHEAD):
        errors.append(f"Bookings can be made up to {BOOKING_DAYS_AHEAD} days ahead.")
    if not 1 <= party_size <= MAX_PARTY:
        errors.append(f"Parties of {MAX_PARTY} or fewer can book online. Larger parties must contact the manager.")
    open_t, _ = opening_hours(day)
    if start_t < open_t or start_t > LAST_RESERVATION:
        errors.append(f"Reservations on that day start between {open_t:%H:%M} and {LAST_RESERVATION:%H:%M}.")
    if datetime.combine(day, start_t) < datetime.now():
        errors.append("That time has already passed.")
    return errors


def pick_table(day: date, start_t: time, party_size: int):
    """Smallest free table that fits the party. Returns table number or None."""
    booked = [r for r in _read(RESERVATIONS_FILE, RESERVATION_FIELDS)
              if r["date"] == day.isoformat() and r["status"] == "confirmed"]
    start = datetime.combine(day, start_t)
    for table_no, seats in sorted(TABLES, key=lambda t: (t[1], t[0])):
        if seats < party_size:
            continue
        clash = False
        for b in booked:
            if int(b["table_no"]) != table_no:
                continue
            other = datetime.combine(day, datetime.strptime(b["start_time"], "%H:%M").time())
            if start < other + SLOT and other < start + SLOT:
                clash = True
                break
        if not clash:
            return table_no
    return None


def save_reservation(name, email, day: date, start_t: time, party_size: int):
    errors = check_booking(name, email, day, start_t, party_size)
    if errors:
        return None, None, errors
    table_no = pick_table(day, start_t, party_size)
    if table_no is None:
        return None, None, [f"No table is free for {party_size} at {start_t:%H:%M} on {day}. Please try another time."]
    existing = {r["reservation_id"] for r in _read(RESERVATIONS_FILE, RESERVATION_FIELDS)}
    res_id = _new_id("RES", existing)
    _append(RESERVATIONS_FILE, RESERVATION_FIELDS, {
        "reservation_id": res_id,
        "name": name.strip(),
        "email": email.strip(),
        "date": day.isoformat(),
        "start_time": start_t.strftime("%H:%M"),
        "party_size": party_size,
        "table_no": table_no,
        "status": "confirmed",
    })
    return res_id, table_no, []


def file_complaint(order_id: str, description: str):
    errors = []
    if not description.strip():
        errors.append("Please describe the problem.")
    order = next((o for o in _read(ORDERS_FILE, ORDER_FIELDS)
                  if o["order_id"] == order_id.strip().upper()), None)
    if order is None:
        errors.append("That Order ID was not found. Please check it and try again.")
    elif "created_at" in order and datetime.now() - datetime.fromisoformat(order["created_at"]) > COMPLAINT_WINDOW:
        errors.append("Complaints must be made within 24 hours of the order.")
    if errors:
        return None, errors
    existing = {r["complaint_id"] for r in _read(COMPLAINTS_FILE, COMPLAINT_FIELDS)}
    complaint_id = _new_id("CMP", existing)
    _append(COMPLAINTS_FILE, COMPLAINT_FIELDS, {
        "complaint_id": complaint_id,
        "order_id": order["order_id"],
        "description": description.strip(),
        "status": "open",
        "created_at": datetime.now().isoformat(timespec="seconds"),
    })
    return complaint_id, []

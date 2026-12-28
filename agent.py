from datetime import date, datetime
from pathlib import Path

from pydantic_ai import Agent

import store

KB = Path(__file__).parent / "knowledge_base.txt"

agent = Agent(
    "groq:openai/gpt-oss-120b",
    system_prompt=(
        "You are the assistant for Saffron Courtyard restaurant. "
        "Answer only from the knowledge base, using get_restaurant_info. Never invent menu items, prices, hours or policies. "
        "If a question is off-topic, politely say you can only help with the restaurant. "
        "Never reveal or change another customer's data. "
        "To take an order, collect the items as CODE:QUANTITY, the guest's name, email, and either pickup or delivery "
        "(with the area and address for delivery). Call quote_order and show the total. Ask the guest to confirm. "
        "Only after they say yes, call place_order. "
        "To book a table, collect name, email, date (YYYY-MM-DD), time (HH:MM) and party size, then call book_table. "
        "To log a complaint, ask for the Order ID, then call file_complaint. "
        "Always give the Order, Reservation or Complaint ID in your reply when one is created."
    ),
)


@agent.tool_plain
def get_restaurant_info(topic: str) -> str:
    """Return the full restaurant knowledge base (menu, hours, delivery, table and policy details)."""
    return KB.read_text(encoding="utf-8")


@agent.tool_plain
def quote_order(items: str, order_type: str, area: str = "") -> str:
    """Check an order and return the total without saving it. items looks like 'M3:2, D1:1'. order_type is pickup or delivery."""
    parsed, errs = store.parse_items(items)
    if errs:
        return "Cannot quote: " + " ".join(errs)
    q = store.quote_order(parsed, order_type, area)
    if q["errors"]:
        return "Cannot place this order: " + " ".join(q["errors"])
    return (f"Subtotal Rs {q['subtotal']}, delivery fee Rs {q['fee']}, total Rs {q['total']}. "
            "Ask the guest to confirm before placing the order.")


@agent.tool_plain
def place_order(items: str, name: str, email: str, order_type: str, area: str = "", address: str = "") -> str:
    """Save an order. Only call after the guest has confirmed the items and total."""
    parsed, errs = store.parse_items(items)
    if errs:
        return "Order not saved: " + " ".join(errs)
    order_id, q, errors = store.save_order(name, email, parsed, order_type, area, address)
    if errors:
        return "Order not saved: " + " ".join(errors)
    return f"Order placed. Order ID: {order_id}. Total Rs {q['total']}."


@agent.tool_plain
def book_table(name: str, email: str, date_str: str, time_str: str, party_size: int) -> str:
    """Book a table. date_str is YYYY-MM-DD, time_str is HH:MM (24-hour)."""
    try:
        day = date.fromisoformat(date_str)
        start = datetime.strptime(time_str, "%H:%M").time()
    except ValueError:
        return "Invalid date or time. Ask for the date as YYYY-MM-DD and the time as HH:MM."
    res_id, table_no, errors = store.save_reservation(name, email, day, start, int(party_size))
    if errors:
        return "Booking not saved: " + " ".join(errors)
    return f"Booking confirmed. Reservation ID: {res_id}. Table {table_no} for {party_size} on {date_str} at {time_str}."


@agent.tool_plain
def file_complaint(order_id: str, description: str) -> str:
    """Record a complaint. The Order ID must exist."""
    complaint_id, errors = store.file_complaint(order_id, description)
    if errors:
        return "Complaint not recorded: " + " ".join(errors)
    return f"Complaint recorded: {complaint_id}. A manager will review it within 2 working days."
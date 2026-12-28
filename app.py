from dotenv import load_dotenv

load_dotenv()

from datetime import date, time, timedelta # noqa: E402

import streamlit as st # noqa: E402

import store # noqa: E402
from agent import agent # noqa: E402

st.set_page_config(page_title="Saffron Courtyard", page_icon="🍛")
st.sidebar.title("Saffron Courtyard")
page = st.sidebar.radio("Go to", ["Home", "Chat", "Order food", "Book a table", "Complaint"])


def show_errors(errors):
    for e in errors:
        st.error(e)


def page_home():
    st.title("Saffron Courtyard")
    st.write("Pakistani and continental family restaurant, Block 4, Clifton, Karachi.")
    st.info("Saturday to Thursday: 12:00 to 23:00. Friday: 14:00 to 23:00. Last delivery order 22:15. Last reservation start 21:30.")


def page_order():
    st.title("Order food")
    st.caption("Enter items as CODE:QUANTITY, one per line, for example M3:2. Minimum order is Rs 800 before delivery.")

    with st.form("order_form"):
        items_text = st.text_area("Items", placeholder="M3:2\nD1:1")
        name = st.text_input("Name")
        email = st.text_input("Email")
        order_type = st.radio("Order type", ["delivery", "pickup"], horizontal=True)
        area = st.selectbox("Delivery area (delivery only)", list(store.DELIVERY_FEES))
        address = st.text_input("Delivery address (delivery only)")
        review = st.form_submit_button("Review order")

    if review:
        items, errs = store.parse_items(items_text)
        if not name.strip():
            errs.append("Name is required.")
        if not store.valid_email(email):
            errs.append("Please enter a valid email address.")
        if order_type == "delivery" and not address.strip():
            errs.append("Please enter a delivery address.")
        q = None
        if not errs:
            q = store.quote_order(items, order_type, area)
            errs = q["errors"]
        if errs:
            st.session_state.pop("pending", None)
            show_errors(errs)
        else:
            st.session_state.pending = {
                "items": items, "name": name, "email": email,
                "order_type": order_type, "area": area, "address": address, "quote": q,
            }

    pending = st.session_state.get("pending")
    if pending:
        q = pending["quote"]
        st.subheader("Order summary")
        for code, qty in pending["items"].items():
            name_, price = store.MENU[code]
            st.write(f"{qty} x {name_} = Rs {price * qty}")
        st.write(f"Subtotal: Rs {q['subtotal']}")
        st.write(f"Delivery fee: Rs {q['fee']}")
        st.write(f"**Total: Rs {q['total']}**")
        if st.button("Confirm and place order"):
            order_id, _, errs = store.save_order(
                pending["name"], pending["email"], pending["items"],
                pending["order_type"], pending["area"], pending["address"],
            )
            st.session_state.pop("pending", None)
            if errs:
                show_errors(errs)
            else:
                st.success(f"Order placed. Order ID: {order_id}")


def page_booking():
    st.title("Book a table")
    st.caption("Tables are held for 90 minutes. Parties of up to 10 can book online.")

    with st.form("booking_form"):
        name = st.text_input("Name")
        email = st.text_input("Email")
        day = st.date_input("Date", min_value=date.today(), max_value=date.today() + timedelta(days=30))
        start = st.time_input("Time", value=time(19, 0), step=900)
        party = st.number_input("Party size", min_value=1, max_value=10, value=2, step=1)
        submit = st.form_submit_button("Book table")

    if submit:
        res_id, table_no, errs = store.save_reservation(name, email, day, start, int(party))
        if errs:
            show_errors(errs)
        else:
            st.success(f"Booking confirmed. Reservation ID: {res_id}. Table {table_no}.")


def page_complaint():
    st.title("Complaint")
    st.caption("You need the Order ID from your order confirmation. Complaints must be made within 24 hours.")

    with st.form("complaint_form"):
        order_id = st.text_input("Order ID (for example ORD-1A2B3C)")
        description = st.text_area("What went wrong?")
        submit = st.form_submit_button("Submit complaint")

    if submit:
        cid, errs = store.file_complaint(order_id, description)
        if errs:
            show_errors(errs)
        else:
            st.success(f"Complaint recorded: {cid}. A manager will review it within 2 working days.")


def page_chat():
    st.title("Chat")
    st.caption("Ask about the menu, order food, book a table, or make a complaint.")

    if "messages" not in st.session_state:
        st.session_state.messages = []
        st.session_state.history = None

    for m in st.session_state.messages:
        with st.chat_message(m["role"]):
            st.write(m["content"])

    prompt = st.chat_input("Type your message")
    if prompt:
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.write(prompt)
        with st.chat_message("assistant"):
            try:
                with st.spinner("Thinking..."):
                    result = agent.run_sync(prompt, message_history=st.session_state.history)
                answer = result.output
                st.session_state.history = result.all_messages()
            except Exception:
                answer = ("Sorry, the chat assistant is unavailable right now. "
                          "You can use the Order food, Book a table, or Complaint pages.")
                st.session_state.history = None
            st.write(answer)
        st.session_state.messages.append({"role": "assistant", "content": answer})


if page == "Home":
    page_home()
elif page == "Chat":
    page_chat()
elif page == "Order food":
    page_order()
elif page == "Book a table":
    page_booking()
else:
    page_complaint()

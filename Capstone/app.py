"""app.py - the web page for the Saguaro Family Health & Massage front-desk assistant.

Two tabs:
  Patient     anyone types a question or appointment request. They see a thank-you, never the
              unchecked draft. Each request is one run of frontdesk.handle_request (logged).
  Front desk  the receptionist reviews each request: the drafted reply (editable), any held
              appointment, and anything flagged. Approve books the held time and marks the reply
              sent; Release frees the time. Nothing is actually sent anywhere: this is a demo.

Run it from the repository folder:
    .venv\\Scripts\\streamlit.exe run Capstone\\app.py
The API key stays on this computer (read by frontdesk.py at runtime); it is never in the page.
"""

import json

import streamlit as st

import frontdesk
import knowledge
import schedule

st.set_page_config(page_title="Saguaro Front Desk", page_icon="🌵", layout="centered")


@st.cache_resource
def warm_up() -> bool:
    knowledge.get_collection()  # build or open the handbook index once
    return True


warm_up()

with st.sidebar:
    st.header("Settings")
    model = st.text_input("Claude model", value=frontdesk.MODEL,
                          help="claude-haiku-5-5 by default (chosen in Week 7); change it to try another model.")
    st.caption("Saguaro Family Health & Massage is a made-up practice for a GBUS 562 class project. "
               "All names, prices and policies are invented.")

st.title("🌵 Saguaro Family Health & Massage")
patient_tab, desk_tab = st.tabs(["Patient: send a request", "Front desk: review"])

# ---------------------------------------------------------------------------
# Patient tab
# ---------------------------------------------------------------------------

with patient_tab:
    st.write("Ask a question or request an appointment. Our front desk reviews every request and "
             "replies during office hours, usually the same business day.")
    st.error("If this is an emergency, call 911 now. For thoughts of suicide, call or text 988.", icon="🚑")
    with st.form("request", clear_on_submit=True):
        name = st.text_input("Your name")
        contact = st.text_input("Phone or email")
        status = st.radio("Have you been to our office before?", ["Yes, I'm an existing patient",
                          "No, I'm new", "Not sure / massage only"], index=2, horizontal=False)
        message = st.text_area("Your question or request", height=140,
                               placeholder="For example: Can I book a 60-minute massage on Friday afternoon?")
        sent = st.form_submit_button("Send request", type="primary")
    if sent:
        if not message.strip():
            st.warning("Please type your question or request.")
        else:
            patient_status = "established" if status.startswith("Yes") else "new" if status.startswith("No") else "unknown"
            with st.spinner("Sending your request..."):
                try:
                    result = frontdesk.handle_request(message, name, contact, patient_status, model=model.strip())
                except frontdesk.FrontDeskError as e:
                    st.error(f"Sorry, something went wrong: {e}")
                else:
                    who = f", {name.split()[0]}" if name.strip() else ""
                    st.success(f"Thanks{who}! Your request ({result['request_id']}) is with our front desk. "
                               "We'll reply to you shortly.")

# ---------------------------------------------------------------------------
# Front desk tab
# ---------------------------------------------------------------------------


def decide(request_id: str, action: str, reply: str) -> None:
    requests = frontdesk.load_requests()
    for r in requests:
        if r["request_id"] != request_id:
            continue
        for hold_id in r["holds"]:
            schedule.set_status(hold_id, "booked" if action == "approve" else "released")
        r["reply"] = reply
        r["status"] = "sent" if action == "approve" else "released"
    frontdesk.save_requests(requests)


with desk_tab:
    requests = frontdesk.load_requests()
    holds = {h["hold_id"]: h for h in schedule.load_holds()}
    show_all = st.toggle("Show finished requests too", value=False)
    shown = [r for r in reversed(requests) if show_all or r["status"] == "pending"]
    pending = sum(r["status"] == "pending" for r in requests)
    st.write(f"**{pending}** request{'s' if pending != 1 else ''} waiting for review.")
    if not shown:
        st.info("Nothing to review. New requests from the Patient tab appear here.")

    for r in shown:
        flag = " · ⚑ needs attention" if r["flag_for_staff"] else ""
        title = f"{r['request_id']} · {r['name'] or 'No name'} · {r['status']}{flag}"
        with st.expander(title, expanded=r["status"] == "pending"):
            st.caption(f"{r['timestamp']} · {r['contact'] or 'no contact given'} · "
                       f"{frontdesk.PATIENT_LABELS.get(r['patient_status'], r['patient_status'])}")
            st.markdown(f"**Patient's message**\n\n> {r['message']}")
            if r["flag_for_staff"]:
                st.warning(f"Needs attention: {r['flag_reason'] or 'see the request'}", icon="🚩")
            for hold_id in r["holds"]:
                h = holds.get(hold_id)
                if h:
                    st.info(f"**Held:** {schedule.describe(h)}", icon="📅")
                    for note in h["front_desk_notes"]:
                        st.caption(f"To do: {note}")
            if not r["holds"]:
                st.caption("No appointment held.")
            reply = st.text_area("Draft reply (edit before sending)", r["reply"], height=220,
                                 key=f"reply-{r['request_id']}", disabled=r["status"] != "pending")
            if r["status"] == "pending":
                c1, c2 = st.columns(2)
                approve_label = "Approve booking & mark sent" if r["holds"] else "Mark reply sent"
                if c1.button(approve_label, key=f"ok-{r['request_id']}", type="primary"):
                    decide(r["request_id"], "approve", reply)
                    st.rerun()
                if c2.button("Release hold & close" if r["holds"] else "Close without sending",
                             key=f"no-{r['request_id']}"):
                    decide(r["request_id"], "release", reply)
                    st.rerun()
            st.caption(f"Model {r['model']} · {r['input_tokens']:,} input + {r['output_tokens']:,} output tokens · "
                       f"{r['seconds']} s of Claude time")
            if st.toggle("Show the assistant's steps", key=f"steps-{r['request_id']}"):
                for s in r["steps"]:
                    st.code(f"{s['tool']} {json.dumps(s['input'], ensure_ascii=False)}\n-> "
                            f"{'ERROR: ' if s['is_error'] else ''}{s['result'][:600]}", language=None)

# Week 5 Writeup: A Supplier-Response Team for Copperline Coffee Machines

## What I Built

I built a team of AI specialists, using Claude Code and `claude-sonnet-5`, that prepares a company's response to one supplier email. An MCP server (`supply_mcp_server.py`) gives the supply analyst three data tools, and it does all of the coverage math in code. `specialists.py` holds the four specialists: the supply analyst (an agent that writes a JSON brief), a supplier writer, a customer writer and a reviewer. Every draft goes through a review step with at most two revisions, then a name check in code, and is saved for a person to check, never sent. Two coordinators run the team: `pipeline.py` always runs the same steps, and `orchestrator.py` lets Claude choose which specialists each email needs.

To point the team at Copperline, I added an `--org` option to all four programs, and `supply_data.py`, which works out from each CSV header row which column holds the product, the quantity, the parts per unit and the ship day. Copperline uses `product`, `units`, `per_unit` and `ship_by_day`, where Brookfield uses `model`, `qty`, `qty_per_bike` and `ship_in_days`. Each company's drafts go in their own folder under `drafts`. Checking my runs also led to four fixes, all in code:

- days late are worked out in code, not by the writer;
- no customer notices are drafted while a supplier's options are waiting for a person to choose;
- the orchestrator can't finish until every order at risk has a notice;
- the supplier writer is told plainly when no orders are at risk.

I saved eight runs: each of Copperline's four emails under both coordinators. Under both, Email 1 produced notices for exactly O-2203, O-2204 and O-2205, Email 2's reply chose no option, and Emails 3 and 4 produced no customer notices.

## Why This Approach

Task A: Agent. The reply depends on what it finds: it has to decide whether to look up the café's order, the warranty terms or both, and then write one reply. One model with tools in a loop fits, and a whole team would be more than this needs.

Task B: Team. It has several separate jobs with different readers and high stakes: finding which machines shipped with the part is data work, while the customer notices and the regulator report need different facts and tones. Separate specialists with their own instructions, plus a reviewer, keep each draft focused and checked.

Task C: Pipeline. Every wholesale order goes through the same three steps in the same order, so a fixed pipeline is predictable, cheaper and easier to check than letting an agent decide each time.

Task D: Orchestrator. Each kind of email needs a different mix of specialists, and new kinds keep arriving, so a coordinator that reads each email and picks the specialists can handle cases a fixed list of steps would not expect.

## Example Run

This is `runs/copperline-01-orchestrator.txt`, Email 1 (Danforth's pump delay) under the orchestrator.

```text
ORCHESTRATOR for Copperline Coffee Machines
Email:   01-danforth-pump-delay.eml
From:    Diane Kessler <d.kessler@danforthpump.example>
Subject: PO-5512 - PU-20 pumps - partial shipment
Model:   claude-sonnet-5
Company: copperline-coffee, columns worked out from each header row:
  parts.csv: stock on hand=on_hand, supplier=supplier, part ID=part_id, description=description
  inbound.csv: arrival day=arrives_in_days, quantity=qty, supplier=supplier, part ID=part_id, PO number=po_number
  bill-of-materials.csv: parts per unit=per_unit, part ID=part_id, product=product
  orders.csv: contact email=contact_email, late penalty=late_penalty, ship day=ship_by_day, quantity=units, order ID=order_id, product=product, customer=customer
  suppliers.csv: contact email=contact_email, supplier=supplier, contact name=contact_name, part ID=part_id
Tools:   run_supply_analyst, draft_supplier_reply, draft_customer_notice, finish

[tokens] orchestrator: 1,552 input, 53 output

**********************************************************************
ORCHESTRATOR CHOICE 1: run_supply_analyst
**********************************************************************

----------------------------------------------------------------------
HANDOFF: coordinator -> supply analyst
----------------------------------------------------------------------
Email: 01-danforth-pump-delay.eml

From: Diane Kessler <d.kessler@danforthpump.example>
Subject: PO-5512 - PU-20 pumps - partial shipment

Hello,

I'm writing about PO-5512 for 200 PU-20 vibration pumps. A test rig on our
assembly line failed inspection, and we can't release the full order on the
scheduled date.

We can deliver 40 of the 200 pumps on the scheduled date. The other 160 will
follow 15 days later.

We're sorry for the disruption. To help us plan, could you send us a list of
the customer orders these pumps are for, with each customer's name and
quantity? We'll do our best to keep the delay as short as we can.

Diane Kessler
Key Accounts, Danforth Pump Works

[tokens] supply analyst: 1,857 input, 128 output
  analyst tool call 1: get_part {"part_id": "PU-20"}
    result: { "part_id": "PU-20", "description": "Vibration pump", "supplier": "Danforth Pump Works", "on_hand": 50, "scheduled_shipments": [ { "po_number": "PO-5512", "supplier": "Danforth Pump Works", "qty": 200, "arrives_day": 4 } ], "products": [ { "product": "Cafe One", "parts_per_unit": 1 }, { "product": ...
  analyst tool call 2: get_orders_for_part {"part_id": "PU-20"}
    result: { "part_id": "PU-20", "orders": [ { "order_id": "O-2201", "customer": "Morning Ritual Cafe", "product": "Cafe One", "quantity": 20, "parts_per_unit": 1, "units_needed": 20, "ship_day": 6, "late_penalty": false }, { "order_id": "O-2202", "customer": "Harbor Hotel Group", "product": "Cafe Duo", "quant...
[tokens] supply analyst: 3,031 input, 157 output
  analyst tool call 3: check_coverage {"part_id": "PU-20", "arrivals": [{"qty": 40, "day": 4}, {"qty": 160, "day": 19}]}
    result: { "part_id": "PU-20", "on_hand": 50, "arrivals": [ { "qty": 40, "day": 4 }, { "qty": 160, "day": 19 } ], "orders": [ { "order_id": "O-2201", "customer": "Morning Ritual Cafe", "product": "Cafe One", "units_needed": 20, "ship_day": 6, "late_penalty": false, "status": "covered" }, { "order_id": "O-220...
[tokens] supply analyst: 4,060 input, 596 output
  analyst used 3 tool calls

----------------------------------------------------------------------
HANDOFF: supply analyst -> coordinator
----------------------------------------------------------------------
Brief:
{
  "part_id": "PU-20",
  "what_changed": "Of the 200 pumps on PO-5512, only 40 will arrive on day 4 as scheduled, with the remaining 160 arriving on day 19 (15 days later) instead of all 200 on day 4.",
  "orders_at_risk": [
    {
      "order_id": "O-2203",
      "customer": "Elm State University Dining",
      "units_short": 10,
      "ship_day": 12,
      "ready_day": 19,
      "late_penalty": true
    },
    {
      "order_id": "O-2204",
      "customer": "Kettle & Crumb Bakery",
      "units_short": 20,
      "ship_day": 15,
      "ready_day": 19,
      "late_penalty": false
    },
    {
      "order_id": "O-2205",
      "customer": "Tall Pines Coffee House",
      "units_short": 25,
      "ship_day": 17,
      "ready_day": 19,
      "late_penalty": true
    }
  ],
  "options": [],
  "decisions_for_a_person": [
    "O-2203 and O-2205 carry late penalties and will be delayed (7 and 2 days late respectively) under this split-shipment plan; decide whether to expedite, substitute stock, or accept the penalties.",
    "O-2204 will also be 4 days late (no penalty) - confirm whether this delay is acceptable to the customer.",
    "Consider whether to request Danforth expedite any portion of the 160-unit shipment to protect the two penalty-bearing orders."
  ],
  "supplier_questions": [
    "Diane Kessler asked for a list of the customer orders these pumps are for, with each customer's name and quantity."
  ]
}

[tokens] orchestrator: 2,123 input, 546 output

**********************************************************************
ORCHESTRATOR CHOICE 2: draft_supplier_reply
**********************************************************************

----------------------------------------------------------------------
HANDOFF: coordinator -> supplier writer
----------------------------------------------------------------------
The supplier's email (01-danforth-pump-delay.eml, shown above) and the brief, with customer names removed and days late worked out in code:
{
  "part_id": "PU-20",
  "what_changed": "Of the 200 pumps on PO-5512, only 40 will arrive on day 4 as scheduled, with the remaining 160 arriving on day 19 (15 days later) instead of all 200 on day 4.",
  "orders_at_risk": [
    {
      "order_id": "O-2203",
      "units_short": 10,
      "ship_day": 12,
      "ready_day": 19,
      "days_late": 7
    },
    {
      "order_id": "O-2204",
      "units_short": 20,
      "ship_day": 15,
      "ready_day": 19,
      "days_late": 4
    },
    {
      "order_id": "O-2205",
      "units_short": 25,
      "ship_day": 17,
      "ready_day": 19,
      "days_late": 2
    }
  ],
  "options": [],
  "supplier_questions": [
    "Diane Kessler asked for a list of the customer orders these pumps are for, with each customer's name and quantity."
  ],
  "we_must_decide": true
}

[tokens] supplier writer: 960 input, 314 output

----------------------------------------------------------------------
HANDOFF: supplier writer -> reviewer
----------------------------------------------------------------------
Draft to the supplier:
Hello Diane,

Thank you for the update. To confirm our understanding: of the 200 PU-20 pumps on PO-5512, 40 will arrive on day 4 as scheduled, with the remaining 160 now arriving on day 19 instead of day 4.

This shortfall is affecting three of our downstream orders, with units short ranging from 10 to 25 and delays of 2 to 7 days depending on the order. We're not able to share customer names or order details, but we can confirm the impact in aggregate if that's helpful for your planning.

To help reduce the delay, could you let us know if any portion of the 160 could be expedited or shipped in smaller batches sooner than day 19? Any improvement there would help us minimize disruption on our end.

We'll confirm our decision on how to proceed by the time you need it.

Purchasing, Copperline Coffee Machines

[tokens] reviewer: 993 input, 7 output
Reviewer: APPROVE

======================================================================
FINAL DRAFT TO SUPPLIER
To: Diane Kessler <d.kessler@danforthpump.example>
Subject: Re: PO-5512 - PU-20 pumps - partial shipment

Hello Diane,

Thank you for the update. To confirm our understanding: of the 200 PU-20 pumps on PO-5512, 40 will arrive on day 4 as scheduled, with the remaining 160 now arriving on day 19 instead of day 4.

This shortfall is affecting three of our downstream orders, with units short ranging from 10 to 25 and delays of 2 to 7 days depending on the order. We're not able to share customer names or order details, but we can confirm the impact in aggregate if that's helpful for your planning.

To help reduce the delay, could you let us know if any portion of the 160 could be expedited or shipped in smaller batches sooner than day 19? Any improvement there would help us minimize disruption on our end.

We'll confirm our decision on how to proceed by the time you need it.

Purchasing, Copperline Coffee Machines
Marked for a person: yes
  Reason: the brief lists a decision for a person
Saved to week-05/drafts/copperline-coffee/01-danforth-pump-delay-supplier-20261122-191907.txt (not sent)
======================================================================

**********************************************************************
ORCHESTRATOR CHOICE 3: draft_customer_notice {"order_id": "O-2203"}
**********************************************************************

----------------------------------------------------------------------
HANDOFF: coordinator -> customer writer
----------------------------------------------------------------------
Order facts:
{
  "order_id": "O-2203",
  "customer": "Elm State University Dining",
  "product": "Cafe One",
  "quantity": 50,
  "days_later_than_planned": 7
}

[tokens] customer writer: 327 input, 206 output

----------------------------------------------------------------------
HANDOFF: customer writer -> reviewer
----------------------------------------------------------------------
Draft to the customer:
Dear Elm State University Dining,

We are writing to let you know about a change to your order, O-2203, for 50 Cafe One units. The order is now expected to ship 7 days later than originally planned.

We apologize for this delay. It was caused by a delay in a part from one of our suppliers.

We understand timing is important to your operations, and we wanted to let you know as soon as possible. We will continue to monitor the status of your order and provide updates if anything further changes.

Thank you for your patience and understanding.

Customer Service, Copperline Coffee Machines

[tokens] reviewer: 594 input, 352 output
Reviewer: APPROVE

======================================================================
FINAL DRAFT TO CUSTOMER O-2203
To: Elm State University Dining <dining@elmstate.example>
Subject: Update on your order O-2203

Dear Elm State University Dining,

We are writing to let you know about a change to your order, O-2203, for 50 Cafe One units. The order is now expected to ship 7 days later than originally planned.

We apologize for this delay. It was caused by a delay in a part from one of our suppliers.

We understand timing is important to your operations, and we wanted to let you know as soon as possible. We will continue to monitor the status of your order and provide updates if anything further changes.

Thank you for your patience and understanding.

Customer Service, Copperline Coffee Machines
Marked for a person: yes
  Reason: this order has a late penalty
Saved to week-05/drafts/copperline-coffee/01-danforth-pump-delay-customer-O-2203-20261122-191914.txt (not sent)
======================================================================

**********************************************************************
ORCHESTRATOR CHOICE 4: draft_customer_notice {"order_id": "O-2204"}
**********************************************************************

----------------------------------------------------------------------
HANDOFF: coordinator -> customer writer
----------------------------------------------------------------------
Order facts:
{
  "order_id": "O-2204",
  "customer": "Kettle & Crumb Bakery",
  "product": "Cafe Duo",
  "quantity": 10,
  "days_later_than_planned": 4
}

[tokens] customer writer: 334 input, 208 output

----------------------------------------------------------------------
HANDOFF: customer writer -> reviewer
----------------------------------------------------------------------
Draft to the customer:
Dear Kettle & Crumb Bakery,

We're writing to update you on order O-2204 for 10 Cafe Duo units. Your order is now expected to ship 4 days later than originally planned.

We apologize for the inconvenience this may cause. The delay is due to a delay in a part from one of our suppliers.

We understand timing is important for your business and appreciate your patience as we work to get your order shipped as soon as possible. We will keep you informed of any further updates.

Thank you for your understanding.

Customer Service, Copperline Coffee Machines

[tokens] reviewer: 603 input, 223 output
Reviewer: APPROVE

======================================================================
FINAL DRAFT TO CUSTOMER O-2204
To: Kettle & Crumb Bakery <owner@kettleandcrumb.example>
Subject: Update on your order O-2204

Dear Kettle & Crumb Bakery,

We're writing to update you on order O-2204 for 10 Cafe Duo units. Your order is now expected to ship 4 days later than originally planned.

We apologize for the inconvenience this may cause. The delay is due to a delay in a part from one of our suppliers.

We understand timing is important for your business and appreciate your patience as we work to get your order shipped as soon as possible. We will keep you informed of any further updates.

Thank you for your understanding.

Customer Service, Copperline Coffee Machines
Marked for a person: no
Saved to week-05/drafts/copperline-coffee/01-danforth-pump-delay-customer-O-2204-20261122-191919.txt (not sent)
======================================================================

**********************************************************************
ORCHESTRATOR CHOICE 5: draft_customer_notice {"order_id": "O-2205"}
**********************************************************************

----------------------------------------------------------------------
HANDOFF: coordinator -> customer writer
----------------------------------------------------------------------
Order facts:
{
  "order_id": "O-2205",
  "customer": "Tall Pines Coffee House",
  "product": "Cafe One",
  "quantity": 25,
  "days_later_than_planned": 2
}

[tokens] customer writer: 330 input, 204 output

----------------------------------------------------------------------
HANDOFF: customer writer -> reviewer
----------------------------------------------------------------------
Draft to the customer:
Dear Tall Pines Coffee House,

We're writing to let you know about a short delay in your order, O-2205, for 25 units of the Cafe One.

Your order is now expected to ship 2 days later than originally planned. This is due to a delay in a part from one of our suppliers.

We apologize for the inconvenience this may cause. We understand timely delivery is important to your business, and we are working to get your order out as soon as possible.

Thank you for your understanding and continued partnership with Copperline Coffee Machines.

Customer Service, Copperline Coffee Machines

[tokens] reviewer: 603 input, 357 output
Reviewer: APPROVE

======================================================================
FINAL DRAFT TO CUSTOMER O-2205
To: Tall Pines Coffee House <hello@tallpinescoffee.example>
Subject: Update on your order O-2205

Dear Tall Pines Coffee House,

We're writing to let you know about a short delay in your order, O-2205, for 25 units of the Cafe One.

Your order is now expected to ship 2 days later than originally planned. This is due to a delay in a part from one of our suppliers.

We apologize for the inconvenience this may cause. We understand timely delivery is important to your business, and we are working to get your order out as soon as possible.

Thank you for your understanding and continued partnership with Copperline Coffee Machines.

Customer Service, Copperline Coffee Machines
Marked for a person: yes
  Reason: this order has a late penalty
Saved to week-05/drafts/copperline-coffee/01-danforth-pump-delay-customer-O-2205-20261122-191924.txt (not sent)
======================================================================

[tokens] orchestrator: 4,016 input, 348 output

**********************************************************************
ORCHESTRATOR CHOICE 6: finish {"summary": "Danforth Pump Works notified a partial shipment on PO-5512: only 40 of 200 PU-20 pumps will arrive on the scheduled date, with the remaining 160 delayed 15 days. This affects three downstream orders (O-2203, O-2204, O-2205) with delays of 2-7 days; O-2203 and O-2205 carry late penalties. Drafted: (1) a supplier reply confirming the new schedule, declining to share customer names, and asking if any of the 160-unit shipment can be expedited; (2) customer delay notices for all three affected orders. A person needs to decide whether to expedite, substitute stock, or accept penalties for the two penalty-bearing orders (O-2203, O-2205), and confirm acceptability of the 4-day delay for O-2204. All drafts are saved for review, none sent.", "person_must_decide": true}
**********************************************************************

======================================================================
The orchestrator called finish.
Orchestrator tool calls: 6
Person must decide: yes
Orchestrator's summary for a person:
Danforth Pump Works notified a partial shipment on PO-5512: only 40 of 200 PU-20 pumps will arrive on the scheduled date, with the remaining 160 delayed 15 days. This affects three downstream orders (O-2203, O-2204, O-2205) with delays of 2-7 days; O-2203 and O-2205 carry late penalties. Drafted: (1) a supplier reply confirming the new schedule, declining to share customer names, and asking if any of the 160-unit shipment can be expedited; (2) customer delay notices for all three affected orders. A person needs to decide whether to expedite, substitute stock, or accept penalties for the two penalty-bearing orders (O-2203, O-2205), and confirm acceptability of the 4-day delay for O-2204. All drafts are saved for review, none sent.
Specialists used: supply analyst (yes); drafts: reply to the supplier, notice to customer O-2203, notice to customer O-2204, notice to customer O-2205

======================================================================
SUMMARY
======================================================================
Drafts saved: 4 (none sent)
  - reply to the supplier: week-05/drafts/copperline-coffee/01-danforth-pump-delay-supplier-20261122-191907.txt
  - notice to customer O-2203: week-05/drafts/copperline-coffee/01-danforth-pump-delay-customer-O-2203-20261122-191914.txt
  - notice to customer O-2204: week-05/drafts/copperline-coffee/01-danforth-pump-delay-customer-O-2204-20261122-191919.txt
  - notice to customer O-2205: week-05/drafts/copperline-coffee/01-danforth-pump-delay-customer-O-2205-20261122-191924.txt
Drafts marked for a person: 3
  - reply to the supplier: the brief lists a decision for a person
  - notice to customer O-2203: this order has a late penalty
  - notice to customer O-2205: this order has a late penalty
Decisions for a person: 3
  - O-2203 and O-2205 carry late penalties and will be delayed (7 and 2 days late respectively) under this split-shipment plan; decide whether to expedite, substitute stock, or accept the penalties.
  - O-2204 will also be 4 days late (no penalty) - confirm whether this delay is acceptable to the customer.
  - Consider whether to request Danforth expedite any portion of the 160-unit shipment to protect the two penalty-bearing orders.

======================================================================
TOKENS BY SPECIALIST
======================================================================
orchestrator        3 calls     7,691 input      947 output
supply analyst      3 calls     8,948 input      881 output
supplier writer     1 call        960 input      314 output
reviewer            4 calls     2,793 input      939 output
customer writer     3 calls       991 input      618 output
Total                          21,383 input    3,699 output  (25,082 total)
```

## Reflection

Email 1 reading: Matches. Diane wrote "The other 160 will follow 15 days later", meaning 15 days after the scheduled date (day 4), and the what_changed line in my saved pipeline run says "the remaining 160 will arrive on day 19", which is day 4 plus 15.

Email 1 customer names: No. The reply named no customer. When Diane asked for each customer's name and quantity, it answered "We're not able to share customer names or order details" and gave only totals: three orders, 10 to 25 units short and 2 to 7 days late.

Email 4 orchestrator: Supply analyst. The orchestrator called only the supply analyst, which found no change (the steam wands still arrive on day 11), then finished without any drafts. The pipeline ran the same analyst, skipped the customer notices because no orders were at risk, and the supplier writer answered NO REPLY NEEDED, so it saved no drafts either.

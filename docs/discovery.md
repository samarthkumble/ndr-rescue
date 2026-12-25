# Discovery: NDR rescue pilot for Dellivery

Sources: Ritu's brief, the kick-off call, 2,000 NDR events, 300 sample chats, and hands-on testing of the TMS sandbox ([notes](tms_notes.md)). Where we assume something, we say so.

## Users

| Who | What they need |
|---|---|
| **Customer** whose parcel failed | To fix it in one short chat, in their own language, without waiting for a call |
| **Fatima's NDR desk** (40 people, Gurugram) | To see only the chats that need a person, and step in without the agent talking over them |
| **Ritu**, Head of Last-Mile Ops | Rescued %, time to resolve and ₹ per rescue, on one screen |
| **Karan**, TMS engineer | No duplicate bookings, and never more than 30 calls a minute |
| **Couriers** | One correct visit per parcel, with a findable address |

## What happens today

1. A courier marks a cash-on-delivery parcel as not delivered. About 18% of first attempts fail.
2. The desk calls customers from a spreadsheet. It reaches about 35%, usually after the parcel is already marked for return.
3. Each return costs the brand ₹150 to ₹200 in freight. The return rate on pilot brands is 31%.

**What the 2,000 events show**

| Reason | Share | What fixes it |
|---|---|---|
| Not reachable | 38% | Ask for a day and slot |
| Address issue | 23% | House number, landmark, checked pincode, **then a day and slot** |
| Asked for later | 14% | A day and slot |
| Refused | 13% | Half say "not ordered": check once, then return |
| Cash not ready | 12% | Payment link or a later day, **then a day and slot** |

- 51% are already second attempts, so many parcels have few chances left.
- The language field is empty for 31% of customers. We start those in English and switch to the language they write in.

**The finding that shaped the design:** fixing the address or switching to prepaid does *not* book a visit. In the TMS the parcel stays failed with no next attempt. An agent that stops there would report a rescue that never reaches the courier. So we count a parcel as rescued only when a visit is booked.

## Success metrics

| Metric | Today | Target in 4 weeks | How we measure it |
|---|---|---|---|
| RTO rate, pilot brands | 31% | below 24% | TMS final status, agent half against desk half of the same brands ([week 1](week1.md)) |
| Re-attempt success | not given, ask in week 1 | above 70% | Delivered ÷ visits we booked |
| Median time to resolve | not given | under 2 hours | First message to confirmed TMS write |
| Contacted within 30 minutes | not measured | 95% (our proposal), 8 AM to 9 PM | Failed attempt to first message |
| Cost per rescued parcel | not given | under ₹10 | Messages and AI cost ÷ visits booked ([cost.md](cost.md)) |

Safety numbers that must stay at zero: double bookings, messages after STOP, promises of money, phone numbers or addresses sent to an AI provider.

The sandbox never delivers a parcel. The demo can therefore show visits booked, but **not** the RTO rate or re-attempt success. Those need the live pilot.

## Scope

**In:** chat in English, Hinglish, Hindi and Tamil; new slot, corrected address, prepaid, return; one reminder, then the desk, which can place an automated voice call; STOP; ops console with takeover; rules per brand; evaluation on the 300 samples.

**Out, and why**

- *Real WhatsApp number*: needs business verification that takes longer than 5 days. The web chat uses the same agent, so only the sending part changes.
- *Changing a visit that is already booked*: the TMS has no way to cancel a visit, so a second booking is what couriers are penalised for. The desk handles it.
- *Refund, discount and quality complaints*: only the brand can decide. The desk handles them.
- *Prepaid orders and first-attempt prediction*: useful, but not this pilot.

## Risks

| Risk | What we do |
|---|---|
| The TMS saves a booking but its answer is lost | Save the decision first, reuse one key, and look at the parcel before trying again |
| 30 calls a minute is too few for full volume | Live chats get priority over background work. For all brands we would ask Karan for a higher limit |
| The agent misreads a message and books a wrong day | Read the plan back and wait for "yes" before any write |
| AI makes up a promise | AI only sorts unclear messages. It never writes to a customer |
| Customers think it is a scam | Name the brand and parcel, never ask for an OTP or payment details in chat |
| Messages at night | Nothing between 9 PM and 8 AM. An evening failure may wait until morning and miss the 30 minutes |

## Questions for Ritu's team in week 1

1. May the desk cancel or move a booked visit in the TMS?
2. If a customer says STOP on one order, does it cover their other orders and brands? We assume yes, by phone number.
3. How long after a failed attempt is a parcel sent back? That is our real deadline.
4. Which two brands start, and may a random half stay with the desk so we can compare fairly?
5. Is the 31% return rate a share of all parcels or of failed ones? Only 18% fail the first visit, so it matters.

# Architecture

One FastAPI app, one Postgres database, one scheduler. No queue, no framework for agents. A 40-person desk has to be able to run this.

```mermaid
flowchart LR
  TMS[(Dellivery TMS)]
  subgraph App["FastAPI app on Vercel, Mumbai"]
    J[jobs.py<br/>sync, first contact,<br/>reminders, retries]
    A[agent.py<br/>decides]
    N[nlu.py<br/>rules read the message]
    L[llm.py<br/>masked, unclear messages only]
    O[ops.py<br/>console]
    V[voice.py<br/>call]
    T[tms.py<br/>limits, retries, look before resend]
  end
  DB[(Postgres on Supabase, Mumbai)]
  G[Gemini 3.5 Flash-Lite]
  C[Customer chat or call page] --> A
  V --> A
  A --> N --> L --> G
  A --> T --> TMS
  J --> A
  J --> T
  O --> A
  A <--> DB
  S[Database scheduler] -->|every 2 min| J
```

## One message, step by step

1. **Lease.** The conversation is locked for one message at a time, in the database. Twenty people pressing "yes" together make one booking.
2. **Read.** Rules look for a day, slot, address, STOP and so on, in four languages. Only if they are unsure, and the message has no address in it, a masked copy goes to Gemini. Gemini returns an intent from a fixed list. It cannot write to the customer or call the TMS.
3. **Plan.** What we understood is merged into a plan and checked against the rules: today to 3 days ahead, no Sunday, slot not over, pincode served, brand allows it.
4. **Read back.** The customer sees the whole plan and says yes. Nothing is written before that.
5. **Save, then send.** The decision is stored in `writes` first, then sent to the TMS.
6. **Reply.** Every sentence comes from `replies.py`. No text is generated.

## Exactly once

The TMS can save a booking and lose its answer. Couriers are penalised for double bookings.

- The idempotency key is made once per decision (`ndr:action:chat:number`) and stored with the write. Every retry uses the same key.
- After a timeout or a 500 we **read the shipment first**. If it already shows our change, we are done.
- Before a booking we check for a visit made by **anyone else**: another chat in our records, or the desk or another system in the TMS. If our last look at the shipment is over 2 minutes old, we read it again. The same visit is confirmed without a second booking. A different one goes to the desk.
- We never trust a bare 200. If a key is reused, the TMS answers 200 with the *old* booking, so we compare the answer with what we asked for.
- If the TMS stays down, the customer is told once that we will confirm, and the job finishes the write later. After 5 tries the desk is told.
- The TMS cannot cancel a visit. A customer who wants to move a booked one goes to the desk.

Measured with 30% of write answers lost and 20% of calls failing: a plain retrying client double-books 31 of 97 visits, ours 0 (`python -m eval.attack`).

## 30 calls a minute

The limit is counted in Postgres, because the app can run as several copies. Background work may use 16 calls, live chats up to 28, and testers 23, because they check the TMS with the same key. The first 16 go straight through, then calls are spread over the rest of the minute. We learned this the hard way: in our first live test of 50 chats, 29 were refused because the budget was gone in seconds.

This limit is also the ceiling. Messaging a customer takes one call and a booking one or two, so one key supports very roughly 500 to 900 failed deliveries an hour. More brands need a higher limit from Karan's team.

## Safety

| Rule | How it is enforced |
|---|---|
| STOP means never again | Stored on our side before the TMS is called. Checked before every first message, reminder, desk message and call. Live customers are matched by a hash of their phone number, so it covers their other orders |
| No phone or address in AI logs | Messages we recognise as addresses are never sent. Numbers, emails, links, and the customer's name and address are masked in the rest. The exact text sent is stored in `llm_calls.sent` and shown in the console |
| No promises | Replies are fixed texts. There is no sentence that offers money |
| Night | No first message, reminder or call from 9 PM to 8 AM. Pretend customers in the demo can be called at any hour |
| Browser voice | Speech is recognised by the browser's own service. So the call never asks for an address. It asks the customer to type it in the chat |

## Data

`ndrs` (from the feed) → `conversations` (one per failed delivery, state and plan) → `messages`, `writes` (the outbox), `events` (the timeline). Also `opt_outs`, `brands`, `llm_calls`, `tms_calls`, `simulations`. The tables are created in `app/db.py`.

A conversation's stage is one of: `open`, `confirming`, `needs_slot` (address or payment done, **no visit yet**), `resolved`, `human`, `closed`, `opted_out`.

## Choices and what they cost

| Choice | Why | Price |
|---|---|---|
| Rules first, AI second | Same answer every time, testable, most chats cost no AI money, works when Gemini is down | New phrasings need new rules. Our unseen sets show the gap |
| New failures first, old backlog 40 a day | The 30-minute promise holds and the desk is not flooded | The backlog takes weeks |
| Five seconds for the AI, then carry on without it | No customer waits long. If two calls in a minute fail, it is skipped | Some unclear messages are asked again |
| Fixed replies | Legal can read all of them in one file | Less warm than generated text |
| Read back and wait for yes | A wrong day costs a courier trip | One extra message |
| Poll the feed as well as the webhook | Karan said the webhook drops events | Uses calls |
| One database for limits, locks and the outbox | One thing to operate | The database is a single point of failure |
| Web chat, not WhatsApp | Business verification takes longer than 5 days | The sending part must be added. The agent stays the same |

## Before real customers

- The WhatsApp Business API, with approved templates for the first message.
- Named logins for the desk instead of one shared passcode.
- TMS keys in a secrets store. Today they are in the database, which only the app can read.
- A phone provider for calls, and a check of call consent and do-not-call rules by Legal.
- A native speaker's review of the Hindi and Tamil texts.

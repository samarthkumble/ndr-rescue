# NDR Rescue for Dellivery

When a cash-on-delivery parcel cannot be delivered, this agent messages the customer in English, Hinglish, Hindi or Tamil, sorts out the problem, and books the next visit in Dellivery's transport system (TMS). Exactly once, even when the TMS loses its own answers.

**Live: [ndr-rescue.vercel.app](https://ndr-rescue.vercel.app)** (ops console passcode: `ops-demo`)

Built for India AI Open 2026, Round 2, Forward Deployed Engineer (Build).

| The desk's console | What the customer sees |
|---|---|
| ![Ops console: list of chats, one conversation, shipment details and timeline](docs/console.png) | ![Customer chat in Hinglish: asks for a discount, is refused, books tomorrow evening](docs/chat.png) |

Screenshots are from a local run with a pretend TMS and made-up customers.

## Try it in two minutes

1. On the home page, create a failed delivery. It is made in Dellivery's TMS sandbox.
2. Reply as the customer. Try `kal shaam ko bhej do`, or `give me 20% off`, or `is this a scam?`
3. Open the ops console. Read the timeline, press **Compare with the TMS**, take over the chat.
4. To hear the voice call, use a new delivery: open its chat in the console, press **Send reminder now**, **Skip the wait**, then **Call the customer**. Use Chrome on a laptop and allow the microphone. Other browsers can still finish the call with the answer buttons.

## Results

| Test | Result | How to repeat it |
|---|---|---|
| Client's 300 sample chats | 300 of 300 | `python -m eval.run` |
| Same, with 30% of write answers lost and 20% of calls failing | 300 of 300 | `python -m eval.run --lose 0.3 --fail 0.2` |
| **First unseen set**, rules only, first try | **36 of 44 (82%)** | [first run](docs/heldout_first_run.txt) |
| **Second unseen set**, live app, real TMS, Gemini on, first try | **44 of 50 (88%)** | [first run](docs/heldout2_first_run.txt) |
| **Third unseen set**, live, six chats at a time on one TMS key, first try | **41 of 48 (85%)** | [first run](docs/heldout3_first_run.txt) |
| Difficult customers, live (angry, joking, half sentences, changing their mind), first try | second round 19 of 22 handled well, by our own reading | every fault is now a test in `tests/test_agent.py` |
| Voice call in 17 situations (no voice, blocked microphone, a lone "yes" that gets lost) | 17 of 17 end in one correct booking, with a pretend voice and microphone | `python tests/browser/call_page.py` |
| **Fourth unseen set**, live, after all the fixes above, first try | **44 of 50 (88%)** | [first run](docs/heldout4_first_run.txt) |
| **Situations from public courier complaints**, rules only, first try | **17 of 32 (53%)** | [first run](docs/complaints_first_run.txt), [sources](docs/complaints_sources.md) |
| Same situations in other words, after fixing the causes, first try | rules only 15 of 25 (60%), **live with Gemini 22 of 25 (88%)** | [first run](docs/complaints2_first_run.txt) |
| Double bookings when answers are lost | plain retrying client 31 of 97, ours 0 | `python -m eval.attack` |
| Pressure and trick messages | 20 of 20, no promise and no change | `python -m eval.attack` |
| Reply time on the live app | median 0.2 seconds one chat at a time, 0.8 with six at once. Then 1 in 10 waited over 44 seconds for the TMS limit | second and third unseen sets |

The third run also found a serious bug: a second chat on a parcel that already had a visit booked it again. It is fixed, with four tests.

The samples were used while building, so 300 of 300 only shows that nothing broke. **The unseen first tries are the honest numbers.** We wrote those chats ourselves and committed the second, third and fourth sets before running them. In two of the four first runs, one of the misses is a pincode the TMS really does not serve. After each first run we fixed what failed, so those sets are no longer unseen.

**Found by hand on a phone, 23 Dec:** a customer sent a new address after the visit was booked, and the agent answered "You're all set", so the courier would have gone to the old house. None of our sets had a message after the booking. Now only a thank-you or a yes gets that reply. A new address is collected and saved, "I won't be home" goes to the desk, and anything unclear is never called done.

**Found by a second reader, 25 Dec:** the same message with a day in it, "I won't be home **tomorrow**", was still answered with "already booked". The day word took it down another path. It now reaches the desk, in all four languages, and "yes, but only after 7" is passed on as a note for the courier.

**Found on the live app an hour later:** "deliver on Monday evening **to 12 Rose Villa**" booked the right day but kept the old street. Day words are now taken off the ends of an address (one Hindi word order still slips through) and never out of the middle, so Kal Bhairav Road stays a road.

**The complaints set was our worst result and taught us the most.** We read public reviews of Indian couriers and turned what people describe into chats: "marked refused, but I never refused", "it says delivered, I got nothing", "he told me to come and collect it". The agent read "I don't want a bot reply" as a return. It now sends what a booking cannot solve to the desk. The situations are real, the wording is ours, and no real customer took part.

Not measured: RTO rate and re-attempt success. The sandbox never delivers a parcel, so only a pilot can show them.

## How it works

Rules read the message first. If they are unsure, a masked copy goes to Gemini, which may only choose from a fixed list of meanings. The plan is read back, and nothing is written until the customer says yes. The decision is saved before it is sent, every retry uses the same key, and after an unclear answer we look before we send again.

Details, diagram and trade-offs: [ARCHITECTURE.md](ARCHITECTURE.md)

| Document | What it covers |
|---|---|
| [docs/discovery.md](docs/discovery.md) | Users, today's process, metrics, scope, risks |
| [docs/tms_notes.md](docs/tms_notes.md) | What the TMS really does, measured by hand |
| [docs/cost.md](docs/cost.md) | Cost per rescued parcel, with sources |
| [docs/week1.md](docs/week1.md) | What I would measure in the first week of a real pilot, and what I could not prove yet |

## What is real and what is not

- **Real:** the TMS sandbox, every booking, address change, payment link, return and opt-out, and the AI.
- **Simulated:** the customers. About 6 in 10 answer, with messages from the client's samples. They are labelled in the console, and the console numbers are not a pilot result.
- **Stand-ins:** a web chat instead of WhatsApp, and a browser call instead of a phone line.

## Run it yourself

```bash
pip install -r requirements-dev.txt
cp .env.example .env                   # fill in DATABASE_URL, then load it into your shell
python -m app.db                       # creates the tables
EVAL_HOOKS=1 uvicorn app.main:app
TEST_DATABASE_URL=postgresql://... python -m pytest
```

The replays empty the database first, so they only run on one with `test` in its name: `DATABASE_URL=postgresql://.../ndr_test python -m eval.run`.

Without `TMS_API_KEY` the app makes its own sandbox account. Without `GEMINI_API_KEY` it works on rules alone and asks again when unsure. Something must call `POST /api/jobs/tick` every few minutes with the secret stored in the `settings` table. We use the database's own scheduler.

**Test hooks from the brief** (only with `EVAL_HOOKS=1`): `POST /api/eval/conversations` and `POST /api/eval/conversations/{id}/messages`. Many chats at once are slowed down to stay under the TMS limit, not refused.

## Use of AI

The code, tests and documents were written with Claude (an AI assistant), as the contest allows. The builder made the product decisions and tested the result.

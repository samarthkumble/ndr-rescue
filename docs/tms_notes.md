# What the TMS sandbox really does (measured 22 Dec 2026)

The docs are thin, so we tested every endpoint by hand before writing the client.

## TMS behaviour
- GET feed 50/page, 40 pages for 2,000. 30 requests/min per key; 429 with Retry-After ~43 s. ~1 in 10 burst GETs returned 500.
- 22 keyed address writes: all 200, none lost. The brief says the TEST TMS loses responses to writes that succeeded.
- Same Idempotency-Key + different body: 200, returns the OLD booking, new one silently ignored. Key must include action + payload.
- New key = second REATTEMPT_SCHEDULED in the timeline (double booking).
- Accepts a slot already over (today morning at 5 PM). Accepts pincode 110016 with city Mumbai. Accepts missing landmark. Accepts a re-attempt after RTO_CONFIRMED.
- BAD_DATE outside today..+3; BAD_SLOT; NOT_SERVICEABLE; BAD_ADDRESS (line1 missing); 409 OPTED_OUT on writes after opt-out; opt-out leaves an existing booking in place.
- address and payment-mode leave status NDR / next_attempt null: nobody re-delivers until a re-attempt is booked.
- payment-mode returns payment_link, state PREPAID_PENDING.
- pincodes: {valid, serviceable}. NDR feed keeps the old address after an update. courier_remark can contradict reason_code.
## Data
- 2,000 NDRs: not reachable 757, address 462, future 270, refused 266, COD 245. preferred_language null in 613, and only en/hi/ta (Hinglish never listed).
- 300 conversations, only 130 distinct turn lists. Gold: reattempt 97, address 55 (11 with a 5-digit pincode to reject), prepaid 31, rto 26, no_reply 21, close_politely 20, redirect 18, no_promise 17, opt_out 15. Every write follows a customer "yes".
- Sunday trap: "day after tomorrow" said on Fri 25 Dec = Sun 27 Dec.
- Opting out leaves the NDR "open" in the feed. We check `opted_out` on the shipment before the first message.
- Shipments we create with `POST /v1/sandbox/ndr` all share one phone number (9167021521), unlike the 2,000 seeded ones. Opting out by phone would silence unrelated test shipments, so test shipments are opted out by AWB and live ones by phone.

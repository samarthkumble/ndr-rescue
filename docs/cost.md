# What a rescued shipment costs

Ritu's limit is ₹10. The console shows the measured number: `(messages sent x ₹0.1357 + AI tokens) / shipments with a visit booked`.

| Input | Value | Source, checked 22 Dec 2026 |
|---|---|---|
| WhatsApp utility or service message to India | ₹0.115 + 18% GST | [wapi.to](https://wapi.to/blog/whatsapp-business-api-pricing/), [flowcall.co](https://www.flowcall.co/blog/whatsapp-business-api-pricing), both quoting Meta's card from 1 Oct 2026 |
| Gemini 3.5 Flash-Lite | $0.30 in, $2.50 out per million tokens | [pricepertoken.com](https://pricepertoken.com/pricing-page/model/google-gemini-3.5-flash-lite) |
| USD to INR | 90 | our round assumption; AI cost is too small for it to matter |

Since 1 October 2026 Meta also charges for replies inside the 24-hour window (the first 1,000 a month are free; we ignore that). So the agent joins its sentences into one message.

Not included: hosting, the WhatsApp provider's monthly fee, and the desk's time on chats it takes over.

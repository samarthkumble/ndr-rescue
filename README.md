# NDR Rescue for Dellivery

An agent that messages customers whose cash-on-delivery parcel could not be delivered, fixes the problem in English, Hinglish, Hindi or Tamil, and writes the result to the transport system (TMS) exactly once.

Built for India AI Open 2026, Round 2, Forward Deployed Engineer (Build).

**Status: work in progress.** Core, evaluation and ops console work. Live link and full docs are coming.

## Run it

```bash
pip install -r requirements-dev.txt
export DATABASE_URL=postgresql://...   # any Postgres
python -m app.db                       # creates the tables
EVAL_HOOKS=1 uvicorn app.main:app
```

## Check it

```bash
python -m pytest                       # needs a Postgres in TEST_DATABASE_URL
python -m eval.run                     # the client's 300 sample conversations
python -m eval.run eval/heldout.jsonl  # harder ones; first score was 36/44, see docs/heldout_first_run.txt
python -m eval.run --lose 0.3 --fail 0.2   # with a TMS that fails and loses answers
```

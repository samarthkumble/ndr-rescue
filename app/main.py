"""The web app: customer chat, ops console, test hooks, webhook and scheduler endpoints."""
import hmac
import time
from pathlib import Path
from uuid import UUID

from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from . import agent, config, dates, db, ingest, jobs, ops, voice
from .tms import TmsClient, TmsRejected, TmsUnavailable, tenant_id

app = FastAPI(title="Dellivery NDR Rescue", docs_url="/docs", redoc_url=None)
STATIC = Path(__file__).parent / "static"


@app.exception_handler(TmsUnavailable)
def tms_down(_, e):
    return JSONResponse({"error": "The TMS is busy or not answering. Please try again in a minute.", "detail": str(e)}, 503)


@app.exception_handler(TmsRejected)
def tms_no(_, e):
    return JSONResponse({"error": e.message or e.code, "code": e.code}, 422 if e.status != 401 else 401)


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/ops")
def ops_page():
    return FileResponse(STATIC / "ops.html")


@app.get("/c/{token}")
def chat_page(token: str):
    return FileResponse(STATIC / "chat.html")


@app.get("/call/{token}")
def call_page(token: str):
    return FileResponse(STATIC / "call.html")


@app.get("/static/{name}")
def static(name: str):
    f = (STATIC / name).resolve()
    if f.parent != STATIC.resolve() or not f.exists():
        raise HTTPException(404)
    return FileResponse(f)


@app.get("/api/health")
def health():
    row = db.one("select value from settings where key='last_tick'")
    return {"ok": True, "last_tick": row and row["value"].get("at")}


# --------------------------------------------------------------------------
# Test hooks from the brief. Only on when EVAL_HOOKS=1.
# --------------------------------------------------------------------------
class EvalStart(BaseModel):
    awb: str = Field(min_length=1, max_length=60)
    tms_api_key: str = Field(min_length=1, max_length=200)


class Text(BaseModel):
    text: str = Field(max_length=5000)
    via: str = "typed"                                     # on a call: spoken, typed or button


def eval_on():
    if not config.EVAL_HOOKS:
        raise HTTPException(404)


@app.post("/api/eval/conversations", dependencies=[Depends(eval_on)])
def eval_start(b: EvalStart):
    client = TmsClient(b.tms_api_key, tester=True)
    known = db.one("select ndr_id from ndrs where tenant_id=%s and awb=%s order by attempted_at desc nulls last limit 1", tenant_id(b.tms_api_key), b.awb)
    n = known or client.ndr_for(b.awb)                     # the call budget is small: do not read the same NDR twice
    if n is None:
        raise HTTPException(404, "No NDR for this AWB")
    tenant = ingest.ensure_tenant(b.tms_api_key, "eval")
    db.run("update tenants set api_key=%s where id=%s and api_key=''", b.tms_api_key, tenant)
    if not known:
        ingest.save_ndr(tenant, n)
    conv, messages = agent.start(tenant, ingest.load_ndr(tenant, n["ndr_id"]), "eval", client)
    return {"conversation_id": str(conv["id"]), "messages": [{"text": m} for m in messages]}


@app.post("/api/eval/conversations/{cid}/messages", dependencies=[Depends(eval_on)])
def eval_message(cid: UUID, b: Text):
    if db.one("select 1 x from conversations where id=%s and source='eval'", cid) is None:
        raise HTTPException(404, "No such conversation")
    return {"messages": [{"text": m} for m in handle_patiently(cid, b.text)]}


def handle_patiently(cid, text):
    """If the previous message is still being handled, wait for it instead of failing."""
    for _ in range(200):
        try:
            return agent.handle(cid, text)
        except agent.Busy:
            time.sleep(0.5)
    raise HTTPException(409, "The previous message is still being handled")


# --------------------------------------------------------------------------
# Customer chat
# --------------------------------------------------------------------------
def by_token(token):
    c = db.one("select * from conversations where token=%s", token)
    if c is None:
        raise HTTPException(404, "This chat link is not valid")
    return c


@app.get("/api/chat/{token}")
def chat_read(token: str, after: int = 0):
    c = by_token(token)
    n = db.one("select brand from ndrs where tenant_id=%s and ndr_id=%s", c["tenant_id"], c["ndr_id"])
    return {"brand": n["brand"], "lang": c["lang"], "stage": c["stage"], "asked": c["asked"], "human": bool(c["human_by"]),
            "messages": db.all_("select id, sender, text, at from messages where conversation_id=%s and id>%s order by id", c["id"], after)}


@app.post("/api/chat/{token}")
def chat_write(token: str, b: Text):
    c = by_token(token)
    if not b.text.strip():
        raise HTTPException(422, "Empty message")
    if db.one("select count(*) n from messages where conversation_id=%s and sender='customer' and at > now() - interval '1 hour'", c["id"])["n"] > 80:
        raise HTTPException(429, "Too many messages, please try later")
    handle_patiently(c["id"], b.text)
    return {"ok": True}


@app.post("/api/call/{token}/{step}")
def call(token: str, step: str, b: Text):
    """The phone page: pick up, say something, hang up."""
    c = by_token(token)
    if c["stage"] not in agent.LIVE_STAGES and step != "end":
        raise HTTPException(409, "This call is over")
    if step == "say":
        for _ in range(200):
            try:
                return voice.answer(c["id"], b.text, b.via)
            except agent.Busy:
                time.sleep(0.5)
        raise HTTPException(409, "Still handling the last thing you said")
    if step not in ("answer", "end"):
        raise HTTPException(404)
    t = ops.leased(c["id"])
    return voice.opening(t) if step == "answer" else voice.hang_up(t) or {"end": True}


# --------------------------------------------------------------------------
# Webhook and scheduler
# --------------------------------------------------------------------------
@app.post("/api/webhooks/tms/{secret}")
async def webhook(secret: str, request: Request):
    """A hint that something new failed. We re-read the NDR from the TMS instead of trusting the caller."""
    if not hmac.compare_digest(secret.encode(), db.cron_secret().encode()):
        raise HTTPException(401)
    try:
        body = await request.json()
        awb = str((body.get("data") or body.get("ndr") or body)["awb"])[:60]
    except (ValueError, AttributeError, TypeError, KeyError):
        raise HTTPException(422, "Expected JSON with an awb") from None
    return await run_in_threadpool(webhook_ndr, awb)        # the TMS can be slow; do not hold up other requests


def webhook_ndr(awb):
    tenant = ingest.main_tenant()
    client = TmsClient(db.one("select api_key from tenants where id=%s", tenant)["api_key"], background=True, deadline_s=20)
    n = client.ndr_for(awb)
    return {"new": bool(n) and ingest.save_ndr(tenant, n)}


@app.post("/api/jobs/tick")
def run_tick(request: Request):
    given = request.headers.get("authorization", "")
    if not hmac.compare_digest(given.encode(), f"Bearer {db.cron_secret()}".encode()):
        raise HTTPException(401)
    return jobs.tick()


# --------------------------------------------------------------------------
# Ops console
# --------------------------------------------------------------------------
def desk(ops_key: str = Cookie(default="")):
    if not hmac.compare_digest(ops_key.encode(), config.OPS_PASSCODE.encode()):
        raise HTTPException(401, "Enter the ops passcode")


class Login(BaseModel):
    passcode: str


@app.post("/api/ops/login")
def login(b: Login, response: Response):
    if not hmac.compare_digest(b.passcode.encode(), config.OPS_PASSCODE.encode()):
        raise HTTPException(401, "Wrong passcode")
    response.set_cookie("ops_key", b.passcode, httponly=True, samesite="strict", secure=True, max_age=7 * 86400)
    return {"ok": True}


app.include_router(ops.router, dependencies=[Depends(desk)])

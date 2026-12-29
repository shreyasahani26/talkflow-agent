"""VoxDesk API and dashboard server."""
import asyncio
import hmac
import os
import time
import uuid
from collections import Counter, defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import agent, db, llm, telephony

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
STATIC = ROOT / "static"
watchers: dict[WebSocket, bool] = {}          # socket -> is admin
hits: dict[str, deque] = defaultdict(deque)   # ip -> request times
locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init()
    yield


app = FastAPI(title="VoxDesk", version="1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


class StartCall(BaseModel):
    script_id: str
    voice: Literal["female", "male"] = "female"


class Say(BaseModel):
    text: str = Field(min_length=1, max_length=300)


class Dial(BaseModel):
    script_id: str
    to: str
    consent: bool
    voice: Literal["female", "male"] = "female"


def is_admin(token: str | None) -> bool:
    secret = os.getenv("ADMIN_TOKEN", "")
    return bool(secret and token) and hmac.compare_digest(token.encode(), secret.encode())


def throttle(request: Request) -> None:
    ip = (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "?")).split(",")[-1].strip()
    q, now = hits[ip], time.time()
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= 60:
        raise HTTPException(429, "Too many requests. Wait a minute and try again.")
    q.append(now)


async def broadcast(call_id: str, channel: str) -> None:
    for ws, admin in list(watchers.items()):
        if channel != "browser" and not admin:
            continue
        try:
            await ws.send_json({"type": "call", "id": call_id, "channel": channel})
        except (RuntimeError, WebSocketDisconnect):
            watchers.pop(ws, None)


async def turn(call_id: str, text: str) -> dict:
    """One caller turn, shared by the browser simulator and the phone webhook."""
    async with locks[call_id]:
        call = db.get(call_id)
        if not call:
            raise HTTPException(404, "Call not found. Start a new call.")
        if call["ended"]:
            raise HTTPException(409, "This call has ended. Start a new one.")
        state = {k: v for k, v in call.items() if k not in ("id", "channel", "demo")}
        began = time.perf_counter()
        planned, analysis = agent.respond(state, text)
        reply, engine = await llm.polish(state, planned)
        state["turns"][-1]["text"] = reply
        latency = round((time.perf_counter() - began) * 1000, 1)
        db.save(call_id, state, call["channel"])
    await broadcast(call_id, call["channel"])
    return {"reply": reply, "engine": engine, "latency_ms": latency, **analysis,
            "call": {"id": call_id, **state}}


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/config")
def config():
    return {"gpt": llm.enabled(), "phone": telephony.configured(), "missing": telephony.missing(),
            "stages": agent.STAGES,
            "scripts": list(agent.SCRIPTS.values())}


@app.post("/api/calls")
async def start(body: StartCall, request: Request):
    throttle(request)
    if body.script_id not in agent.SCRIPTS:
        raise HTTPException(404, "Unknown script.")
    call_id, state = uuid.uuid4().hex, agent.new_state(body.script_id, body.voice)
    db.save(call_id, state)
    await broadcast(call_id, "browser")
    return {"id": call_id, **state}


@app.post("/api/calls/{call_id}/say")
async def say(call_id: str, body: Say, request: Request):
    throttle(request)
    call = db.get(call_id)
    if call and call["channel"] == "phone":
        raise HTTPException(403, "Phone calls can only be driven by the phone line.")
    if call and call["channel"] == "link" and not call.get("answered"):
        raise HTTPException(409, "Accept the call first.")
    return await turn(call_id, body.text.strip())


@app.post("/api/calls/{call_id}/end")
async def end(call_id: str):
    call = db.get(call_id)
    if not call or call["channel"] == "phone":
        raise HTTPException(404, "Call not found.")
    if not call["ended"]:
        state = {k: v for k, v in call.items() if k not in ("id", "channel", "demo")}
        state.update(ended=True, outcome="hung up" if state.get("answered", True) else "declined")
        db.save(call_id, state, call["channel"])
        await broadcast(call_id, call["channel"])
    return db.get(call_id)


def link_call(call_id: str) -> dict:
    call = db.get(call_id)
    if not call or call["channel"] != "link":
        raise HTTPException(404, "This call link is not valid any more. Ask the sender for a new one.")
    if not call.get("answered") and time.time() - call["started"] > 86400:
        raise HTTPException(410, "This call link has expired. Ask the sender for a new one.")
    return call


@app.post("/api/invites")
async def invite(body: StartCall, request: Request):
    throttle(request)
    if body.script_id not in agent.SCRIPTS:
        raise HTTPException(404, "Unknown script.")
    call_id, state = uuid.uuid4().hex, agent.new_state(body.script_id, body.voice)
    state.update(answered=False, outcome="ringing")
    db.save(call_id, state, "link")
    return {"id": call_id}


@app.get("/api/invites/{call_id}")
def invite_state(call_id: str):
    call = link_call(call_id)
    return {**call, "company": agent.SCRIPTS[call["script_id"]]["company"]}


@app.post("/api/invites/{call_id}/answer")
async def answer(call_id: str, request: Request):
    throttle(request)
    call = link_call(call_id)
    if call["ended"]:
        raise HTTPException(409, "This call has already ended.")
    if not call.get("answered"):
        state = {k: v for k, v in call.items() if k not in ("id", "channel", "demo")}
        state.update(answered=True, outcome="in progress")
        db.save(call_id, state, "link")
        await broadcast(call_id, "link")
    return {"ok": True}


@app.get("/c/{call_id}")
def call_page(call_id: str):
    return FileResponse(STATIC / "call.html")


@app.get("/api/calls")
def calls(x_admin_token: str | None = Header(None)):
    return db.recent(is_admin(x_admin_token))


@app.get("/api/analytics")
def analytics(x_admin_token: str | None = Header(None)):
    rows = db.recent(is_admin(x_admin_token), limit=1000)
    done = [c for c in rows if c["ended"]]
    days = [time.strftime("%a", time.localtime(time.time() - i * 86400)) for i in range(6, -1, -1)]
    volume = Counter(time.strftime("%a", time.localtime(c["started"]))
                     for c in rows if time.time() - c["started"] < 7 * 86400)
    per_script = {}
    for sid, s in agent.SCRIPTS.items():
        mine = [c for c in done if c["script_id"] == sid]
        per_script[s["name"]] = round(100 * sum(c["outcome"] == "goal reached" for c in mine) / len(mine)) if mine else 0
    return {
        "total": len(rows), "sample": sum(c["demo"] for c in rows),
        "success_rate": round(100 * sum(c["outcome"] == "goal reached" for c in done) / len(done)) if done else 0,
        "avg_score": round(sum(c["score"] for c in rows) / len(rows)) if rows else 0,
        "objections": sum(len(c["objections"]) for c in rows),
        "objection_types": Counter(o for c in rows for o in c["objections"]),
        "outcomes": Counter(c["outcome"] for c in done),
        "volume": [{"day": d, "calls": volume[d]} for d in days],
        "scripts": per_script,
    }


@app.post("/api/phone/dial")
async def phone_dial(body: Dial, request: Request, x_admin_token: str | None = Header(None)):
    throttle(request)
    if not telephony.configured():
        raise HTTPException(503, "Phone calling isn't set up. Add the Twilio settings listed in README.md.")
    if not is_admin(x_admin_token):
        raise HTTPException(401, "Wrong admin token.")
    if body.script_id not in agent.SCRIPTS:
        raise HTTPException(404, "Unknown script.")
    if not body.consent:
        raise HTTPException(400, "Confirm that this person agreed to receive an AI call.")
    number = "".join(c for c in body.to if c not in " -()")
    if not telephony.valid_number(number):
        raise HTTPException(400, "Enter the number with + and country code, such as +91XXXXXXXXXX.")
    if not telephony.may_call(number):
        raise HTTPException(400, "This number isn't in ALLOWED_NUMBERS. Add it, or set ALLOWED_NUMBERS=*")
    if db.phone_calls_today() >= int(os.getenv("DIAL_DAILY_LIMIT", "20")):
        raise HTTPException(429, "Daily phone call limit reached.")
    if db.is_dnc(number):
        raise HTTPException(403, "This number asked not to be called.")
    call_id, state = uuid.uuid4().hex, agent.new_state(body.script_id, body.voice)
    state["number"] = number
    db.save(call_id, state, "phone")
    try:
        await telephony.dial(number, call_id)
    except (httpx.HTTPError, ValueError) as exc:
        state.update(ended=True, outcome="failed")
        db.save(call_id, state, "phone")
        raise HTTPException(502, f"Twilio could not place the call: {exc}") from exc
    return {"id": call_id}


async def twilio_form(request: Request) -> dict[str, str]:
    token = os.getenv("TWILIO_AUTH_TOKEN")
    if not token or not telephony.public_url():
        raise HTTPException(503, "Twilio is not configured.")
    params = {k: str(v) for k, v in (await request.form()).items()}
    url = telephony.public_url() + request.url.path + (f"?{request.url.query}" if request.url.query else "")
    expected = telephony.signature(url, params, token)
    if not hmac.compare_digest(expected.encode(), request.headers.get("x-twilio-signature", "").encode()):
        raise HTTPException(403, "Bad signature.")
    return params


def xml(body: str) -> Response:
    return Response(body, media_type="application/xml")


@app.post("/twilio/voice")
async def voice(call_id: str, request: Request):
    await twilio_form(request)
    call = db.get(call_id)
    if not call:
        raise HTTPException(404)
    return xml(telephony.twiml(call["turns"][-1]["text"], call_id, call["ended"], call.get("voice", "female")))


@app.post("/twilio/gather")
async def gather(call_id: str, request: Request):
    params = await twilio_form(request)
    call = db.get(call_id)
    if not call or call["ended"]:
        return xml(telephony.twiml("Goodbye.", call_id, True))
    voice_name = call.get("voice", "female")
    heard = params.get("SpeechResult", "").strip()[:300]
    if not heard:
        return xml(telephony.twiml("Sorry, I didn't catch that. Could you say it again?", call_id, False, voice_name))
    result = await turn(call_id, heard)
    if result["intent"] == "opt_out":
        db.add_dnc(call["number"])
    return xml(telephony.twiml(result["reply"], call_id, result["call"]["ended"], voice_name))


@app.post("/twilio/status")
async def status(call_id: str, request: Request):
    params = await twilio_form(request)
    call = db.get(call_id)
    if call and not call["ended"]:
        result = params.get("CallStatus", "failed")
        state = {k: v for k, v in call.items() if k not in ("id", "channel", "demo")}
        state.update(ended=True, outcome="hung up" if result == "completed" else result)
        db.save(call_id, state, "phone")
        await broadcast(call_id, "phone")
    return Response(status_code=204)


@app.websocket("/ws")
async def live(ws: WebSocket):
    await ws.accept()
    watchers[ws] = False
    try:
        while True:
            watchers[ws] = is_admin(await ws.receive_text())
    except WebSocketDisconnect:
        watchers.pop(ws, None)

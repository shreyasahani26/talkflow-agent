"""Conversation state machine: decides what the agent says and where the call goes."""
import json
import re
import time
from pathlib import Path

from .nlu import model, sentiment

SCRIPTS = {s["id"]: s for s in json.loads(
    (Path(__file__).resolve().parent.parent / "data" / "scripts.json").read_text(encoding="utf-8"))}
VOICES = {"female": "Asha", "male": "Arjun"}
STAGES = ["opening", "discovery", "pitch", "close"]
OBJECTIONS = {"price", "busy", "not_interested", "competitor"}
SCORE = {"affirm": 14, "detail": 6, "info": 4, "email": 6, "price": 2, "competitor": -6,
         "busy": -8, "deny": -12, "not_interested": -20, "opt_out": -50}


def new_state(script_id: str, voice: str = "female") -> dict:
    s = SCRIPTS[script_id]
    name = VOICES[voice]
    return {"voice": voice, "agent": name, "script_id": script_id, "stage": "opening", "score": 40, "outcome": "in progress",
            "ended": False, "pushbacks": 0, "objections": [], "started": time.time(),
            "turns": [{"who": "agent", "text": s["opening"].replace(s["agent"], name)}]}


def respond(state: dict, text: str) -> tuple[str, dict]:
    """Advance the call by one caller turn. Returns (reply, analysis) and mutates state."""
    s = SCRIPTS[state["script_id"]]
    intent, confidence = model.predict(text)
    mood = sentiment(text)
    stage = state["stage"]
    state["turns"].append({"who": "caller", "text": text, "intent": intent, "sentiment": mood})
    state["score"] = max(0, min(100, state["score"] + SCORE.get(intent, 0)))
    if intent in OBJECTIONS | {"deny"}:
        state["objections"].append(intent)

    def current_question() -> str:
        line = s[stage]  # repeat only the question, not the whole line
        return re.split(r"(?<=[.!?]) ", line)[-1]

    def finish(outcome: str, line: str) -> str:
        state["outcome"], state["ended"] = outcome, True
        return line

    if intent == "opt_out":
        reply = finish("opted out", "Understood. I've marked you as do not call. Sorry for the bother, goodbye.")
    elif intent == "human":
        reply = finish("handoff", "Of course. I'll ask a team member to call you back. Thank you!")
    elif intent == "goodbye":
        reply = finish("ended by caller", "Thanks for your time. Goodbye!")
    elif intent == "robot":
        reply = f"Yes, I'm an AI assistant for {s['company']}, not a person. {current_question()}"
    elif intent == "busy":
        reply = finish("callback", "No problem at all. I'll note that you'd like a call back later. Take care!")
    elif intent in {"price", "competitor", "info", "email"}:
        reply = f"{s[intent]} {current_question()}"
    elif intent in {"not_interested", "deny"}:
        state["pushbacks"] += 1
        if state["pushbacks"] >= 2 or stage == "close":
            reply = finish("not interested", "That's completely fine. Thank you for your time, goodbye.")
        else:
            reply = f"I understand. Just so you know, {s['info'][0].lower()}{s['info'][1:]} Would it be okay if I asked one thing? {s['discovery']}"
            state["stage"] = "discovery"
    elif stage == "close":
        if intent == "affirm":
            state["score"] = max(state["score"], 85)
            reply = finish("goal reached", s["success"])
        else:
            reply = f"Thanks for sharing. {s['close']}"
    else:
        state["stage"] = STAGES[STAGES.index(stage) + 1]
        reply = s[state["stage"]]

    state["turns"].append({"who": "agent", "text": reply})
    return reply, {"intent": intent, "confidence": confidence, "sentiment": mood}

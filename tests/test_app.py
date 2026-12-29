import os

import pytest
from fastapi.testclient import TestClient

from app import agent, telephony
from app.main import app
from app.nlu import model


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "t.db"))
    for key in ("OPENAI_API_KEY", "TWILIO_AUTH_TOKEN", "ADMIN_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    with TestClient(app) as c:
        yield c


def test_five_scripts():
    assert len(agent.SCRIPTS) == 5


def test_every_script_discloses_ai():
    assert all("AI assistant" in s["opening"] for s in agent.SCRIPTS.values())


@pytest.mark.parametrize("script", list(agent.SCRIPTS))
def test_happy_path(script):
    state = agent.new_state(script)
    for line in ("yes", "we have a team of five", "sounds useful", "yes please"):
        agent.respond(state, line)
    assert state["outcome"] == "goal reached"


@pytest.mark.parametrize("line", ["stop calling me", "please don't call again", "remove my number"])
def test_opt_out_ends_call(line):
    state = agent.new_state("saas")
    agent.respond(state, line)
    assert state["ended"] and state["outcome"] == "opted out"


def test_admits_being_ai():
    state = agent.new_state("saas")
    reply, _ = agent.respond(state, "are you a real person?")
    assert "not a person" in reply


def test_objection_keeps_call_open():
    state = agent.new_state("saas")
    agent.respond(state, "how much does it cost")
    assert not state["ended"] and state["objections"] == ["price"]


def test_objection_reply_does_not_repeat_pitch():
    state = agent.new_state("saas")
    for line in ("yes", "we use excel sheets"):
        agent.respond(state, line)
    reply, _ = agent.respond(state, "how much does it cost")
    assert reply.endswith("Does that sound useful?") and "one screen" not in reply


def test_excellent_means_yes():
    assert model.predict("excellent")[0] == "affirm"


@pytest.mark.parametrize("line", ["yeah I do have a great moment can we talk", "yes go ahead we have time"])
def test_long_yes_is_yes(line):
    assert model.predict(line)[0] == "affirm"


def test_yes_followed_by_objection_is_not_yes():
    assert model.predict("yes but how much does it cost")[0] == "price"


def test_unanswered_call_is_closed(client, monkeypatch):
    from app import db
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "secret")
    monkeypatch.setenv("PUBLIC_URL", "https://example.test")
    db.save("p1", agent.new_state("saas"), "phone")
    form = {"CallStatus": "no-answer"}
    sig = telephony.signature("https://example.test/twilio/status?call_id=p1", form, "secret")
    r = client.post("/twilio/status?call_id=p1", data=form, headers={"X-Twilio-Signature": sig})
    assert r.status_code == 204 and db.get("p1")["outcome"] == "no-answer"


def test_unknown_words_are_detail():
    assert model.predict("zxqv blorp")[0] == "detail"


def test_api_flow(client):
    call = client.post("/api/calls", json={"script_id": "saas"}).json()
    r = client.post(f"/api/calls/{call['id']}/say", json={"text": "yes"})
    assert r.status_code == 200 and r.json()["call"]["stage"] == "discovery"
    assert client.post(f"/api/calls/{call['id']}/end").json()["outcome"] == "hung up"
    assert client.post(f"/api/calls/{call['id']}/say", json={"text": "yes"}).status_code == 409
    assert client.get("/api/analytics").json()["total"] == 1  # no sample data by default


def test_dial_is_locked_without_setup(client):
    body = {"script_id": "saas", "to": "+919999999999", "consent": True}
    assert client.post("/api/phone/dial", json=body).status_code == 503


def test_unsigned_webhook_rejected(client, monkeypatch):
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "secret")
    monkeypatch.setenv("PUBLIC_URL", "https://example.test")
    assert client.post("/twilio/voice?call_id=x", data={"a": "b"}).status_code == 403


def test_twiml_escapes_text():
    assert "<b>" not in telephony.twiml("<b>", "x", True)


def test_male_voice_changes_name_and_phone_voice():
    state = agent.new_state("saas", "male")
    assert "Arjun" in state["turns"][0]["text"]
    assert "Neural2-B" in telephony.twiml("hi", "x", False, "male")


def test_star_allows_any_number(monkeypatch):
    monkeypatch.setenv("ALLOWED_NUMBERS", "*")
    assert telephony.may_call("+919999999999")


def test_dial_checks_consent_and_passes_voice(client, monkeypatch):
    for key, value in {"TWILIO_ACCOUNT_SID": "AC1", "TWILIO_AUTH_TOKEN": "t", "TWILIO_FROM_NUMBER": "+15550000000",
                       "ADMIN_TOKEN": "adm", "ALLOWED_NUMBERS": "*", "PUBLIC_URL": "https://example.test"}.items():
        monkeypatch.setenv(key, value)
    dialled = []

    async def fake_dial(number, call_id):
        dialled.append(number)

    monkeypatch.setattr(telephony, "dial", fake_dial)
    head, body = {"X-Admin-Token": "adm"}, {"script_id": "saas", "to": "+91 99999 99999", "consent": False, "voice": "male"}
    assert client.post("/api/phone/dial", json=body, headers=head).status_code == 400
    r = client.post("/api/phone/dial", json={**body, "consent": True}, headers=head)
    assert r.status_code == 200 and dialled == ["+919999999999"]


def test_link_call_needs_accept_and_stays_private(client):
    call_id = client.post("/api/invites", json={"script_id": "clinic", "voice": "male"}).json()["id"]
    assert client.post(f"/api/calls/{call_id}/say", json={"text": "yes"}).status_code == 409
    assert client.post(f"/api/invites/{call_id}/answer", json={}).status_code == 200
    assert client.post(f"/api/calls/{call_id}/say", json={"text": "yes"}).status_code == 200
    assert client.get("/api/calls").json() == []  # not listed publicly
    assert client.get(f"/c/{call_id}").status_code == 200


def test_declined_link_call(client):
    call_id = client.post("/api/invites", json={"script_id": "saas"}).json()["id"]
    assert client.post(f"/api/calls/{call_id}/end").json()["outcome"] == "declined"


def test_bad_link(client):
    assert client.get("/api/invites/nope").status_code == 404

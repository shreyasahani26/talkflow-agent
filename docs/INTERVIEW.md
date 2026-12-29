# Interview notes

## What is it?
A full-stack conversational AI web app: a voice agent for sales, reminder and follow-up calls, with a live dashboard.

## Languages and tools
- Python 3.14: backend (FastAPI, Uvicorn, httpx), agent logic, intent classifier
- JavaScript, HTML, CSS: dashboard, with no frontend framework
- SQL (SQLite): call storage
- Browser Web Speech API: speech to text and text to speech
- Optional: OpenAI API (rewording), Twilio (phone calls)
- pytest and GitHub Actions for tests, Render for hosting

## How one turn works
1. The browser turns speech into text and sends it to `POST /api/calls/{id}/say`.
2. `nlu.py` finds the intent: rules for critical phrases, Naive Bayes for the rest.
3. `agent.py` picks the reply and the next stage, and updates the lead score.
4. `llm.py` optionally rewords it with GPT, falling back to the script on failure.
5. `db.py` saves it, a WebSocket tells the dashboard, and the browser speaks the reply.

## Likely questions
- **Why not let GPT run the whole call?** A state machine is predictable and testable.
- **Did you train a model?** Only a small Naive Bayes intent classifier. The five scripts are not training data.
- **How accurate is it?** Run `python eval.py`. The test set is 28 phrases, so it is a rough check only.
- **Weaknesses?** English only, simple keyword sentiment, no audio streaming, SQLite on one server.
- **How would you scale it?** Postgres, Redis, several stateless workers, streaming speech.
- **Abuse prevention?** Admin token, number allow-list, do-not-call table, signed webhooks, rate limit.
- **Did you use AI tools?** Say yes if asked, and explain what you understand and changed.

## Free link calls
The sender creates a one-off link. The invited person must accept before the agent continues. Speech is turned into text in their browser, sent over HTTPS, and the sender's page polls for new turns. It is not WebRTC and does not use the phone network.

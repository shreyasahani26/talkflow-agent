**Live demo:** https://talkflow-agent.onrender.com

The free server sleeps when idle, so the first load can take about a minute.
# VoxDesk: AI calling agent

A voice agent that runs sales, reminder and follow-up calls, handles objections, and shows the call live on a dashboard.

![Dashboard](docs/dashboard.png)

## Features
- Free internet calls: send a link, the other person accepts and talks to the agent from any country
- Talk to the agent in the browser (speech in and out, Chrome or Edge), no API keys needed
- Intent classifier written from scratch (Naive Bayes) plus hard rules for opt-out, "are you a robot?" and "give me a human"
- Call state machine: opening, discovery, pitch, close
- Optional GPT rewording with timeout, daily limit and fallback to the script
- Optional real phone calls through Twilio
- Live lead score, caller mood, analytics and call history
- Safety: says it is an AI, honours do-not-call, signed webhooks, number allow-list, admin token, rate limit

## How it works
    Browser mic or Twilio  ->  FastAPI  ->  intent + sentiment  ->  state machine  ->  (GPT rewording)  ->  voice
                                              |
                                           SQLite  ->  dashboard (WebSocket updates)

The five scripts in `data/scripts.json` are not used to train a model. They drive the state machine.
The classifier learns from the short phrase list in `data/intents.json`.

## Run on Windows with VS Code
1. Install Python 3.14 from python.org (keep the "py launcher" option on) and VS Code.
2. Unzip, then in VS Code choose File > Open Folder > `voxdesk`.
3. Open a terminal (Ctrl+`) and run `.\setup.bat`
4. Run `.\run.bat` and open http://127.0.0.1:8000 (or press F5 after installing the recommended extensions).

Tests: `.venv\Scripts\python -m pytest`  Accuracy check: `.venv\Scripts\python eval.py`

## Push to GitHub
Create an empty repository on github.com (no README), then in the project folder:

    git init
    git add .
    git commit -m "VoxDesk AI calling agent"
    git branch -M main
    git remote add origin https://github.com/YOUR_NAME/voxdesk.git
    git push -u origin main

Check that `.env` is not listed on GitHub. It holds your keys.

## Deploy on Render
1. Sign in at render.com with GitHub.
2. New > Blueprint > pick your repository. Render reads `render.yaml`.
3. Enter `OPENAI_API_KEY`, or leave it blank for scripted replies.
4. Open the `onrender.com` address it gives you, and add that link to this README and your resume.

On the free plan the service sleeps when idle (first load is slow) and saved calls are lost on restart.
Open the site a minute before showing it to anyone.

## Real phone calls (optional)
1. Create a Twilio account and get a voice number. Upgrade it: trial accounts can't run this.
2. In Render > Environment, add `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER`, `ALLOWED_NUMBERS`.
3. Copy `ADMIN_TOKEN` from the same page and use it in the dashboard's Phone tab.

Only call people who agreed to it. Commercial calling is regulated (in India by TRAI), so check the rules before using this beyond your own test numbers.

> Phone calls need an upgraded (paid) Twilio account. Trial accounts cannot point calls at your own server.
> For India, Twilio places calls only from international numbers, and the person must have consented.

## Voices and hands-free
Pick the female (Asha) or male (Arjun) agent on the Live call tab. Turn on Hands-free to talk back and forth without clicking.
Browser voices depend on your computer. Phone calls use neural voices through Twilio.

## Calling any number
Set `ALLOWED_NUMBERS=*`. The admin token, consent tick, do-not-call list and `DIAL_DAILY_LIMIT` still apply.

## Free calls by link
1. Deploy to Render (the link must be https and public).
2. Open your onrender.com address, choose **Free call link**, create a link and send it.
3. The other person opens it in Chrome, taps **Accept**, allows the microphone and talks.

This is an internet call, not a phone-network call: they need internet and must open the link.
Only send links to people who expect them. Link calls are left out of the public history.

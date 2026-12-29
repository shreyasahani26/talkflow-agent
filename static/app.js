const $ = id => document.getElementById(id);
const el = (tag, text, cls) => { const e = document.createElement(tag); if (text != null) e.textContent = text; if (cls) e.className = cls; return e; };
const nice = s => String(s).replaceAll('_', ' ');
let gender = 'female', allRows = [], cfg, call = null, busy = false, speaking = false, listening = false, moods = [], started = 0, ticker, ws;

async function api(path, body, headers = {}) {
  const res = await fetch(path, body === undefined ? { headers } :
    { method: 'POST', headers: { 'Content-Type': 'application/json', ...headers }, body: JSON.stringify(body) });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Request failed. Check your input and try again.');
  return data;
}
const adminHeaders = () => $('token').value ? { 'X-Admin-Token': $('token').value } : {};
const script = () => cfg.scripts.find(s => s.id === $('script').value);

/* ---------- voice: browser speech synthesis and recognition ---------- */
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let rec = null;
function speak(text) {
  if (!window.speechSynthesis) return Promise.resolve();
  speechSynthesis.cancel();
  return new Promise(done => {
    const u = new SpeechSynthesisUtterance(text);
    const chosen = speechSynthesis.getVoices().find(v => v.name === $('voice').value);
    u.voice = chosen || null;
    u.rate = 1;
    u.pitch = chosen && genderOf(chosen) === gender ? 1 : gender === 'male' ? 0.75 : 1.15;
    const finish = () => { clearTimeout(guard); speaking = false; setState(call && !call.ended ? 'Your turn.' : 'Call ended.'); done(); if ($('handsfree').checked) listen(); };
    const guard = setTimeout(finish, 3000 + text.length * 90); // some browsers never fire onend
    u.onend = finish;
    u.onerror = e => { if (e.error !== 'interrupted' && e.error !== 'canceled') finish(); else clearTimeout(guard); };
    speaking = true; setState('Agent is speaking.'); speechSynthesis.speak(u);
  });
}
function listen() {
  if (!Recognition || listening || busy || !call || call.ended) return;
  speechSynthesis?.cancel(); speaking = false; // barge-in: the customer interrupts
  rec = new Recognition(); rec.lang = 'en-IN'; rec.interimResults = false;
  rec.onstart = () => { listening = true; $('mic').classList.add('listening'); $('mic').textContent = 'Listening'; setState('Listening to you.'); };
  rec.onresult = e => send(e.results[0][0].transcript);
  rec.onerror = e => setState(e.error === 'not-allowed' ? 'Microphone blocked. Allow it in the address bar, or type instead.' : 'Nothing heard. Try again or type.');
  rec.onend = () => { listening = false; $('mic').classList.remove('listening'); $('mic').textContent = 'Speak'; };
  rec.start();
}
$('mic').onclick = () => listening ? rec.stop() : listen();
const setState = t => $('voicestate').textContent = t;

const genderOf = v => /female|heera|neerja|zira|swara|samantha|susan|hazel|kalpana|aria|jenny|sonia/i.test(v.name) ? 'female'
  : /male|ravi|prabhat|david|mark|george|daniel|hemant|madhur|guy|ryan/i.test(v.name) ? 'male' : '';
function fillVoices() {
  if (!window.speechSynthesis) return;
  const list = speechSynthesis.getVoices().filter(v => v.lang.startsWith('en'));
  // best first: matching gender, then natural-sounding, then Indian English
  const rank = v => (genderOf(v) === gender ? 4 : 0) + (/natural|neural|online/i.test(v.name) ? 2 : 0) + (v.lang === 'en-IN' ? 1 : 0);
  list.sort((a, b) => rank(b) - rank(a));
  $('voice').replaceChildren(...list.map(v => new Option(v.name.replace(/^Microsoft |\s*-\s*English.*$/g, ''), v.name)));
  if (!list.length) $('voice').append(new Option('Default', ''));
}

/* ---------- waveform ---------- */
function draw(t) {
  const c = $('wave'), dpr = devicePixelRatio || 1, w = c.clientWidth, h = c.clientHeight;
  if (w) {
    if (c.width !== Math.round(w * dpr)) { c.width = Math.round(w * dpr); c.height = Math.round(h * dpr); }
    const g = c.getContext('2d'); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h);
    const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
    $('orb').className = speaking ? 'talking' : listening ? 'hearing' : '';
    const amp = speaking || listening ? 1 : 0.07, time = still ? 0 : t / 180;
    g.fillStyle = listening ? '#62d6c8' : '#ffb547';
    for (let x = 0, i = 0; x < w; x += 7, i++) {
      const env = Math.sin(Math.PI * x / w);
      const n = Math.abs(Math.sin(i * .55 + time) * Math.sin(i * .21 - time * .7) + .35 * Math.sin(i * 1.7 + time * 1.9));
      const bar = 3 + n * env * amp * (h - 16);
      g.fillRect(x, (h - bar) / 2, 3, bar);
    }
  }
  requestAnimationFrame(draw);
}

/* ---------- call console ---------- */
function bubble(turn) {
  const m = el('div', turn.text, 'msg ' + turn.who);
  if (turn.intent) m.append(el('small', nice(turn.intent)));
  return m;
}
function render() {
  const s = script();
  const name = call?.agent || (gender === 'male' ? 'Arjun' : 'Asha');
  $('who').textContent = call ? `${name} from ${s.company}` : 'Ready to call';
  $('orb').textContent = name[0];
  $('goal').textContent = 'Goal: ' + s.goal.toLowerCase();
  const at = call ? cfg.stages.indexOf(call.stage) : -1;
  $('pipeline').replaceChildren(...cfg.stages.map((n, i) => el('li', n, call?.outcome === 'goal reached' || i < at ? 'done' : i === at ? 'now' : '')));
  const had = $('transcript').childElementCount;
  $('transcript').replaceChildren(...(call?.turns || []).map((t, i) => { const m = bubble(t); if (i >= had) m.classList.add('new'); return m; }));
  $('transcript').scrollTop = $('transcript').scrollHeight;
  const score = call ? call.score : 0;
  $('score').textContent = call ? score : '--'; $('arc').style.strokeDasharray = `${score} 100`;
  $('outcome').textContent = call ? call.outcome : 'Not started';
  $('objections').replaceChildren(...(call?.objections.length ? call.objections : ['none yet']).map(o => el('li', nice(o))));
  const live = !!call && !call.ended;
  ['say', 'send'].forEach(i => $(i).disabled = !live);
  $('mic').disabled = !live || !Recognition;
  $('script').disabled = live;
  $('start').textContent = live ? 'End call' : 'Start call'; $('start').classList.toggle('end', live);
  if (!live) clearInterval(ticker);
  document.querySelectorAll('[data-voice]').forEach(b => b.disabled = live);
  summarise();
  drawMood();
}
const NEXT = { 'goal reached': 'Send a confirmation message.', callback: 'Schedule the call back.', handoff: 'Assign to a team member.',
  'opted out': 'Keep this contact off future lists.', 'not interested': 'Close the lead.', 'hung up': 'Review where the call stopped.', 'ended by caller': 'Review and follow up if useful.' };
function summarise() {
  const box = $('summary'); box.hidden = !call?.ended;
  if (box.hidden) return;
  const replies = call.turns.filter(t => t.who === 'caller').length;
  const save = el('button', 'Download transcript'); save.type = 'button';
  save.onclick = () => download('transcript.txt', call.turns.map(t => `${t.who === 'agent' ? call.agent : 'Customer'}: ${t.text}`).join('\n'));
  box.replaceChildren(el('h2', 'Call summary: ' + call.outcome), el('p', `${replies} customer replies, lead score ${call.score}, ${call.objections.length} objections.`),
    el('p', 'Next step: ' + (NEXT[call.outcome] || 'Review the transcript.')), save);
}
function download(name, text) {
  const a = el('a'); a.href = URL.createObjectURL(new Blob([text], { type: 'text/plain' })); a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function drawMood() {
  const pts = moods.map((m, i) => [moods.length === 1 ? 120 : 8 + i * 224 / (moods.length - 1), 35 - m * 28]);
  $('mood').innerHTML = '<line x1="0" y1="35" x2="240" y2="35" stroke="#23505c"/>' +
    (pts.length ? `<polyline points="${pts.join(' ')}" fill="none" stroke="#62d6c8" stroke-width="2" vector-effect="non-scaling-stroke"/>` +
      pts.map(p => `<circle cx="${p[0]}" cy="${p[1]}" r="3.5" fill="#62d6c8"/>`).join('') : '');
}
async function startCall() {
  call = await api('/api/calls', { script_id: $('script').value, voice: gender });
  moods = []; ['intent', 'conf', 'latency'].forEach(i => $(i).textContent = 'None yet');
  started = Date.now(); clearInterval(ticker); $('timer').textContent = '00:00';
  ticker = setInterval(() => { const s = Math.floor((Date.now() - started) / 1000); $('timer').textContent = `${String(s / 60 | 0).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`; }, 500);
  render(); speak(call.turns[0].text);
}
async function send(text) {
  text = text.trim();
  if (!text || !call || call.ended || busy) return;
  busy = true; speechSynthesis?.cancel(); speaking = false; setState('Thinking.');
  call.turns.push({ who: 'caller', text }); render(); $('say').value = '';
  try {
    const r = await api(`/api/calls/${call.id}/say`, { text });
    await new Promise(ok => setTimeout(ok, 350)); // a human-like pause before replying
    call = r.call; moods.push(r.sentiment);
    $('intent').textContent = nice(r.intent); $('conf').textContent = r.confidence ? Math.round(r.confidence * 100) + '%' : 'not sure';
    $('latency').textContent = `${r.latency_ms} ms (${r.engine})`;
    render(); speak(r.reply);
  } catch (e) { call.turns.pop(); render(); setState(e.message); }
  busy = false;
}
$('start').onclick = async () => {
  try {
    if (call && !call.ended) { speechSynthesis?.cancel(); speaking = false; rec?.abort(); call = await api(`/api/calls/${call.id}/end`, {}); render(); setState('Call ended.'); }
    else await startCall();
  } catch (e) { setState(e.message); }
};
$('sayform').onsubmit = e => { e.preventDefault(); send($('say').value); };
['Yes, sure', 'How much does it cost?', "I'm busy right now", "I'm not interested", 'We already use another tool', 'Are you a robot?', 'Stop calling me']
  .forEach(t => { const b = el('button', t); b.type = 'button'; b.onclick = () => send(t); $('chips').append(b); });

/* ---------- analytics, history, scripts ---------- */
function countUp(node, value) {
  const end = parseInt(value, 10), tail = String(value).replace(/^\d+/, '');
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const t0 = performance.now();
  const step = t => { const k = Math.min(1, (t - t0) / 800); node.textContent = Math.round(end * (1 - (1 - k) ** 3)) + tail; if (k < 1) requestAnimationFrame(step); };
  node.textContent = '0' + tail; requestAnimationFrame(step);
}
function bars(node, entries, suffix = '') {
  const max = suffix === '%' ? 100 : Math.max(1, ...entries.map(e => e[1]));
  node.replaceChildren(...entries.sort((a, b) => b[1] - a[1]).map(([k, v]) => {
    const d = el('div', null, 'bar'), p = el('p'), track = el('span'), fill = el('i');
    p.append(el('span', nice(k)), el('strong', v + suffix)); fill.style.width = 100 * v / max + '%';
    track.append(fill); d.append(p, track); return d;
  }));
}
async function loadAnalytics() {
  const a = await api('/api/analytics', undefined, adminHeaders());
  $('samplenote').textContent = a.sample ? `Includes ${a.sample} generated sample calls, so the charts have data. Set DEMO_DATA=0 to remove them.` : '';
  $('kpis').replaceChildren(...[[a.total, 'Calls'], [a.success_rate + '%', 'Goal reached'], [a.avg_score, 'Average lead score'], [a.objections, 'Objections met']].map(([v, l]) => {
    const d = el('div'), b = el('b', v); countUp(b, v); d.append(b, el('span', l)); return d;
  }));
  const max = Math.max(1, ...a.volume.map(v => v.calls)), cols = el('div', null, 'cols');
  a.volume.forEach(v => { const d = el('div'), i = el('i'); i.style.height = 80 * v.calls / max + '%'; d.append(el('strong', v.calls), i, el('span', v.day)); cols.append(d); });
  $('volume').replaceChildren(cols);
  bars($('byscript'), Object.entries(a.scripts), '%');
  bars($('outcomes'), Object.entries(a.outcomes));
  bars($('objtypes'), Object.entries(a.objection_types));
}
const scriptName = c => cfg.scripts.find(s => s.id === c.script_id).name;
const whenOf = c => new Date(c.started * 1000).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
const filtered = () => allRows.filter(c => (!$('filter').value || c.outcome === $('filter').value) &&
  c.turns.some(t => t.text.toLowerCase().includes($('search').value.toLowerCase())));
function drawHistory() {
  $('rows').replaceChildren(...filtered().map(c => {
    const tr = el('tr'); tr.tabIndex = 0;
    [whenOf(c), scriptName(c) + (c.demo ? ' (sample)' : c.channel === 'phone' ? ' (phone)' : ''), c.outcome, c.score].forEach(v => tr.append(el('td', v)));
    tr.onclick = () => $('detail').replaceChildren(el('h2', scriptName(c)), ...c.turns.map(bubble));
    tr.onkeydown = e => { if (e.key === 'Enter') tr.onclick(); };
    return tr;
  }));
}
async function loadHistory() {
  allRows = await api('/api/calls', undefined, adminHeaders());
  const chosen = $('filter').value;
  $('filter').replaceChildren(new Option('All outcomes', ''), ...[...new Set(allRows.map(c => c.outcome))].map(o => new Option(o, o)));
  $('filter').value = chosen; drawHistory();
}
$('search').oninput = $('filter').onchange = drawHistory;
$('export').onclick = () => {
  const cell = v => `"${String(v).replace(/^[=+\-@]/, "'$&").replaceAll('"', '""')}"`; // blocks spreadsheet formulas
  download('calls.csv', [['When', 'Script', 'Voice', 'Outcome', 'Score'], ...filtered().map(c => [whenOf(c), scriptName(c), c.voice || 'female', c.outcome, c.score])]
    .map(r => r.map(cell).join(',')).join('\n'));
};
function show(view) {
  document.querySelectorAll('.view').forEach(v => v.hidden = v.id !== view);
  document.querySelectorAll('nav button').forEach(b => b.setAttribute('aria-selected', b.dataset.view === view));
  if (view === 'analytics') loadAnalytics();
  if (view === 'history') loadHistory();
  history.replaceState(null, '', '#' + view);
}
document.querySelectorAll('nav button').forEach(b => b.onclick = () => show(b.dataset.view));

/* ---------- free call links ---------- */
let watching = null, seen = 0;
const MON = { ringing: 'Waiting for them to accept', 'in progress': 'On the call now' };
async function watch() {
  if (!watching) return;
  const id = watching;
  try {
    const c = await api(`/api/invites/${id}`);
    if (id !== watching) return;
    $('monstate').textContent = MON[c.outcome] || `Call finished: ${c.outcome}, lead score ${c.score}`;
    $('radar').className = 'radar ' + (c.ended ? '' : c.answered ? 'live' : 'ringing');
    const turns = c.answered ? c.turns : [];
    if (turns.length !== seen) { seen = turns.length; $('monitor').replaceChildren(...turns.map(bubble)); $('monitor').scrollTop = $('monitor').scrollHeight; }
    if (c.ended) return;
  } catch (e) { $('monstate').textContent = e.message; }
  setTimeout(() => id === watching && watch(), 1500);
}
$('inviteform').onsubmit = async e => {
  e.preventDefault(); $('invmsg').textContent = '';
  try {
    const { id } = await api('/api/invites', { script_id: $('invscript').value, voice: $('invvoice').value });
    const url = `${location.origin}/c/${id}`;
    $('link').value = url; $('share').hidden = false;
    let n = $('wa').value.replace(/\D/g, ''); if (n.length === 10) n = '91' + n;
    const who = cfg.scripts.find(s => s.id === $('invscript').value).company;
    $('whatsapp').href = `https://wa.me/${n}?text=` + encodeURIComponent(`${who}: our AI assistant would like a short internet call with you. Open in Chrome: ${url}`);
    watching = id; seen = -1; $('monitor').replaceChildren(); watch();
  } catch (err) { $('invmsg').textContent = err.message; }
};
$('copy').onclick = async () => {
  try { await navigator.clipboard.writeText($('link').value); $('invmsg').textContent = 'Link copied.'; }
  catch { $('link').select(); $('invmsg').textContent = 'Press Ctrl+C to copy.'; }
};
$('localwarn').hidden = !['localhost', '127.0.0.1'].includes(location.hostname);

/* ---------- phone and live updates ---------- */
function fullNumber() {
  const raw = $('to').value.trim(), code = $('cc').value.slice(1);
  let digits = raw.replace(/\D/g, '');
  if (raw.startsWith('+')) return '+' + digits;
  if (digits.length > 10 && digits.startsWith(code)) digits = digits.slice(code.length);
  return '+' + code + digits;
}
$('dialform').onsubmit = async e => {
  e.preventDefault(); $('dialmsg').textContent = 'Placing call.';
  try {
    ws?.send($('token').value);
    await api('/api/phone/dial', { script_id: $('dialscript').value, to: fullNumber(), voice: $('dialvoice').value, consent: $('consent').checked }, adminHeaders());
    $('dialmsg').textContent = 'Call placed. Follow it under Call history.';
  } catch (err) { $('dialmsg').textContent = err.message; }
};
function connect() {
  ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`);
  ws.onopen = () => { $('socket').classList.add('on'); if ($('token').value) ws.send($('token').value); };
  ws.onmessage = () => { if (!$('history').hidden) loadHistory(); if (!$('analytics').hidden) loadAnalytics(); };
  ws.onclose = () => { $('socket').classList.remove('on'); setTimeout(connect, 3000); };
}
(async () => {
  cfg = await api('/api/config');
  cfg.scripts.forEach(s => ['script', 'dialscript', 'invscript'].forEach(id => $(id).append(new Option(s.name, s.id))));
  $('engine').textContent = cfg.gpt ? 'GPT replies on' : 'Scripted replies';
  $('phonenote').textContent = cfg.phone ? 'Phone calling is ready. Only call people who agreed to it.' : 'Phone calling needs a paid Twilio account. Add the settings marked "missing" (see README.md).';
  ['TWILIO_ACCOUNT_SID', 'TWILIO_AUTH_TOKEN', 'TWILIO_FROM_NUMBER', 'ADMIN_TOKEN', 'ALLOWED_NUMBERS', 'PUBLIC_URL']
    .forEach(k => $('checklist').append(el('li', `${k}: ${cfg.missing.includes(k) ? 'missing' : 'set'}`, cfg.missing.includes(k) ? '' : 'ok')));
  document.querySelectorAll('[data-voice]').forEach(b => b.onclick = () => {
    gender = b.dataset.voice; call = null; moods = []; $('timer').textContent = '00:00';
    document.querySelectorAll('[data-voice]').forEach(x => x.setAttribute('aria-pressed', x === b));
    fillVoices(); render();
  });
  fillVoices(); if (window.speechSynthesis) speechSynthesis.onvoiceschanged = fillVoices;
  cfg.scripts.forEach(s => {
    const d = el('details'); d.append(el('summary', `${s.name}: ${s.company}`));
    ['opening', 'discovery', 'pitch', 'close', 'success', 'price', 'competitor'].forEach(k => { const p = el('p'); p.append(el('b', k + ': '), s[k]); d.append(p); });
    $('scriptlist').append(d);
  });
  if (!Recognition) $('mic').title = 'Speech input needs Chrome or Edge';
  $('script').onchange = () => { call = null; moods = []; $('timer').textContent = '00:00'; render(); };
  render(); connect(); requestAnimationFrame(draw);
  if ($(location.hash.slice(1))?.classList.contains('view')) show(location.hash.slice(1));
})();

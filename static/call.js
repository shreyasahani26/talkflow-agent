const $ = id => document.getElementById(id);
const id = location.pathname.split('/').pop();
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let call, rec, over = false, busy = false, misses = 0;

async function api(path, body) {
  const res = await fetch(path, body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Something went wrong. Try again.');
  return data;
}
const status = t => $('status').textContent = t;
function add(who, text) {
  const d = document.createElement('div'); d.className = `msg ${who} new`; d.textContent = text;
  $('log').append(d); $('log').scrollTop = $('log').scrollHeight;
}
function finish(text) {
  over = true; rec?.abort(); $('ringing').hidden = $('talk').hidden = true; $('radar').className = 'radar'; status(text);
}
function speak(text) {
  const done = () => { if (!over) { status('Your turn. Speak or type.'); listen(); } else status('Call ended.'); };
  if (!window.speechSynthesis) return done();
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  const male = call.voice === 'male';
  const names = male ? /\bmale|ravi|prabhat|david|george/i : /female|heera|neerja|zira|samantha/i;
  const voices = speechSynthesis.getVoices().filter(v => v.lang.startsWith('en'));
  u.voice = voices.find(v => names.test(v.name) && v.lang === 'en-IN') || voices.find(v => names.test(v.name)) || null;
  u.pitch = u.voice ? 1 : male ? 0.75 : 1.1;
  let finished = false;
  const once = () => { if (!finished) { finished = true; done(); } };
  u.onend = once; setTimeout(once, 3000 + text.length * 90); // some phones never fire onend
  status(`${call.agent} is speaking.`); speechSynthesis.speak(u);
}
function listen() {
  if (!Recognition || over || busy) return;
  rec?.abort();
  rec = new Recognition(); rec.lang = 'en-IN';
  rec.onstart = () => { status('Listening.'); $('radar').className = 'radar live'; };
  rec.onresult = e => { misses = 0; send(e.results[0][0].transcript); };
  rec.onerror = e => {
    if (e.error === 'no-speech' && ++misses < 3) return setTimeout(listen, 300);
    if (e.error !== 'aborted') status('Tap Speak to try again, or type your reply.');
  };
  try { rec.start(); } catch { status('Tap Speak, or type your reply.'); }
}
async function send(text) {
  text = text.trim();
  if (!text || busy || over) return;
  busy = true; rec?.abort(); window.speechSynthesis?.cancel(); add('caller', text); $('text').value = ''; status('Thinking.');
  try {
    const r = await api(`/api/calls/${id}/say`, { text });
    add('agent', r.reply); busy = false;
    if (r.call.ended) finish('Call ended.');
    speak(r.reply);
  } catch (e) { busy = false; status(e.message); }
}
$('accept').onclick = async () => {
  $('ringing').hidden = true;
  // phones only allow sound that starts directly from a tap, so speak before waiting on the server
  add('agent', call.turns[0].text); speak(call.turns[0].text);
  try { await api(`/api/invites/${id}/answer`, {}); $('talk').hidden = false; $('mic').hidden = !Recognition; }
  catch (e) { window.speechSynthesis?.cancel(); finish(e.message); }
};
$('decline').onclick = $('hang').onclick = async () => {
  window.speechSynthesis?.cancel(); finish('Call ended.');
  try { await api(`/api/calls/${id}/end`, {}); } catch { /* already ended */ }
};
$('mic').onclick = () => { window.speechSynthesis?.cancel(); misses = 0; listen(); };
$('form').onsubmit = e => { e.preventDefault(); send($('text').value); };
(async () => {
  try {
    call = await api(`/api/invites/${id}`);
    $('who').textContent = `${call.agent} from ${call.company}`;
    if (call.ended) return finish('This call has already ended.');
    status('Incoming AI call'); $('ringing').hidden = false;
    window.speechSynthesis?.getVoices();
  } catch (e) { $('who').textContent = 'Call unavailable'; finish(e.message); }
})();

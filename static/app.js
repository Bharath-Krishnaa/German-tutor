const main = document.getElementById("main");
const errorBox = document.getElementById("error");
const chats = { speak: [], ask: [] };
let page = "speak";
let busy = false;
let readAloud = true;
let slow = false;

const TOPICS = {
  speak: [
    ["Talk about my week", "Lass uns über meine Woche sprechen. Fang bitte an."],
    ["At the doctor", "Rollenspiel: Ich bin beim Arzt. Du spielst die Ärztin. Fang bitte an."],
    ["Job interview", "Rollenspiel: Ich habe ein Vorstellungsgespräch. Du bist die Chefin. Fang bitte an."],
    ["Looking at a flat", "Rollenspiel: Ich besichtige eine Wohnung. Du bist die Vermieterin. Fang bitte an."],
    ["At the Bürgeramt", "Rollenspiel: Ich bin beim Bürgeramt und möchte mich anmelden. Du arbeitest dort. Fang bitte an."],
    ["Chat with a neighbour", "Rollenspiel: Wir sind Nachbarn und treffen uns im Treppenhaus. Fang bitte an."],
  ],
  ask: [
    ["When do I use dem and den?", "When do I use dem and den?"],
    ["Where does the verb go after weil?", "Where does the verb go after weil?"],
    ["Perfekt or Präteritum?", "When do I use Perfekt and when Präteritum?"],
    ["What should I practise next?", "How am I doing, and what should I practise next?"],
  ],
};

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

function showError(text) {
  errorBox.textContent = text || "";
  errorBox.hidden = !text;
}

async function api(path, body) {
  showError("");
  let response;
  try {
    response = await fetch("/api/" + path, body === undefined ? {} : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  } catch {
    throw new Error("The app isn't answering. Check that python app.py is still running.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "Something went wrong. Look at the PowerShell window for details.");
  return data;
}

// text with **bold** parts, without ever treating it as html
function paragraphs(text) {
  return text.split(/\n+/).filter((line) => line.trim()).map((line) =>
    el("p", {}, ...line.split(/\*\*(.+?)\*\*/).map((part, i) => (i % 2 ? el("strong", { textContent: part }) : part))));
}

function noun(word) {
  const gender = (word.match(/^(der|die|das) /) || [])[1];
  return el("b", { textContent: word, className: gender || "" });
}

// ---------- translation ----------
const found = new Map();
let popup = null;

// German text where every word can be clicked and any part can be selected
function german(text) {
  const lines = text.split(/\n+/).filter((line) => line.trim()).map((line) =>
    el("p", {}, ...line.split(/(\p{L}[\p{L}-]*)/u).map((part, i) => (i % 2 ? el("span", { className: "word", textContent: part }) : part))));
  const box = el("div", { className: "german", lang: "de" }, ...lines);
  box.onclick = (event) => {
    const selection = getSelection();
    const selected = selection.toString().replace(/\s+/g, " ").trim();
    const inside = selected && box.contains(selection.anchorNode) && box.contains(selection.focusNode);
    const word = event.target.closest(".word");
    if (inside) lookUp(text, selected, selection.getRangeAt(0).getBoundingClientRect());
    else if (word) lookUp(text, word.textContent, word.getBoundingClientRect());
  };
  return box;
}

function closePopup() {
  if (popup) popup.remove();
  popup = null;
}

async function lookUp(text, part, place) {
  closePopup();
  const box = popup = el("div", { className: "popup", role: "dialog", ariaLabel: "Meaning of " + part }, "Looking up “" + part + "”…");
  document.body.append(box);
  const width = Math.min(340, innerWidth - 24);
  box.style.width = width + "px";
  box.style.left = Math.max(12, Math.min(place.left, innerWidth - width - 12)) + scrollX + "px";
  const position = () => {
    const below = place.bottom + 8 + box.offsetHeight < innerHeight;
    box.style.top = (below ? place.bottom + 8 : Math.max(8, place.top - box.offsetHeight - 8)) + scrollY + "px";
  };
  position();
  const key = part + "|" + text;
  try {
    if (!found.has(key)) found.set(key, await api("translate", { text, part }));
    const x = found.get(key);
    const save = el("button", { className: "link", textContent: "Save to my words" });
    save.onclick = async () => {
      save.disabled = true;
      try {
        await api("words", x);
        save.textContent = "Saved";
      } catch (e) { showError(e.message); save.disabled = false; }
    };
    box.replaceChildren(noun(x.word), " = " + x.meaning, el("p", { textContent: x.note }), el("p", { lang: "de", textContent: x.example }),
      save, el("button", { className: "link", textContent: "Listen", onclick: () => say(part) }),
      el("button", { className: "link", textContent: "Close", onclick: closePopup }));
  } catch (e) { box.replaceChildren(e.message); }
  position();
}

document.addEventListener("mousedown", (e) => { if (popup && !popup.contains(e.target)) closePopup(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closePopup(); });

function translateButton(message) {
  const english = el("p", { className: "english", textContent: message.english || "", hidden: !message.showEnglish });
  const button = el("button", { className: "link", textContent: message.showEnglish ? "Hide English" : "Translate" });
  button.onclick = async () => {
    if (!message.english) {
      button.disabled = true;
      button.textContent = "Translating…";
      try {
        message.english = (await api("translate", { text: message.text })).translation;
      } catch (e) { showError(e.message); }
      button.disabled = false;
    }
    message.showEnglish = !!message.english && !message.showEnglish;
    english.textContent = message.english || "";
    english.hidden = !message.showEnglish;
    button.textContent = message.showEnglish ? "Hide English" : "Translate";
  };
  return [button, english];
}

// ---------- voice ----------
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let recorder = null;

function germanVoice() {
  const voices = speechSynthesis.getVoices().filter((v) => v.lang.toLowerCase().startsWith("de"));
  return voices.find((v) => /natural|online|google/i.test(v.name)) || voices[0];
}

function say(text, rate) {
  if (!window.speechSynthesis) return;
  speechSynthesis.cancel();
  const voice = germanVoice();
  const speech = new SpeechSynthesisUtterance(text.replace(/\*\*/g, ""));
  speech.lang = "de-DE";
  if (voice) speech.voice = voice;
  speech.rate = rate || (slow ? 0.75 : 1);
  speechSynthesis.speak(speech);
}

function stopVoice() {
  if (window.speechSynthesis) speechSynthesis.cancel();
  if (recorder) recorder.cancel();
}

function listen(box, onChange, onSend) {
  if (window.speechSynthesis) speechSynthesis.cancel();
  const recognition = new Recognition();
  const before = box.value.trim();
  let send = false;
  recognition.lang = "de-DE";
  recognition.continuous = true;
  recognition.interimResults = true;
  recognition.onresult = (event) => {
    const heard = [...event.results].map((r) => r[0].transcript.trim()).join(" ");
    box.value = (before + " " + heard).trim();
  };
  recognition.onerror = (event) => {
    if (event.error === "not-allowed") showError("The browser can't use your microphone. Allow it next to the address bar.");
    else if (event.error === "network") showError("Speech recognition needs an internet connection.");
    else if (event.error !== "aborted" && event.error !== "no-speech") showError("Speech recognition stopped: " + event.error);
  };
  recognition.onend = () => {
    recorder = null;
    onChange();
    if (send && box.value.trim()) onSend();
  };
  recorder = {
    finish() { send = true; recognition.stop(); },
    cancel() { send = false; recognition.abort(); },
  };
  recognition.start();
  onChange();
}

// ---------- chat ----------
function margin(extras) {
  return extras.map((x) => x.type === "record_mistake"
    ? el("div", { className: "fix" }, el("s", { textContent: x.wrong }), el("b", { textContent: x.correct }), el("small", { textContent: x.rule }))
    : el("div", { className: "vocab" }, noun(x.word), " = " + x.meaning, el("small", { textContent: x.example })));
}

function chatPage() {
  const mode = page;
  const messages = chats[mode];
  const speaking = mode === "speak";
  main.replaceChildren();

  if (!messages.length) {
    main.append(el("section", { className: "start" },
      el("h2", { textContent: speaking ? "What shall we talk about?" : "What would you like to understand?" }),
      el("p", { textContent: speaking
        ? "Frau Klein speaks German with you and always asks something back. Your corrections appear in the margin. Click any word she says to see what it means."
        : "Ask in English or German. She explains it, then checks that you understood." }),
      el("div", { className: "topics" }, ...TOPICS[mode].map(([label, text]) =>
        el("button", { textContent: label, disabled: busy, onclick: () => send(mode, text) })))));
  }

  const book = el("section", { className: "book" });
  messages.forEach((m, i) => {
    const mine = m.role === "user";
    const next = messages[i + 1];
    // mistakes belong next to what the student said, words next to the tutor
    const notes = mine ? (next ? next.extras.filter((x) => x.type === "record_mistake") : [])
                       : m.extras.filter((x) => x.type === "save_word");
    book.append(el("div", { className: "turn " + (mine ? "me" : "tutor") },
      el("div", { className: "said" }, el("span", { className: "who", textContent: mine ? "You" : "Frau Klein" }), ...(!mine && speaking ? [german(m.text)] : paragraphs(m.text)),
        !mine && speaking && el("button", { className: "link", textContent: "Listen again", onclick: () => say(m.text) }),
        !mine && speaking && el("button", { className: "link", textContent: "Slowly", onclick: () => say(m.text, 0.7) }),
        ...(!mine && speaking ? translateButton(m) : [])),
      el("div", { className: "margin" }, ...margin(notes))));
  });
  if (busy) book.append(el("div", { className: "turn tutor" }, el("div", { className: "said wait", textContent: "Frau Klein is thinking…" })));
  if (messages.length || busy) main.append(book);

  const box = el("textarea", { rows: 1, placeholder: speaking ? "Speak, or write in German" : "Ask your question", ariaLabel: "Your message" });
  const submit = () => { const text = box.value.trim(); if (text && !busy) send(mode, text); };
  box.onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); if (!recorder) submit(); } };

  const mic = el("button", { className: "do mic" });
  const cancel = el("button", { className: "do quiet", textContent: "Cancel", onclick: () => { box.value = ""; recorder && recorder.cancel(); } });
  const sendButton = el("button", { className: "do", textContent: "Send", disabled: busy, onclick: submit });
  const update = () => {
    mic.textContent = recorder ? "Done, send" : "Speak";
    mic.classList.toggle("on", !!recorder);
    mic.disabled = busy;
    cancel.hidden = !recorder;
    sendButton.hidden = !!recorder;
  };
  mic.onclick = () => (recorder ? recorder.finish() : listen(box, update, submit));
  update();

  const check = (label, value, change) => el("label", {}, el("input", { type: "checkbox", checked: value, onchange: (e) => change(e.target.checked) }), " " + label);
  main.append(el("div", { className: "write" }, box, speaking && Recognition && mic, speaking && Recognition && cancel, sendButton,
    el("div", { className: "tools" },
      speaking && check("Read answers aloud", readAloud, (v) => { readAloud = v; if (!v) speechSynthesis.cancel(); }),
      speaking && check("Speak slowly", slow, (v) => { slow = v; }),
      speaking && !Recognition && "To speak, open this page in Chrome or Edge.",
      messages.length > 0 && el("button", { className: "link", textContent: "Start a new conversation", disabled: busy, onclick: () => clearChat(mode) }))));
  if (messages.length || busy) window.scrollTo(0, document.body.scrollHeight);
  if (!busy && messages.length) box.focus({ preventScroll: true });
}

async function send(mode, text) {
  const mine = { role: "user", text, extras: [] };
  chats[mode].push(mine);
  busy = true;
  chatPage();
  let failed = "";
  try {
    const answer = await api("chat/" + mode, { text });
    chats[mode].push({ role: "assistant", ...answer });
    if (mode === "speak" && page === "speak" && readAloud) say(answer.text);
  } catch (e) {
    chats[mode].splice(chats[mode].indexOf(mine), 1);
    failed = e.message;
  }
  busy = false;
  if (page === mode) {
    chatPage();
    if (failed) main.querySelector("textarea").value = text;
  } else if (page === "speak" || page === "ask") chatPage();
  if (failed) showError(failed);
}

async function clearChat(mode) {
  try {
    await api(`chat/${mode}/clear`, {});
    stopVoice();
    chats[mode] = [];
    chatPage();
  } catch (e) { showError(e.message); }
}

// ---------- reading and homework ----------
async function exercisePage() {
  const kind = page;
  const reading = kind === "reading";
  const list = await api("exercises/" + kind);
  if (page !== kind) return;
  const topic = el("input", { type: "text", placeholder: reading ? "Topic, for example moving house" : "Topic, or leave empty", ariaLabel: "Topic", maxLength: 200 });
  const button = el("button", { className: "do", textContent: reading ? "Write a text for me" : "Give me homework" });
  const wait = el("p", { hidden: true, textContent: "Frau Klein is preparing it. This can take up to a minute." });
  button.onclick = async () => {
    button.disabled = true;
    wait.hidden = false;
    try {
      const exercise = await api("exercises/" + kind, { topic: topic.value });
      if (page === kind) showExercise(exercise);
    } catch (e) { showError(e.message); }
    button.disabled = false;
    wait.hidden = true;
  };
  main.replaceChildren(el("section", { className: "page" },
    el("h2", { textContent: reading ? "Reading" : "Homework" }),
    el("p", { textContent: reading
      ? "A short German text at your level, followed by five questions."
      : "Six tasks built from the mistakes you made while speaking and writing. The more you talk, the better they fit." }),
    el("div", { className: "new" }, topic, button), wait,
    list.length > 0 && el("ul", { className: "list" }, ...list.map((x) => el("li", {},
      el("button", { onclick: () => openExercise(x.id) }, el("span", { textContent: x.title }),
        el("span", { textContent: x.score === null ? "To do" : Math.round(x.score * 100) + "% correct" })))))));
}

async function openExercise(id) {
  const kind = page;
  try {
    const exercise = await api("exercise/" + id);
    if (page === kind) showExercise(exercise);
  } catch (e) { showError(e.message); }
}

function showExercise(x) {
  const { title, instructions, text, words, questions } = x.content;
  const done = x.results;
  const items = questions.map((q, i) => {
    const li = el("li", {}, el("span", { textContent: q.question }));
    if (q.options && q.options.length) {
      q.options.forEach((option) => li.append(el("label", {},
        el("input", { type: "radio", name: "q" + i, value: option, disabled: !!done, checked: !!done && x.answers[i] === option }), option)));
    } else {
      li.append(el("textarea", { rows: 2, ariaLabel: "Answer " + (i + 1), disabled: !!done, value: done ? x.answers[i] : "" }));
    }
    if (done) {
      const r = done.results[i];
      li.append(el("div", { className: "mark" + (r.correct ? " ok" : "") }, el("b", { textContent: r.correct ? "Correct. " : "Not yet. " }), r.feedback,
        !r.correct && el("div", { textContent: "Possible answer: " + q.answer })));
    }
    return li;
  });
  const hand = el("button", { className: "do", textContent: "Hand in" });
  hand.onclick = async () => {
    const answers = items.map((li) => {
      const area = li.querySelector("textarea");
      const picked = li.querySelector("input:checked");
      return area ? area.value : picked ? picked.value : "";
    });
    const open = answers.filter((a) => !a.trim()).length;
    if (open && !confirm(`${open} of ${answers.length} questions have no answer. Hand in anyway?`)) return;
    hand.disabled = true;
    hand.textContent = "Frau Klein is correcting…";
    const kind = page;
    try {
      const result = await api(`exercise/${x.id}/answers`, { answers });
      if (page === kind) showExercise(result);
    } catch (e) {
      showError(e.message);
      hand.disabled = false;
      hand.textContent = "Hand in";
    }
  };
  main.replaceChildren(el("section", { className: "page" },
    el("button", { className: "link", textContent: "Back to the list", onclick: () => open(page) }),
    el("h2", { textContent: title }),
    done && el("p", {}, el("strong", { textContent: Math.round(x.score * 100) + "% correct. " }), done.summary || ""),
    el("p", { textContent: instructions }),
    text && el("button", { className: "link", textContent: "Read it to me", onclick: () => say(text) }),
    text && el("button", { className: "link", textContent: "Stop", onclick: () => speechSynthesis.cancel() }),
    text && el("p", { className: "hint", textContent: "Click a word, or select a few words, to see what they mean." }),
    text && el("div", { className: "text" }, german(text)),
    text && words && words.length > 0 && el("details", { className: "help" }, el("summary", { textContent: "Help with difficult words" }),
      ...words.map((w) => el("div", {}, noun(w.word), " = " + w.meaning))),
    el("ol", { className: "questions" }, ...items), !done && hand));
  window.scrollTo(0, 0);
}

// ---------- progress ----------
async function progressPage() {
  const p = await api("progress");
  if (page !== "progress") return;
  const most = Math.max(1, ...p.categories.map((c) => c.count));
  main.replaceChildren(el("section", { className: "page" },
    el("h2", { textContent: "Progress" }),
    el("p", { textContent: p.done.count
      ? `You have finished ${p.done.count} exercise${p.done.count === 1 ? "" : "s"}, with ${Math.round(p.done.average * 100)}% correct on average.`
      : "Finish a reading or homework exercise to see your first score here." }),
    el("div", { className: "cols" },
      el("div", {}, el("h3", { textContent: "What to work on" }),
        ...(p.categories.length ? p.categories.map((c) => el("div", { className: "bar" }, el("span", { textContent: c.category }),
          el("i", { style: `width:${(c.count / most) * 100}%` }), el("span", { textContent: c.count }))) : ["Your mistakes are collected here while you talk."])),
      el("div", {}, el("h3", { textContent: "Recent corrections" }),
        ...(p.mistakes.length ? margin(p.mistakes.map((m) => ({ type: "record_mistake", ...m }))) : ["Nothing yet."])),
      el("div", {}, el("h3", { textContent: "Your words" }),
        ...(p.words.length ? margin(p.words.map((w) => ({ type: "save_word", ...w }))) : ["New words from your lessons appear here."])))));
}

// ---------- pages ----------
async function open(name) {
  closePopup();
  stopVoice();
  page = name;
  showError("");
  document.querySelectorAll("nav button").forEach((b) => (b.dataset.page === name ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current")));
  try {
    if (name === "speak" || name === "ask") chatPage();
    else if (name === "progress") await progressPage();
    else await exercisePage();
  } catch (e) { showError(e.message); }
}

document.querySelectorAll("nav button").forEach((b) => (b.onclick = () => open(b.dataset.page)));
const level = document.getElementById("level");
level.onchange = () => api("level", { level: level.value }).catch((e) => showError(e.message));

const nameBox = document.getElementById("name");
nameBox.onchange = () => api("name", { name: nameBox.value }).catch((e) => showError(e.message));

api("state").then((state) => {
  nameBox.value = state.name;
  level.value = state.level;
  Object.assign(chats, state.chats);
  open("speak");
}).catch((e) => showError(e.message));

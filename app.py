import html
import json
import re
import textwrap
import unicodedata
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import chromadb
import ollama
import requests
import streamlit as st
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
from pypdf import PdfReader

# Two small AIs. Both run on your own laptop, one at a time.
TEACHER = "llama3.2"         # finds the main idea, marks and asks
TRANSLATOR = "qwen3.5:2b-q4_K_M"    # turns Bangla and other languages into the PDF's language

# On the internet there is no Ollama, so the page uses a free online AI (Groq) there.
# The key is kept in the secret settings of the website. Never write it in this file.
ONLINE_AIS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"]
try:
    GROQ_KEY = st.secrets.get("GROQ_KEY", "")
except FileNotFoundError:
    GROQ_KEY = ""    # on your own laptop

st.set_page_config(page_title="Exam Coach: explain your notes to an AI", page_icon="🎓", layout="wide")

# ---------- Design: colours, round corners and fonts ----------

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&display=swap');
.stApp { background: radial-gradient(circle at 100% 18%, #4F46E5 0%, #2A1F8F 22%, transparent 52%) fixed, linear-gradient(180deg, #05050F 0%, #0A0A24 100%) fixed; }
.stAppHeader { background: transparent; }
.stApp p, .stApp h1, .stApp h2, .stApp h3, .stApp label, .stApp input, .stApp textarea, .stApp button p, .stApp a { font-family: 'DM Sans', sans-serif; }
.stMainBlockContainer { max-width: 1200px; margin: 0 auto; padding: 64px 32px 40px; }
.stApp h2 { font-weight: 600; font-size: 1.35rem; }
.hero { font-family: 'DM Sans', sans-serif; font-weight: 700; font-size: 3.6rem; line-height: 1.1; color: #FFFFFF; }
.hero span { background: linear-gradient(90deg, #9B5CFF, #6CA0FF); -webkit-background-clip: text; background-clip: text; color: transparent; }
.tagline { font-family: 'DM Sans', sans-serif; font-size: 1.1rem; color: #C3C2DC; margin: 14px 0 20px; }
.st-key-panel { background: #0F1023; border: 1px solid #2C2D4F; border-radius: 24px; padding: 28px; }
.stSidebar { background: #0F1023; border-right: 1px solid #2C2D4F; }
.stSidebar a { display: block; color: #E6E4FF !important; text-decoration: none !important; padding: 8px 12px; border-radius: 10px; }
.stSidebar .stVerticalBlock { gap: 0.3rem; }
.stSidebar a:hover { background: #2B2260; }
.card { background: #181A33; border: 1px solid #2C2D4F; border-right: 4px solid; border-radius: 14px; padding: 16px 18px; margin-bottom: 14px; color: #F3F1FF; }
.card b { display: block; margin-bottom: 6px; font-weight: 600; font-size: 0.92rem; }
.card .big { font-size: 1.9rem; font-weight: 600; line-height: 1.15; }
.card div { font-family: 'DM Sans', sans-serif; overflow-wrap: anywhere; }
.pink { border-right-color: #F472B6; } .pink b { color: #F9A8D4; }
.peach { border-right-color: #F59E0B; } .peach b { color: #FCD34D; }
.lilac { border-right-color: #8B5CF6; } .lilac b { color: #C4B5FD; }
.mint { border-right-color: #34D399; } .mint b { color: #6EE7B7; }
.blue { border-right-color: #3B82F6; } .blue b { color: #93C5FD; }
.stButton button { background: #7C3AED !important; border-color: #7C3AED !important; color: #FFFFFF !important; }
.stChatInput > div { border-radius: 28px !important; }
@media (max-width: 1150px) {
  .st-key-panel .stColumn { flex: 1 1 180px !important; min-width: 180px !important; }
  .st-key-main .stColumn { min-width: 100% !important; }
}
@media (max-width: 700px) {
  .stMainBlockContainer { padding: 60px 14px 24px; }
  .st-key-panel { padding: 18px 14px; }
  .hero { font-size: 2.4rem; }
}
</style>
""", unsafe_allow_html=True)


def card(colour, label, text, size=""):
    st.markdown(f'<div class="card {colour}"><b>{html.escape(label)}</b>'
                f'<div class="{size}">{html.escape(text)}</div></div>',
                unsafe_allow_html=True)


# A 25 minute timer. It runs in the browser, so the page does not reload.
TIMER = """
<style>
body { margin: 0; font-family: sans-serif; color: #F3F1FF; text-align: center; }
#ring { width: 150px; height: 150px; margin: 4px auto 14px; border-radius: 50%; display: grid; place-items: center; }
#time { width: 128px; height: 128px; border-radius: 50%; background: #181A33; display: grid; place-items: center; font-size: 30px; }
button { background: #7C3AED; color: #FFFFFF; border: 0; border-radius: 10px; padding: 10px 16px; font-size: 14px; cursor: pointer; }
#reset { background: #2C2D4F; }
</style>
<div id="ring"><div id="time">25:00</div></div>
<button id="start">Start focus</button> <button id="reset">Reset</button>
<script>
const FULL = 25 * 60;
let left = FULL, end = null;
const get = (id) => document.getElementById(id);
function show() {
  const m = Math.floor(left / 60), s = left % 60;
  get("time").textContent = left ? m + ":" + String(s).padStart(2, "0") : "Done!";
  get("ring").style.background = "conic-gradient(#8B5CF6 " + (left / FULL * 360) + "deg, #2C2D4F 0)";
  get("start").textContent = end ? "Pause" : "Start focus";
}
function tick() {
  if (!end) return;
  left = Math.max(0, Math.round((end - Date.now()) / 1000));
  if (left === 0) end = null;
  show();
}
get("start").onclick = () => {
  if (end) { tick(); end = null; }
  else { if (left === 0) left = FULL; end = Date.now() + left * 1000; }
  show();
};
get("reset").onclick = () => { end = null; left = FULL; show(); };
setInterval(tick, 500);
show();
</script>
"""

# ---------- Left menu ----------

menu = st.sidebar.container()
menu.markdown("## 🎓 Exam Coach")
menu.markdown("[📤 Upload](#upload-your-notes)")
menu.markdown("[🔎 Ask your notes](#ask-your-notes)")
menu.markdown("[⏱️ Focus timer](#focus-timer)")
st.sidebar.caption("Small steps every day lead to big results.")

# ---------- Top of the page ----------

st.markdown('<div class="hero">Your Notes.<br><span>Remembered.</span></div>'
            '<div class="tagline">Upload. Explain. Remember more.</div>',
            unsafe_allow_html=True)

panel = st.container(key="panel")
boxes_row = panel.container()
left, right = panel.container(key="main").columns([2, 1], gap="large")

with right:
    st.header("Focus timer")
    st.iframe(TIMER, height=230)

# ---------- Upload the PDF ----------

with left:
    st.header("Upload your notes")
    pdf = st.file_uploader("Upload your lecture PDF", type="pdf")
    if GROQ_KEY:
        st.caption("Parts of your PDF and your answers are sent to Groq, an online AI. Do not upload private papers.")

if pdf is None:
    a, b, c = boxes_row.columns(3)
    with a:
        card("lilac", "Step 1", "Upload your notes")
    with b:
        card("blue", "Step 2", "Ask a question")
    with c:
        card("mint", "Step 3", "Open the right page")
    st.stop()

# ---------- Read the PDF and cut it into small parts ----------

pages = []
for page in PdfReader(pdf).pages:
    pages.append(page.extract_text())

parts = []
part_pages = []
word_count = 0
for number, text in enumerate(pages, start=1):
    words = text.split()
    word_count = word_count + len(words)
    for start in range(0, len(words), 100):
        parts.append(" ".join(words[start:start + 120]))
        part_pages.append({"page": number})

if len(parts) == 0:
    st.error("No text found. This PDF may be scanned photos.")
    st.stop()

a, b, c, d = boxes_row.columns(4)
with a:
    card("lilac", "Pages", str(len(pages)), "big")
with b:
    card("blue", "Words", str(word_count), "big")
with c:
    card("mint", "Small parts", str(len(parts)), "big")
with d:
    # Most people read about 200 words in a minute
    card("peach", "Reading time", f"{max(1, round(word_count / 200))} min", "big")

with right:
    with st.expander("See the text of page 1"):
        st.text(pages[0])

# ---------- Search the notes ----------

@st.cache_resource(show_spinner="Reading your notes...", max_entries=20)
def make_search(parts, part_pages):
    database = chromadb.EphemeralClient()
    search = database.create_collection("notes-" + uuid.uuid4().hex)
    ids = [str(i) for i in range(len(parts))]
    search.add(ids=ids, documents=parts, metadatas=part_pages)
    return search

search = make_search(parts, part_pages)

with left:
    st.header("Ask your notes")
    question = st.text_input("Type a question")

    if question:
        found = search.query(query_texts=[question], n_results=3)
        colours = ["lilac", "blue", "mint"]
        for i in range(len(found["documents"][0])):
            page_number = found["metadatas"][0][i]["page"]
            card(colours[i], f"Page {page_number}", found["documents"][0][i])

# ---------- Teach the AI ----------

menu.markdown("[🧑‍🏫 Teach the AI](#teach-the-ai)")


TEXT = {"type": "string"}


def ask_online(talk, answer_parts):
    parts_only = {name: {k: v for k, v in part.items() if k != "maxItems"} for name, part in answer_parts.items()}
    shape = {"type": "object", "properties": parts_only, "required": list(parts_only),
             "additionalProperties": False}
    for model in ONLINE_AIS:    # if one is used up, try the next one
        reply = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {GROQ_KEY}"},
            json={"model": model, "messages": talk, "temperature": 0, "reasoning_effort": "low",
                  "response_format": {"type": "json_schema", "json_schema": {
                      "name": "answer", "strict": True, "schema": shape}}},
            timeout=60)
        if reply.status_code == 401:
            raise ValueError("The online AI did not accept the key.")
        if reply.status_code == 200:
            return json.loads(reply.json()["choices"][0]["message"]["content"])
    raise ValueError("The free online AI is busy or used up for today. Please try again later.")


def ask_ai(talk, answer_parts):
    if GROQ_KEY:
        return ask_online(talk, answer_parts)
    shape = {"type": "object", "properties": answer_parts, "required": list(answer_parts)}
    reply = ollama.chat(
        model=TEACHER,
        messages=talk,
        format=shape,
        keep_alive="15m",    # stay ready, so the next answer is fast
        options={"temperature": 0, "num_ctx": 4096},
    )
    return json.loads(reply.message.content)


# The words that come right after the topic's name. Here the notes usually explain it.
def get_passage(name, notes):
    for after in (r"\s*:", r"\s+(is|are|means|was|were)\b", r"\b"):
        found = list(re.finditer(re.escape(name.rstrip("s")) + "s?" + after, notes, re.IGNORECASE))
        if found:
            return " ".join(notes[found[-1].start():].split("\n\n")[0].split()[:60])
    return " ".join(notes.split()[:60])


# First job: find the main idea in your notes. The AI does not see your explanation yet.
def read_topic(topic, notes):
    rules = (f"You are a teacher. Use only what the notes say about {topic}. Never add your own knowledge. "
             "The notes also talk about other things. Leave those out.\n"
             "full_name: the full name of the topic, as the notes write it. The student may write only a part of it.\n"
             "from_notes: copy the one or two sentences from the notes that say what the topic itself is, word for word. "
             "Do not copy only a title.\n"
             "details: one or two more short facts about it from the notes, each one full sentence, "
             "different from those sentences. No stories and no examples.\n"
             "question: one short, easy question a curious student would ask about it. Do not give the answer.")
    talk = [{"role": "system", "content": rules},
            {"role": "user", "content": f"Notes:\n{notes}\n\nTopic: {topic}"}]
    lesson = ask_ai(talk, {"full_name": TEXT, "from_notes": TEXT,
                           "details": {"type": "array", "items": TEXT, "maxItems": 2},
                           "question": TEXT})
    # The main idea stays in the words of your notes, so the AI cannot change it.
    name, idea = lesson["full_name"], lesson.pop("from_notes").strip()
    sentences = [x for x in re.split(r"(?<=[.!?])\s+", notes) if len(x.split()) > 4] or [notes]
    if len(idea.split()) < len(name.split()) + 3 or idea not in notes:
        passage = get_passage(name, notes)
        idea = passage if len(idea.split()) < len(name.split()) + 3 else idea    # it was only a title
    else:
        passage = " ".join(notes[notes.index(idea):].split("\n\n")[0].split()[:60])
    # Your answer is compared with this: the main idea, and the words that come after it in the notes.
    lesson["passage"] = passage if name.lower() in passage.lower() else f"{name}: {passage}"
    lesson["main_idea"] = idea if name.lower() in idea.lower() else f"{name}: {idea}"
    # Show only details that are really in the notes, and not the main idea again.
    lesson["details"] = [d for d in lesson["details"][:2]
                         if len(d.split()) > 3 and closeness(d, [lesson["main_idea"]]) < 0.75
                         and closeness(d, sentences) > 0.75]
    # a warm-up, so your real answer is marked faster
    if not GROQ_KEY:
        give_verdict(lesson, "")
    return lesson


# This tool turns sentences into numbers, so we can measure how close two meanings are.
# 1 means the same meaning. 0 means nothing in common.
meaning = DefaultEmbeddingFunction()


def closeness(text, others):
    first, *rest = meaning([text] + others)
    return max(float(first @ other) for other in rest)


# Second job: does the student have the main idea? We show the AI some examples first.
MARK_RULES = (
    "You are a kind and fair teacher. A student explains a topic in their own words. Look at the "
    "meaning, never at the words. The student's English can be a little broken, because it is "
    "translated, and the voice tool can write a wrong word that sounds the same. Guess what they "
    "meant.\n"
    "Many students do not give a definition. They tell a small story from life. A story that "
    "shows the main idea is right.\n"
    "means: first say in general words what the student describes.\n"
    "reason: compare that with the main idea.\n"
    "right = the same idea, or a story that shows it. Short answers, simple words and missing "
    "details are fine.\n"
    "partly = one piece of the main idea is there, but an important piece is missing.\n"
    "no = nothing real about the main idea, or about something else.\n"
    "wrong = the opposite, or it fits another thing and not this one.")
EMPATHY = "Empathy is feeling what another person feels."
ARTERIES = "Arteries are blood vessels that carry blood away from the heart."
DELAY = "Procrastination is delaying a task although you know the delay will hurt you."
EXAMPLES = [
    ("Empathy", EMPATHY, "My friend lost his cat and cried, and then I also became sad with him.",
     "a person feels the sadness of a friend",
     "feeling what another person feels, the story shows it", "right"),
    ("Empathy", EMPATHY, "My friend lost his cat and cried, but I did not care.",
     "a person does not feel the friend's sadness",
     "the opposite of feeling with another person", "wrong"),
    ("Arteries", ARTERIES, "They are like pipes, the heart pushes blood out to my hands and legs.",
     "pipes that take blood out of the heart",
     "blood goes away from the heart, same idea", "right"),
    ("Arteries", ARTERIES, "Arteries are very important and we must learn about them.",
     "arteries are important",
     "does not say what they do", "no"),
    ("Arteries", ARTERIES, "Arteries are tubes with blood inside.",
     "tubes that have blood",
     "blood vessels, but not where the blood goes", "partly"),
    ("Procrastination", DELAY, "I have an exam tomorrow, I no I should read, but I watch videos all night.",
     "a person puts off work and knows it is bad",
     "delaying a task although it hurts, the story shows it", "right"),
    ("Procrastination", DELAY, "I finish all my homework early so I can rest.",
     "a person does work early",
     "early is the opposite of delaying", "wrong"),
]


def give_verdict(lesson, explanation):
    talk = [{"role": "system", "content": MARK_RULES}]
    for name, idea, answer, means, reason, verdict in EXAMPLES:
        talk.append({"role": "user", "content": f"Topic: {name}\nMain idea: {idea}\nStudent: {answer}"})
        talk.append({"role": "assistant",
                     "content": json.dumps({"means": means, "reason": reason, "verdict": verdict})})
    talk.append({"role": "user", "content": (
        f"Topic: {lesson['full_name']}\nMain idea: {lesson['passage']}\n"
        f"Student: {explanation}")})
    verdicts = {"type": "string", "enum": ["right", "partly", "no", "wrong"]}
    return ask_ai(talk, {"means": TEXT, "reason": TEXT, "verdict": verdicts})["verdict"]


# Find the 4 best parts of the notes. Parts that really have the topic's words come first.
def find_notes(topic):
    found = search.query(query_texts=[topic], n_results=len(parts))
    order = list(zip(found["documents"][0], found["metadatas"][0]))    # closest meaning first
    words = [w.rstrip("s") for w in re.findall(r"\w+", topic.lower()) if len(w) > 3]

    def count(part):
        text = part[0].lower()
        return sum(min(3, len(re.findall(r"\b" + re.escape(w), text))) for w in words)

    best = [part for part in order if count(part) >= len(words) > 0][:2]
    best += [part for part in sorted(order, key=count, reverse=True)[:1] if part not in best]
    best += [part for part in order if part not in best]
    return best[:4]


# The AI reads your notes in the background, while you are still speaking or writing.
@st.cache_resource(show_spinner=False)
def get_helper():
    return ThreadPoolExecutor(max_workers=1), {}


def prepare(topic):
    helper, jobs = get_helper()
    best = find_notes(topic)
    notes = "\n\n".join(text for text, page in best)
    job = jobs.get((topic, notes))
    if job is None or (job.done() and job.exception()):
        job = jobs[(topic, notes)] = helper.submit(read_topic, topic, notes)
    return job, sorted({page["page"] for text, page in best})


# Our code chooses the colour, not the AI.
COLOURS = {"right": "green", "partly": "yellow", "no": "red", "wrong": "red"}
RESULTS = {"right": "you have the main idea! 🎉",
           "partly": "you have a part of the main idea",
           "no": "the main idea is missing",
           "wrong": "this is different from your notes"}


# ---------- Languages: speak or write in any language ----------

# We can see most languages from their letters. No AI is needed.
ALPHABETS = {"BENGALI": "Bengali", "DEVANAGARI": "Hindi", "ARABIC": "Arabic", "CYRILLIC": "Russian",
             "TAMIL": "Tamil", "TELUGU": "Telugu", "GUJARATI": "Gujarati", "GURMUKHI": "Punjabi",
             "THAI": "Thai", "GREEK": "Greek", "HANGUL": "Korean", "HIRAGANA": "Japanese",
             "KATAKANA": "Japanese", "CJK": "Chinese"}
# Short names the browser's translator uses.
CODES = {"English": "en", "Bengali": "bn", "Hindi": "hi", "Arabic": "ar", "Russian": "ru", "Tamil":
         "ta", "Telugu": "te", "Gujarati": "gu", "Punjabi": "pa", "Thai": "th", "Greek":
         "el", "Korean": "ko", "Japanese": "ja", "Chinese": "zh"}
ENGLISH_WORDS = {"the", "is", "are", "and", "of", "it", "that", "this", "they", "from", "with",
                 "when", "because", "not", "which", "by", "means", "then", "to", "have", "has"}


@st.cache_data(show_spinner=False)
def get_language(text):
    alphabets = [unicodedata.name(letter, "?").split()[0] for letter in text if letter.isalpha()]
    if not alphabets:
        return "English"
    most = max(set(alphabets), key=alphabets.count)
    if most in ALPHABETS:
        return ALPHABETS[most]
    # English letters, but is it English? Look for common English words.
    if ENGLISH_WORDS & set(re.findall(r"[a-z]+", text.lower())):
        return "English"
    return "another language"


def translate(text, language, topic):
    rules = (f"You are a translator. A student talks about {topic or 'a lesson'}. "
             f"Translate the student's words into simple {language}. "
             "The text can come from a voice tool, so some letters may be wrong. "
             "If the student makes a mistake, keep the mistake. Do not correct, add or explain anything.")
    if GROQ_KEY:
        talk = [{"role": "system", "content": rules}, {"role": "user", "content": text}]
        return ask_online(talk, {"translation": TEXT})["translation"].strip()
    shape = {
        "type": "object",
        "properties": {"translation": {"type": "string"}},
        "required": ["translation"],
    }
    # Two AIs at once are too much for a small laptop. Put the teacher away first.
    ollama.generate(model=TEACHER, keep_alive=0)
    reply = ollama.chat(
        model=TRANSLATOR,
        messages=[{"role": "system", "content": rules}, {"role": "user", "content": text}],
        format=shape,
        think=False,
        keep_alive=0,    # leave the memory right after the work
        options={"temperature": 0, "num_ctx": 4096},
    )
    return json.loads(reply.message.content)["translation"].strip()


# The mic. Your browser (Chrome or Edge) writes down what you say. It is free and needs no key,
# but the browser sends your voice to Google or Microsoft to do this.
# Then the browser's own translator turns your words into the PDF's language, on your laptop.
MIC_HTML = """
<div class="row">
  <button id="mic">🎤 Speak</button>
  <select id="lang" aria-label="Language you speak">
    <option value="bn-BD">বাংলা</option>
    <option value="en-US">English</option>
    <option value="hi-IN">हिन्दी</option>
    <option value="ur-PK">اردو</option>
    <option value="ar-SA">العربية</option>
    <option value="es-ES">Español</option>
    <option value="fr-FR">Français</option>
  </select>
</div>
<div id="live"></div>
"""
MIC_CSS = """
.row { display: flex; gap: 10px; align-items: center; }
button, select { font: inherit; color: #F4F2FF; border-radius: 20px; padding: 8px 18px;
                 border: 1px solid #3B3760; background: #1B1838; cursor: pointer; }
option { background: #1B1838; }
button.on { background: #DC2626; border-color: #DC2626; }
#live { color: #BDB8DC; margin-top: 8px; min-height: 1.5em; }
"""
MIC_JS = """
const PROBLEMS = {
  "not-allowed": "The mic is blocked. Click the icon left of the web address and allow the microphone.",
  "audio-capture": "I cannot find a microphone.",
  "network": "The browser could not reach its voice service. Check your internet, or open this page in Google Chrome.",
  "service-not-allowed": "This browser does not allow voice typing. Please open this page in Google Chrome.",
  "language-not-supported": "This browser does not know this language. Please open this page in Google Chrome.",
};
let listener = null;     // the browser tool that listens
let on = false;          // are we listening now?
let saved = "";          // words that are finished
let send = null;
let to = "en";           // the language of the PDF
let translator = null;   // the browser's own translator
let loaded = 0;

// The first time, the browser downloads the translator. If it has none, we get null.
function getTranslator(from) {
  if (from === to || !("Translator" in window)) return Promise.resolve(null);
  loaded = 0;
  const ready = Translator.create({
    sourceLanguage: from, targetLanguage: to,
    monitor: (m) => m.addEventListener("downloadprogress", (e) => { loaded = e.loaded / (e.total || 1); }),
  }).catch(() => null);
  const tooLong = new Promise((done) => setTimeout(() => done(null), 180000));
  return Promise.race([ready, tooLong]);
}

export default function(component) {
  const page = component.parentElement;
  const mic = page.querySelector("#mic"), lang = page.querySelector("#lang"), live = page.querySelector("#live");
  send = component.setTriggerValue;
  to = component.data.to;
  lang.value = localStorage.getItem("my-voice-language") || "bn-BD";
  lang.onchange = () => localStorage.setItem("my-voice-language", lang.value);

  async function translate(heard) {
    const from = lang.value.split("-")[0];
    if (from === to) return heard;
    const wait = setInterval(() => {
      live.textContent = "Getting the translator ready, only the first time: " + Math.round(loaded * 100) + "%";
    }, 1000);
    try {
      const tool = await translator;
      return tool ? await tool.translate(heard) : "";
    } catch (error) {
      return "";     // then the small AI translates
    } finally {
      clearInterval(wait);
    }
  }

  async function finish(problem) {
    on = false;
    mic.textContent = "🎤 Speak";
    mic.className = "";
    live.textContent = problem || "";
    const heard = saved.trim();
    saved = "";
    if (heard) {
      mic.disabled = true;
      live.textContent = "Translating...";
      const translated = await translate(heard);
      mic.disabled = false;
      live.textContent = "You said: " + heard + (translated ? "" : " (translated by the small AI)");
      const box = document.querySelector('[data-testid="stChatInput"] textarea');
      send("words", { heard: heard, translated: translated, before: box ? box.value : "" });
    } else if (!problem) live.textContent = "I could not hear any words. Please try again.";
    lang.disabled = false;
  }

  mic.onclick = () => {
    if (on) { on = false; mic.textContent = "..."; listener.stop(); return; }
    const Tool = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Tool) { live.textContent = PROBLEMS["service-not-allowed"]; return; }
    let problem = "", ready = "";
    saved = "";
    on = true;
    translator = getTranslator(lang.value.split("-")[0]);
    listener = new Tool();
    listener.lang = lang.value;
    listener.continuous = true;
    listener.interimResults = true;
    listener.onresult = (event) => {
      let now = "";
      ready = "";
      for (const part of event.results) {
        if (part.isFinal) ready += part[0].transcript + " ";
        else now += part[0].transcript;
      }
      live.textContent = saved + ready + now;
    };
    listener.onerror = (event) => {
      if (event.error === "no-speech" || event.error === "aborted") return;
      problem = PROBLEMS[event.error] || "The voice tool stopped: " + event.error;
      on = false;
    };
    listener.onend = () => {
      saved += ready;
      ready = "";
      if (on) listener.start();     // you only stopped to think, so keep listening
      else finish(problem);
    };
    listener.start();
    mic.textContent = "⏹ Stop";
    mic.className = "on";
    lang.disabled = true;
    live.textContent = "Listening...";
  };
}
"""
mic_button = st.components.v2.component("mic_button", html=MIC_HTML, css=MIC_CSS, js=MIC_JS)


# The AI marks one explanation and gives back everything we want to show.
def check(topic, explanation):
    job, pages = prepare(topic)
    lesson = job.result()
    verdict = give_verdict(lesson, explanation)
    return {"verdict": verdict, "colour": COLOURS[verdict], "pages": pages, **lesson}


# Turn any text into the language of the PDF.
def to_pdf_language(text, topic, language):
    if text and get_language(text) != language:
        return translate(text, language, topic)
    return text


def show_answer(answer):
    boxes = {"green": "mint", "yellow": "peach", "red": "pink"}
    card(boxes[answer["colour"]], f"Result: {answer['full_name']}",
         f"{answer['colour']}: {RESULTS[answer['verdict']]}", "big")
    card("blue", "The main idea in your notes", answer["main_idea"])
    for detail in answer["details"]:
        card("lilac", "You can also say", detail)
    card("lilac", "The AI asks", answer["question"])
    st.write("Check these pages:", ", ".join(str(n) for n in answer["pages"]))


# ---------- Save your progress ----------

# On your laptop: in a small file, next to app.py.
# On the internet: in each visitor's own browser, so nobody sees another person's map.
SAVE_FILE = Path(__file__).parent / "progress.json"
BROWSER_JS = """
export default function(component) {
  const name = "exam-coach-progress";
  if (component.data.save) localStorage.setItem(name, component.data.save);
  else if (localStorage.getItem(name)) component.setStateValue("saved", localStorage.getItem(name));
}
"""
if GROQ_KEY:
    browser = st.components.v2.component("browser_memory", js=BROWSER_JS)
    old = browser(key="browser", data={"save": st.session_state.get("progress", "")},
                  on_saved_change=lambda: None).saved
    if old and "progress" not in st.session_state:
        st.session_state["progress"] = old


def load_progress():
    try:
        if GROQ_KEY:
            return json.loads(st.session_state.get("progress", ""))
        return json.loads(SAVE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}    # nothing saved yet


def save_topic(name, colour):
    progress = load_progress()
    topics = progress.setdefault(pdf.name, {})
    # "Cell wall" and "cell Wall" are the same topic.
    same = [old for old in topics if old.lower() == name.lower()]
    topics[same[0] if same else name] = colour
    text = json.dumps(progress, indent=2, ensure_ascii=False)
    if GROQ_KEY:
        st.session_state["progress"] = text
    else:
        SAVE_FILE.write_text(text, encoding="utf-8")


with left:
    st.header("Teach the AI")
    topic = st.text_input("Which topic will you explain?").strip()
    if topic:
        prepare(topic)    # starts now, so the answer comes faster later
    st.markdown("Explain it in your own words")

    # The words from your voice go into the writing box. You can change them before you send.
    if "voice_words" in st.session_state:
        st.session_state["explain"] = st.session_state.pop("voice_words")
    sent = st.chat_input("Write here, or press Speak", key="explain")
    language = get_language(" ".join(parts)[:3000])
    if language == "another language":
        language = "English"
    voice = mic_button(key="mic", data={"to": CODES.get(language, "en")}, on_words_change=lambda: None).words

    memory = st.session_state.setdefault("teach " + pdf.name, {"answer": None, "problem": ""})
    if sent or voice:
        memory["problem"] = ""
        words = (sent or voice["before"]).strip()
        try:
            if voice:
                with st.spinner(f"Turning your words into {language}..."):
                    heard = voice["translated"] or to_pdf_language(voice["heard"], topic, language)
                st.session_state["voice_words"] = (words + " " + heard).strip()
            elif not topic:
                memory["problem"] = "Please write the topic first."
                st.session_state["voice_words"] = words
            else:
                with st.spinner("The AI is reading your answer..."):
                    words = to_pdf_language(words, topic, language)
                    memory["answer"] = {"topic": topic, **check(topic, words)}
                    save_topic(memory["answer"]["full_name"], memory["answer"]["colour"])
        except Exception as error:
            # Keep your text, and what you said too.
            st.session_state["voice_words"] = f"{words} {voice['heard'] if voice else ''}".strip()
            if isinstance(error, ollama.ResponseError) and error.status_code == 404:
                memory["problem"] = ("One AI is not downloaded yet. Open cmd and write: "
                                     f"ollama pull {TEACHER} and then: ollama pull {TRANSLATOR}")
            elif isinstance(error, requests.RequestException):
                memory["problem"] = "The online AI did not answer. Please try again."
            elif isinstance(error, ConnectionError):
                memory["problem"] = "Ollama is not open. Please open it and try again."
            else:
                memory["problem"] = "Something went wrong. " + str(error)
        st.rerun()

    if memory["problem"]:
        st.warning(memory["problem"])
    if memory["answer"]:
        show_answer(memory["answer"])

# ---------- My topic map ----------

PAINT = {"green": "#34D399", "yellow": "#FCD34D", "red": "#F472B6", "grey": "#8B8FB0"}


def draw_map(topics):
    lines = ['graph { layout=neato; overlap=false; splines=true; bgcolor="transparent"; sep="+12";',
             'node [shape=box, style="filled,rounded", penwidth=0, fontname="sans-serif", '
             'fontsize=15, margin="0.2,0.12", fontcolor="#0F1024"];',
             'edge [color="#4B4D7A", penwidth=2, len=1.7];',
             'middle [label="My notes", fillcolor="#8B5CF6", fontcolor="#FFFFFF", fontsize=18];']
    for number, (name, colour) in enumerate(topics.items()):
        label = json.dumps("\n".join(textwrap.wrap(name, 18)), ensure_ascii=False)
        lines.append(f'topic{number} [label={label}, fillcolor="{PAINT[colour]}"]; middle -- topic{number};')
    return "\n".join(lines) + "}"


menu.markdown("[🗺️ My topic map](#my-topic-map)")
with panel:
    st.header("My topic map")
    later = st.chat_input("Add a topic to learn later", key="later")
    topics = load_progress().get(pdf.name, {})
    if later and later.strip().lower() not in [name.lower() for name in topics]:
        save_topic(later.strip(), "grey")
        st.rerun()
    if topics:
        st.caption("🟢 I know it   🟡 almost   🔴 learn again   ⚪ not yet")
        st.graphviz_chart(draw_map(topics), width="content")
    else:
        st.caption("Explain your first topic, and it will appear here.")

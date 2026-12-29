import json
import os
from pathlib import Path

import anthropic
from dotenv import load_dotenv

import db

load_dotenv(Path(__file__).parent / "settings.env", encoding="utf-8-sig")
MODEL = os.environ.get("MODEL", "claude-haiku-5-5")
MAX_STEPS = 6
HISTORY = 24
CATEGORIES = ["article/gender", "case", "verb form", "word order", "preposition",
              "adjective ending", "plural", "word choice", "spelling", "other"]

BASE = """You are Frau Klein, a patient, friendly private German teacher.
Your student is an adult at level {level} who understands explanations best in English.
Use natural, modern standard German at level {level}: a little challenging, never far above it.
Be honest. Don't praise wrong sentences, and never invent grammar rules. If you are unsure, say so.
"""

SPEAK = """You are having a spoken conversation. Your reply is read aloud.
- Speak only German, in 1 to 3 short sentences. No lists, emojis, brackets or formatting.
- React to what he said, then end with one question so that he has to talk.
- Keep to the topic or role he chose. If he chose a role play, stay in your role.
- For each real mistake in his last message, call record_mistake (at most 3, the most useful ones).
  The app shows these to him, so don't correct him in your spoken reply.
- His words come from speech recognition. Ignore capital letters, punctuation and odd words
  that were probably misheard.
- When you use a word that is probably new to him, call save_word (at most 1 per reply).
- If he says in English that he is stuck, give him one simple German sentence he could say next.
"""

ASK = """He asks you questions about German, like in a lesson.
- Explain in clear, simple English with German examples and their translation.
- Start with the short answer, then the rule, then 2 or 3 examples. Keep it under 200 words.
- End with one small question that checks whether he understood.
- When he answers a check question, say if it is right, explain why, and correct it if needed.
  If it is wrong, call record_mistake.
- Call save_word for a useful new word he asked about.
- If he asks how he is doing or what to practise, call get_progress first.
- Use **bold** for important words. No tables or headings.
"""

EXERCISE = """You write and correct exercises. Use the tool you are asked to use."""

TEXT = {"type": "string"}


def tool(name, description, properties, required=None):
    return {"name": name, "description": description, "input_schema": {
        "type": "object", "properties": properties, "required": required or list(properties)}}


RECORD_MISTAKE = tool("record_mistake", "Save a mistake the student made, so it can be practised later.", {
    "wrong": {"type": "string", "description": "the part he said or wrote wrongly"},
    "correct": {"type": "string", "description": "the corrected version"},
    "rule": {"type": "string", "description": "the reason in one short English sentence"},
    "category": {"type": "string", "enum": CATEGORIES}})

SAVE_WORD = tool("save_word", "Save a new German word to the student's vocabulary list.", {
    "word": {"type": "string", "description": "dictionary form, nouns with article, e.g. die Verspätung"},
    "meaning": {"type": "string", "description": "English meaning"},
    "example": {"type": "string", "description": "a short German example sentence"}})

GET_PROGRESS = tool("get_progress", "Read the student's past mistakes, words and exercise scores.", {})

QUESTIONS = {"type": "array", "minItems": 3, "items": {
    "type": "object",
    "properties": {
        "question": TEXT,
        "options": {"type": "array", "items": TEXT, "description": "3 or 4 choices, or empty for a written answer"},
        "answer": {"type": "string", "description": "the correct or a model answer"}},
    "required": ["question", "options", "answer"]}}

CREATE_EXERCISE = tool("create_exercise", "Give the student a finished exercise.", {
    "title": TEXT,
    "instructions": {"type": "string", "description": "what to do, in simple English"},
    "text": {"type": "string", "description": "the German reading text, or empty if there is none"},
    "words": {"type": "array", "description": "up to 6 difficult words from the text", "items": {
        "type": "object", "properties": {"word": TEXT, "meaning": TEXT}, "required": ["word", "meaning"]}},
    "questions": QUESTIONS})

GRADE = tool("grade_exercise", "Give the result for every question, in the same order.", {
    "results": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "correct": {"type": "boolean"},
            "feedback": {"type": "string", "description": "one or two short English sentences"}},
        "required": ["correct", "feedback"]}},
    "mistakes": {"type": "array", "description": "language mistakes worth practising again, may be empty",
                 "items": RECORD_MISTAKE["input_schema"]},
    "summary": {"type": "string", "description": "what went well and what to practise next, in 2 English sentences"}})

TRANSLATE = tool("give_translation", "Show the student the English translation.", {
    "translation": {"type": "string", "description": "natural English translation of the whole text"}})

EXPLAIN = tool("explain_part", "Explain one German word or phrase to the student.", {
    "word": {"type": "string", "description": "dictionary form, nouns with article, verbs in the infinitive. "
                                              "For a phrase, the phrase itself"},
    "meaning": {"type": "string", "description": "what it means in this text, in a few English words"},
    "note": {"type": "string", "description": "one short English sentence about the form or use, e.g. why it is dative"},
    "example": {"type": "string", "description": "another short German sentence with it"}})


def progress():
    mistakes = db.query("SELECT category, COUNT(*) AS count FROM mistakes GROUP BY category ORDER BY count DESC")
    recent = db.query("SELECT wrong, correct, category FROM mistakes ORDER BY id DESC LIMIT 10")
    scores = db.query("SELECT kind, score, created_at FROM exercises WHERE score IS NOT NULL ORDER BY id DESC LIMIT 10")
    words = db.query("SELECT COUNT(*) AS count FROM words")[0]["count"]
    return {"mistakes_by_category": mistakes, "recent_mistakes": recent, "recent_scores": scores,
            "words_saved": words}


def run_tool(name, args):
    if name == "record_mistake":
        db.insert("mistakes", **{k: args[k] for k in ("wrong", "correct", "rule", "category")})
        return "saved"
    if name == "save_word":
        db.insert("words", **{k: args[k] for k in ("word", "meaning", "example")})
        return "saved"
    if name == "get_progress":
        return json.dumps(progress(), ensure_ascii=False)
    return f"error: unknown tool {name}"


def base():
    text = BASE.format(level=db.get_setting("level", "B1"))
    name = db.get_setting("name", "")
    if name:
        text += f"His name is {name}. Speech recognition often gets it wrong, so always use this spelling.\n"
    return text


def client():
    headers = {}
    if os.environ.get("WORKSPACE_ID"):
        headers["anthropic-workspace-id"] = os.environ["WORKSPACE_ID"]
    return anthropic.Anthropic(default_headers=headers)


def reminders():
    """Old mistakes and words the teacher should bring back into the conversation."""
    mistakes = db.query("SELECT DISTINCT wrong, correct FROM mistakes ORDER BY id DESC LIMIT 6")
    words = db.query("SELECT word FROM words ORDER BY random() LIMIT 6")
    text = ""
    if mistakes:
        text += "\nHis recent mistakes. Ask questions that make him use these forms again:\n"
        text += "\n".join(f"- {m['wrong']} -> {m['correct']}" for m in mistakes)
    if words:
        text += "\nWords he is learning. Use one when it fits: " + ", ".join(w["word"] for w in words)
    return text


def chat(mode, text):
    past = db.query("SELECT role, text FROM messages WHERE mode = ? ORDER BY id DESC LIMIT ?", (mode, HISTORY))
    messages = [{"role": m["role"], "content": m["text"]} for m in reversed(past)]
    while messages and messages[0]["role"] != "user":
        messages.pop(0)
    messages.append({"role": "user", "content": text})

    system = base() + (SPEAK if mode == "speak" else ASK) + reminders()
    tools = [RECORD_MISTAKE, SAVE_WORD] + ([GET_PROGRESS] if mode == "ask" else [])
    api = client()
    said, extras = [], []

    for _ in range(MAX_STEPS):
        reply = api.messages.create(model=MODEL, max_tokens=8000, system=system, tools=tools, messages=messages)
        messages.append({"role": "assistant", "content": reply.content})
        said += [b.text.strip() for b in reply.content if b.type == "text" and b.text.strip()]
        calls = [b for b in reply.content if b.type == "tool_use"]
        if not calls:
            break

        results = []
        for call in calls:
            try:
                result = run_tool(call.name, call.input)
                if call.name != "get_progress" and result == "saved":
                    extras.append({"type": call.name, **call.input})
            except Exception as e:
                result = f"error: {type(e).__name__}: {e}"
            results.append({"type": "tool_result", "tool_use_id": call.id, "content": result})
        messages.append({"role": "user", "content": results})

    answer = "\n\n".join(said)
    if not answer:
        raise RuntimeError("the tutor gave no answer, please try again")
    db.insert("messages", mode=mode, role="user", text=text)
    db.insert("messages", mode=mode, role="assistant", text=answer, extras=json.dumps(extras, ensure_ascii=False))
    return {"text": answer, "extras": extras}


def use_tool(prompt, wanted, check):
    """Ask for one tool call and return its input. Asks once more if the result can't be used."""
    system = base() + EXERCISE
    messages = [{"role": "user", "content": f"{prompt}\n\nUse the {wanted['name']} tool."}]
    api = client()
    for _ in range(2):
        reply = api.messages.create(model=MODEL, max_tokens=8000, system=system, tools=[wanted], messages=messages)
        for block in reply.content:
            if block.type == "tool_use" and check(block.input):
                return block.input
    raise RuntimeError("the tutor couldn't finish the exercise, please try again")


def translate(text, part=""):
    if part:
        return use_tool(f"The student is reading this German text:\n{text}\n\n"
                        f"He doesn't understand this part: {part}\nExplain what it means here.",
                        EXPLAIN, lambda r: all(r.get(k) for k in ("word", "meaning", "note", "example")))
    return use_tool(f"Translate this into English:\n{text}", TRANSLATE, lambda r: r.get("translation"))


def good_exercise(content):
    questions = content.get("questions")
    if not isinstance(questions, list) or len(questions) < 3:
        return False
    for q in questions:
        if not isinstance(q, dict) or not q.get("question") or not q.get("answer"):
            return False
        if q.get("options") and q["answer"] not in q["options"]:
            return False
    return True


def create_exercise(kind, topic):
    if kind == "reading":
        prompt = (f"Write a reading comprehension exercise about: {topic or 'an everyday situation in Germany'}.\n"
                  "The German text has 150 to 220 words. Write 5 questions in German about the text: "
                  "3 with options and 2 with a written answer in full sentences. "
                  "The answer to every question must be in the text.")
    else:
        weak = db.query("SELECT wrong, correct, rule, category FROM mistakes ORDER BY id DESC LIMIT 12")
        words = db.query("SELECT word, meaning FROM words ORDER BY random() LIMIT 8")
        prompt = f"Write a homework exercise with 6 short tasks. Topic: {topic or 'choose what helps him most'}.\n"
        if weak:
            prompt += "Practise the rules behind these mistakes, with new sentences:\n"
            prompt += json.dumps(weak, ensure_ascii=False) + "\n"
        if words:
            prompt += "Use some of these words: " + json.dumps(words, ensure_ascii=False) + "\n"
        prompt += ("Mix gap sentences, sentences to translate into German, and as the last task a short text "
                   "of 3 to 4 sentences to write. Leave the text field empty. Each task must have one clear answer, "
                   "except the last.")
    content = use_tool(prompt, CREATE_EXERCISE, good_exercise)
    return db.insert("exercises", kind=kind, content=json.dumps(content, ensure_ascii=False))


def grade_exercise(exercise, answers):
    questions = exercise["content"]["questions"]
    work = [{"question": q["question"], "expected": q["answer"], "options": q.get("options") or [], "student": a}
            for q, a in zip(questions, answers)]
    prompt = ("Correct this work. The expected answer is one possible answer: accept any other correct one. "
              "An empty answer is wrong. For reading questions, judge the content first and mention language "
              "mistakes in the feedback.\n\n"
              f"Text: {exercise['content'].get('text') or 'none'}\n\nWork: {json.dumps(work, ensure_ascii=False)}")
    grade = use_tool(prompt, GRADE, lambda g: isinstance(g.get("results"), list) and len(g["results"]) == len(work))

    # choices have one right answer, so the code decides, not the model
    for item, result in zip(work, grade["results"]):
        if item["options"]:
            result["correct"] = item["student"] == item["expected"]
        elif not item["student"].strip():
            result["correct"] = False
    score = sum(r["correct"] for r in grade["results"]) / len(work)

    for mistake in grade.get("mistakes") or []:
        try:
            run_tool("record_mistake", mistake)
        except (KeyError, TypeError):
            pass
    db.query("UPDATE exercises SET answers = ?, results = ?, score = ? WHERE id = ?",
             (json.dumps(answers, ensure_ascii=False), json.dumps(grade, ensure_ascii=False), score, exercise["id"]))

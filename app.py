import json

import anthropic
from flask import Flask, jsonify, request

import db
import tutor

app = Flask(__name__, static_url_path="")
db.setup()


def public(exercise):
    """The page only gets the answers after the exercise is corrected."""
    if exercise["results"] is None:
        for q in exercise["content"]["questions"]:
            q.pop("answer", None)
    return exercise


@app.errorhandler(anthropic.AuthenticationError)
def bad_key(e):
    return jsonify(error="Claude didn't accept the API key. Check settings.env, then restart the app."), 502


@app.errorhandler(anthropic.APIError)
@app.errorhandler(RuntimeError)
@app.errorhandler(TypeError)
def failed(e):
    app.logger.error(e)
    return jsonify(error=f"That didn't work: {e}"), 502


@app.get("/")
def index():
    return app.send_static_file("index.html")


@app.get("/api/state")
def state():
    chats = {}
    for mode in ("speak", "ask"):
        rows = db.query("SELECT role, text, extras FROM messages WHERE mode = ? ORDER BY id DESC LIMIT 40", (mode,))
        chats[mode] = [{**r, "extras": json.loads(r["extras"] or "[]")} for r in reversed(rows)]
    return jsonify(level=db.get_setting("level", "B1"), name=db.get_setting("name", ""), chats=chats)


@app.post("/api/chat/<mode>")
def chat(mode):
    text = str(request.get_json().get("text", "")).strip()[:4000]
    if mode not in ("speak", "ask") or not text:
        return jsonify(error="Write or say something first."), 400
    return jsonify(tutor.chat(mode, text))


@app.post("/api/chat/<mode>/clear")
def clear(mode):
    request.get_json()
    db.query("DELETE FROM messages WHERE mode = ?", (mode,))
    return jsonify(ok=True)


@app.post("/api/translate")
def translate():
    data = request.get_json()
    text = str(data.get("text", "")).strip()[:4000]
    part = str(data.get("part", "")).strip()[:300]
    if not text:
        return jsonify(error="There is nothing to translate."), 400
    return jsonify(tutor.translate(text, part))


@app.post("/api/words")
def save_word():
    data = request.get_json()
    word, meaning, example = (str(data.get(k, "")).strip()[:300] for k in ("word", "meaning", "example"))
    if not word or not meaning:
        return jsonify(error="The word or its meaning is missing."), 400
    db.insert("words", word=word, meaning=meaning, example=example)
    return jsonify(ok=True)


@app.post("/api/level")
def level():
    value = request.get_json().get("level")
    if value not in ("A1", "A2", "B1", "B2", "C1"):
        return jsonify(error="unknown level"), 400
    db.insert("settings", name="level", value=value)
    return jsonify(ok=True)


@app.post("/api/name")
def name():
    value = " ".join(str(request.get_json().get("name", "")).split())[:40]
    db.insert("settings", name="name", value=value)
    return jsonify(ok=True)


@app.get("/api/exercises/<kind>")
def exercises(kind):
    rows = db.query("SELECT id, content, score FROM exercises WHERE kind = ? ORDER BY id DESC LIMIT 30", (kind,))
    return jsonify([{"id": r["id"], "title": json.loads(r["content"])["title"], "score": r["score"]} for r in rows])


@app.post("/api/exercises/<kind>")
def new_exercise(kind):
    if kind not in ("reading", "homework"):
        return jsonify(error="unknown exercise"), 400
    topic = str(request.get_json().get("topic", "")).strip()[:200]
    return jsonify(public(db.get_exercise(tutor.create_exercise(kind, topic))))


@app.get("/api/exercise/<int:exercise_id>")
def one_exercise(exercise_id):
    exercise = db.get_exercise(exercise_id)
    if exercise is None:
        return jsonify(error="not found"), 404
    return jsonify(public(exercise))


@app.post("/api/exercise/<int:exercise_id>/answers")
def hand_in(exercise_id):
    exercise = db.get_exercise(exercise_id)
    if exercise is None or exercise["results"]:
        return jsonify(error="This exercise is already corrected."), 400
    answers = [str(a)[:2000] for a in request.get_json().get("answers", [])]
    if len(answers) != len(exercise["content"]["questions"]):
        return jsonify(error="Some answers are missing."), 400
    tutor.grade_exercise(exercise, answers)
    return jsonify(db.get_exercise(exercise_id))


@app.get("/api/progress")
def progress():
    return jsonify(
        categories=db.query("SELECT category, COUNT(*) AS count FROM mistakes GROUP BY category ORDER BY count DESC"),
        mistakes=db.query("SELECT wrong, correct, rule FROM mistakes ORDER BY id DESC LIMIT 20"),
        words=db.query("SELECT word, meaning, example FROM words ORDER BY created_at DESC LIMIT 100"),
        done=db.query("SELECT COUNT(*) AS count, AVG(score) AS average FROM exercises WHERE score IS NOT NULL")[0])


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)

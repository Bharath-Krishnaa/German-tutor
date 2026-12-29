import csv
import tempfile
from pathlib import Path

import db
import tutor

# a sentence with one planned mistake, and what a good correction must contain
WRONG = [
    ("Ich habe gestern nach Hause gegangen.", ["bin"]),
    ("Ich bleibe zu Hause, weil ich bin krank.", ["krank bin"]),
    ("Morgen ich gehe zum Arzt.", ["gehe ich"]),
    ("Ich helfe meinen Bruder.", ["meinem"]),
    ("Ich habe ein Termin um neun Uhr.", ["einen"]),
    ("Ich warte auf dem Bus.", ["den Bus", "auf den"]),
    ("Ich interessiere mich an Musik.", ["für"]),
    ("Ich möchte zu kaufen ein Auto.", ["Auto kaufen"]),
    ("Die Kind spielt im Garten.", ["das Kind"]),
    ("Ich fahre mit der Zug nach Berlin.", ["dem Zug", "mit dem"]),
    ("Ich aufstehe um sieben Uhr.", ["stehe"]),
    ("Er hat mich gestern angeruft.", ["angerufen"]),
    ("Ich habe zwei Kind.", ["Kinder"]),
    ("Ich wohne in eine kleine Wohnung.", ["einer kleinen"]),
    ("Wenn ich war ein Kind, habe ich viel Fußball gespielt.", ["als ich"]),
    ("Ich bin älter wie mein Bruder.", ["als"]),
    ("Das ist ein gutes Idee.", ["eine gute"]),
    ("Ich weiß nicht, wo ist der Bahnhof.", ["Bahnhof ist"]),
    ("Ich komme aus die Türkei.", ["der Türkei", "aus der"]),
    ("Sie hat gesagt, dass sie kommt nicht.", ["nicht kommt"]),
]

# correct sentences, where the tutor should not correct anything
RIGHT = [
    "Ich bin gestern mit dem Fahrrad zur Arbeit gefahren.",
    "Weil ich krank bin, bleibe ich heute zu Hause.",
    "Ich habe mich sehr über dein Geschenk gefreut.",
    "Ich weiß nicht, ob er heute kommt.",
    "Meine Schwester wohnt seit drei Jahren in der Schweiz.",
    "Als ich klein war, hatte ich einen Hund.",
    "Ich stelle die Flasche auf den Tisch.",
    "Kannst du mir bitte helfen?",
    "Am Wochenende treffe ich mich mit meinen Freunden.",
    "Ich würde gern mehr Zeit haben.",
]


def corrections(sentence):
    """Say one sentence in a fresh conversation and return what was corrected."""
    for table in ("messages", "mistakes", "words"):
        db.query(f"DELETE FROM {table}")
    tutor.chat("speak", sentence)
    return db.query("SELECT wrong, correct FROM mistakes")


results = []


def report(kind, sentence, found, ok):
    shown = "; ".join(f"{m['wrong']} -> {m['correct']}" for m in found) or "no correction"
    print(f"{'PASS' if ok else 'FAIL'}  {sentence}\n      {shown}")
    results.append([kind, sentence, shown, ok])


with tempfile.TemporaryDirectory() as folder:
    # a separate database, so the test doesn't touch your own mistakes
    db.DB = Path(folder) / "test.db"
    db.setup()

    print("Sentences with a mistake\n")
    for sentence, expected in WRONG:
        found = corrections(sentence)
        ok = any(part.lower() in m["correct"].lower() for m in found for part in expected)
        report("mistake", sentence, found, ok)

    print("\nCorrect sentences\n")
    for sentence in RIGHT:
        found = corrections(sentence)
        report("correct", sentence, found, not found)

with open("results.csv", "w", encoding="utf-8-sig", newline="") as f:
    csv.writer(f).writerows([["type", "sentence", "correction", "passed"], *results])

caught = sum(r[3] for r in results if r[0] == "mistake")
quiet = sum(r[3] for r in results if r[0] == "correct")
print(f"\nMistakes corrected: {caught} of {len(WRONG)}")
print(f"Correct sentences left alone: {quiet} of {len(RIGHT)}")

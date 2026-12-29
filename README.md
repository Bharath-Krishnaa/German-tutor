# German tutor

A German teacher you can talk to. She holds a conversation by voice, shows your mistakes in the margin, and builds homework from the mistakes you made.

## 1. Start page

<img width="1464" height="812" alt="image" src="https://github.com/user-attachments/assets/5a26e709-67a7-448a-95e7-aaee150234b4" />

Choose a situation, such as a doctor's visit, a job interview or the Bürgeramt, and the tutor starts the conversation in German. You can also ignore the topics and just start talking.

Enter your name so that the tutor spells it correctly, because speech recognition often gets names wrong.

## 2. Choose your level

The level at the top right goes from A1 (beginner) to C1 (advanced). It sets how difficult the tutor's German is, in conversations, reading texts and homework.

## 3. Have a conversation

![Screenshot of a conversation](screenshot.png)

Speak or type your answer. The tutor replies aloud and asks something back. Corrections appear in red in the margin, each with a short reason, and new words are shown there too.

If you don't understand something, click a word to see its meaning, or click **Translate** for the whole message.
![Screenshot of a conversation](screenshot.png)




## What it does

| Page | |
|---|---|
| Speak | Conversations and role plays in German, by voice or text. Corrections and new words appear in the margin |
| Ask | Questions about German, explained in English, with a short check question |
| Read | A text at your level with five questions, which are then corrected |
| Homework | Tasks built from your own past mistakes |
| Progress | Weak areas, recent corrections, saved words and scores |

In conversations and reading texts you can click a word, or select a few, to see what they mean.

## How it works

The tutor is an agent loop in plain Python. While it answers, the model can call tools:

| Tool | What it does |
|---|---|
| `record_mistake` | saves a mistake with its correction, rule and type |
| `save_word` | saves a new word with its meaning and an example |
| `get_progress` | reads past mistakes and scores |

The model itself remembers nothing between requests, so the memory is a SQLite database. Before each reply, the latest mistakes and some saved words are added to the instructions, so the tutor brings them up again. Homework is built from the same table.

Multiple choice answers are scored by the code. Written answers are corrected by the model.

Speech recognition and the voice come from the browser.

## Results

`evaluate.py` gives the tutor 30 single sentences, each in a new conversation.

| Test | Result |
|---|---|
| Sentences with a planned mistake, corrected | 19 of 20 |
| Correct sentences left alone | 10 of 10 |

The missed one: for "Wenn ich war ein Kind", the tutor fixed the word order but kept "wenn", where German needs "als".

This is one run with Claude Haiku 5.5, on short typed sentences with common mistakes. It doesn't test speech recognition, long answers, or the quality of the explanations and homework.

## Limits

- It can't judge pronunciation. It only sees the words that the browser recognised.
- Names and unclear words are often misheard.
- The model can be wrong about grammar.
- It is made for one learner on their own computer. There are no user accounts.
- Conversations are sent to the Claude API, and the browser may send your voice to its maker for speech recognition.

## Run it

1. Install the packages: `pip install -r requirements.txt`
2. Create a file called `settings.env`:

```
ANTHROPIC_API_KEY=your-claude-api-key
MODEL=claude-haiku-5-5
```

3. Start it with `python app.py` and open http://localhost:5000 in Chrome or Edge.

To run the test: `python evaluate.py`

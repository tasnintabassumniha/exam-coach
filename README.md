# 🎓 Exam Coach
**Try it here: https://my-exam-coach.streamlit.app**

Upload your lecture PDF, explain a topic in your own words, and see what you really know.

Reading notes again and again feels like learning, but it is hard to know what you can really explain. Exam Coach turns it around: **you teach the AI**, and it checks your explanation against your own notes.

![Exam Coach](screenshot.png)

## What it does

- **Ask your notes:** type a question and get the closest parts of the PDF, with page numbers.
- **Teach the AI:** explain a topic by typing or speaking. The AI compares the *meaning* of your answer with your notes, not the exact words. Your own examples count too.
- **Speak your own language:** explain in Bangla, Hindi, Arabic and more. The app turns it into the language of the PDF.
- **Topic map:** green means you know it, yellow means almost, pink means learn it again, and grey means not yet. Your progress is saved.
- **Focus timer:** 25 minutes of quiet study.

## How it works

1. `pypdf` reads the text of the PDF, and the app cuts it into small parts.
2. `ChromaDB` stores the meaning of each part as numbers, so the app can find the right part for a topic.
3. An AI finds the main idea of the topic in those parts.
4. The AI compares your explanation with that text and answers: right, partly, missing or wrong.
5. Normal Python code turns the answer into a colour and saves it. On your computer it goes into `progress.json`, online it stays in the visitor's browser.

On your own computer the AI is `llama3.2` with Ollama. The online version uses Groq.

Built with Python, Streamlit, ChromaDB, Ollama and Groq.

## Run it on your computer

You need [Python](https://www.python.org/downloads/) (tested with 3.13) and [Ollama](https://ollama.com/download).

```
pip install -r requirements.txt
ollama pull llama3.2
ollama pull qwen3.5:2b-q4_K_M
streamlit run app.py
```

Voice typing needs Chrome or Edge.

## Privacy

- **On your computer:** the PDF and the AI stay on your computer.
- **Online version:** the PDF goes to the website's server, and parts of it and your answers are sent to Groq. Do not upload private papers.
- If you use the **Speak** button, the browser sends your voice to its own online service (Google or Microsoft) to write it down. Typing does not do this.

## Limits

- The AI sometimes gives a wrong mark. The app always shows the main idea from the notes, so you can check.
- It cannot read PDFs that are only scanned photos.
- The topic must be in the PDF.

# AI Tutor — Memory vs. No-Memory Comparison

This folder has the two final code files for your thesis project:

- `tutor_agent.py` — the core tutor engine. Defines the two conditions (`stateless_tutor` = no memory, `memory_augmented_tutor` = RAG memory via ChromaDB) on top of Mistral's Ministral-8B.
- `chat_app.py` — a ChatGPT-style Streamlit interface on top of `tutor_agent.py`, so you can chat with the memory tutor live and see the no-memory tutor's answer to the same question side by side.
- `requirements.txt` — the three Python packages both files need.

## 1. Install Python

You need Python 3.9 or newer. Check what you have:

```
python --version
```

(On some systems the command is `python3` instead of `python`.) If you don't have Python, install it from https://www.python.org/downloads/ — on Windows, tick "Add Python to PATH" during install.

## 2. Put the files in one folder

Put `tutor_agent.py`, `chat_app.py`, and `requirements.txt` all in the same folder — nothing else needs to be there to start.

## 3. Install the required packages

Open a terminal (PowerShell on Windows, Terminal on Mac/Linux) **in that folder**, then run:

```
pip install -r requirements.txt
```

If `pip` isn't recognized, try `pip3` or `python -m pip install -r requirements.txt`.

## 4. Get a Mistral API key

Sign up / log in at https://console.mistral.ai and create an API key (there is a free tier). Copy the key.

## 5. Set the API key as an environment variable

**Windows (PowerShell):**
```
$env:MISTRAL_API_KEY = "your-real-key-here"
```

**Mac / Linux (bash or zsh):**
```
export MISTRAL_API_KEY="your-real-key-here"
```

This only lasts for the current terminal session — if you close the terminal, you'll need to set it again next time before running either script.

## 6. Run it

**Option A — quick command-line demo** (no interface, just prints a short demo to the terminal, good for a first sanity check that everything's wired up):

```
python tutor_agent.py
```

This runs `run_quick_demo()` at the bottom of the file: it asks the tutor the same question twice across two "sessions" for a demo student, once with no memory and once with memory, and prints both answers so you can see the difference immediately.

**Option B — the full chat interface** (what you'll actually want for demos / your professor):

```
python -m streamlit run chat_app.py
```

This opens a browser tab automatically (usually at `http://localhost:8501`). In the sidebar:
1. Pick a student from the dropdown (or choose "+ new student..." and type a name).
2. Click **+ New chat**.
3. Type a question in the chat box at the bottom and press Enter.
4. The main reply is from the memory-augmented tutor. Click **"Compare: a tutor with no memory of this student"** under any reply to see what the no-memory tutor would have said to the same question.
5. Close the tab or stop the terminal (Ctrl+C) any time — your chats are saved to `chat_threads.json` in the same folder and will still be there next time you run the app.

## What gets created automatically

The first time you run either script, two things appear in the folder on their own — you don't need to create them:

- `tutor_memory_db/` — a folder where ChromaDB stores the tutor's long-term memory (one entry per question-and-answer exchange, tagged by student).
- `chat_threads.json` — only created once you run `chat_app.py` and send at least one message; stores your saved chat threads per student.

## Resetting / starting clean

- To wipe **one student's** memory: use the "Clear this student's long-term memory" button in the sidebar of `chat_app.py`.
- To wipe **everything** (all students' memory and all saved chats) and start completely from scratch: close the app, then delete the `tutor_memory_db` folder and the `chat_threads.json` file from the project folder. They'll be recreated empty the next time you run either script.

## Troubleshooting

- **`ERROR: MISTRAL_API_KEY environment variable is not set`** — you opened a new terminal without re-running the `$env:` / `export` command from step 5. Set it again in the terminal you're using to run the script.
- **Rate limit messages while running** — this is expected and handled automatically: the code waits and retries on its own (see `_call_mistral` in `tutor_agent.py`). You don't need to do anything.
- **`streamlit: command not found` / `No module named streamlit`** — the install in step 3 didn't complete, or you're running the command from a different Python environment than the one you installed into. Re-run `pip install -r requirements.txt` in the same terminal you're using to launch the app.

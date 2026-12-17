import sys
import os
import time

print("CHECKPOINT 1: tutor_agent.py started, os imported.", flush=True)
sys.stdout.flush()

os.environ["ANONYMIZED_TELEMETRY"] = "FALSE"

print("CHECKPOINT 2: about to import chromadb...", flush=True)
sys.stdout.flush()

import chromadb

print("CHECKPOINT 3: chromadb imported successfully. About to import groq...", flush=True)
sys.stdout.flush()

from groq import Groq

print("CHECKPOINT 4: groq imported successfully.", flush=True)
sys.stdout.flush()

# NOTE: a real key is hardcoded below as a fallback so you don't have to set
# an environment variable every time. This is convenient but NOT safe to
# share - if you upload this file anywhere (GitHub, a zipped project folder
# you send to someone, your thesis submission), delete the hardcoded string
# below first and regenerate the key at console.groq.com, since anyone who
# gets this file gets your key too.
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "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")
if not GROQ_API_KEY:
    raise SystemExit(
        "ERROR: GROQ_API_KEY environment variable is not set. "
        "In PowerShell, set it like this before running the script:\n"
        '  $env:GROQ_API_KEY = "your-real-key-here"\n'
        "On Mac/Linux, use: export GROQ_API_KEY=\"your-real-key-here\""
    )

groq_client = Groq(api_key=GROQ_API_KEY)

# Hugging Face token - NOT actually required by this project (ChromaDB's
# default embedding model, all-MiniLM-L6-v2, is public and downloads with no
# login). It's set here only as an environment variable so it's available
# automatically in case a future embedding model you switch to needs it.
# Safe to ignore / delete this block if you never see an auth error from
# Hugging Face.
os.environ.setdefault("HF_TOKEN", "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")
os.environ.setdefault("HUGGINGFACEHUB_API_TOKEN", os.environ["HF_TOKEN"])

# This is Groq's free-tier, no-credit-card chat model used as the tutor.
# "llama-3.1-8b-instant" was fully removed from Groq on 08/16/26, so this now
# uses Groq's own documented replacement model instead.
TUTOR_MODEL = "openai/gpt-oss-20b"

print("Setting up long-term memory database (ChromaDB)...", flush=True)
try:
    chroma_client = chromadb.PersistentClient(path="./tutor_memory_db")
    print("ChromaDB client ready. Preparing memory collection (this is the step that may download a small model on first run)...", flush=True)
    memory_collection = chroma_client.get_or_create_collection(name="student_memory")
    print("Memory database is ready.", flush=True)
except Exception as e:
    print(f"ERROR while setting up ChromaDB: {e}", flush=True)
    raise

SYSTEM_PROMPT = (
    "You are a friendly, patient Python programming tutor for beginners. "
    "Explain concepts clearly, use small code examples, and ask questions "
    "to check understanding. Keep responses concise (3-6 sentences)."
)

# --- Rate-limit-safe wrapper around the Groq API call -----------------------
# If Groq's free tier tells us to slow down (a "429 rate limit" style error),
# we wait a bit and try again automatically, instead of the whole script
# crashing. We also specifically detect a decommissioned-model error and
# raise a clear, actionable message instead of a confusing stack trace.

MAX_RETRIES = 6
BASE_WAIT_SECONDS = 8


def _call_groq(messages):
    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = groq_client.chat.completions.create(model=TUTOR_MODEL, messages=messages)
            return response.choices[0].message.content
        except Exception as e:
            last_error = e
            error_text = str(e).lower()

            is_decommissioned = "decommission" in error_text or "model_not_found" in error_text or "does not exist" in error_text
            if is_decommissioned:
                raise RuntimeError(
                    f"The model '{TUTOR_MODEL}' appears to be unavailable on Groq right now "
                    f"(original error: {e}). Open tutor_agent.py and change TUTOR_MODEL to "
                    '"openai/gpt-oss-20b" (Groq\'s documented replacement), then try again.'
                )

            is_rate_limit = (
                "429" in error_text
                or "rate limit" in error_text
                or "rate_limit" in error_text
                or "too many requests" in error_text
            )
            if is_rate_limit and attempt < MAX_RETRIES:
                wait_seconds = BASE_WAIT_SECONDS * attempt
                print(
                    f"  Rate limit hit calling Groq. Waiting {wait_seconds} seconds, "
                    f"then retrying (attempt {attempt}/{MAX_RETRIES})...",
                    flush=True,
                )
                time.sleep(wait_seconds)
                continue
            else:
                # Not a rate-limit problem (or we're out of retries) - stop trying.
                raise
    raise RuntimeError(f"Gave up calling Groq after {MAX_RETRIES} retries. Last error: {last_error}")


def stateless_tutor(student_question):
    """Condition A: no memory. Answers fresh every single time."""
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": student_question},
    ]
    return _call_groq(messages)


def remember_exchange(persona_id, student_question, tutor_answer, session_id="session"):
    doc_id = f"{persona_id}-{session_id}-{memory_collection.count()}"
    memory_collection.add(
        documents=[f"Student asked: {student_question}\nTutor answered: {tutor_answer}"],
        metadatas=[{"persona_id": persona_id, "session_id": session_id}],
        ids=[doc_id],
    )


def recall_relevant_memory(persona_id, student_question, n_results=3):
    if memory_collection.count() == 0:
        return None
    results = memory_collection.query(
        query_texts=[student_question],
        n_results=n_results,
        where={"persona_id": persona_id},
    )
    docs = results.get("documents", [[]])[0]
    if not docs:
        return None
    return "\n---\n".join(docs)


def memory_augmented_tutor(student_question, persona_id, session_id="session"):
    """Condition B: uses long-term memory (ChromaDB) about this specific student."""
    past_context = recall_relevant_memory(persona_id, student_question)
    if past_context:
        context_note = (
            f"Here is relevant history with this specific student from earlier sessions:\n{past_context}\n\n"
            "Use this to avoid re-explaining things they already understand, and to gently "
            "address any misconceptions you've seen before."
        )
    else:
        context_note = "You have no prior history with this student yet."

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT + "\n\n" + context_note},
        {"role": "user", "content": student_question},
    ]
    answer = _call_groq(messages)
    remember_exchange(persona_id, student_question, answer, session_id)
    return answer


def run_quick_demo():
    print("\n--- QUICK DEMO ---")
    print("\n[Session 1] Student asks a question for the first time.")
    q1 = "What is a Python list?"
    print(f"Student: {q1}")
    print(f"Stateless tutor: {stateless_tutor(q1)}")
    print(f"Memory tutor:    {memory_augmented_tutor(q1, 'demo_student', 'session1')}")

    print("\n[Session 2] Same student comes back later and asks a related question.")
    q2 = "Can you remind me what a list is again, and how it's different from a tuple?"
    print(f"Student: {q2}")
    print(f"Stateless tutor: {stateless_tutor(q2)}")
    print(f"Memory tutor:    {memory_augmented_tutor(q2, 'demo_student', 'session2')}")


if __name__ == "__main__":
    run_quick_demo()
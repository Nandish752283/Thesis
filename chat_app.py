"""
chat_app.py

A ChatGPT/Claude-style interface for your real tutor model. Pick a student
from your dataset in the sidebar, start a "New chat" or reopen an old one,
and talk to the tutor. Every reply comes from the real memory-augmented
tutor (Groq + ChromaDB) with a small collapsible section under each answer
showing what a tutor with NO memory would have said instead, so you can
demonstrate the difference live.

Chats are saved to chat_threads.json in this folder, so closing and
reopening the app does not lose anything - "continue chat" really means
continue, even after restarting the app. Any custom student name you type
in and actually chat with is remembered permanently too - once you've sent
at least one message as a custom student, their name stays in the dropdown
forever (it's rebuilt from this same saved file every time the app loads),
so refreshing the page no longer makes them disappear.

Long-term memory itself lives in tutor_memory_db (ChromaDB), same as
before, per student.

HOW TO RUN THIS:
1. Put this file in the same folder as your updated tutor_agent.py.
2. Open PowerShell in that folder.
3. Set your key: $env:GROQ_API_KEY = "your-real-key-here"
4. Run: python -m streamlit run chat_app.py
5. Pick a student on the left, click "+ New chat", and start typing.
   Click an old chat to continue exactly where you left off.
"""

import json
import os
import time

import streamlit as st
import tutor_agent as ta

st.set_page_config(page_title="AI Tutor", page_icon="🎓", layout="wide")

HISTORY_FILE = "chat_threads.json"
KNOWN_PERSONAS = ["alex", "priya", "miguel", "sara", "tariq", "chen", "fatima", "daniel"]
NEW_STUDENT_OPTION = "+ new student..."


def load_all_threads():
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_all_threads(data):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


if "threads" not in st.session_state:
    st.session_state.threads = load_all_threads()  # {persona_id: {thread_id: {"title", "messages":[...]}}}

if "active_thread" not in st.session_state:
    st.session_state.active_thread = None

st.markdown(
    """
    <style>
    section[data-testid="stSidebar"] { background-color: #171a1f; }
    section[data-testid="stSidebar"] * { color: #e7ecf1 !important; }
    section[data-testid="stSidebar"] button { background-color: #262b33 !important; border: none !important; }
    section[data-testid="stSidebar"] button:hover { background-color: #33393f !important; }
    </style>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.markdown("## 🎓 AI Tutor")

    # Build the student list fresh from whatever has actually been saved,
    # so any custom student you've chatted with before shows up here
    # permanently, not just for the current browser session.
    saved_persona_ids = sorted(pid for pid in st.session_state.threads.keys() if pid not in KNOWN_PERSONAS)
    persona_options = KNOWN_PERSONAS + saved_persona_ids + [NEW_STUDENT_OPTION]

    persona_choice = st.selectbox("Student", persona_options, key="persona_select")

    persona_id = None
    if persona_choice == NEW_STUDENT_OPTION:
        typed_name = st.text_input("New student's name", value="", key="new_persona_name").strip()
        if typed_name:
            persona_id = typed_name
        else:
            st.caption("Type a name above to create this student.")
    else:
        persona_id = persona_choice

    if persona_id:
        st.session_state.threads.setdefault(persona_id, {})

        if st.button("+ New chat", use_container_width=True):
            new_id = f"chat_{int(time.time() * 1000)}"
            st.session_state.threads[persona_id][new_id] = {"title": "New chat", "messages": []}
            st.session_state.active_thread = new_id
            save_all_threads(st.session_state.threads)
            st.rerun()

        st.markdown("---")
        st.caption(f"Chats with {persona_id}")

        thread_ids = sorted(st.session_state.threads[persona_id].keys(), reverse=True)
        if not thread_ids:
            st.caption("No chats yet - start one above.")

        for tid in thread_ids:
            thread = st.session_state.threads[persona_id][tid]
            label = thread["title"] or "New chat"
            is_active = tid == st.session_state.active_thread
            cols = st.columns([5, 1])
            with cols[0]:
                if st.button(("• " if is_active else "") + label, key=f"open_{tid}", use_container_width=True):
                    st.session_state.active_thread = tid
                    st.rerun()
            with cols[1]:
                if st.button("✕", key=f"del_{tid}"):
                    del st.session_state.threads[persona_id][tid]
                    if st.session_state.active_thread == tid:
                        st.session_state.active_thread = None
                    save_all_threads(st.session_state.threads)
                    st.rerun()

        st.markdown("---")
        if st.button("Clear this student's long-term memory", use_container_width=True):
            try:
                existing = ta.memory_collection.get(where={"persona_id": persona_id})
                ids_to_delete = existing.get("ids", [])
                if ids_to_delete:
                    ta.memory_collection.delete(ids=ids_to_delete)
                    st.success(f"Cleared {len(ids_to_delete)} stored memories for '{persona_id}'.")
                else:
                    st.info("No stored memories found for this student.")
            except Exception as e:
                st.error(str(e))

if not persona_id:
    st.title("Chat")
    st.info("Pick a student, or type a new student's name, in the sidebar to get started.")
else:
    active_thread_id = st.session_state.active_thread
    threads_for_persona = st.session_state.threads.get(persona_id, {})

    st.title(f"Chat — {persona_id}")

    if active_thread_id is None or active_thread_id not in threads_for_persona:
        st.info("Start a new chat from the sidebar, or click an existing one to continue it.")
    else:
        thread = threads_for_persona[active_thread_id]

        for msg in thread["messages"]:
            with st.chat_message("user"):
                st.write(msg["question"])
            with st.chat_message("assistant", avatar="🎓"):
                st.write(msg["memory_answer"])
                with st.expander("Compare: a tutor with no memory of this student"):
                    st.write(msg["stateless_answer"])

        question = st.chat_input("Message the tutor...")
        if question:
            with st.spinner("Thinking..."):
                try:
                    memory_answer = ta.memory_augmented_tutor(question, persona_id, active_thread_id)
                except Exception as e:
                    memory_answer = f"(Error getting memory-augmented answer: {e})"
                try:
                    stateless_answer = ta.stateless_tutor(question)
                except Exception as e:
                    stateless_answer = f"(Error getting stateless answer: {e})"

            thread["messages"].append({
                "question": question,
                "memory_answer": memory_answer,
                "stateless_answer": stateless_answer,
            })
            if thread["title"] == "New chat" and len(thread["messages"]) == 1:
                thread["title"] = question[:40] + ("..." if len(question) > 40 else "")

            save_all_threads(st.session_state.threads)
            st.rerun()
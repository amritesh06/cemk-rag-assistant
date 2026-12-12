import os
import re
import html
import time

import streamlit as st

from mail_ingest import sync_mail
from rag_utility import (
    process_docoment_to_chroma_db,
    answer_question,
    kb_is_ready,
    build_kb_store,
    KB_DIR,
)

# ----------------------------------------------------------------------------
# Page setup
# ----------------------------------------------------------------------------
st.set_page_config(page_title="CampusMate", page_icon="🎓", layout="centered")

working_dir = os.path.dirname(os.path.abspath(__file__))
upload_dir = os.path.join(working_dir, "uploads")
os.makedirs(upload_dir, exist_ok=True)

BOT_AVATAR = "🎓"
USER_AVATAR = "🙂"

SUGGESTIONS = [
    "What courses does CEMK offer?",
    "Who is the HOD of CSE?",
    "What are the hostel facilities?",
    "How can I contact the college?",
]

# ----------------------------------------------------------------------------
# Styling
# ----------------------------------------------------------------------------
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

:root {
  --accent-1: #6366f1;
  --accent-2: #8b5cf6;
  --soft: rgba(128, 128, 128, 0.10);
  --soft-2: rgba(128, 128, 128, 0.16);
  --line: rgba(128, 128, 128, 0.24);
}

/* Font: only on text containers (never on icon fonts) */
.stApp, .stApp .stMarkdown, .stApp button, .stApp textarea, .stApp input, .stApp label {
  font-family: 'Inter', 'Segoe UI Variable', 'Segoe UI', system-ui, sans-serif;
}

#MainMenu, footer, [data-testid="stDecoration"] { visibility: hidden; height: 0; }
header[data-testid="stHeader"] { background: transparent; }
.block-container { max-width: 800px; padding-top: 1rem; padding-bottom: 8rem; }

/* ---------- hero (empty state) / top bar (during chat) ---------- */
.hero { text-align: center; padding: 1.2rem 0 0.4rem 0; }
.hero .logo {
  width: 64px; height: 64px; margin: 0 auto 12px auto; border-radius: 20px;
  display: flex; align-items: center; justify-content: center; font-size: 32px;
  background: linear-gradient(135deg, var(--accent-1), var(--accent-2));
  box-shadow: 0 12px 32px rgba(99, 102, 241, 0.40);
}
.hero h1 {
  margin: 0; padding: 0; font-size: 2rem; font-weight: 700; letter-spacing: -0.02em; line-height: 1.2;
  background: linear-gradient(90deg, var(--accent-1), var(--accent-2));
  -webkit-background-clip: text; background-clip: text; color: transparent;
}
.hero p { margin: 6px 0 0 0; opacity: 0.7; font-size: 0.95rem; }

.status {
  display: inline-flex; align-items: center; gap: 7px; margin-top: 12px;
  padding: 4px 12px; border-radius: 999px; font-size: 0.75rem;
  background: var(--soft); border: 1px solid var(--line);
}
.dot { width: 7px; height: 7px; border-radius: 50%; background: #22c55e; box-shadow: 0 0 8px #22c55e; }

.topbar {
  display: flex; align-items: center; gap: 12px; padding: 0.3rem 0 0.9rem 0;
  margin-bottom: 0.4rem; border-bottom: 1px solid var(--line);
}
.topbar .mini-logo {
  width: 38px; height: 38px; border-radius: 12px; font-size: 19px; flex: none;
  display: flex; align-items: center; justify-content: center;
  background: linear-gradient(135deg, var(--accent-1), var(--accent-2));
}
.topbar .name { font-weight: 650; font-size: 1.02rem; line-height: 1.2; }
.topbar .status { margin: 2px 0 0 0; padding: 0; background: none; border: none; opacity: 0.7; }

/* ---------- chat rows ---------- */
[data-testid="stChatMessage"] {
  display: flex; align-items: flex-start; gap: 0.65rem;
  background: transparent !important; border: none !important;
  padding: 0.35rem 0 !important;
}

/* avatars: round, with contrast (emoji avatars use stChatMessageAvatarCustom) */
[data-testid="stChatMessageAvatarCustom"] {
  background: linear-gradient(135deg, var(--accent-1), var(--accent-2)) !important;
  border: none !important; border-radius: 50% !important;
  width: 2.1rem !important; height: 2.1rem !important; font-size: 1.05rem;
}
[data-testid="stChatMessage"]:has(.msg-user) [data-testid="stChatMessageAvatarCustom"] {
  background: var(--soft-2) !important;
}
[data-testid="chatAvatarIcon-assistant"], [data-testid="stChatMessageAvatarAssistant"] {
  background: linear-gradient(135deg, var(--accent-1), var(--accent-2)) !important;
  border-radius: 50% !important; width: 2.1rem !important; height: 2.1rem !important;
}
[data-testid="chatAvatarIcon-user"], [data-testid="stChatMessageAvatarUser"] {
  background: var(--soft-2) !important;
  border-radius: 50% !important; width: 2.1rem !important; height: 2.1rem !important;
}

/* bubbles: shrink to fit the text, never full-width */
[data-testid="stChatMessageContent"] {
  flex: 1 1 auto !important; width: auto !important; min-width: 0;
  max-width: min(100% - 3rem, 44rem); overflow-wrap: break-word;
  padding: 0.8rem 1.05rem; border-radius: 18px 18px 18px 6px;
  background: var(--soft); border: 1px solid var(--line);
}
[data-testid="stChatMessageContent"] p,
[data-testid="stChatMessageContent"] li { line-height: 1.62; font-size: 0.96rem; }
[data-testid="stChatMessageContent"] p { margin: 0 0 0.55rem 0; }
[data-testid="stChatMessageContent"] p:last-child { margin-bottom: 0; }
[data-testid="stChatMessageContent"] ul, [data-testid="stChatMessageContent"] ol { margin: 0.2rem 0 0.5rem 0; padding-left: 1.2rem; }
[data-testid="stChatMessageContent"] li { margin-bottom: 0.2rem; }
[data-testid="stChatMessageContent"] [data-testid="stVerticalBlock"] { gap: 0.4rem; }

/* user rows: right side, gradient bubble */
[data-testid="stChatMessage"]:has(.msg-user) {
  flex-direction: row !important; justify-content: flex-end !important; gap: 0.6rem;
}
[data-testid="stChatMessage"]:has(.msg-user) > *:first-child { order: 2; margin: 0 !important; }   /* avatar: far right */
[data-testid="stChatMessage"]:has(.msg-user) [data-testid="stChatMessageContent"] {
  order: 1; margin: 0 !important; flex: 0 1 auto !important;                                         /* bubble: right next to it */
}
[data-testid="stChatMessage"]:has(.msg-user) [data-testid="stChatMessageContent"] {
  flex: 0 1 auto !important;
  background: linear-gradient(135deg, var(--accent-1), var(--accent-2));
  border: none; border-radius: 18px 18px 6px 18px; max-width: min(100% - 3rem, 30rem);
  box-shadow: 0 6px 18px rgba(99, 102, 241, 0.28);
}
.msg-user { color: #fff; white-space: pre-wrap; word-break: break-word; line-height: 1.55; font-size: 0.96rem; padding-bottom: 2px; }

/* time stamps */
.ts { font-size: 0.68rem; line-height: 1.2; opacity: 0.55; margin-top: 6px; }
.msg-user .ts { text-align: right; color: #fff; opacity: 0.75; }

/* tables inside answers */
[data-testid="stChatMessageContent"] table {
  display: block; overflow-x: auto; max-width: 100%; border-collapse: collapse;
  font-size: 0.86rem; margin: 0.3rem 0;
}
[data-testid="stChatMessageContent"] th, [data-testid="stChatMessageContent"] td {
  padding: 0.45rem 0.7rem; border: 1px solid var(--line); text-align: left; vertical-align: top;
}
[data-testid="stChatMessageContent"] th { background: var(--soft-2); font-weight: 600; }

/* the "typing" bubble stays small */
[data-testid="stChatMessageContent"]:has(.typing) { flex: 0 0 auto !important; }

/* Streamlit gives markdown a negative bottom margin that clips bubble padding */
[data-testid="stChatMessageContent"] .stMarkdown,
[data-testid="stChatMessageContent"] [data-testid="stMarkdown"],
[data-testid="stChatMessageContent"] [data-testid="stMarkdownContainer"] { margin-bottom: 0 !important; }

/* typing indicator */
.typing { display: inline-flex; gap: 5px; padding: 0.45rem 0.1rem; }
.typing span {
  width: 8px; height: 8px; border-radius: 50%; background: var(--accent-1);
  opacity: 0.4; animation: bounce 1.2s infinite ease-in-out;
}
.typing span:nth-child(2) { animation-delay: 0.15s; }
.typing span:nth-child(3) { animation-delay: 0.30s; }
@keyframes bounce {
  0%, 80%, 100% { transform: translateY(0); opacity: 0.35; }
  40% { transform: translateY(-6px); opacity: 1; }
}

/* source chips */
.chips-wrap { margin-top: 12px; padding-top: 10px; border-top: 1px dashed var(--line); }
.chips-label { font-size: 0.68rem; letter-spacing: 0.06em; text-transform: uppercase; opacity: 0.55; margin-bottom: 6px; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; }
.chip {
  display: inline-block; max-width: 100%; box-sizing: border-box;
  font-size: 0.74rem; line-height: 1.4; padding: 3px 11px; border-radius: 999px;
  text-decoration: none !important; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  background: rgba(99, 102, 241, 0.13); color: #a5a8ff !important;
  border: 1px solid rgba(99, 102, 241, 0.32);
}
a.chip:hover { background: rgba(99, 102, 241, 0.26); }

/* welcome card */
.welcome {
  text-align: center; padding: 1.3rem 1rem 1.1rem 1rem; margin: 1rem 0 0.9rem 0;
  border-radius: 20px; border: 1px solid var(--line);
  background: linear-gradient(160deg, rgba(99,102,241,0.12), rgba(139,92,246,0.05));
}
.welcome h3 { margin: 0 0 4px 0; padding: 0; font-weight: 650; font-size: 1.2rem; }
.welcome p { margin: 0; opacity: 0.72; font-size: 0.92rem; }

/* buttons */
.stButton > button {
  width: 100%; border-radius: 14px; border: 1px solid var(--line); background: var(--soft);
  padding: 0.55rem 0.9rem; font-weight: 500; transition: all .15s ease;
}
.stButton > button:hover {
  border-color: var(--accent-1); color: #a5a8ff;
  transform: translateY(-1px); box-shadow: 0 6px 16px rgba(99, 102, 241, 0.20);
}

/* toggles / focus rings use the accent colour even without the theme file */
label[data-baseweb="checkbox"]:has(input:checked) > div:first-child { background-color: var(--accent-1) !important; }
[data-testid="stChatInput"] > div:focus-within,
[data-testid="stChatInput"] [data-baseweb="textarea"]:focus-within,
[data-testid="stChatInput"] [data-baseweb="base-input"]:focus-within {
  border-color: var(--accent-1) !important; outline: none !important;
}
[data-testid="stAppDeployButton"], .stDeployButton, .stAppDeployButton { display: none !important; }

/* chat input */
[data-testid="stChatInput"] > div, [data-testid="stChatInput"] [data-baseweb="textarea"], [data-testid="stChatInput"] [data-baseweb="base-input"] {
  border-radius: 28px; border: 1px solid var(--line);
  box-shadow: 0 8px 28px rgba(0, 0, 0, 0.22);
}
[data-testid="stChatInput"] > div:focus-within { border-color: var(--accent-1); box-shadow: 0 8px 28px rgba(99,102,241,0.25); }
[data-testid="stChatInputSubmitButton"] {
  background: linear-gradient(135deg, var(--accent-1), var(--accent-2)) !important;
  border-radius: 50% !important; color: #fff !important;
}

/* sidebar */
section[data-testid="stSidebar"] { border-right: 1px solid var(--line); }
section[data-testid="stSidebar"] .block-container { padding-top: 1.4rem; }
.brand { display: flex; align-items: center; gap: 12px; margin-bottom: 1rem; }
.brand-logo {
  width: 42px; height: 42px; border-radius: 13px; font-size: 21px; flex: none;
  display: flex; align-items: center; justify-content: center;
  background: linear-gradient(135deg, var(--accent-1), var(--accent-2));
  box-shadow: 0 6px 18px rgba(99, 102, 241, 0.35);
}
.brand-name { font-weight: 700; font-size: 1.02rem; line-height: 1.2; }
.brand-sub { font-size: 0.74rem; opacity: 0.6; }
.side-title {
  font-weight: 650; font-size: 0.72rem; letter-spacing: 0.08em; text-transform: uppercase;
  opacity: 0.6; margin: 1.1rem 0 0.4rem 0;
}
[data-testid="stFileUploaderDropzone"] {
  border: 1.5px dashed var(--line); border-radius: 14px; background: var(--soft); padding: 0.8rem;
}
[data-testid="stExpander"] { border-radius: 14px; border: 1px solid var(--line); }

/* phones */
@media (max-width: 640px) {
  .block-container { padding-left: 0.8rem; padding-right: 0.8rem; }
  [data-testid="stChatMessageContent"] { max-width: calc(100% - 2.8rem); padding: 0.7rem 0.85rem; }
  .hero h1 { font-size: 1.6rem; }
}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

# ----------------------------------------------------------------------------
# State
# ----------------------------------------------------------------------------
if "messages" not in st.session_state:
    st.session_state.messages = []   # {"role", "content", "time", "sources", "docs"}

# ----------------------------------------------------------------------------
# Knowledge base (built automatically the first time)
# ----------------------------------------------------------------------------
if not kb_is_ready():
    if not os.path.isdir(KB_DIR):
        st.error(
            f"Knowledge-base folder not found: {KB_DIR}\n\n"
            "Unzip cemk-rag-data.zip next to main.py."
        )
        st.stop()
    with st.spinner("Setting things up — building the knowledge base (first run only)..."):
        n = build_kb_store()
    st.toast(f"Knowledge base ready ({n} chunks)", icon="✅")

# ----------------------------------------------------------------------------
# Sidebar
# ----------------------------------------------------------------------------
with st.sidebar:
    st.markdown(
        '<div class="brand"><div class="brand-logo">🎓</div>'
        '<div><div class="brand-name">CampusMate</div>'
        '<div class="brand-sub">College knowledge chatbot</div></div></div>',
        unsafe_allow_html=True,
    )

    if st.button("＋  New chat", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

    st.markdown('<div class="side-title">Extra sources</div>', unsafe_allow_html=True)

    use_upload = False
    uploaded_file = st.file_uploader("Add a PDF", type=["pdf"], label_visibility="collapsed")
    if uploaded_file is not None:
        file_key = f"{uploaded_file.name}:{uploaded_file.size}"
        if st.session_state.get("processed_file") != file_key:
            save_path = os.path.join(upload_dir, os.path.basename(uploaded_file.name))
            with open(save_path, "wb") as f:
                f.write(uploaded_file.getbuffer())
            try:
                with st.spinner("Reading PDF..."):
                    process_docoment_to_chroma_db(save_path)
                st.session_state["processed_file"] = file_key
            except Exception as e:
                st.session_state.pop("processed_file", None)
                st.error(f"Could not process the PDF: {e}")
        if st.session_state.get("processed_file") == file_key:
            use_upload = st.toggle("Search my PDF", value=True)

    use_mail = st.toggle("Search my emails", value=False)
    if use_mail and st.button("Sync mail now", use_container_width=True):
        try:
            with st.spinner("Fetching new emails..."):
                n = sync_mail()
            st.success(f"Indexed {n} new email chunks.")
        except Exception as e:
            st.error(f"Mail sync failed: {e}")

    st.markdown('<div class="side-title">Advanced</div>', unsafe_allow_html=True)
    show_debug = st.toggle("Show retrieved text", value=False)
    if st.button("Rebuild knowledge base", use_container_width=True):
        with st.spinner("Rebuilding..."):
            n = build_kb_store()
        st.success(f"Rebuilt ({n} chunks).")

# ----------------------------------------------------------------------------
# Input first (it is pinned to the bottom anyway) so the welcome screen
# disappears as soon as a question is sent.
# ----------------------------------------------------------------------------
typed = st.chat_input("Message with CampusMate...")
prompt = st.session_state.pop("pending", None) or typed

history_before = list(st.session_state.messages)
if prompt:
    st.session_state.messages.append(
        {"role": "user", "content": prompt, "time": time.strftime("%H:%M")}
    )

# ----------------------------------------------------------------------------
# Header
# ----------------------------------------------------------------------------
STATUS = '<span class="status"><span class="dot"></span>Knowledge base online</span>'
if st.session_state.messages:
    st.markdown(
        f'<div class="topbar"><div class="mini-logo">🎓</div>'
        f'<div><div class="name">CEMK Assistant</div>{STATUS}</div></div>',
        unsafe_allow_html=True,
    )
else:
    st.markdown(
        f"""<div class="hero"><div class="logo">🎓</div><h1>CampusMate</h1>
<p>Ask about courses, fees, faculty, admissions and campus life</p>{STATUS}</div>""",
        unsafe_allow_html=True,
    )


# ----------------------------------------------------------------------------
# Rendering helpers
# ----------------------------------------------------------------------------
def short_label(section):
    s = (section or "source").strip()
    if s.startswith("Email:"):
        return "✉ " + s[6:].split(" — ")[0].strip()
    s = s.split(">")[-1].strip()
    s = re.sub(r"^\d+(?:\.\d+)*\.?\s*", "", s)          # drop numbering like "3.2 "
    return s or "source"


def render_chips(sources):
    seen, chips = set(), []
    for s in sources or []:
        label = short_label(s.get("section"))
        if label in seen:
            continue
        seen.add(label)
        text = html.escape(label if len(label) <= 42 else label[:41] + "…")
        url = s.get("url") or ""
        if url.startswith("http"):
            chips.append(f'<a class="chip" href="{html.escape(url)}" target="_blank" title="{html.escape(label)}">↗ {text}</a>')
        else:
            chips.append(f'<span class="chip" title="{html.escape(label)}">{text}</span>')
        if len(chips) == 4:
            break
    if chips:
        st.markdown(
            '<div class="chips-wrap"><div class="chips-label">Sources</div>'
            f'<div class="chips">{"".join(chips)}</div></div>',
            unsafe_allow_html=True,
        )


def render_debug(docs):
    if show_debug and docs:
        with st.expander("Retrieved text sent to the model"):
            for i, d in enumerate(docs, 1):
                st.markdown(f"**Excerpt {i}** — {d['section']}")
                st.code(d["text"], language="markdown")


def stamp(m):
    return f'<div class="ts">{html.escape(m.get("time", ""))}</div>' if m.get("time") else ""


def render_message(m):
    if m["role"] == "user":
        with st.chat_message("user", avatar=USER_AVATAR):
            st.markdown(
                f'<div class="msg-user">{html.escape(m["content"])}{stamp(m)}</div>',
                unsafe_allow_html=True,
            )
    else:
        with st.chat_message("assistant", avatar=BOT_AVATAR):
            st.markdown(m["content"])
            render_chips(m.get("sources"))
            if m.get("time"):
                st.markdown(stamp(m), unsafe_allow_html=True)
            render_debug(m.get("docs"))


TYPING = '<div class="typing"><span></span><span></span><span></span></div>'


def reveal(placeholder, text):
    """Typewriter effect (skipped for long answers so they never feel slow)."""
    words = text.split(" ")
    if len(words) > 220:
        placeholder.markdown(text)
        return
    buf = ""
    for i in range(0, len(words), 3):
        buf += " ".join(words[i:i + 3]) + " "
        placeholder.markdown(buf + "▌")
        time.sleep(0.03)
    placeholder.markdown(text)


# ----------------------------------------------------------------------------
# Conversation
# ----------------------------------------------------------------------------
if not st.session_state.messages:
    st.markdown(
        """<div class="welcome"><h3>👋 Hi! How can I help you today?</h3>
<p>I answer from the official CEMK knowledge base. Try one of these:</p></div>""",
        unsafe_allow_html=True,
    )
    cols = st.columns(2)
    for i, q in enumerate(SUGGESTIONS):
        if cols[i % 2].button(q, key=f"sugg_{i}", use_container_width=True):
            st.session_state["pending"] = q
            st.rerun()

for m in st.session_state.messages:
    render_message(m)

# ----------------------------------------------------------------------------
# Answer the new question
# ----------------------------------------------------------------------------
if prompt:
    with st.chat_message("assistant", avatar=BOT_AVATAR):
        slot = st.empty()
        slot.markdown(TYPING, unsafe_allow_html=True)
        try:
            answer, sources, docs = answer_question(
                prompt,
                include_upload=use_upload,
                include_mail=use_mail,
                history=history_before,
            )
            reveal(slot, answer)
            doc_info = [
                {
                    "section": d.metadata.get("section") or d.metadata.get("source", "uploaded PDF"),
                    "text": d.page_content,
                }
                for d in docs
            ]
            now = time.strftime("%H:%M")
            render_chips(sources)
            st.markdown(f'<div class="ts">{now}</div>', unsafe_allow_html=True)
            render_debug(doc_info)
            st.session_state.messages.append(
                {"role": "assistant", "content": answer, "time": now, "sources": sources, "docs": doc_info}
            )
        except Exception as e:
            err = f"⚠️ Sorry, something went wrong: {e}"
            slot.markdown(err)
            st.session_state.messages.append(
                {"role": "assistant", "content": err, "time": time.strftime("%H:%M")}
            )

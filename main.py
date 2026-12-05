import os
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
st.set_page_config(page_title="CEMK Assistant", page_icon="🎓", layout="centered")

working_dir = os.path.dirname(os.path.abspath(__file__))
upload_dir = os.path.join(working_dir, "uploads")
os.makedirs(upload_dir, exist_ok=True)

BOT_AVATAR = "🎓"
USER_AVATAR = "🧑"

SUGGESTIONS = [
    "What courses does CEMK offer?",
    "Who is the HOD of CSE?",
    "What are the hostel facilities?",
    "How can I contact the college?",
]

# ----------------------------------------------------------------------------
# Styling (works in both light and dark theme)
# ----------------------------------------------------------------------------
st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

:root {
  --accent-1: #6366f1;
  --accent-2: #8b5cf6;
  --soft: rgba(128, 128, 128, 0.10);
  --line: rgba(128, 128, 128, 0.22);
}

html, body, [class*="css"], .stMarkdown, .stTextInput, .stTextArea, button {
  font-family: 'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif !important;
}

#MainMenu, footer { visibility: hidden; }
header[data-testid="stHeader"] { background: transparent; }
.block-container { max-width: 820px; padding-top: 1.2rem; padding-bottom: 6rem; }

/* ---------- hero / header ---------- */
.hero { text-align: center; padding: 0.6rem 0 1.1rem 0; }
.hero .logo {
  width: 58px; height: 58px; margin: 0 auto 10px auto; border-radius: 18px;
  display: flex; align-items: center; justify-content: center; font-size: 30px;
  background: linear-gradient(135deg, var(--accent-1), var(--accent-2));
  box-shadow: 0 10px 30px rgba(99, 102, 241, 0.35);
}
.hero h1 {
  margin: 0; font-size: 1.9rem; font-weight: 700; letter-spacing: -0.02em;
  background: linear-gradient(90deg, var(--accent-1), var(--accent-2));
  -webkit-background-clip: text; background-clip: text; color: transparent;
}
.hero p { margin: 4px 0 0 0; opacity: 0.7; font-size: 0.95rem; }
.status {
  display: inline-flex; align-items: center; gap: 7px; margin-top: 10px;
  padding: 4px 12px; border-radius: 999px; font-size: 0.78rem;
  background: var(--soft); border: 1px solid var(--line);
}
.dot { width: 8px; height: 8px; border-radius: 50%; background: #22c55e; box-shadow: 0 0 8px #22c55e; }

/* ---------- chat bubbles ---------- */
[data-testid="stChatMessage"] {
  background: transparent; border: none; padding: 0.35rem 0; gap: 0.7rem;
  align-items: flex-start;
}
[data-testid="stChatMessage"] [data-testid="stChatMessageContent"] {
  border-radius: 18px; padding: 0.7rem 1rem; max-width: 86%;
  background: var(--soft); border: 1px solid var(--line);
  border-top-left-radius: 6px;
}
[data-testid="stChatMessage"] p { margin-bottom: 0.45rem; line-height: 1.6; }
[data-testid="stChatMessage"] p:last-child { margin-bottom: 0; }

/* user messages: right aligned, gradient bubble */
[data-testid="stChatMessage"]:has(.msg-user) { flex-direction: row-reverse; }
[data-testid="stChatMessage"]:has(.msg-user) [data-testid="stChatMessageContent"] {
  background: linear-gradient(135deg, var(--accent-1), var(--accent-2));
  border: none; color: #fff; border-radius: 18px; border-top-right-radius: 6px;
  box-shadow: 0 6px 18px rgba(99, 102, 241, 0.28);
}
[data-testid="stChatMessage"]:has(.msg-user) [data-testid="stChatMessageContent"] * { color: #fff !important; }
.msg-user, .msg-bot { display: none; }

/* ---------- source chips ---------- */
.chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
.chip {
  font-size: 0.72rem; padding: 3px 10px; border-radius: 999px; text-decoration: none !important;
  background: rgba(99, 102, 241, 0.12); color: var(--accent-1) !important;
  border: 1px solid rgba(99, 102, 241, 0.30); white-space: nowrap; max-width: 100%;
  overflow: hidden; text-overflow: ellipsis;
}
a.chip:hover { background: rgba(99, 102, 241, 0.22); }

/* ---------- welcome card ---------- */
.welcome {
  text-align: center; padding: 1.6rem 1rem 1rem 1rem; margin: 0.4rem 0 1rem 0;
  border-radius: 22px; border: 1px solid var(--line);
  background: linear-gradient(160deg, rgba(99,102,241,0.10), rgba(139,92,246,0.05));
}
.welcome h3 { margin: 0 0 4px 0; font-weight: 650; }
.welcome p { margin: 0; opacity: 0.72; }

/* ---------- buttons ---------- */
.stButton > button {
  border-radius: 14px; border: 1px solid var(--line); background: var(--soft);
  padding: 0.55rem 0.9rem; font-weight: 500; transition: all .15s ease; width: 100%;
}
.stButton > button:hover {
  border-color: var(--accent-1); color: var(--accent-1);
  transform: translateY(-1px); box-shadow: 0 6px 16px rgba(99, 102, 241, 0.18);
}

/* ---------- chat input ---------- */
[data-testid="stChatInput"] > div {
  border-radius: 26px; border: 1px solid var(--line);
  box-shadow: 0 8px 28px rgba(0, 0, 0, 0.10);
}
[data-testid="stChatInput"] > div:focus-within { border-color: var(--accent-1); }
[data-testid="stChatInputSubmitButton"] {
  background: linear-gradient(135deg, var(--accent-1), var(--accent-2)) !important;
  border-radius: 50% !important; color: #fff !important;
}

/* ---------- sidebar ---------- */
section[data-testid="stSidebar"] { border-right: 1px solid var(--line); }
.side-title { font-weight: 650; font-size: 0.95rem; margin: 0.2rem 0 0.3rem 0; }
.side-note { font-size: 0.78rem; opacity: 0.65; margin-bottom: 0.5rem; }
[data-testid="stExpander"] { border-radius: 14px; border: 1px solid var(--line); }
</style>
""",
    unsafe_allow_html=True,
)

# ----------------------------------------------------------------------------
# State
# ----------------------------------------------------------------------------
if "messages" not in st.session_state:
    st.session_state.messages = []   # {"role", "content", "sources", "docs"}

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
    st.markdown("### 🎓 CEMK Assistant")

    if st.button("➕  New chat"):
        st.session_state.messages = []
        st.rerun()

    st.markdown('<div class="side-title">Sources</div>', unsafe_allow_html=True)
    st.markdown('<div class="side-note">College knowledge base is always on.</div>', unsafe_allow_html=True)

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
            use_upload = st.toggle("📄 Search my PDF", value=True)

    use_mail = st.toggle("✉️ Search my emails", value=False)
    if use_mail and st.button("🔄  Sync mail now"):
        try:
            with st.spinner("Fetching new emails..."):
                n = sync_mail()
            st.success(f"Indexed {n} new email chunks.")
        except Exception as e:
            st.error(f"Mail sync failed: {e}")

    st.divider()
    show_debug = st.toggle("🛠 Show retrieved text", value=False)
    if st.button("♻️  Rebuild knowledge base"):
        with st.spinner("Rebuilding..."):
            n = build_kb_store()
        st.success(f"Rebuilt ({n} chunks).")

# ----------------------------------------------------------------------------
# Input first (it is pinned to the bottom of the page anyway), so that the
# welcome card disappears as soon as the first question is sent.
# ----------------------------------------------------------------------------
typed = st.chat_input("Ask anything about CEMK...")
prompt = st.session_state.pop("pending", None) or typed

history_before = list(st.session_state.messages)
if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})

# ----------------------------------------------------------------------------
# Header
# ----------------------------------------------------------------------------
st.markdown(
    """
<div class="hero">
  <div class="logo">🎓</div>
  <h1>CEMK Assistant</h1>
  <p>Ask about courses, fees, faculty, admissions and campus life</p>
  <span class="status"><span class="dot"></span>Knowledge base online</span>
</div>
""",
    unsafe_allow_html=True,
)


# ----------------------------------------------------------------------------
# Rendering helpers
# ----------------------------------------------------------------------------
def render_chips(sources):
    chips = []
    for s in (sources or [])[:5]:
        label = html.escape((s.get("section") or "source")[:60])
        url = s.get("url") or ""
        if url.startswith("http"):
            chips.append(f'<a class="chip" href="{html.escape(url)}" target="_blank">🔗 {label}</a>')
        else:
            chips.append(f'<span class="chip">📌 {label}</span>')
    if chips:
        st.markdown(f'<div class="chips">{"".join(chips)}</div>', unsafe_allow_html=True)


def render_debug(docs):
    if show_debug and docs:
        with st.expander("Retrieved text sent to the model"):
            for i, d in enumerate(docs, 1):
                st.markdown(f"**Excerpt {i}** — {d['section']}")
                st.code(d["text"], language="markdown")


def render_message(m):
    if m["role"] == "user":
        with st.chat_message("user", avatar=USER_AVATAR):
            st.markdown('<span class="msg-user"></span>', unsafe_allow_html=True)
            st.markdown(m["content"])
    else:
        with st.chat_message("assistant", avatar=BOT_AVATAR):
            st.markdown('<span class="msg-bot"></span>', unsafe_allow_html=True)
            st.markdown(m["content"])
            render_chips(m.get("sources"))
            render_debug(m.get("docs"))


def typewriter(text):
    for word in text.split(" "):
        yield word + " "
        time.sleep(0.008)


# ----------------------------------------------------------------------------
# Conversation
# ----------------------------------------------------------------------------
if not st.session_state.messages:
    st.markdown(
        """
<div class="welcome">
  <h3>👋 Hi! How can I help you today?</h3>
  <p>I answer from the official CEMK knowledge base. Try one of these:</p>
</div>
""",
        unsafe_allow_html=True,
    )
    cols = st.columns(2)
    for i, q in enumerate(SUGGESTIONS):
        if cols[i % 2].button(q, key=f"sugg_{i}"):
            st.session_state["pending"] = q
            st.rerun()

for m in st.session_state.messages:
    render_message(m)

# ----------------------------------------------------------------------------
# Answer the new question
# ----------------------------------------------------------------------------
if prompt:
    with st.chat_message("assistant", avatar=BOT_AVATAR):
        st.markdown('<span class="msg-bot"></span>', unsafe_allow_html=True)
        try:
            with st.spinner("Searching the knowledge base..."):
                answer, sources, docs = answer_question(
                    prompt,
                    include_upload=use_upload,
                    include_mail=use_mail,
                    history=history_before,
                )
            st.write_stream(typewriter(answer))
            doc_info = [
                {
                    "section": d.metadata.get("section") or d.metadata.get("source", "uploaded PDF"),
                    "text": d.page_content,
                }
                for d in docs
            ]
            render_chips(sources)
            render_debug(doc_info)
            st.session_state.messages.append(
                {"role": "assistant", "content": answer, "sources": sources, "docs": doc_info}
            )
        except Exception as e:
            err = f"⚠️ Sorry, something went wrong: {e}"
            st.markdown(err)
            st.session_state.messages.append({"role": "assistant", "content": err})

"""
Index your mailbox into a local vector store (read-only, via IMAP).

Setup (Gmail):
  1. Turn on 2-Step Verification, then create an App Password:
     https://myaccount.google.com/apppasswords
  2. Put the settings in environment variables (or in config.json):
       MAIL_USER          = you@gmail.com
       MAIL_APP_PASSWORD  = the 16-character app password
       MAIL_IMAP_HOST     = imap.gmail.com        (default)
       MAIL_FOLDERS       = INBOX                 (comma separated, default INBOX)
       MAIL_SINCE         = 01-Jan-2026           (optional: ignore older mail)
  3. Run:  python mail_ingest.py        (re-run any time: only NEW mail is added)
"""
import os
import re
import json
import html
import imaplib
import email
from email import policy
from email.utils import parsedate_to_datetime

working_dir = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(working_dir, "mail_state.json")
MAX_PER_RUN = int(os.environ.get("MAIL_MAX_PER_RUN", "500"))


def _cfg(name, default=None):
    v = os.environ.get(name)
    if v:
        return v
    try:
        with open(os.path.join(working_dir, "config.json")) as f:
            return json.load(f).get(name, default)
    except Exception:
        return default


# ---------------------------------------------------------------- parsing (pure stdlib)
def _html_to_text(raw):
    raw = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</li>", "\n", raw)
    raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    return html.unescape(raw)


def _clean(text):
    lines = [l.rstrip() for l in text.splitlines() if not l.lstrip().startswith(">")]  # drop quoted replies
    text = "\n".join(lines)
    text = re.sub(r"[ \t\xa0]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def parse_message(raw_bytes):
    """raw RFC-822 bytes -> dict(subject, sender, to, date_iso, date_ts, message_id, attachments, body)"""
    msg = email.message_from_bytes(raw_bytes, policy=policy.default)

    date_iso, date_ts = "", 0
    try:
        dt = parsedate_to_datetime(str(msg["date"]))
        date_iso, date_ts = dt.isoformat(), int(dt.timestamp())
    except Exception:
        pass

    body = ""
    part = msg.get_body(preferencelist=("plain", "html"))
    if part is not None:
        try:
            body = part.get_content()
            if part.get_content_type() == "text/html":
                body = _html_to_text(body)
        except Exception:
            body = ""

    attachments = [p.get_filename() for p in msg.iter_attachments() if p.get_filename()]

    return {
        "subject": str(msg["subject"] or "(no subject)"),
        "sender": str(msg["from"] or ""),
        "to": str(msg["to"] or ""),
        "date_iso": date_iso,
        "date_ts": date_ts,
        "message_id": str(msg["message-id"] or "").strip(),
        "attachments": attachments,
        "body": _clean(body),
    }


def message_to_chunks(m, folder, uid, max_chars=1000):
    """-> list of (id, text, metadata). Every chunk repeats the mail header so it stays searchable."""
    header = (
        f"Email | Subject: {m['subject']}\nFrom: {m['sender']}\nTo: {m['to']}\nDate: {m['date_iso']}\n"
        + (f"Attachments: {', '.join(m['attachments'])}\n" if m["attachments"] else "")
    )
    body = m["body"] or "(empty body)"
    pieces, cur = [], ""
    for para in body.split("\n"):
        while len(para) > max_chars:
            if cur:
                pieces.append(cur); cur = ""
            pieces.append(para[:max_chars]); para = para[max_chars:]
        if cur and len(cur) + len(para) + 1 > max_chars:
            pieces.append(cur); cur = para
        else:
            cur = f"{cur}\n{para}" if cur else para
    if cur.strip():
        pieces.append(cur)

    base = m["message_id"] or f"{folder}:{uid}"
    meta = {
        "source_file": "email",
        "section": f"Email: {m['subject']} — from {m['sender']} ({m['date_iso'][:10]})",
        "category": "email",
        "subject": m["subject"],
        "sender": m["sender"],
        "date": m["date_iso"],
        "date_ts": m["date_ts"],
        "folder": folder,
        "source_url": "",
    }
    return [(f"{base}#{i}", f"{header}\n{piece}", dict(meta)) for i, piece in enumerate(pieces)]


# ---------------------------------------------------------------- IMAP sync
def _load_state():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except Exception:
        return {}


def _save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f)


def sync_mail():
    """Fetch new mail (read-only) and add it to the vector store. Returns number of chunks added."""
    user, pwd = _cfg("MAIL_USER"), _cfg("MAIL_APP_PASSWORD")
    if not user or not pwd:
        raise RuntimeError("Set MAIL_USER and MAIL_APP_PASSWORD (environment variables or config.json).")
    host = _cfg("MAIL_IMAP_HOST", "imap.gmail.com")
    folders = [f.strip() for f in _cfg("MAIL_FOLDERS", "INBOX").split(",") if f.strip()]
    since = _cfg("MAIL_SINCE")

    from rag_utility import _store, MAIL_PERSIST_DIR, MAIL_COLLECTION   # heavy imports only when syncing
    from langchain_core.documents import Document

    db = _store(MAIL_PERSIST_DIR, MAIL_COLLECTION)

    state = _load_state()
    total, budget, done = 0, MAX_PER_RUN, 0

    def flush():
        db.save()
        _save_state(state)

    imap = imaplib.IMAP4_SSL(host)
    try:
        imap.login(user, pwd)
        for folder in folders:
            if budget <= 0:
                break
            typ, _ = imap.select(f'"{folder}"', readonly=True)      # readonly: never marks mail as read
            if typ != "OK":
                print(f"! cannot open folder {folder}")
                continue
            uidvalidity = int(imap.response("UIDVALIDITY")[1][0])
            st = state.get(folder, {})
            if st.get("uidvalidity") != uidvalidity:                  # mailbox was rebuilt -> start over
                st = {"uidvalidity": uidvalidity, "last_uid": 0}
            last = st["last_uid"]

            criteria = ["UID", f"{last + 1}:*"]
            if since:
                criteria += ["SINCE", since]
            typ, data = imap.uid("SEARCH", None, *criteria)
            uids = sorted(int(u) for u in data[0].split() if int(u) > last)   # "n:*" always returns the newest mail
            uids = uids[:budget]

            for uid in uids:
                typ, msg_data = imap.uid("FETCH", str(uid), "(BODY.PEEK[])")
                if typ != "OK" or not msg_data or not isinstance(msg_data[0], tuple):
                    continue
                chunks = message_to_chunks(parse_message(msg_data[0][1]), folder, uid)
                db.add_documents(
                    [Document(page_content=t, metadata=md) for _, t, md in chunks],
                    ids=[i for i, _, _ in chunks],                    # same mail -> same ids -> no duplicates
                    save=False,
                )
                total += len(chunks)
                st["last_uid"] = uid
                state[folder] = st
                done += 1
                if done % 25 == 0:                                    # save vectors + progress together
                    flush()
            budget -= len(uids)
            state[folder] = st
            print(f"{folder}: {len(uids)} new mails")
    finally:
        try:
            flush()                      # vectors and progress are always saved together
        finally:
            try:
                imap.logout()
            except Exception:
                pass
    return total


if __name__ == "__main__":
    print(f"Indexed {sync_mail()} new chunks.")

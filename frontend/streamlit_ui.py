import html
import os
import requests
import streamlit as st

API_URL = os.getenv("API_URL", "http://127.0.0.1:8000")

st.set_page_config(page_title="Knowledge Assistant", page_icon="✦", layout="centered",
                   initial_sidebar_state="expanded")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Source+Serif+4:opsz,wght@8..60,500;8..60,600&display=swap');

:root {
    --bg: #FAF9F5;
    --sidebar: #F2F0E8;
    --card: #FFFFFF;
    --text: #2B2A27;
    --muted: #7A766C;
    --border: #E6E2D6;
    --accent: #C96442;
    --accent-dark: #B0543A;
    --accent-soft: #F5E6DE;
    --user-bubble: #EFEBE0;
}

/* ---------- Base ---------- */
.stApp { background: var(--bg); color: var(--text); color-scheme: light; }
.stApp, .stApp p, .stApp label, .stApp input, .stApp textarea, .stApp button {
    font-family: 'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif;
}
#MainMenu, footer, [data-testid="stAppDeployButton"], .stAppDeployButton { display: none; }
header[data-testid="stHeader"] { background: transparent !important; }
.block-container { max-width: 780px; padding-top: 2.5rem; padding-bottom: 7rem; }

/* ---------- Brand ---------- */
.logo {
    display: inline-flex; align-items: center; justify-content: center;
    width: 30px; height: 30px; border-radius: 9px;
    background: var(--accent); color: #fff; font-size: 1rem;
}
.logo-lg { width: 46px; height: 46px; border-radius: 13px; font-size: 1.5rem; }
.brand {
    display: flex; align-items: center; gap: .55rem; margin-bottom: .9rem;
    font-family: 'Source Serif 4', Georgia, serif; font-size: 1.3rem; font-weight: 600;
}

/* ---------- Sidebar ---------- */
[data-testid="stSidebar"] { background: var(--sidebar); border-right: 1px solid var(--border); }
[data-testid="stSidebar"] .stButton button {
    justify-content: flex-start; border-radius: 10px; border: 1px solid transparent;
    background: transparent; color: var(--text); font-size: .9rem; padding: .45rem .75rem;
}
[data-testid="stSidebar"] .stButton button:hover { background: #E8E4D8; color: var(--text); border-color: transparent; }
[class*="st-key-open_"] button p { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

[data-testid="stSidebar"] button[kind="primary"],
[data-testid="stSidebar"] [data-testid="stBaseButton-primary"] {
    background: var(--accent-soft) !important; color: var(--accent) !important;
    font-weight: 600; border: 1px solid transparent !important;
}

.st-key-new_chat button {
    background: var(--accent) !important; color: #fff !important;
    justify-content: center !important; font-weight: 600; box-shadow: 0 1px 3px rgba(0,0,0,.1);
}
.st-key-new_chat button:hover { background: var(--accent-dark) !important; color: #fff !important; }

[class*="st-key-del_"] button { justify-content: center !important; opacity: .4; padding: .45rem .3rem; }
[class*="st-key-del_"] button:hover { opacity: 1; background: #F6DCD3 !important; }

.st-key-logout_btn button {
    justify-content: center !important; background: var(--card) !important;
    border: 1px solid var(--border) !important;
}

.side-label {
    font-size: .72rem; letter-spacing: .08em; text-transform: uppercase;
    color: var(--muted); font-weight: 600; margin: 1.1rem 0 .4rem;
}
.user-chip {
    display: flex; align-items: center; gap: .6rem; padding: .5rem .65rem; margin-bottom: .9rem;
    background: var(--card); border: 1px solid var(--border); border-radius: 12px; font-size: .9rem;
}
.user-chip .av {
    width: 28px; height: 28px; border-radius: 50%; background: var(--text); color: #fff;
    display: flex; align-items: center; justify-content: center; font-weight: 600; font-size: .8rem;
}
.doc-item {
    padding: .4rem .65rem; margin-bottom: .35rem; border-radius: 8px; font-size: .85rem;
    background: var(--card); border: 1px solid var(--border);
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.doc-empty { font-size: .85rem; color: var(--muted); }

/* ---------- Empty chat ---------- */
.hero { text-align: center; margin: 15vh 0 2rem; }
.hero-title {
    display: flex; align-items: center; justify-content: center; gap: .75rem;
    font-family: 'Source Serif 4', Georgia, serif; font-size: 2.4rem; font-weight: 500;
}
.hero-sub { color: var(--muted); margin-top: .6rem; font-size: 1rem; }
.hints { display: flex; gap: .6rem; justify-content: center; flex-wrap: wrap; margin-top: 1.6rem; }
.hint {
    background: var(--card); border: 1px solid var(--border); border-radius: 999px;
    padding: .45rem .95rem; font-size: .85rem; color: var(--muted);
}

/* ---------- Chat messages ---------- */
[data-testid="stChatMessage"] { background: transparent; padding: .9rem 1rem; }
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]),
[aria-label="Chat message from user"] {
    background: var(--user-bubble); border-radius: 16px;
}
[data-testid="stChatMessageAvatarCustom"] { background: var(--accent); color: #fff; border-radius: 10px; }
[aria-label="Chat message from user"] [data-testid="stChatMessageAvatarCustom"] { background: var(--text); }

[data-testid="stExpander"] details {
    border: 1px solid var(--border); border-radius: 12px; background: var(--card);
}
[data-testid="stExpander"] summary p { font-size: .85rem; color: var(--muted); }

/* ---------- Chat input ---------- */
[data-testid="stBottom"], [data-testid="stBottom"] > div,
[data-testid="stBottomBlockContainer"] { background: var(--bg) !important; }
[data-testid="stChatInput"] {
    border-radius: 20px !important; border: 1px solid var(--border) !important;
    background: var(--card) !important; box-shadow: 0 4px 18px rgba(60,50,30,.08);
}
[data-testid="stChatInputSubmitButton"] { background: var(--accent) !important; color: #fff !important; border-radius: 10px; }

/* ---------- Login ---------- */
.login-hero { text-align: center; margin: 7vh 0 1.8rem; }
.login-title {
    font-family: 'Source Serif 4', Georgia, serif; font-size: 2rem; font-weight: 600; margin-top: .9rem;
}
.login-sub { color: var(--muted); margin-top: .35rem; }
.stTabs [data-baseweb="tab-list"] { justify-content: center; gap: 1.5rem; }
.stTabs [aria-selected="true"] { color: var(--accent) !important; }
.stTabs [data-baseweb="tab-highlight"] { background-color: var(--accent) !important; }
[data-testid="stForm"] {
    background: var(--card); border: 1px solid var(--border); border-radius: 16px;
    padding: 1.5rem; box-shadow: 0 6px 24px rgba(60,50,30,.06);
}
[data-baseweb="input"] { border-radius: 10px; }
[data-testid="stFormSubmitButton"] button {
    background: var(--accent) !important; color: #fff !important; border: none !important;
    border-radius: 10px; font-weight: 600; padding: .6rem;
}
[data-testid="stFormSubmitButton"] button:hover { background: var(--accent-dark) !important; }
</style>
""", unsafe_allow_html=True)


# Login token, username ani current chat session madhe
for key in ["token", "username", "current"]:
    if key not in st.session_state:
        st.session_state[key] = None


def logout():
    st.session_state.token = None
    st.session_state.username = None
    st.session_state.current = None


def api(method, path, **kwargs):
    headers = {"Authorization": f"Bearer {st.session_state.token}"}
    res = requests.request(method, API_URL + path, headers=headers, timeout=300, **kwargs)

    # Token expire zala tar parat login page
    if res.status_code == 401:
        logout()
        st.rerun()

    res.raise_for_status()
    return res.json()


def show_message(msg):
    avatar = ":material/person:" if msg["role"] == "user" else ":material/auto_awesome:"
    with st.chat_message(msg["role"], avatar=avatar):
        st.markdown(msg["content"])
        if msg.get("sources"):
            with st.expander("Sources"):
                for s in msg["sources"]:
                    st.caption(f"📄 {s['source']}")


# ---------- Login / Sign up page ----------
def auth_form(mode):
    label = "Login" if mode == "login" else "Sign up"

    with st.form(mode):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")

        if st.form_submit_button(label, use_container_width=True):
            try:
                res = requests.post(f"{API_URL}/{mode}", timeout=90,
                                    json={"username": username, "password": password})
            except requests.RequestException as e:
                st.error(f"Cannot reach {API_URL}\n\n{e}")
                return

            try:
                data = res.json()
            except ValueError:
                st.error(f"Backend error {res.status_code}: {res.text[:200]}")
                return

            if res.ok:
                st.session_state.token = data["token"]
                st.session_state.username = data["username"]
                st.rerun()
            else:
                st.error(data.get("detail", "Something went wrong"))


if not st.session_state.token:
    st.markdown("""
        <div class="login-hero">
            <span class="logo logo-lg">✦</span>
            <div class="login-title">Knowledge Assistant</div>
            <div class="login-sub">Your private assistant for your own documents</div>
        </div>
    """, unsafe_allow_html=True)

    _, middle, _ = st.columns([1, 3, 1])
    with middle:
        tab1, tab2 = st.tabs(["Login", "Sign up"])
        with tab1:
            auth_form("login")
        with tab2:
            auth_form("signup")
        st.caption(f"Backend: {API_URL}")

    st.stop()


# ---------- Sidebar ----------
with st.sidebar:
    st.markdown('<div class="brand"><span class="logo">✦</span>Knowledge Assistant</div>',
                unsafe_allow_html=True)

    name = html.escape(st.session_state.username)
    st.markdown(f'<div class="user-chip"><span class="av">{name[:1].upper()}</span>{name}</div>',
                unsafe_allow_html=True)

    if st.button("＋ New chat", key="new_chat", use_container_width=True):
        st.session_state.current = None
        st.rerun()

    try:
        sessions = api("GET", "/sessions")["sessions"]
        docs = api("GET", "/documents")["documents"]
    except requests.RequestException as e:
        st.error(f"API error: {e}")
        st.stop()

    st.markdown('<div class="side-label">Recents</div>', unsafe_allow_html=True)
    for s in sessions:
        is_current = s["id"] == st.session_state.current
        col1, col2 = st.columns([5, 1])

        if col1.button(s["title"], key=f"open_{s['id']}", use_container_width=True,
                       type="primary" if is_current else "secondary"):
            st.session_state.current = s["id"]
            st.rerun()

        if col2.button("🗑️", key=f"del_{s['id']}"):
            api("DELETE", f"/sessions/{s['id']}")
            if is_current:
                st.session_state.current = None
            st.rerun()

    st.markdown('<div class="side-label">Documents</div>', unsafe_allow_html=True)
    for d in docs:
        st.markdown(f'<div class="doc-item">📄 {html.escape(d)}</div>', unsafe_allow_html=True)
    if not docs:
        st.markdown('<div class="doc-empty">Attach PDFs with the ＋ in the chat box.</div>',
                    unsafe_allow_html=True)

    st.divider()
    if st.button("Logout", key="logout_btn", use_container_width=True):
        logout()
        st.rerun()


# ---------- Main chat ----------
messages = []
if st.session_state.current:
    messages = api("GET", f"/sessions/{st.session_state.current}/messages")["messages"]

if not messages:
    st.markdown("""
        <div class="hero">
            <div class="hero-title"><span class="logo logo-lg">✦</span>How can I help you today?</div>
            <div class="hero-sub">Upload your PDFs and ask anything about them.</div>
            <div class="hints">
                <span class="hint">📎 Attach PDFs with ＋</span>
                <span class="hint">💬 Ask in plain language</span>
                <span class="hint">📚 Sources with every answer</span>
            </div>
        </div>
    """, unsafe_allow_html=True)

for msg in messages:
    show_message(msg)

prompt = st.chat_input("First Upload Pdf And Then Ask Questions....",
                       accept_file="multiple", file_type=["pdf"])

if prompt:
    question = prompt.text.strip()
    files = prompt.files

    user_text = question
    if files:
        user_text += "\n\n" + "  ".join(f"📎 {f.name}" for f in files)
    show_message({"role": "user", "content": user_text.strip()})

    with st.spinner("Thinking..."):
        try:
            # Navin chat asel tar aadhi database madhe session banva
            if st.session_state.current is None:
                title = (question or files[0].name)[:40]
                st.session_state.current = api("POST", "/sessions", json={"title": title})["session_id"]

            if files:
                payload = [("files", (f.name, f.getvalue(), "application/pdf")) for f in files]
                api("POST", "/upload", files=payload, data={"session_id": st.session_state.current})

            if question:
                api("POST", "/chat", json={"session_id": st.session_state.current, "question": question})

        except requests.RequestException as e:
            st.error(f"Error: {e}")
            st.stop()

    st.rerun()
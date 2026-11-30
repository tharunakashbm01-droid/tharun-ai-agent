"""Streamlit dashboard for the autonomous research agent."""
from __future__ import annotations

import time
from functools import partial

import streamlit as st

from agent import auth_ui
from agent import db
from agent import knowledge
from agent import voice
from agent import voice_component
from agent.config import load_config
from agent.engine import ResearchEngine
from agent.safety import escape_html

st.set_page_config(page_title="THARUN AI — Autonomous Research Agent", page_icon="🛰️", layout="wide")

CSS = """
<style>
  .stApp, [data-testid="stAppViewContainer"] { background: #0b0f17; color: #e6edf3; }
  [data-testid="stSidebar"] { background: #101722; border-right: 1px solid #223047; color: #e6edf3; }
  [data-testid="stHeader"] { background: rgba(11,15,23,0.9); }
  h1, h2, h3, h4 { color: #e6edf3; }
  a { color: #60a5fa !important; }
  [data-testid="stCaptionContainer"], .stCaption, [data-testid="stWidgetLabel"],
  .stMarkdown, .stTextInput, .stTextArea, .stSelectbox { color: #e6edf3 !important; }
  .appbar {
    display:flex; align-items:center; justify-content:space-between; gap:18px;
    background:linear-gradient(120deg,#101a2b 0%,#131b28 55%,#0d1420 100%);
    border:1px solid #24334a; border-radius:16px; padding:16px 20px; margin:4px 0 18px;
    box-shadow:0 12px 32px rgba(0,0,0,.22);
  }
  .brand { display:flex; align-items:center; gap:14px; }
  .logo {
    width:46px; height:46px; border-radius:13px; display:grid; place-items:center;
    background:#1d4ed8; color:#fff; font-size:22px; box-shadow:0 6px 18px rgba(29,78,216,.35);
  }
  .brand-title { font-size:22px; font-weight:750; letter-spacing:.4px; color:#e6edf3; }
  .brand-sub { font-size:12px; color:#9fb0c8; margin-top:2px; }
  .appbar-right { display:flex; align-items:center; gap:10px; flex-wrap:wrap; }
  .nav-pill { font-size:12px; color:#9fb0c8; border:1px solid #2d3c52; border-radius:999px; padding:6px 12px; }
  .mode-pill { font-size:12px; font-weight:650; color:#bfdbfe; background:#152a45; border:1px solid #27508a; border-radius:999px; padding:6px 12px; }
  .section-kicker { font-size:11px; font-weight:700; letter-spacing:1.6px; color:#60a5fa; margin-bottom:4px; }
  .card { background:#131b28; border:1px solid #24334a; border-radius:16px; padding:20px; margin-bottom:16px; box-shadow:0 8px 24px rgba(0,0,0,.16); }
  .card-soft { background:#0f1724; border:1px solid #223047; border-radius:14px; padding:14px; margin:10px 0; }
  .chip { display:inline-block; padding:4px 10px; border-radius:999px; font-size:12px; font-weight:600; }
  .chip.ok { background:#123521; color:#4ade80; border:1px solid #1e5c37; }
  .chip.run { background:#33280c; color:#fbbf24; border:1px solid #6b5218; }
  .chip.err { background:#3b1518; color:#f87171; border:1px solid #7a252b; }
  .chip.idle { background:#1d2735; color:#93a4bb; border:1px solid #2d3c52; }
  .logline { font-family:Consolas,monospace; font-size:12px; line-height:1.35; margin:2px 0; }
  .logtime { color:#93a4bb; }
  .logINFO { color:#93c5fd; }
  .logWARN { color:#fbbf24; }
  .logERROR { color:#f87171; }
  .logDEBUG { color:#8b9bb1; }
  .stButton button { border-radius:10px !important; color:#e6edf3 !important; }
  .stButton button[kind="secondary"] { background:#1d2735 !important; border:1px solid #2d3c52 !important; }
  .stButton button:disabled { opacity:.45; }
  .stTabs [data-baseweb="tab-list"] { gap:8px; }
  .stTabs [data-baseweb="tab"] { border-radius:10px 10px 0 0; color:#9fb0c8; }
  .stTabs [aria-selected="true"] { color:#e6edf3 !important; background:#131b28 !important; }
  textarea, input[type="text"] { color:#e6edf3 !important; background:#0a0e15 !important; caret-color:#60a5fa !important; }
  ::placeholder { color:#94a3b8 !important; }
  div[data-testid="stMetricValue"] { color:#60a5fa; }

  /* Phone layout: Streamlit stacks columns below this width; these rules keep
     the custom app bar, tabs, inputs and buttons usable on a small screen. */
  @media (max-width: 640px) {
    .block-container { padding: 0.8rem 0.7rem 2rem !important; }
    .appbar { flex-direction:column; align-items:flex-start; gap:10px; padding:13px 14px; margin-bottom:12px; }
    .brand { align-items:flex-start; gap:10px; }
    .logo { width:38px; height:38px; border-radius:11px; font-size:19px; }
    .brand-title { font-size:19px; }
    .brand-sub { font-size:11px; line-height:1.35; }
    .appbar-right { width:100%; }
    .nav-pill, .mode-pill { font-size:11px; padding:5px 9px; }
    .card { padding:14px; border-radius:13px; margin-bottom:12px; }
    .card-soft { padding:10px; }
    [data-testid="stHorizontalBlock"] { flex-direction:column !important; gap:0.5rem !important; }
    [data-testid="stColumn"] { width:100% !important; flex:1 1 100% !important; min-width:0 !important; }
    .stButton button { min-height:44px; font-size:14px; }
    textarea, input[type="text"] { font-size:16px !important; }
    .stTabs [data-baseweb="tab-list"] { flex-wrap:nowrap; overflow-x:auto; padding-bottom:4px; }
    .stTabs [data-baseweb="tab"] { white-space:nowrap; font-size:13px; padding:8px 10px; }
    div[data-testid="stMetricValue"] { font-size:20px; }
    .logline { font-size:11px; }
  }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

_startup_config = load_config()
if _startup_config.require_login and not auth_ui.render_gate(
    _startup_config.db_path, signup_enabled=_startup_config.signup_enabled
):
    st.stop()


@st.cache_resource(show_spinner=False)
def get_engine() -> ResearchEngine:
    config = load_config()
    engine = ResearchEngine(config)
    engine.mark_stale_as_interrupted()
    try:
        knowledge.refresh_if_stale(config)
    except Exception:
        pass  # Knowledge refresh is best-effort; the dashboard must still load.
    return engine


engine = get_engine()
cfg = engine.config


def answer_voice(question: str, lang: str, style: str = "Clear") -> None:
    """Answer a spoken or typed question and mark the reply for auto speech."""
    question = question.strip()
    if not question:
        return
    parts = []
    tid = st.session_state.get("active_task_id")
    if tid:
        task = db.get_task(cfg.db_path, tid)
        report = (task or {}).get("report") or ""
        if report:
            parts.append("<active_report>\n" + report[:2500] + "\n</active_report>")
    local = knowledge.context_for_query(cfg, question, limit=3)
    if local:
        parts.append("<local_knowledge_untrusted>\n" + local[:2500] + "\n</local_knowledge_untrusted>")
    context = "\n\n".join(parts)
    reply = voice.chat_reply(question, lang, context, cfg, style=style)
    st.session_state.setdefault("voice_chat", []).extend(
        [("You", question), ("THARUN AI", reply)]
    )
    st.session_state.voice_last_reply = reply
    st.session_state.voice_auto_reply = reply
    st.session_state.voice_auto_ts = time.time_ns() // 1_000_000
    st.session_state.voice_question = ""
    st.session_state.clear_typed_next = True
    st.session_state.voice_error = ""


def _clear_form_message() -> None:
    st.session_state.form_message = None
    st.session_state.form_message_kind = "info"


def _set_objective(text: str) -> None:
    st.session_state.objective = text
    _clear_form_message()


st.markdown(
    f"""
    <div class="appbar">
      <div class="brand">
        <div class="logo">🛰️</div>
        <div>
          <div class="brand-title">THARUN AI</div>
          <div class="brand-sub">Autonomous Research Agent · Plan → Search → Analyze → Report → Verify → Save</div>
        </div>
      </div>
      <div class="appbar-right">
        <span class="nav-pill">Local · Persistent · Safety-controlled</span>
        {f'<span class="nav-pill">👤 {escape_html(auth_ui.current_user())} · {escape_html(auth_ui.current_role().title() or "Member")}</span>' if cfg.require_login and auth_ui.current_user() else ''}
        <span class="mode-pill">{escape_html(cfg.mode)}</span>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.header("Workspace")
    if cfg.require_login:
        auth_ui.render_user_box(cfg.db_path)
        st.divider()
    st.markdown(f"**Mode:** `{cfg.mode}`")
    st.markdown(f"**LLM key:** {'set' if cfg.llm_api_key else 'missing (mock)'}")
    st.markdown(f"**Tavily key:** {'set' if cfg.tavily_api_key else 'missing (mock)'}")
    st.divider()
    st.markdown(f"Max steps: **{cfg.max_steps}** · Results/query: **{cfg.max_results_per_query}**")
    st.markdown(f"Runtime limit: **{cfg.max_runtime_seconds}s**")
    st.caption("Retrieved web content is treated as untrusted data. API keys are never displayed or logged.")
    st.divider()
    st.subheader("Recoverable tasks")
    candidates = engine.resume_candidates()
    user_stopped = [
        t for t in db.list_tasks(cfg.db_path)
        if t["status"] == "interrupted" and t["stop_requested"]
    ]
    if not candidates:
        st.caption(
            f"{len(user_stopped)} task(s) stopped by user; not auto-resumed."
            if user_stopped else "No interrupted tasks."
        )
    for t in candidates[:5]:
        if st.button(f"Resume {t['id']} · {t['objective'][:28]}…", key=f"resume_{t['id']}"):
            engine.launch(t["id"])
            st.session_state.active_task_id = t["id"]
            st.rerun()


def _new_task_form() -> None:
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown('<div class="section-kicker">01 / RESEARCH FORM</div>', unsafe_allow_html=True)
    st.subheader("Create a research task")
    st.caption(
        "Describe what you want investigated. The agent handles planning, search, analysis and reporting. "
        "To talk to THARUN AI, open the 🎙️ Voice Chat tab."
    )
    objective = st.text_area(
        "Research objective",
        placeholder="e.g. Summarize recent advances in battery recycling",
        height=130,
        key="objective",
        on_change=_clear_form_message,
        help="Any non-empty objective works. The agent expands it in the planning stage.",
    )

    with st.container():
        st.caption("Try an example")
        ex1, ex2, ex3, ex4 = st.columns(4)
        ex1.button("⚡ Energy", use_container_width=True,
                   on_click=partial(_set_objective, "Summarize recent advances in solid-state batteries"))
        ex2.button("🤖 AI", use_container_width=True,
                   on_click=partial(_set_objective, "Research the current state of autonomous AI agents"))
        ex3.button("🌍 Climate", use_container_width=True,
                   on_click=partial(_set_objective, "Assess urban heat island mitigation methods"))
        ex4.button("🧹 Clear", type="secondary", use_container_width=True,
                   on_click=partial(_set_objective, ""))

    msg_box = st.empty()
    c1, c2 = st.columns([1.2, 1])
    has_text = bool((st.session_state.get("objective") or "").strip())
    start = c1.button("▶ Start Agent", type="primary", use_container_width=True, disabled=not has_text)
    stop = c2.button("⏹ Stop Agent", type="secondary", use_container_width=True)

    if start:
        text = (objective or "").strip()
        if not text:
            st.session_state.form_message = "Enter a research objective first."
            st.session_state.form_message_kind = "warning"
        else:
            status, tid, msg = engine.start(text)
            st.session_state.form_message = msg
            st.session_state.form_message_kind = {
                "started": "success", "duplicate": "info", "error": "error",
            }.get(status, "error")
            if status in {"started", "duplicate"}:
                st.session_state.active_task_id = tid
                if status == "started":
                    engine.launch(tid)
                else:
                    task = db.get_task(cfg.db_path, tid)
                    if (task and not task.get("stop_requested")
                            and task["status"] in {"queued", "interrupted"}):
                        engine.launch(tid)
                st.rerun()
    if stop:
        tid = st.session_state.get("active_task_id")
        if tid:
            engine.stop(tid)
            st.session_state.form_message = "Stop signal sent to the running agent."
            st.session_state.form_message_kind = "warning"
            st.rerun()
        else:
            st.session_state.form_message = "No active task selected."
            st.session_state.form_message_kind = "info"

    message = st.session_state.get("form_message")
    kind = st.session_state.get("form_message_kind", "info")
    if message:
        getattr(msg_box, kind)(message)
    st.markdown("</div>", unsafe_allow_html=True)


def _voice_panel() -> None:
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown('<div class="section-kicker">02 / VOICE CHAT</div>', unsafe_allow_html=True)
    st.subheader("Talk with THARUN AI")
    st.caption(
        "Press Start speaking, talk, and THARUN AI will answer aloud. You can also type below. "
        "On a phone over Wi-Fi, typing works directly; microphone access needs HTTPS or localhost."
    )
    if cfg.mock_llm:
        st.info("Mock mode: answers are simulated. Typed chat works offline; browser speech may need internet. Add LLM_API_KEY for live answers.")
    else:
        st.caption("Live mode: answers come from your configured LLM. Allow microphone access when prompted.")

    lang_col, style_col = st.columns([1.2, 1])
    lang = lang_col.selectbox("Language", list(voice.LANGUAGES.keys()))
    if "voice_style" not in st.session_state:
        st.session_state.voice_style = "Clear"
    style = style_col.selectbox("Reply style", ["Clear", "Quick", "Slang"],
                                key="voice_style",
                                help="Quick = short answer. Slang = casual everyday language.")
    if st.session_state.pop("clear_typed_next", False):
        st.session_state.voice_typed = ""
    mic = voice_component.voice_input(
        voice.LANGUAGES[lang]["tts"],
        reply=st.session_state.get("voice_auto_reply", ""),
        reply_ts=st.session_state.get("voice_auto_ts", 0),
    )
    typed = st.text_input("Or type your question", key="voice_typed")
    ask = st.button("Ask THARUN AI", use_container_width=True)

    if isinstance(mic, dict) and mic.get("ts") != st.session_state.get("voice_mic_ts"):
        st.session_state.voice_mic_ts = mic.get("ts")
        if mic.get("text"):
            spoken = mic["text"].strip()
            st.session_state.voice_heard = spoken
            try:
                answer_voice(spoken, lang, style)
            except voice.VoiceError as exc:
                st.session_state.voice_error = str(exc)
        elif mic.get("error"):
            detail = str(mic["error"])
            hint = " Use Chrome or Edge, allow mic permission, and use HTTPS on a phone."
            if "not-allowed" in detail.lower() or "denied" in detail.lower():
                hint = " Mic permission was denied. Allow it in browser settings, or type instead."
            st.session_state.voice_error = f"Microphone error: {detail}.{hint}"
        st.rerun()
    if st.session_state.get("voice_error"):
        st.warning(st.session_state.voice_error)
    if st.session_state.get("voice_heard"):
        st.caption(f"🎧 Last heard: {st.session_state.voice_heard}")

    question = (typed or "").strip()
    if ask:
        if not question:
            st.info("Speak or type a question first.")
        else:
            try:
                answer_voice(question, lang, style)
            except voice.VoiceError as exc:
                st.session_state.voice_error = str(exc)
            st.rerun()

    if st.session_state.get("voice_chat"):
        st.markdown('<div class="card-soft">', unsafe_allow_html=True)
        for who, text in st.session_state.get("voice_chat", [])[-6:]:
            with st.chat_message("user" if who == "You" else "assistant"):
                st.markdown(text)
        st.markdown("</div>", unsafe_allow_html=True)
    if st.session_state.get("voice_last_reply"):
        st.caption("🔊 Reply is spoken automatically. Tap **Enable sound** once if your browser blocks audio.")
    st.markdown("</div>", unsafe_allow_html=True)


def _history_panel() -> None:
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown('<div class="section-kicker">03 / HISTORY</div>', unsafe_allow_html=True)
    st.subheader("Task history")
    st.caption("Load an earlier task to inspect its plan, logs, sources and report.")
    tasks = db.list_tasks(cfg.db_path, limit=20)
    if tasks:
        options = {f"{t['id']} · {t['status']} · {t['objective'][:42]}": t["id"] for t in tasks}
        chosen = st.selectbox("Select a task", list(options.keys()), label_visibility="collapsed")
        if st.button("Load selected task", use_container_width=True):
            st.session_state.active_task_id = options[chosen]
            st.rerun()
        st.caption(f"{len(tasks)} saved task(s) · reports stored locally in `reports/`")
    else:
        st.caption("No tasks yet.")
    st.markdown("</div>", unsafe_allow_html=True)


def _knowledge_panel() -> None:
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown('<div class="section-kicker">04 / KNOWLEDGE</div>', unsafe_allow_html=True)
    st.subheader("News & knowledge library")
    st.caption(
        "Public headlines and encyclopedia summaries are refreshed, sanitized and stored locally. "
        "THARUN AI retrieves them as evidence — it is not all-knowing or sentient."
    )

    refresh_col, _ = st.columns([1, 2])
    if refresh_col.button("🔄 Refresh now", use_container_width=True):
        with st.spinner("Refreshing public sources..."):
            stats = knowledge.refresh(cfg, force=True)
        st.session_state.knowledge_message = (
            f"Added/updated {stats['added']} item(s). "
            f"{stats['failed']} feed(s) failed. {stats['total']} stored."
        )
        st.rerun()
    if st.session_state.get("knowledge_message"):
        st.info(st.session_state.knowledge_message)

    last = db.get_knowledge_meta(cfg.db_path, "knowledge_last_refresh", "never")
    count = db.get_knowledge_meta(cfg.db_path, "knowledge_count", "0")
    st.caption(f"**{count}** item(s) stored · Last refresh: `{last}`")

    query = st.text_input("Search local knowledge", key="knowledge_query",
                          placeholder="e.g. battery recycling or climate policy")
    topic = st.selectbox("Topic", knowledge.topics(cfg), key="knowledge_topic")
    if (query or "").strip():
        items = db.search_knowledge(cfg.db_path, query.strip(), limit=25)
    else:
        items = db.list_knowledge(cfg.db_path, topic=topic, limit=25)
    st.caption(f"Showing {len(items)} item(s).")
    for item in items:
        st.markdown(f"**[{escape_html(item['title'])}]({item['url']})**")
        st.caption(f"{item['source']} · {item['topic']} · {item['published']}")
        with st.expander("Preview", expanded=False):
            st.markdown(item["summary"] or item["content"])
    if not items:
        st.info("No knowledge items yet. Tap Refresh now, or add KNOWLEDGE_FEEDS in .env.")
    st.markdown("</div>", unsafe_allow_html=True)


STATUS_CHIP = {
    "queued": ("idle", "QUEUED"),
    "running": ("run", "RUNNING"),
    "completed": ("ok", "COMPLETED"),
    "interrupted": ("run", "INTERRUPTED"),
    "failed": ("err", "FAILED"),
}


@st.fragment(run_every="1s")
def live_panel() -> None:
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown('<div class="section-kicker">LIVE EXECUTION</div>', unsafe_allow_html=True)
    st.subheader("Run monitor")
    tid = st.session_state.get("active_task_id")
    if not tid:
        st.info("Start a task to see live logs, progress and results here.")
        st.markdown("</div>", unsafe_allow_html=True)
        return
    task = db.get_task(cfg.db_path, tid)
    if not task:
        st.error("Task not found.")
        st.markdown("</div>", unsafe_allow_html=True)
        return

    cls, label = STATUS_CHIP.get(task["status"], ("idle", task["status"].upper()))
    st.markdown(f'<span class="chip {cls}">{label}</span> &nbsp; `{tid}`', unsafe_allow_html=True)
    st.caption(task["objective"])
    st.progress(float(task["progress"] or 0), text=f"Progress: {int((task['progress'] or 0) * 100)}%")

    cols = st.columns(3)
    cols[0].metric("Current step", f"{task['current_step'] or 0}/{len(db.list_steps(cfg.db_path, tid)) or 0}")
    cols[1].metric("Sources", len(db.list_sources(cfg.db_path, tid)))
    cols[2].metric("Tool calls", task["tool_calls"] or 0)

    steps = db.list_steps(cfg.db_path, tid)
    if steps:
        st.markdown("**Plan**")
        for s in steps:
            icon = {"pending": "○", "running": "◐", "done": "●", "failed": "✖", "interrupted": "◌"}.get(s["status"], "○")
            st.markdown(f"{icon} **{s['idx'] + 1}.** {s['title']} — `{s['status']}`")

    st.markdown("**Execution logs**")
    logs = db.list_logs(cfg.db_path, tid, limit=200)
    log_html = "".join(
        f'<div class="logline"><span class="logtime">{escape_html(l["created_at"][11:19])}</span> '
        f'<span class="log{escape_html(l["level"])}">[{escape_html(l["level"])}]</span> '
        f'{escape_html(l["message"])}</div>'
        for l in logs
    )
    st.markdown(
        f'<div style="height:240px;overflow:auto;background:#0a0e15;border:1px solid #223047;'
        f'border-radius:10px;padding:10px;">{log_html}</div>',
        unsafe_allow_html=True,
    )

    if task["status"] == "running":
        st.caption("Live updates every second. Stop is available in the Research tab.")
    if task.get("error"):
        st.error(task["error"])

    if task.get("report"):
        st.divider()
        st.subheader("Research results")
        st.markdown(task["report"])
        st.download_button(
            "⬇ Download report (.md)",
            data=task["report"].encode("utf-8"),
            file_name=f"report_{tid}.md",
            mime="text/markdown",
        )
        with st.expander("Collected sources"):
            for s in db.list_sources(cfg.db_path, tid):
                st.markdown(f"- [{s['title']}]({s['url']})")
    st.markdown("</div>", unsafe_allow_html=True)


tab_research, tab_voice, tab_history, tab_knowledge = st.tabs(
    ["🧪 Research", "🎙️ Voice Chat", "🗂️ History", "📚 Knowledge"]
)

with tab_research:
    form_col, monitor_col = st.columns([1.0, 1.15], gap="large")
    with form_col:
        _new_task_form()
    with monitor_col:
        live_panel()

with tab_voice:
    _voice_panel()

with tab_history:
    _history_panel()

with tab_knowledge:
    _knowledge_panel()

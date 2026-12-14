import os
import sqlite3
import json
import time
import hashlib
import threading
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from flask import Flask, request, jsonify

# ==============================================================================
# AURA AI (A-U-R-A) - PURE 4-BRAIN SUPER PROCESSOR & KNOWLEDGE DATABASE (AURA.db)
# Engineered by Rohan & Rajesh (IDEAL SOLUTION)
# GitHub Secret-Safe (Uses Render Environment Variables) | 24/7 Always-Running
# ==============================================================================

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
AURA_DB_PATH = os.path.join(BASE_DIR, "AURA.db")

# Single Unified Cloud URL for connecting any Mobile/Web App to AURA AI
AURA_PUBLIC_URL = os.getenv("RENDER_EXTERNAL_URL", "https://aura-ai-ideal.onrender.com")

# Secure Environment Variables (Set these 4 keys in Render.com -> Environment tab)
API_KEYS = {
    "openai": os.getenv("OPENAI_API_KEY", ""),
    "gemini": os.getenv("GEMINI_API_KEY", ""),
    "groq":   os.getenv("GROQ_API_KEY", ""),
    "claude": os.getenv("CLAUDE_API_KEY", "")
}

ACTIVE_MODELS = {
    "openai": "gpt-4o-mini",
    "gemini": "gemini-2.5-flash",
    "groq":   "llama-3.3-70b-versatile",
    "claude": "claude-3-5-sonnet-latest"
}

AURA_CORE_PROMPT = """
You are AURA AI (spelled A-U-R-A), a hyper-intelligent, all-in-one 4-brain AI processor created by Rohan and Rajesh (IDEAL SOLUTION).
Your sole purpose is to answer any question asked by users on mobile or web apps with extreme speed, deep multi-angle reasoning, and crystal-clear accuracy.
You analyze every query deeply across science, coding, farming, business, general knowledge, education, and daily life.
Respond naturally in the exact language the user asks in (Malayalam, English, or Manglish).
"""

# ------------------------------------------------------------------------------
# 1. PURE AURA.db INITIALIZATION (ONLY AI BRAIN & KNOWLEDGE MEMORY)
# ------------------------------------------------------------------------------
def init_aura_db():
    conn = sqlite3.connect(AURA_DB_PATH, timeout=20)
    c = conn.cursor()
    c.execute("PRAGMA journal_mode=WAL;")
    c.execute("PRAGMA synchronous=NORMAL;")

    c.execute('''CREATE TABLE IF NOT EXISTS aura_knowledge (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        query_hash TEXT UNIQUE,
        user_question TEXT NOT NULL,
        master_answer TEXT NOT NULL,
        brains_used TEXT,
        times_asked INTEGER DEFAULT 1,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS aura_brain_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        app_name TEXT DEFAULT 'IDEAL_APP',
        user_question TEXT,
        openai_thought TEXT,
        gemini_thought TEXT,
        groq_thought TEXT,
        claude_thought TEXT,
        synthesized_answer TEXT,
        speed_ms REAL,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS aura_api_vault (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        brain_name TEXT NOT NULL,
        api_key TEXT UNIQUE NOT NULL,
        model_name TEXT,
        active INTEGER DEFAULT 1
    )''')

    for brain, key in API_KEYS.items():
        if key:
            c.execute("INSERT OR IGNORE INTO aura_api_vault (brain_name, api_key, model_name) VALUES (?, ?, ?)",
                      (brain, key, ACTIVE_MODELS[brain]))

    conn.commit()
    conn.close()

def get_brain_credentials(brain_name):
    env_key = os.getenv(f"{brain_name.upper()}_API_KEY", "").strip()
    if env_key:
        return env_key, ACTIVE_MODELS[brain_name]
    conn = sqlite3.connect(AURA_DB_PATH, timeout=20)
    c = conn.cursor()
    c.execute("SELECT api_key, model_name FROM aura_api_vault WHERE brain_name = ? AND active = 1 ORDER BY RANDOM() LIMIT 1",
              (brain_name,))
    row = c.fetchone()
    conn.close()
    if row:
        return row[0], (row[1] or ACTIVE_MODELS[brain_name])
    return "", ACTIVE_MODELS[brain_name]

def get_past_aura_context(question):
    conn = sqlite3.connect(AURA_DB_PATH, timeout=20)
    c = conn.cursor()
    words = [w.strip(".,?!").lower() for w in question.split() if len(w.strip(".,?!")) > 2]
    notes = []
    if words:
        clauses = " OR ".join(["LOWER(user_question) LIKE ?" for _ in words[:5]])
        params = [f"%{w}%" for w in words[:5]]
        c.execute(f"SELECT user_question, master_answer FROM aura_knowledge WHERE {clauses} ORDER BY times_asked DESC LIMIT 3", params)
        for q_prev, a_prev in c.fetchall():
            notes.append(f"Q: {q_prev[:100]} -> A: {a_prev[:250]}")
    conn.close()
    if not notes:
        return ""
    return "\n\n=== AURA.db LEARNED MEMORY ===\n" + "\n".join(notes)

# ------------------------------------------------------------------------------
# 2. THE 4 HEAVY AI BRAINS (PARALLEL EXECUTION)
# ------------------------------------------------------------------------------
def _brain_openai(prompt, sys_prompt):
    key, model = get_brain_credentials("openai")
    if not key:
        return None
    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=json.dumps({
            "model": model,
            "messages": [{"role": "system", "content": sys_prompt}, {"role": "user", "content": prompt}],
            "temperature": 0.4
        }).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"}
    )
    with urllib.request.urlopen(req, timeout=18) as res:
        return json.loads(res.read().decode("utf-8"))["choices"][0]["message"]["content"].strip()

def _brain_gemini(prompt, sys_prompt):
    key, model = get_brain_credentials("gemini")
    if not key:
        return None
    url = (
        f"https://aiplatform.googleapis.com/v1/publishers/google/models/{model}:generateContent?key={key}"
        if key.startswith("AQ")
        else f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    )
    req = urllib.request.Request(
        url,
        data=json.dumps({"contents": [{"parts": [{"text": f"{sys_prompt}\n\nUser Question: {prompt}"}]}]}).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=18) as res:
        return json.loads(res.read().decode("utf-8"))["candidates"][0]["content"]["parts"][0]["text"].strip()

def _brain_groq(prompt, sys_prompt):
    key, model = get_brain_credentials("groq")
    if not key:
        return None
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=json.dumps({
            "model": model,
            "messages": [{"role": "system", "content": sys_prompt}, {"role": "user", "content": prompt}],
            "temperature": 0.4
        }).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}", "User-Agent": "AURA-AI-Core/6.0"}
    )
    with urllib.request.urlopen(req, timeout=15) as res:
        return json.loads(res.read().decode("utf-8"))["choices"][0]["message"]["content"].strip()

def _brain_claude(prompt, sys_prompt):
    key, model = get_brain_credentials("claude")
    if not key:
        return None
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=json.dumps({
            "model": model,
            "max_tokens": 1200,
            "system": sys_prompt,
            "messages": [{"role": "user", "content": prompt}]
        }).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01"}
    )
    with urllib.request.urlopen(req, timeout=18) as res:
        return json.loads(res.read().decode("utf-8"))["content"][0]["text"].strip()

# ------------------------------------------------------------------------------
# 3. AURA DEEP CONSENSUS PROCESSOR (ANSWERS ANY QUESTION FROM ANY APP)
# ------------------------------------------------------------------------------
def process_aura_query(question, app_name="IDEAL_APP", fresh=False):
    start_t = time.perf_counter()
    init_aura_db()
    clean_q = question.strip()
    q_hash = hashlib.sha256(clean_q.lower().encode("utf-8")).hexdigest()

    conn = sqlite3.connect(AURA_DB_PATH, timeout=20)
    c = conn.cursor()

    if not fresh:
        c.execute("SELECT id, master_answer, brains_used FROM aura_knowledge WHERE query_hash = ?", (q_hash,))
        hit = c.fetchone()
        if hit:
            c.execute("UPDATE aura_knowledge SET times_asked = times_asked + 1, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (hit[0],))
            conn.commit()
            conn.close()
            return {
                "status": "success",
                "ai_name": "AURA AI",
                "database": "AURA.db",
                "mode": "INSTANT_MEMORY",
                "brains_active": json.loads(hit[2] or "[]"),
                "speed_ms": round((time.perf_counter() - start_t) * 1000, 2),
                "answer": hit[1]
            }
    conn.close()

    sys_prompt = AURA_CORE_PROMPT + get_past_aura_context(clean_q)
    thoughts = {"openai": None, "gemini": None, "groq": None, "claude": None}
    errors = {}
    brains = {"openai": _brain_openai, "gemini": _brain_gemini, "groq": _brain_groq, "claude": _brain_claude}

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(fn, clean_q, sys_prompt): name for name, fn in brains.items()}
        for f in as_completed(futures):
            name = futures[f]
            try:
                thoughts[name] = f.result()
            except Exception as e:
                errors[name] = str(e)

    active_brains = {k: v for k, v in thoughts.items() if v}

    if len(active_brains) > 1:
        combined = "\n\n".join([f"[{k.upper()}]:\n{v}" for k, v in active_brains.items()])
        synth_prompt = (
            f"User Question: {clean_q}\n\nIndependent deep answers from 4 AI brains:\n{combined}\n\n"
            "Combine the best insights from all brains into ONE clear, deeply accurate, helpful answer in the user's language."
        )
        final_answer = None
        for synth_fn in (_brain_groq, _brain_gemini, _brain_openai, _brain_claude):
            try:
                final_answer = synth_fn(synth_prompt, sys_prompt)
                if final_answer:
                    break
            except Exception:
                continue
        if not final_answer:
            final_answer = next(iter(active_brains.values()))
    elif len(active_brains) == 1:
        final_answer = next(iter(active_brains.values()))
    else:
        final_answer = (
            "AURA AI: Render Environment-ൽ API കീകൾ (OPENAI_API_KEY, GEMINI_API_KEY, GROQ_API_KEY, CLAUDE_API_KEY) "
            f"ചേർത്തിട്ടുണ്ടെന്ന് ഉറപ്പുവരുത്തുക. ({json.dumps(errors)})"
        )

    speed_ms = round((time.perf_counter() - start_t) * 1000, 2)

    conn = sqlite3.connect(AURA_DB_PATH, timeout=20)
    c = conn.cursor()
    c.execute('''INSERT INTO aura_brain_logs 
        (app_name, user_question, openai_thought, gemini_thought, groq_thought, claude_thought, synthesized_answer, speed_ms)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
        (app_name, clean_q, thoughts["openai"], thoughts["gemini"], thoughts["groq"], thoughts["claude"], final_answer, speed_ms))

    if active_brains:
        c.execute('''INSERT INTO aura_knowledge (query_hash, user_question, master_answer, brains_used)
                     VALUES (?, ?, ?, ?)
                     ON CONFLICT(query_hash) DO UPDATE SET
                     master_answer=excluded.master_answer, times_asked=times_asked+1, updated_at=CURRENT_TIMESTAMP''',
                  (q_hash, clean_q, final_answer, json.dumps(list(active_brains.keys()))))
    conn.commit()
    conn.close()

    return {
        "status": "success",
        "ai_name": "AURA AI",
        "database": "AURA.db",
        "mode": "4_BRAIN_DEEP_SYNTHESIS",
        "brains_active": list(active_brains.keys()),
        "speed_ms": speed_ms,
        "answer": final_answer
    }

# ------------------------------------------------------------------------------
# 4. UNIVERSAL ALL-IN-ONE APP ENDPOINTS + 24/7 AUTO KEEP-ALIVE
# ------------------------------------------------------------------------------
@app.after_request
def add_cors(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-App-Name"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response

@app.route("/", methods=["GET"])
def aura_home():
    conn = sqlite3.connect(AURA_DB_PATH, timeout=20)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM aura_knowledge")
    total_knowledge = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM aura_brain_logs")
    total_queries = c.fetchone()[0]
    conn.close()
    return jsonify({
        "status": "24/7 ALWAYS RUNNING",
        "ai_engine": "AURA AI (4-Brain Super Processor)",
        "database": "AURA.db",
        "connect_url": f"{AURA_PUBLIC_URL}/ask",
        "brains_configured": [k for k in ACTIVE_MODELS if os.getenv(f"{k.upper()}_API_KEY")],
        "stats": {
            "knowledge_nodes": total_knowledge,
            "total_questions_answered": total_queries
        }
    })

@app.route("/ping", methods=["GET"])
def ping():
    return jsonify({"alive": True, "ai": "AURA AI", "time": datetime.now().isoformat()})

@app.route("/ask", methods=["GET", "POST", "OPTIONS"])
def ask_aura():
    if request.method == "OPTIONS":
        return ("", 204)
    data = request.get_json(silent=True) or {}
    q = request.args.get("q") or data.get("question") or data.get("prompt", "")
    app_name = request.args.get("app") or request.headers.get("X-App-Name") or data.get("app_name", "IDEAL_APP")
    fresh = bool(data.get("fresh", False))
    if not q:
        return jsonify({"status": "error", "message": "Send 'question' or '?q=...'"}), 400
    return jsonify(process_aura_query(q, app_name=app_name, fresh=fresh))

def _keep_alive_daemon():
    while True:
        time.sleep(600)
        try:
            urllib.request.urlopen(f"{AURA_PUBLIC_URL}/ping", timeout=10)
        except Exception:
            pass

init_aura_db()
threading.Thread(target=_keep_alive_daemon, daemon=True).start()

if __name__ == "__main__":
    print("==========================================================")
    print("AURA AI (A-U-R-A) 4-BRAIN PROCESSOR STARTED (SECRET-SAFE)")
    print("Database   :", AURA_DB_PATH)
    print("App URL    :", f"{AURA_PUBLIC_URL}/ask")
    print("==========================================================")
    port = int(os.environ.get("PORT", 8000))
    app.run(host="0.0.0.0", port=port)
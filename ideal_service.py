import os
import sys
import json
import time
import hashlib
import sqlite3
import threading
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from flask import Flask, request, jsonify, render_template_string

# Ensure current folder is always in Python path (Zero VS Code / Pylance warnings)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

# ==============================================================================
# IDEAL SERVICE — UNIFIED 24/7 PRODUCTION PLATFORM (AMT.db + AURA.db)
# Engineered by Rohan & Rajesh (IDEAL SOLUTION - Bhoodanam, Nilambur, Kerala)
# Features:
#   1. GitHub Secret-Safe (Uses Render Environment Variables for API Keys)
#   2. Isolated AURA.db (Pure 4-Brain AI) + Isolated AMT.db (LoRa 4G IoT)
#   3. LoRa Multi-Hop Chain (Sec 4 -> Sec 3 -> Sec 2 -> Sec 1 -> 4G Master)
#   4. 4-Channel Optocoupler Relay Bidirectional Control (ON/OFF, High/Low, Siren, Aux)
#   5. Auto-Pairing Registration + Multi-User Shared Alerts + 24/7 Keep-Alive
# ==============================================================================

app = Flask(__name__)

AURA_DB_PATH = os.path.join(BASE_DIR, "AURA.db")
AMT_DB_PATH  = os.path.join(BASE_DIR, "AMT.db")

UNIFIED_URL      = os.getenv("RENDER_EXTERNAL_URL", "https://aura-ai-ideal.onrender.com")
AURA_ASK_URL     = f"{UNIFIED_URL}/aura/ask"
AMT_ESP32_URL    = f"{UNIFIED_URL}/amt/esp32"
AMT_CONTROL_URL  = f"{UNIFIED_URL}/amt/control"
AMT_FEED_URL     = f"{UNIFIED_URL}/amt/feed"
AMT_REGISTER_URL = f"{UNIFIED_URL}/amt/register"

# ------------------------------------------------------------------------------
# 1. AURA AI 4-BRAIN PROCESSOR (AURA.db — SECRET-SAFE VIA ENV VARIABLES)
# ------------------------------------------------------------------------------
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

AURA_CORE_PROMPT = (
    "You are AURA AI (spelled A-U-R-A), a hyper-intelligent 4-brain AI processor created by Rohan and Rajesh (IDEAL SOLUTION). "
    "Provide fast, deeply accurate, practical answers in Malayalam or English."
)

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

    conn.commit()
    conn.close()

def get_brain_key(brain_name):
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

def _brain_openai(prompt, sys_prompt):
    key, model = get_brain_key("openai")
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
    key, model = get_brain_key("gemini")
    if not key:
        return None
    url = (
        f"https://aiplatform.googleapis.com/v1/publishers/google/models/{model}:generateContent?key={key}"
        if key.startswith("AQ")
        else f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    )
    req = urllib.request.Request(
        url,
        data=json.dumps({"contents": [{"parts": [{"text": f"{sys_prompt}\n\nQuestion: {prompt}"}]}]}).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=18) as res:
        return json.loads(res.read().decode("utf-8"))["candidates"][0]["content"]["parts"][0]["text"].strip()

def _brain_groq(prompt, sys_prompt):
    key, model = get_brain_key("groq")
    if not key:
        return None
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=json.dumps({
            "model": model,
            "messages": [{"role": "system", "content": sys_prompt}, {"role": "user", "content": prompt}],
            "temperature": 0.4
        }).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}", "User-Agent": "AURA-AI/8.0"}
    )
    with urllib.request.urlopen(req, timeout=15) as res:
        return json.loads(res.read().decode("utf-8"))["choices"][0]["message"]["content"].strip()

def _brain_claude(prompt, sys_prompt):
    key, model = get_brain_key("claude")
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

def ask_aura_brain(question, app_name="IDEAL_APP", fresh=False):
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
                "engine": "AURA AI",
                "database": "AURA.db",
                "brains_active": json.loads(hit[2] or "[]"),
                "speed_ms": round((time.perf_counter() - start_t) * 1000, 2),
                "answer": hit[1]
            }
    conn.close()

    thoughts = {}
    brains = {"openai": _brain_openai, "gemini": _brain_gemini, "groq": _brain_groq, "claude": _brain_claude}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(fn, clean_q, AURA_CORE_PROMPT): name for name, fn in brains.items()}
        for f in as_completed(futures):
            name = futures[f]
            try:
                thoughts[name] = f.result()
            except Exception:
                thoughts[name] = None

    active = {k: v for k, v in thoughts.items() if v}
    if len(active) > 1:
        combined = "\n\n".join([f"[{k.upper()}]: {v}" for k, v in active.items()])
        synth_q = f"Question: {clean_q}\n\n4-Brain Analyses:\n{combined}\n\nSynthesize ONE accurate, clear answer in the user's language."
        final_answer = None
        for fn in (_brain_groq, _brain_gemini, _brain_openai, _brain_claude):
            try:
                final_answer = fn(synth_q, AURA_CORE_PROMPT)
                if final_answer:
                    break
            except Exception:
                continue
        if not final_answer:
            final_answer = next(iter(active.values()))
    elif len(active) == 1:
        final_answer = next(iter(active.values()))
    else:
        final_answer = (
            "AURA AI: Render Environment-ൽ OPENAI_API_KEY, GEMINI_API_KEY, GROQ_API_KEY, CLAUDE_API_KEY "
            "എന്നിവ ചേർത്തിട്ടുണ്ടെന്ന് ഉറപ്പുവരുത്തുക."
        )

    speed_ms = round((time.perf_counter() - start_t) * 1000, 2)
    conn = sqlite3.connect(AURA_DB_PATH, timeout=20)
    c = conn.cursor()
    c.execute("INSERT INTO aura_brain_logs (app_name, user_question, synthesized_answer, speed_ms) VALUES (?, ?, ?, ?)",
              (app_name, clean_q, final_answer, speed_ms))
    if active:
        c.execute('''INSERT INTO aura_knowledge (query_hash, user_question, master_answer, brains_used)
                     VALUES (?, ?, ?, ?)
                     ON CONFLICT(query_hash) DO UPDATE SET
                     master_answer=excluded.master_answer, times_asked=times_asked+1, updated_at=CURRENT_TIMESTAMP''',
                  (q_hash, clean_q, final_answer, json.dumps(list(active.keys()))))
    conn.commit()
    conn.close()

    return {
        "status": "success",
        "engine": "AURA AI",
        "database": "AURA.db",
        "brains_active": list(active.keys()),
        "speed_ms": speed_ms,
        "answer": final_answer
    }

# ------------------------------------------------------------------------------
# 2. AMT.db INITIALIZATION (LORA MULTI-HOP + 4G GSM + 4-CHANNEL RELAY)
# ------------------------------------------------------------------------------
def get_amt_conn():
    conn = sqlite3.connect(AMT_DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    return conn

def init_amt_database():
    conn = get_amt_conn()
    c = conn.cursor()
    c.execute("PRAGMA journal_mode=WAL;")
    c.execute("PRAGMA synchronous=NORMAL;")

    c.execute('''CREATE TABLE IF NOT EXISTS amt_devices (
        esp32_id TEXT PRIMARY KEY,
        owner_name TEXT DEFAULT '',
        place_name TEXT DEFAULT '',
        reg_date TEXT DEFAULT '',
        lat REAL DEFAULT 11.2750,
        lng REAL DEFAULT 76.2250,
        is_paired INTEGER DEFAULT 0,
        last_seen DATETIME DEFAULT CURRENT_TIMESTAMP
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS amt_user_links (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_name TEXT NOT NULL,
        phone TEXT DEFAULT '',
        esp32_id TEXT NOT NULL,
        place_name TEXT NOT NULL,
        reg_date TEXT NOT NULL,
        role TEXT DEFAULT 'OWNER',
        linked_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(user_name, esp32_id)
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS amt_section_telemetry (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        esp32_id TEXT NOT NULL,
        section_no INTEGER NOT NULL,
        section_name TEXT,
        feed_kv REAL DEFAULT 0.0,
        ground_kv REAL DEFAULT 0.0,
        battery_v REAL DEFAULT 24.0,
        lora_rssi INTEGER DEFAULT -65,
        hop_path TEXT DEFAULT 'Direct',
        status TEXT DEFAULT 'NORMAL',
        lat REAL,
        lng REAL,
        day_name TEXT,
        date_str TEXT,
        recorded_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS amt_relay_controls (
        esp32_id TEXT PRIMARY KEY,
        ch1_power TEXT DEFAULT 'ON',
        ch2_voltage_mode TEXT DEFAULT 'HIGH',
        ch3_siren TEXT DEFAULT 'OFF',
        ch4_aux TEXT DEFAULT 'OFF',
        pending_command TEXT DEFAULT 'NONE',
        updated_by TEXT DEFAULT 'SYSTEM',
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS amt_alert_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        esp32_id TEXT NOT NULL,
        owner_name TEXT,
        place_name TEXT,
        section_no INTEGER,
        alert_type TEXT,
        voltage_kv REAL,
        message_ml TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )''')

    conn.commit()
    conn.close()

@app.after_request
def apply_cors(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-App-Name, X-Device-ID"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response

# ------------------------------------------------------------------------------
# 3. API ROUTES (AURA AI + AMT 4G ESP32 + AUTO-PAIR + 4-CHANNEL RELAY)
# ------------------------------------------------------------------------------
@app.route("/aura/ask", methods=["GET", "POST", "OPTIONS"])
@app.route("/ask", methods=["GET", "POST", "OPTIONS"])
def route_aura_ask():
    if request.method == "OPTIONS":
        return ("", 204)
    d = request.get_json(silent=True) or {}
    q = request.args.get("q") or d.get("question") or d.get("prompt", "")
    app_name = request.args.get("app") or d.get("app_name", "IDEAL_SERVICE_APP")
    fresh = bool(d.get("fresh", False))
    if not q:
        return jsonify({"status": "error", "message": "Provide 'question' or '?q=...'"}), 400
    result = ask_aura_brain(q, app_name=app_name, fresh=fresh)
    result["unified_url"] = UNIFIED_URL
    return jsonify(result)

@app.route("/amt/register", methods=["POST", "OPTIONS"])
def amt_register_device():
    if request.method == "OPTIONS":
        return ("", 204)
    d = request.get_json(silent=True) or {}
    user_name = d.get("user_name", "").strip()
    phone = d.get("phone", "").strip()
    place_name = d.get("place_name", "").strip()
    reg_date = d.get("reg_date", datetime.now().strftime("%Y-%m-%d")).strip()
    owner_key = d.get("owner_name", user_name).strip()
    explicit_esp_id = d.get("esp32_id", "").strip().upper()

    if not user_name or not place_name:
        return jsonify({"status": "error", "message": "പേരും സ്ഥലവും (Place) നിർബന്ധമാണ്."}), 400

    conn = get_amt_conn()
    c = conn.cursor()

    c.execute('''SELECT esp32_id, owner_name, place_name FROM amt_devices
                 WHERE is_paired = 1 AND LOWER(place_name) = LOWER(?) AND reg_date = ? AND LOWER(owner_name) = LOWER(?)''',
              (place_name, reg_date, owner_key))
    existing = c.fetchone()
    if existing:
        esp_id = existing["esp32_id"]
        c.execute('''INSERT OR IGNORE INTO amt_user_links (user_name, phone, esp32_id, place_name, reg_date, role)
                     VALUES (?, ?, ?, ?, ?, 'MEMBER')''', (user_name, phone, esp_id, place_name, reg_date))
        conn.commit()
        conn.close()
        return jsonify({
            "status": "SHARED_ALERT_LINKED",
            "message": f"{place_name} സൈറ്റിലെ അലേർട്ടുകൾ നിങ്ങളുടെ ഫോണിലേക്കും ബന്ധിപ്പിച്ചു!",
            "esp32_id": esp_id,
            "place_name": place_name
        })

    if explicit_esp_id:
        c.execute("SELECT esp32_id FROM amt_devices WHERE esp32_id = ?", (explicit_esp_id,))
        target = c.fetchone()
    else:
        c.execute("SELECT esp32_id FROM amt_devices WHERE is_paired = 0 ORDER BY last_seen DESC LIMIT 1")
        target = c.fetchone()

    if not target:
        conn.close()
        return jsonify({
            "status": "WAITING_FOR_ESP32_TEST_SIGNAL",
            "message": "പുതിയ Master ESP32 ടെസ്റ്റ് സിഗ്നൽ ലഭിച്ചിട്ടില്ല. ഡിവൈസ് ഓൺ ചെയ്ത് 10 സെക്കൻഡിന് ശേഷം വീണ്ടും ശ്രമിക്കുക."
        }), 404

    esp_id = target["esp32_id"]
    c.execute('''UPDATE amt_devices SET owner_name = ?, place_name = ?, reg_date = ?, is_paired = 1
                 WHERE esp32_id = ?''', (owner_key, place_name, reg_date, esp_id))
    c.execute('''INSERT OR REPLACE INTO amt_user_links (user_name, phone, esp32_id, place_name, reg_date, role)
                 VALUES (?, ?, ?, ?, ?, 'OWNER')''', (user_name, phone, esp_id, place_name, reg_date))
    c.execute("INSERT OR IGNORE INTO amt_relay_controls (esp32_id) VALUES (?)", (esp_id,))

    conn.commit()
    conn.close()
    return jsonify({
        "status": "AUTO_PAIRED_SUCCESS",
        "message": f"വിജയകരം! {esp_id} എന്ന എനർജൈസർ ({place_name}) നിങ്ങളുടെ അക്കൗണ്ടുമായി ബന്ധിപ്പിച്ചു.",
        "esp32_id": esp_id,
        "place_name": place_name
    })

@app.route("/amt/esp32", methods=["POST", "OPTIONS"])
def amt_esp32_ingest():
    if request.method == "OPTIONS":
        return ("", 204)
    d = request.get_json(silent=True) or {}
    esp32_id = d.get("esp32_id", "IDEAL-ESP-101").strip().upper()
    section_no = int(d.get("section_no", 1))
    section_name = d.get("section_name", f"Section {section_no}").strip()
    feed_kv = float(d.get("feed_kv", 8.8))
    ground_kv = float(d.get("ground_kv", 0.15))
    battery_v = float(d.get("battery_v", 24.5))
    lora_rssi = int(d.get("lora_rssi", -68))
    hop_path = d.get("hop_path", f"Sec{section_no}->Master").strip()
    lat = float(d.get("lat", 11.2750))
    lng = float(d.get("lng", 76.2250))

    status = "NORMAL"
    alert_ml = f"സെക്ഷൻ {section_no}: ഫെൻസ് നോർമൽ ({feed_kv} kV)"
    if feed_kv < 4.5:
        status = "SHORT_OR_BREAK"
        alert_ml = f"അലേർട്ട്! സെക്ഷൻ {section_no}-ൽ വോൾട്ടേജ് കുറഞ്ഞു ({feed_kv} kV) - കമ്പി പൊട്ടലോ ഷോർട്ടോ പരിശോധിക്കുക!"
    elif ground_kv > 0.8:
        status = "EARTHING_FAULT"
        alert_ml = f"മുന്നറിയിപ്പ്! സെക്ഷൻ {section_no}-ൽ എർത്തിംഗ് തകരാർ (Ground: {ground_kv} kV)."
    elif battery_v < 22.0:
        status = "LOW_BATTERY"
        alert_ml = f"ബാറ്ററി വോൾട്ടേജ് കുറവാണ് ({battery_v} V) - സോളാർ ചാർജിംഗ് പരിശോധിക്കുക."

    now = datetime.now()
    day_name = now.strftime("%A")
    date_str = now.strftime("%Y-%m-%d")

    conn = get_amt_conn()
    c = conn.cursor()

    c.execute('''INSERT INTO amt_devices (esp32_id, lat, lng, reg_date, is_paired, last_seen)
                 VALUES (?, ?, ?, ?, 0, CURRENT_TIMESTAMP)
                 ON CONFLICT(esp32_id) DO UPDATE SET
                 lat = excluded.lat, lng = excluded.lng, last_seen = CURRENT_TIMESTAMP''',
              (esp32_id, lat, lng, date_str))

    c.execute("SELECT owner_name, place_name, is_paired FROM amt_devices WHERE esp32_id = ?", (esp32_id,))
    dev = c.fetchone()

    c.execute('''INSERT INTO amt_section_telemetry
        (esp32_id, section_no, section_name, feed_kv, ground_kv, battery_v, lora_rssi, hop_path, status, lat, lng, day_name, date_str)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
        (esp32_id, section_no, section_name, feed_kv, ground_kv, battery_v, lora_rssi, hop_path, status, lat, lng, day_name, date_str))

    if status != "NORMAL":
        c.execute('''INSERT INTO amt_alert_history (esp32_id, owner_name, place_name, section_no, alert_type, voltage_kv, message_ml)
                     VALUES (?, ?, ?, ?, ?, ?, ?)''',
                  (esp32_id, dev["owner_name"], dev["place_name"], section_no, status, feed_kv, alert_ml))

    c.execute("INSERT OR IGNORE INTO amt_relay_controls (esp32_id) VALUES (?)", (esp32_id,))
    c.execute("SELECT * FROM amt_relay_controls WHERE esp32_id = ?", (esp32_id,))
    relay = c.fetchone()
    pending_cmd = relay["pending_command"]

    if pending_cmd != "NONE":
        c.execute("UPDATE amt_relay_controls SET pending_command = 'NONE' WHERE esp32_id = ?", (esp32_id,))

    conn.commit()
    conn.close()

    return jsonify({
        "status": "AMT_SYNC_OK",
        "esp32_id": esp32_id,
        "section_no": section_no,
        "alert_status": status,
        "is_paired": bool(dev["is_paired"]),
        "execute_command": pending_cmd,
        "relay_states": {
            "ch1_power": relay["ch1_power"],
            "ch2_voltage_mode": relay["ch2_voltage_mode"],
            "ch3_siren": relay["ch3_siren"],
            "ch4_aux": relay["ch4_aux"]
        }
    })

@app.route("/amt/control", methods=["POST", "OPTIONS"])
def amt_relay_control():
    if request.method == "OPTIONS":
        return ("", 204)
    d = request.get_json(silent=True) or {}
    esp32_id = d.get("esp32_id", "IDEAL-ESP-101").strip().upper()
    command = d.get("command", "").strip().upper()
    user_name = d.get("user_name", "MobileApp").strip()

    valid_commands = {
        "POWER_ON":  ("ch1_power", "ON"),
        "POWER_OFF": ("ch1_power", "OFF"),
        "VOLT_HIGH": ("ch2_voltage_mode", "HIGH"),
        "VOLT_LOW":  ("ch2_voltage_mode", "LOW"),
        "SIREN_ON":  ("ch3_siren", "ON"),
        "SIREN_OFF": ("ch3_siren", "OFF"),
        "AUX_ON":    ("ch4_aux", "ON"),
        "AUX_OFF":   ("ch4_aux", "OFF")
    }

    if command not in valid_commands:
        return jsonify({"status": "error", "message": f"Invalid command. Use: {list(valid_commands.keys())}"}), 400

    col_name, new_val = valid_commands[command]
    conn = get_amt_conn()
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO amt_relay_controls (esp32_id) VALUES (?)", (esp32_id,))
    c.execute(f'''UPDATE amt_relay_controls 
                  SET {col_name} = ?, pending_command = ?, updated_by = ?, updated_at = CURRENT_TIMESTAMP
                  WHERE esp32_id = ?''', (new_val, command, user_name, esp32_id))
    conn.commit()
    conn.close()

    return jsonify({
        "status": "RELAY_COMMAND_QUEUED",
        "esp32_id": esp32_id,
        "command": command,
        "target_channel": col_name,
        "state": new_val
    })

@app.route("/amt/feed", methods=["GET"])
def amt_app_live_feed():
    user_name = request.args.get("user_name", "").strip()
    conn = get_amt_conn()
    c = conn.cursor()

    if user_name:
        c.execute('''SELECT d.* FROM amt_devices d
                     JOIN amt_user_links u ON d.esp32_id = u.esp32_id
                     WHERE LOWER(u.user_name) = LOWER(?)''', (user_name,))
    else:
        c.execute("SELECT * FROM amt_devices ORDER BY last_seen DESC LIMIT 10")

    devices = c.fetchall()
    output_devices = []

    for dev in devices:
        esp_id = dev["esp32_id"]
        sections = []
        for sec_no in (1, 2, 3, 4):
            c.execute('''SELECT * FROM amt_section_telemetry 
                         WHERE esp32_id = ? AND section_no = ? ORDER BY id DESC LIMIT 1''', (esp_id, sec_no))
            s = c.fetchone()
            if s:
                sections.append({
                    "section_no": sec_no,
                    "section_name": s["section_name"],
                    "feed_kv": s["feed_kv"],
                    "ground_kv": s["ground_kv"],
                    "battery_v": s["battery_v"],
                    "lora_rssi": s["lora_rssi"],
                    "hop_path": s["hop_path"],
                    "status": s["status"],
                    "day": s["day_name"],
                    "date": s["date_str"],
                    "updated_at": s["recorded_at"]
                })
            else:
                sections.append({
                    "section_no": sec_no,
                    "section_name": f"Section {sec_no}",
                    "feed_kv": 0.0,
                    "ground_kv": 0.0,
                    "battery_v": 0.0,
                    "lora_rssi": 0,
                    "hop_path": "Waiting",
                    "status": "NO_SIGNAL",
                    "day": datetime.now().strftime("%A"),
                    "date": datetime.now().strftime("%Y-%m-%d"),
                    "updated_at": None
                })

        c.execute("SELECT * FROM amt_relay_controls WHERE esp32_id = ?", (esp_id,))
        r = c.fetchone()
        relays = {
            "ch1_power": r["ch1_power"] if r else "ON",
            "ch2_voltage_mode": r["ch2_voltage_mode"] if r else "HIGH",
            "ch3_siren": r["ch3_siren"] if r else "OFF",
            "ch4_aux": r["ch4_aux"] if r else "OFF"
        }

        output_devices.append({
            "esp32_id": esp_id,
            "owner_name": dev["owner_name"],
            "place_name": dev["place_name"],
            "is_paired": bool(dev["is_paired"]),
            "location": {
                "lat": dev["lat"],
                "lng": dev["lng"],
                "google_maps_url": f"https://maps.google.com/?q={dev['lat']},{dev['lng']}"
            },
            "relays": relays,
            "sections": sections,
            "last_seen": dev["last_seen"]
        })

    c.execute("SELECT * FROM amt_alert_history ORDER BY id DESC LIMIT 10")
    alerts = [dict(row) for row in c.fetchall()]
    conn.close()

    return jsonify({
        "status": "LIVE",
        "unified_url": UNIFIED_URL,
        "aura_ai_url": AURA_ASK_URL,
        "devices": output_devices,
        "recent_alerts": alerts
    })

@app.route("/ping", methods=["GET"])
def health_ping():
    return jsonify({"alive": True, "service": "IDEAL_SERVICE_AMT_AND_AURA", "time": datetime.now().isoformat()})

# ------------------------------------------------------------------------------
# 4. BUILT-IN LIVE COMMAND CENTER UI
# ------------------------------------------------------------------------------
COMMAND_CENTER_HTML = """
<!DOCTYPE html>
<html lang="ml">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>IDEAL SERVICE | AMT & AURA AI Command Center</title>
<style>
  body { font-family: system-ui, -apple-system, sans-serif; background: #0b1120; color: #f8fafc; margin: 0; padding: 16px; }
  .header { background: linear-gradient(135deg, #065f46, #0f172a); padding: 18px; border-radius: 14px; border: 1px solid #10b981; margin-bottom: 16px; }
  .header h1 { margin: 0; font-size: 1.4rem; color: #34d399; }
  .header p { margin: 4px 0 0; font-size: 0.85rem; color: #cbd5e1; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 12px; margin-bottom: 16px; }
  .card { background: #1e293b; border-radius: 12px; padding: 14px; border: 1px solid #334155; }
  .badge-ok { background: #064e3b; color: #34d399; padding: 3px 8px; border-radius: 6px; font-size: 0.75rem; font-weight: bold; }
  .badge-err { background: #7f1d1d; color: #fca5a5; padding: 3px 8px; border-radius: 6px; font-size: 0.75rem; font-weight: bold; }
  .btn { padding: 10px 14px; border: none; border-radius: 8px; font-weight: bold; cursor: pointer; margin: 4px; color: white; }
  .btn-green { background: #059669; } .btn-red { background: #dc2626; } .btn-amber { background: #d97706; } .btn-blue { background: #2563eb; }
  input { padding: 10px; border-radius: 8px; border: 1px solid #475569; background: #0f172a; color: white; width: 70%; }
  #auraOut { background: #0f172a; padding: 12px; border-radius: 8px; margin-top: 10px; border-left: 4px solid #34d399; white-space: pre-wrap; font-size: 0.92rem; }
</style>
</head>
<body>
  <div class="header">
    <h1>⚡ IDEAL SERVICE — AMT & AURA AI 24/7 Cloud</h1>
    <p>Unified URL: <b>{{ url }}</b> | Databases: <b>AMT.db</b> (LoRa 4G IoT) + <b>AURA.db</b> (4-Brain AI)</p>
  </div>

  <div class="card" style="margin-bottom:16px;">
    <h3>🎛️ 4-Channel Optocoupler Relay Control (Master ESP32)</h3>
    <button class="btn btn-green" onclick="sendRelay('POWER_ON')">CH1: Energizer ON</button>
    <button class="btn btn-red" onclick="sendRelay('POWER_OFF')">CH1: Energizer OFF</button>
    <button class="btn btn-amber" onclick="sendRelay('VOLT_HIGH')">CH2: High Voltage</button>
    <button class="btn btn-blue" onclick="sendRelay('VOLT_LOW')">CH2: Low Voltage</button>
    <button class="btn btn-red" onclick="sendRelay('SIREN_ON')">CH3: Siren ON</button>
    <button class="btn btn-green" onclick="sendRelay('SIREN_OFF')">CH3: Siren OFF</button>
    <button class="btn btn-blue" onclick="sendRelay('AUX_ON')">CH4: Aux ON</button>
    <button class="btn btn-red" onclick="sendRelay('AUX_OFF')">CH4: Aux OFF</button>
    <p id="relayMsg" style="color:#34d399; font-size:0.85rem;"></p>
  </div>

  <div id="sectionsGrid" class="grid">Loading 4-Section LoRa Telemetry...</div>

  <div class="card">
    <h3>🧠 AURA AI (4-Brain Super Processor — AURA.db)</h3>
    <input type="text" id="auraQ" placeholder="AURA AI-യോട് എന്തും ചോദിക്കൂ...">
    <button class="btn btn-green" onclick="askAura()">Ask AURA</button>
    <div id="auraOut">AURA AI തയ്യാറാണ്...</div>
  </div>

<script>
async function loadFeed() {
  const res = await fetch('/amt/feed');
  const data = await res.json();
  const grid = document.getElementById('sectionsGrid');
  if (!data.devices || data.devices.length === 0) {
    grid.innerHTML = '<div class="card">Master ESP32 4G സിഗ്നലിനായി കാത്തിരിക്കുന്നു...</div>';
    return;
  }
  const dev = data.devices[0];
  grid.innerHTML = dev.sections.map(s => `
    <div class="card">
      <div style="display:flex;justify-content:space-between;">
        <b>${s.section_name}</b>
        <span class="${s.status === 'NORMAL' ? 'badge-ok' : 'badge-err'}">${s.status}</span>
      </div>
      <h2 style="margin:8px 0;color:#38bdf8;">${s.feed_kv} kV</h2>
      <div style="font-size:0.82rem;color:#94a3b8;">
        Ground: ${s.ground_kv} kV | Battery: ${s.battery_v} V<br>
        LoRa Path: ${s.hop_path} (${s.lora_rssi} dBm)<br>
        ${s.day}, ${s.date} | <a href="${dev.location.google_maps_url}" target="_blank" style="color:#34d399;">📍 Map</a>
      </div>
    </div>
  `).join('');
}

async function sendRelay(cmd) {
  const res = await fetch('/amt/control', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({esp32_id: 'IDEAL-ESP-101', command: cmd})
  });
  const d = await res.json();
  document.getElementById('relayMsg').innerText = 'Command Queued: ' + d.command + ' (' + d.state + ')';
}

async function askAura() {
  const q = document.getElementById('auraQ').value;
  if (!q) return;
  document.getElementById('auraOut').innerText = '4 AI Brains ചിന്തിക്കുന്നു...';
  const res = await fetch('/aura/ask', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({question: q})
  });
  const d = await res.json();
  document.getElementById('auraOut').innerText = d.answer;
}

loadFeed();
setInterval(loadFeed, 10000);
</script>
</body>
</html>
"""

@app.route("/", methods=["GET"])
def home_dashboard():
    return render_template_string(COMMAND_CENTER_HTML, url=UNIFIED_URL)

def _keep_alive_worker():
    while True:
        time.sleep(600)
        try:
            urllib.request.urlopen(f"{UNIFIED_URL}/ping", timeout=10)
        except Exception:
            pass

init_aura_db()
init_amt_database()
threading.Thread(target=_keep_alive_worker, daemon=True).start()

if __name__ == "__main__":
    print("==================================================================")
    print("IDEAL SERVICE SECRET-SAFE ENGINE STARTED (AMT.db + AURA.db)")
    print("Unified Base URL :", UNIFIED_URL)
    print("AURA AI URL      :", AURA_ASK_URL)
    print("AMT 4G ESP32 URL :", AMT_ESP32_URL)
    print("AMT Control URL  :", AMT_CONTROL_URL)
    print("==================================================================")
    port = int(os.environ.get("PORT", 8000))
    app.run(host="0.0.0.0", port=port)
import os
import json
from datetime import datetime
from flask import Flask, request, jsonify
from flask_cors import CORS
from dotenv import load_dotenv
import mysql.connector
import requests

load_dotenv()

app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'my_super_secret_key_for_mood_journal_app_2025!@#')
CORS(app, resources={r"/api/*": {"origins": os.getenv("CORS_ORIGINS", "*")}})

DB_CFG = {
    "host": os.getenv("DB_HOST", "127.0.0.1"),
    "port": int(os.getenv("DB_PORT", "3306")),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", "732108"),
    "database": os.getenv("DB_NAME", "mood_journal"),
}

HF_API_TOKEN = os.getenv("HF_API_TOKEN", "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")
HF_MODEL = os.getenv("HF_MODEL", "j-hartmann/emotion-english-distilroberta-base")
HF_URL = f"https://api-inference.huggingface.co/models/{HF_MODEL}"

def get_db():
    return mysql.connector.connect(**DB_CFG)

def analyze_text(text: str):
    """
    Calls Hugging Face Inference API for emotion classification.
    Maps common labels to {joy, sadness, anger, fear, neutral}.
    Returns (sentiment_label, emotions_dict)
    """
    if not HF_API_TOKEN:
        # Fallback: basic fake neutral
        return "neutral", {"joy": 0.0, "sadness": 0.0, "anger": 0.0, "fear": 0.0, "neutral": 1.0}

    headers = {"Authorization": f"Bearer {HF_API_TOKEN}"}
    payload = {"inputs": text}
    try:
        r = requests.post(HF_URL, headers=headers, json=payload, timeout=45)
        r.raise_for_status()
        data = r.json()
        # Responses can be nested; normalize
        # Expect: [[{"label":"joy","score":0.98}, ...]]
        if isinstance(data, list) and data and isinstance(data[0], list):
            preds = data[0]
        elif isinstance(data, list):
            preds = data
        else:
            preds = []

        # Canonical map
        agg = {"joy": 0.0, "sadness": 0.0, "anger": 0.0, "fear": 0.0, "neutral": 0.0}
        label_map = {
            "joy": "joy",
            "happiness": "joy",
            "sadness": "sadness",
            "anger": "anger",
            "fear": "fear",
            "anxiety": "fear",
            "worry": "fear",
            "neutral": "neutral",
            "surprise": None,  # ignore
            "love": "joy",
            "disgust": "anger",
        }
        for p in preds:
            lbl = str(p.get("label", "")).lower()
            score = float(p.get("score", 0.0))
            key = label_map.get(lbl)
            if key:
                agg[key] = max(agg[key], score)  # take max confidence per bucket

        # Derive a top label
        top_label = max(agg.items(), key=lambda x: x[1])[0] if agg else "neutral"
        return top_label, agg
    except requests.exceptions.HTTPError as e:
        # Model loading / rate limit handling
        return "neutral", {"joy": 0.0, "sadness": 0.0, "anger": 0.0, "fear": 0.0, "neutral": 1.0}
    except Exception as e:
        return "neutral", {"joy": 0.0, "sadness": 0.0, "anger": 0.0, "fear": 0.0, "neutral": 1.0}

def row_to_dict(row):
    return {
        "id": row[0],
        "title": row[1],
        "content": row[2],
        "sentiment_label": row[3],
        "emotions": json.loads(row[4]) if row[4] else {},
        "joy": float(row[5]) if row[5] is not None else None,
        "sadness": float(row[6]) if row[6] is not None else None,
        "anger": float(row[7]) if row[7] is not None else None,
        "fear": float(row[8]) if row[8] is not None else None,
        "neutral": float(row[9]) if row[9] is not None else None,
        "created_at": row[10].isoformat() if row[10] else None,
        "updated_at": row[11].isoformat() if row[11] else None,
    }

@app.get("/api/health")
def health():
    return {"ok": True, "model": HF_MODEL}

@app.get("/api/entries")
def list_entries():
    cn = get_db()
    cur = cn.cursor()
    cur.execute("""
        SELECT id, title, content, sentiment_label, emotions_json,
               joy, sadness, anger, fear, neutral, created_at, updated_at
        FROM entries ORDER BY created_at DESC, id DESC
    """)
    rows = [row_to_dict(r) for r in cur.fetchall()]
    cur.close(); cn.close()
    return jsonify(rows)

@app.post("/api/entries")
def create_entry():
    data = request.get_json(force=True)
    title = data.get("title", "").strip()
    content = data.get("content", "").strip()
    if not title or not content:
        return ("Missing title/content", 400)

    label, emotions = analyze_text(content)

    cn = get_db()
    cur = cn.cursor()
    cur.execute("""
        INSERT INTO entries (title, content, sentiment_label, emotions_json, joy, sadness, anger, fear, neutral)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """, (
        title, content, label, json.dumps(emotions),
        emotions.get("joy"), emotions.get("sadness"), emotions.get("anger"),
        emotions.get("fear"), emotions.get("neutral")
    ))
    cn.commit()
    new_id = cur.lastrowid
    cur.close(); cn.close()
    return jsonify({"id": new_id, "sentiment_label": label, "emotions": emotions}), 201

@app.get("/api/entries/<int:entry_id>")
def get_entry(entry_id):
    cn = get_db(); cur = cn.cursor()
    cur.execute("""
        SELECT id, title, content, sentiment_label, emotions_json,
               joy, sadness, anger, fear, neutral, created_at, updated_at
        FROM entries WHERE id=%s
    """, (entry_id,))
    r = cur.fetchone()
    cur.close(); cn.close()
    if not r: return ("Not found", 404)
    return jsonify(row_to_dict(r))

@app.put("/api/entries/<int:entry_id>")
def update_entry(entry_id):
    data = request.get_json(force=True)
    title = data.get("title", "").strip()
    content = data.get("content", "").strip()
    if not title or not content:
        return ("Missing title/content", 400)

    label, emotions = analyze_text(content)

    cn = get_db(); cur = cn.cursor()
    cur.execute("""
        UPDATE entries
        SET title=%s, content=%s, sentiment_label=%s, emotions_json=%s,
            joy=%s, sadness=%s, anger=%s, fear=%s, neutral=%s
        WHERE id=%s
    """, (
        title, content, label, json.dumps(emotions),
        emotions.get("joy"), emotions.get("sadness"), emotions.get("anger"),
        emotions.get("fear"), emotions.get("neutral"),
        entry_id
    ))
    cn.commit()
    cur.close(); cn.close()
    return jsonify({"id": entry_id, "sentiment_label": label, "emotions": emotions})

@app.delete("/api/entries/<int:entry_id>")
def delete_entry(entry_id):
    cn = get_db(); cur = cn.cursor()
    cur.execute("DELETE FROM entries WHERE id=%s", (entry_id,))
    cn.commit()
    cur.close(); cn.close()
    return ("", 204)

@app.get("/api/stats")
def stats():
    cn = get_db(); cur = cn.cursor()
    cur.execute("""
        SELECT DATE(created_at) as day,
               AVG(joy), AVG(sadness), AVG(anger), AVG(fear), AVG(neutral)
        FROM entries
        GROUP BY day
        ORDER BY day ASC
    """)
    rows = cur.fetchall()
    cur.close(); cn.close()
    out = [{
        "date": r[0].isoformat(),
        "joy": float(r[1]) if r[1] is not None else 0.0,
        "sadness": float(r[2]) if r[2] is not None else 0.0,
        "anger": float(r[3]) if r[3] is not None else 0.0,
        "fear": float(r[4]) if r[4] is not None else 0.0,
        "neutral": float(r[5]) if r[5] is not None else 0.0,
    } for r in rows]
    return jsonify(out)

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=os.getenv("FLASK_ENV")=="development")

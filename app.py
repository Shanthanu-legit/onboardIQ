import os
from pathlib import Path
from flask import Flask, render_template, request, jsonify
from google import genai
from google.genai import types
from database import get_connection, init_db
from pdf_helper import build_policy_context

env_path = Path(__file__).resolve().parent / ".env"
if env_path.exists():
    for line in env_path.read_text(encoding="utf-8-sig").splitlines():
        clean = line.strip()
        if "=" in clean and not clean.startswith("#"):
            k, v = clean.split("=", 1)
            os.environ[k.strip()] = v.strip().strip('"').strip("'")

app = Flask(__name__)
init_db()


def get_gemini_client():
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        env_file = Path(__file__).resolve().parent / ".env"
        if env_file.exists():
            for line in env_file.read_text(encoding="utf-8-sig").splitlines():
                clean = line.strip()
                if clean.startswith("GEMINI_API_KEY="):
                    api_key = clean.split("=", 1)[1].strip().strip('"').strip("'")
                    break
    if not api_key:
        return None
    return genai.Client(api_key=api_key)

@app.route("/")
def home():
    return render_template("index.html")


@app.route("/api/state")
def get_state():
    conn = get_connection()
    tasks = [dict(row) for row in conn.execute("SELECT * FROM tasks").fetchall()]
    requests_list = [
        dict(row)
        for row in conn.execute("SELECT * FROM access_requests ORDER BY id DESC").fetchall()
    ]
    conn.close()

    total = len(tasks)
    completed = sum(1 for t in tasks if t["done"])
    progress_pct = int((completed / total) * 100) if total else 0

    return jsonify({
        "tasks": tasks,
        "requests": requests_list,
        "progress_pct": progress_pct,
        "completed": completed,
        "total": total,
    })


@app.route("/api/tasks/<int:task_id>/toggle", methods=["POST"])
def toggle_task(task_id):
    conn = get_connection()
    row = conn.execute("SELECT done FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if row:
        new_done = 0 if row["done"] else 1
        conn.execute("UPDATE tasks SET done = ? WHERE id = ?", (new_done, task_id))
        conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/requests", methods=["POST"])
def create_request():
    data = request.get_json() or {}
    tool_name = (data.get("tool_name") or "GitHub").strip()
    conn = get_connection()
    conn.execute(
        "INSERT INTO access_requests (tool_name, status) VALUES (?, 'Pending Approval')",
        (tool_name,),
    )
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/requests/<int:req_id>/approve", methods=["POST"])
def approve_request(req_id):
    conn = get_connection()
    conn.execute(
        "UPDATE access_requests SET status = 'Approved' WHERE id = ?",
        (req_id,),
    )
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json() or {}
    msg = (data.get("message") or "").strip()
    if not msg:
        return jsonify({"reply": "Ask a policy question or type 'request GitHub access'."})

    policy_context, sources = build_policy_context()
    client = get_gemini_client()

    if client is None:
        return jsonify({
            "reply": "GEMINI_API_KEY is missing in your .env file. Add your key and save!"
        })

    system_instruction = (
        "You are OnboardIQ, a helpful employee onboarding copilot. "
        "Answer questions using the provided company policy excerpts when relevant, and mention the exact PDF file name and page number. "
        "If the user asks for software access (like GitHub, Jira, VPN, or VS Code), end your response with "
        "[ACTION: ACCESS | <ToolName>] (for example: [ACTION: ACCESS | GitHub])."
    )

    prompt = f"""Company Policy Documents:
{policy_context}

New Employee Question:
{msg}
"""

    try:
        response = client.models.generate_content(
            model="gemini-3.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.3,
            ),
        )
        raw_reply = (response.text or "").strip()
    except Exception as e:
        return jsonify({"reply": f"Gemini API error: {e}"})

    created_tool = None
    clean_reply = raw_reply
    if "[ACTION: ACCESS |" in raw_reply and "]" in raw_reply:
        start = raw_reply.index("[ACTION: ACCESS |") + len("[ACTION: ACCESS |")
        end = raw_reply.index("]", start)
        created_tool = raw_reply[start:end].strip() or "GitHub"
        clean_reply = raw_reply[: raw_reply.index("[ACTION: ACCESS |")] + raw_reply[end + 1 :]
        clean_reply = clean_reply.strip()

        conn = get_connection()
        conn.execute(
            "INSERT INTO access_requests (tool_name, status) VALUES (?, 'Pending Approval')",
            (created_tool,),
        )
        conn.commit()
        conn.close()

    if not clean_reply and created_tool:
        clean_reply = f"I submitted a '{created_tool}' access request for manager approval."

    return jsonify({
        "reply": clean_reply,
        "created_tool": created_tool,
        "sources": sources[:3],
    })

@app.route("/api/reset", methods=["POST"])
def reset_demo():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM access_requests")
    cur.execute("UPDATE tasks SET done = 0")
    conn.commit()
    conn.close()
    return jsonify({"status": "reset_complete"})

if __name__ == "__main__":
    app.run(debug=True)
  
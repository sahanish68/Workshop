import os
import sqlite3
from datetime import datetime
from pathlib import Path

from authlib.integrations.flask_client import OAuth
from dotenv import load_dotenv
from flask import (
    Flask,
    jsonify,
    redirect,
    render_template_string,
    request,
    send_from_directory,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = Path(__file__).resolve().parent / "data.db"

load_dotenv()

app = Flask(__name__, static_folder=str(BASE_DIR), static_url_path="")
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev-secret-change-me")

oauth = OAuth(app)
oauth.register(
    name="google",
    client_id=os.environ.get("GOOGLE_CLIENT_ID", ""),
    client_secret=os.environ.get("GOOGLE_CLIENT_SECRET", ""),
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_kwargs={"scope": "openid email profile"},
)
oauth.register(
    name="facebook",
    client_id=os.environ.get("FACEBOOK_CLIENT_ID", ""),
    client_secret=os.environ.get("FACEBOOK_CLIENT_SECRET", ""),
    access_token_url="https://graph.facebook.com/v18.0/oauth/access_token",
    authorize_url="https://www.facebook.com/v18.0/dialog/oauth",
    api_base_url="https://graph.facebook.com/v18.0/",
    client_kwargs={"scope": "email public_profile"},
)

ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "AnishSAH123"
SEED_EMAIL = os.environ.get("SEED_EMAIL", "").strip().lower()
SEED_PASSWORD = os.environ.get("SEED_PASSWORD", "")
SEED_NAME = os.environ.get("SEED_NAME", "Sahanish").strip()


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                provider TEXT NOT NULL,
                provider_id TEXT NOT NULL,
                name TEXT NOT NULL,
                email TEXT,
                avatar TEXT,
                password_hash TEXT,
                created_at TEXT NOT NULL,
                UNIQUE(provider, provider_id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                text TEXT NOT NULL,
                lane TEXT NOT NULL,
                priority TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
            """
        )
        columns = [row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()]
        if "password_hash" not in columns:
            conn.execute("ALTER TABLE users ADD COLUMN password_hash TEXT")
        if SEED_EMAIL and SEED_PASSWORD:
            existing = conn.execute(
                "SELECT id FROM users WHERE provider = ? AND provider_id = ?",
                ("local", SEED_EMAIL),
            ).fetchone()
            if not existing:
                created = now_iso()
                conn.execute(
                    """
                    INSERT INTO users (provider, provider_id, name, email, avatar, password_hash, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "local",
                        SEED_EMAIL,
                        SEED_NAME or "Sahanish",
                        SEED_EMAIL,
                        "",
                        generate_password_hash(SEED_PASSWORD),
                        created,
                    ),
                )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS activity (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                action TEXT NOT NULL,
                details TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
            """
        )


def now_iso():
    return datetime.utcnow().isoformat() + "Z"


def log_activity(user_id, action, details=""):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO activity (user_id, action, details, created_at) VALUES (?, ?, ?, ?)",
            (user_id, action, details, now_iso()),
        )


def get_or_create_user(provider, provider_id, name, email, avatar):
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE provider = ? AND provider_id = ?",
            (provider, provider_id),
        ).fetchone()
        if row:
            conn.execute(
                "UPDATE users SET name = ?, email = ?, avatar = ? WHERE id = ?",
                (name, email, avatar, row["id"]),
            )
            return dict(row)
        created = now_iso()
        conn.execute(
            "INSERT INTO users (provider, provider_id, name, email, avatar, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (provider, provider_id, name, email, avatar, created),
        )
        row = conn.execute(
            "SELECT * FROM users WHERE provider = ? AND provider_id = ?",
            (provider, provider_id),
        ).fetchone()
        return dict(row)


def require_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return user_id


def require_admin():
    return session.get("is_admin") is True


@app.route("/")
def index():
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/auth/google")
def auth_google():
    if not os.environ.get("GOOGLE_CLIENT_ID") or not os.environ.get("GOOGLE_CLIENT_SECRET"):
        return "Missing GOOGLE_CLIENT_ID or GOOGLE_CLIENT_SECRET", 500
    redirect_uri = url_for("auth_google_callback", _external=True)
    return oauth.google.authorize_redirect(redirect_uri)


@app.route("/auth/google/callback")
def auth_google_callback():
    token = oauth.google.authorize_access_token()
    userinfo = oauth.google.parse_id_token(token)
    if not userinfo:
        return redirect("/")
    user = get_or_create_user(
        "google",
        userinfo.get("sub", ""),
        userinfo.get("name") or userinfo.get("given_name") or "User",
        userinfo.get("email") or "",
        userinfo.get("picture") or "",
    )
    session["user_id"] = user["id"]
    session["user"] = {
        "name": user["name"],
        "email": user.get("email") or "",
        "avatar": user.get("avatar") or "",
    }
    log_activity(user["id"], "login", "Google login")
    return redirect("/")


@app.route("/auth/facebook")
def auth_facebook():
    if not os.environ.get("FACEBOOK_CLIENT_ID") or not os.environ.get("FACEBOOK_CLIENT_SECRET"):
        return "Missing FACEBOOK_CLIENT_ID or FACEBOOK_CLIENT_SECRET", 500
    redirect_uri = url_for("auth_facebook_callback", _external=True)
    return oauth.facebook.authorize_redirect(redirect_uri)


@app.route("/auth/facebook/callback")
def auth_facebook_callback():
    token = oauth.facebook.authorize_access_token()
    profile = oauth.facebook.get(
        "me",
        params={"fields": "id,name,email,picture.width(200).height(200)"},
    ).json()
    user = get_or_create_user(
        "facebook",
        profile.get("id", ""),
        profile.get("name") or "User",
        profile.get("email") or "",
        (profile.get("picture") or {}).get("data", {}).get("url") or "",
    )
    session["user_id"] = user["id"]
    session["user"] = {
        "name": user["name"],
        "email": user.get("email") or "",
        "avatar": user.get("avatar") or "",
    }
    log_activity(user["id"], "login", "Facebook login")
    return redirect("/")


@app.route("/auth/me")
def auth_me():
    user = session.get("user")
    if not user:
        return jsonify({"authenticated": False, "user": None})
    return jsonify({"authenticated": True, "user": user})


@app.route("/auth/logout", methods=["POST", "GET"])
def auth_logout():
    session.clear()
    return jsonify({"authenticated": False})


@app.route("/auth/signup", methods=["POST"])
def auth_signup():
    payload = request.get_json(silent=True) or {}
    name = (payload.get("name") or "").strip()
    email = (payload.get("email") or "").strip().lower()
    password = payload.get("password") or ""
    if not name or not email or not password:
        return jsonify({"error": "missing_fields"}), 400
    with get_db() as conn:
        existing = conn.execute(
            "SELECT * FROM users WHERE provider = ? AND provider_id = ?",
            ("local", email),
        ).fetchone()
        if existing:
            return jsonify({"error": "user_exists"}), 409
        created = now_iso()
        conn.execute(
            """
            INSERT INTO users (provider, provider_id, name, email, avatar, password_hash, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            ("local", email, name, email, "", generate_password_hash(password), created),
        )
        user_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    session["user_id"] = user_id
    session["user"] = {"name": name, "email": email, "avatar": ""}
    log_activity(user_id, "signup", "Local signup")
    return jsonify({"ok": True, "user": session["user"]})


@app.route("/auth/login", methods=["POST"])
def auth_login():
    payload = request.get_json(silent=True) or {}
    email = (payload.get("email") or "").strip().lower()
    password = payload.get("password") or ""
    if not email or not password:
        return jsonify({"error": "missing_fields"}), 400
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE provider = ? AND provider_id = ?",
            ("local", email),
        ).fetchone()
    if not row or not row["password_hash"] or not check_password_hash(row["password_hash"], password):
        return jsonify({"error": "invalid_credentials"}), 401
    session["user_id"] = row["id"]
    session["user"] = {
        "name": row["name"],
        "email": row["email"] or "",
        "avatar": row["avatar"] or "",
    }
    log_activity(row["id"], "login", "Local login")
    return jsonify({"ok": True, "user": session["user"]})


@app.route("/api/tasks", methods=["GET", "POST"])
def api_tasks():
    user_id = require_user()
    if not user_id:
        return jsonify({"error": "unauthorized"}), 401

    if request.method == "GET":
        with get_db() as conn:
            rows = conn.execute(
                "SELECT id, text, lane, priority, updated_at FROM tasks WHERE user_id = ? ORDER BY id DESC",
                (user_id,),
            ).fetchall()
        return jsonify([dict(row) for row in rows])

    payload = request.get_json(silent=True) or {}
    text = (payload.get("text") or "").strip()
    lane = (payload.get("lane") or "todo").strip()
    priority = (payload.get("priority") or "medium").strip()
    if not text:
        return jsonify({"error": "text required"}), 400
    created = now_iso()
    with get_db() as conn:
        conn.execute(
            "INSERT INTO tasks (user_id, text, lane, priority, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, text, lane, priority, created, created),
        )
        task_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    log_activity(user_id, "task_create", f"Created task {task_id}")
    return jsonify({"id": task_id, "text": text, "lane": lane, "priority": priority}), 201


@app.route("/api/tasks/<int:task_id>", methods=["PATCH", "DELETE"])
def api_task_detail(task_id):
    user_id = require_user()
    if not user_id:
        return jsonify({"error": "unauthorized"}), 401

    if request.method == "DELETE":
        with get_db() as conn:
            conn.execute(
                "DELETE FROM tasks WHERE id = ? AND user_id = ?",
                (task_id, user_id),
            )
        log_activity(user_id, "task_delete", f"Deleted task {task_id}")
        return jsonify({"ok": True})

    payload = request.get_json(silent=True) or {}
    fields = {}
    for key in ("text", "lane", "priority"):
        if key in payload:
            value = (payload.get(key) or "").strip()
            if value:
                fields[key] = value
    if not fields:
        return jsonify({"error": "no changes"}), 400
    fields["updated_at"] = now_iso()
    columns = ", ".join(f"{key} = ?" for key in fields)
    values = list(fields.values()) + [task_id, user_id]
    with get_db() as conn:
        conn.execute(
            f"UPDATE tasks SET {columns} WHERE id = ? AND user_id = ?",
            values,
        )
    log_activity(user_id, "task_update", f"Updated task {task_id}")
    return jsonify({"ok": True})


@app.route("/api/lanes/<lane>/replace", methods=["POST"])
def api_lane_replace(lane):
    user_id = require_user()
    if not user_id:
        return jsonify({"error": "unauthorized"}), 401
    payload = request.get_json(silent=True) or {}
    items = payload.get("items") or []
    created = now_iso()
    with get_db() as conn:
        conn.execute("DELETE FROM tasks WHERE user_id = ? AND lane = ?", (user_id, lane))
        for item in items:
            if isinstance(item, str):
                text = item.strip()
                priority = "medium"
            else:
                text = (item.get("text") or "").strip()
                priority = (item.get("priority") or "medium").strip()
            if not text:
                continue
            conn.execute(
                "INSERT INTO tasks (user_id, text, lane, priority, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (user_id, text, lane, priority, created, created),
            )
    log_activity(user_id, "task_replace", f"Replaced lane {lane}")
    return jsonify({"ok": True})


@app.route("/api/lanes/<lane>/append", methods=["POST"])
def api_lane_append(lane):
    user_id = require_user()
    if not user_id:
        return jsonify({"error": "unauthorized"}), 401
    payload = request.get_json(silent=True) or {}
    items = payload.get("items") or []
    created = now_iso()
    with get_db() as conn:
        for item in items:
            if isinstance(item, str):
                text = item.strip()
                priority = "medium"
            else:
                text = (item.get("text") or "").strip()
                priority = (item.get("priority") or "medium").strip()
            if not text:
                continue
            conn.execute(
                "INSERT INTO tasks (user_id, text, lane, priority, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (user_id, text, lane, priority, created, created),
            )
    log_activity(user_id, "task_append", f"Appended lane {lane}")
    return jsonify({"ok": True})


@app.route("/admin", methods=["GET"])
def admin():
    if session.get("is_admin"):
        return render_template_string(
            """
            <!doctype html>
            <html lang="en">
              <head>
                <meta charset="UTF-8" />
                <meta name="viewport" content="width=device-width, initial-scale=1.0" />
                <title>Admin Panel</title>
                <link rel="stylesheet" href="/styles.css" />
                <style>
                  .admin-shell { min-height: 100vh; padding: 36px 20px; }
                  .admin-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; }
                  .admin-grid { display: grid; gap: 18px; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); }
                  .admin-card { background: #fff; border-radius: 20px; padding: 20px; box-shadow: var(--shadow); }
                  .admin-card h3 { font-family: "Fraunces", "Times New Roman", serif; margin-bottom: 10px; }
                  .admin-list { display: grid; gap: 8px; font-size: 13px; color: var(--muted); }
                  .admin-table { width: 100%; border-collapse: collapse; font-size: 13px; }
                  .admin-table th, .admin-table td { text-align: left; padding: 8px 6px; border-bottom: 1px solid #f1e7dc; }
                  .admin-actions { display: flex; gap: 6px; }
                  .admin-input { width: 100%; padding: 6px 8px; border-radius: 10px; border: 1px solid #e4e4e4; font-size: 12px; }
                  .admin-select { padding: 6px 8px; border-radius: 10px; border: 1px solid #e4e4e4; font-size: 12px; }
                </style>
              </head>
              <body>
                <div class="admin-shell">
                  <div class="admin-header">
                    <div>
                      <span class="hero__tag">Admin Panel</span>
                      <h2>System overview</h2>
                      <p>Monitor users and edit tasks in real time.</p>
                    </div>
                    <form method="post" action="/admin/logout">
                      <button class="ghost" type="submit">Sign out</button>
                    </form>
                  </div>

                  <div class="admin-grid">
                    <section class="admin-card">
                      <h3>Users</h3>
                      <div class="admin-list" id="admin-users">Loading...</div>
                    </section>

                    <section class="admin-card">
                      <h3>Recent Activity</h3>
                      <div class="admin-list" id="admin-activity">Loading...</div>
                    </section>
                  </div>

                  <section class="admin-card" style="margin-top: 18px;">
                    <h3>All Tasks</h3>
                    <div style="overflow-x:auto;">
                      <table class="admin-table">
                        <thead>
                          <tr>
                            <th>User</th>
                            <th>Task</th>
                            <th>Lane</th>
                            <th>Priority</th>
                            <th>Actions</th>
                          </tr>
                        </thead>
                        <tbody id="admin-tasks"></tbody>
                      </table>
                    </div>
                  </section>
                </div>

                <script>
                  const base = window.location.origin;
                  const usersEl = document.getElementById("admin-users");
                  const activityEl = document.getElementById("admin-activity");
                  const tasksEl = document.getElementById("admin-tasks");

                  const fetchJson = async (url, options = {}) => {
                    const response = await fetch(url, {
                      credentials: "include",
                      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
                      ...options,
                    });
                    if (!response.ok) {
                      throw new Error(`Request failed: ${response.status}`);
                    }
                    return response.json();
                  };

                  const renderUsers = (users) => {
                    if (!users.length) {
                      usersEl.textContent = "No users yet.";
                      return;
                    }
                    usersEl.innerHTML = users
                      .map((user) => `${user.name} (${user.email || "no email"})`)
                      .map((line) => `<div>${line}</div>`)
                      .join("");
                  };

                  const renderActivity = (items) => {
                    if (!items.length) {
                      activityEl.textContent = "No activity yet.";
                      return;
                    }
                    activityEl.innerHTML = items
                      .map((item) => `${item.created_at}: ${item.action} ${item.details || ""}`)
                      .map((line) => `<div>${line}</div>`)
                      .join("");
                  };

                  const renderTasks = (tasks) => {
                    if (!tasks.length) {
                      tasksEl.innerHTML = `<tr><td colspan="5">No tasks yet.</td></tr>`;
                      return;
                    }
                    tasksEl.innerHTML = tasks
                      .map((task) => {
                        return `
                          <tr data-id="${task.id}">
                            <td>${task.user_name} (${task.user_email || "no email"})</td>
                            <td><input class="admin-input" data-field="text" value="${task.text.replace(/"/g, "&quot;")}" /></td>
                            <td>
                              <select class="admin-select" data-field="lane">
                                ${["todo", "backtodo", "pending", "notdone"]
                                  .map(
                                    (lane) =>
                                      `<option value="${lane}" ${lane === task.lane ? "selected" : ""}>${lane}</option>`
                                  )
                                  .join("")}
                              </select>
                            </td>
                            <td>
                              <select class="admin-select" data-field="priority">
                                ${["low", "medium", "high"]
                                  .map(
                                    (priority) =>
                                      `<option value="${priority}" ${priority === task.priority ? "selected" : ""}>${priority}</option>`
                                  )
                                  .join("")}
                              </select>
                            </td>
                            <td class="admin-actions">
                              <button class="ghost" data-action="save">Save</button>
                              <button class="ghost" data-action="delete">Delete</button>
                            </td>
                          </tr>
                        `;
                      })
                      .join("");
                  };

                  const loadAll = async () => {
                    const [users, tasks, activity] = await Promise.all([
                      fetchJson(`${base}/admin/api/users`),
                      fetchJson(`${base}/admin/api/tasks`),
                      fetchJson(`${base}/admin/api/activity`),
                    ]);
                    renderUsers(users);
                    renderTasks(tasks);
                    renderActivity(activity);
                  };

                  tasksEl.addEventListener("click", async (event) => {
                    const row = event.target.closest("tr[data-id]");
                    if (!row) {
                      return;
                    }
                    const taskId = row.dataset.id;
                    if (event.target.dataset.action === "save") {
                      const payload = {};
                      row.querySelectorAll("[data-field]").forEach((field) => {
                        payload[field.dataset.field] = field.value;
                      });
                      await fetchJson(`${base}/admin/api/tasks/${taskId}`, {
                        method: "PATCH",
                        body: JSON.stringify(payload),
                      });
                      await loadAll();
                    }
                    if (event.target.dataset.action === "delete") {
                      await fetchJson(`${base}/admin/api/tasks/${taskId}`, { method: "DELETE" });
                      await loadAll();
                    }
                  });

                  loadAll();
                  setInterval(loadAll, 4000);
                </script>
              </body>
            </html>
            """
        )

    error = request.args.get("error")
    return render_template_string(
        """
        <!doctype html>
        <html lang="en">
          <head>
            <meta charset="UTF-8" />
            <meta name="viewport" content="width=device-width, initial-scale=1.0" />
            <title>Admin Login</title>
            <link rel="stylesheet" href="/styles.css" />
            <style>
              .admin-shell { min-height: 100vh; display: grid; place-items: center; padding: 40px 20px; }
              .admin-card { width: min(420px, 100%); background: #fff; border-radius: 20px; padding: 28px; box-shadow: var(--shadow); }
              .admin-card h2 { font-family: "Fraunces", "Times New Roman", serif; margin-bottom: 8px; }
              .admin-card p { color: var(--muted); margin-bottom: 18px; }
              .admin-error { color: var(--coral); font-size: 13px; margin-bottom: 12px; }
            </style>
          </head>
          <body>
            <div class="admin-shell">
              <section class="admin-card">
                <h2>Admin Login</h2>
                <p>Use your admin credentials to continue.</p>
                {% if error %}
                  <div class="admin-error">{{ error }}</div>
                {% endif %}
                <form method="post" action="/admin/login" class="auth__form is-visible">
                  <label>
                    Username
                    <input name="username" type="text" required />
                  </label>
                  <label>
                    Password
                    <input name="password" type="password" required />
                  </label>
                  <button class="primary" type="submit">Sign in</button>
                </form>
              </section>
            </div>
          </body>
        </html>
        """,
        error=error,
    )


@app.route("/admin/login", methods=["POST"])
def admin_login():
    username = request.form.get("username", "")
    password = request.form.get("password", "")
    # Hard-coded credentials per request; replace with secure storage in production.
    if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
        session["is_admin"] = True
        return redirect("/admin")
    return redirect("/admin?error=Invalid+credentials")


@app.route("/admin/logout", methods=["POST"])
def admin_logout():
    session.pop("is_admin", None)
    return redirect("/admin")


@app.route("/admin/api/users")
def admin_api_users():
    if not require_admin():
        return jsonify({"error": "unauthorized"}), 401
    with get_db() as conn:
        rows = conn.execute("SELECT name, email FROM users ORDER BY id DESC").fetchall()
    return jsonify([dict(row) for row in rows])


@app.route("/admin/api/tasks")
def admin_api_tasks():
    if not require_admin():
        return jsonify({"error": "unauthorized"}), 401
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT tasks.id, tasks.text, tasks.lane, tasks.priority,
                   users.name AS user_name, users.email AS user_email
            FROM tasks
            JOIN users ON tasks.user_id = users.id
            ORDER BY tasks.updated_at DESC
            """
        ).fetchall()
    return jsonify([dict(row) for row in rows])


@app.route("/admin/api/tasks/<int:task_id>", methods=["PATCH", "DELETE"])
def admin_api_task_detail(task_id):
    if not require_admin():
        return jsonify({"error": "unauthorized"}), 401

    if request.method == "DELETE":
        with get_db() as conn:
            conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        log_activity(None, "admin_task_delete", f"Admin deleted task {task_id}")
        return jsonify({"ok": True})

    payload = request.get_json(silent=True) or {}
    fields = {}
    for key in ("text", "lane", "priority"):
        if key in payload:
            value = (payload.get(key) or "").strip()
            if value:
                fields[key] = value
    if not fields:
        return jsonify({"error": "no changes"}), 400
    fields["updated_at"] = now_iso()
    columns = ", ".join(f"{key} = ?" for key in fields)
    values = list(fields.values()) + [task_id]
    with get_db() as conn:
        conn.execute(f"UPDATE tasks SET {columns} WHERE id = ?", values)
    log_activity(None, "admin_task_update", f"Admin updated task {task_id}")
    return jsonify({"ok": True})


@app.route("/admin/api/activity")
def admin_api_activity():
    if not require_admin():
        return jsonify({"error": "unauthorized"}), 401
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT activity.created_at, activity.action, activity.details
            FROM activity
            ORDER BY activity.id DESC
            LIMIT 20
            """
        ).fetchall()
    return jsonify([dict(row) for row in rows])


if __name__ == "__main__":
    init_db()
    app.run(debug=True)

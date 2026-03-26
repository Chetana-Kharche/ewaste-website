"""
EcoTrack Backend — Flask + SQLite
Endpoints:
  POST /api/auth/register
  POST /api/auth/login
  GET  /api/auth/me          (auth required)
  GET  /api/requests         (auth required)
  POST /api/requests         (auth required)
  GET  /api/requests/<id>    (auth required)
  PUT  /api/requests/<id>    (auth required)
  DELETE /api/requests/<id>  (auth required)
  POST /api/upload           (auth required)  — photo upload
  GET  /api/stats            (auth required)
  GET  /uploads/<filename>   — serve uploaded files
"""

import os, sqlite3, uuid, hashlib, datetime, json, re
from functools import wraps
from flask import Flask, request, jsonify, send_from_directory, g

# ── Config ────────────────────────────────────────
BASE_DIR    = os.path.dirname(__file__)
DB_PATH     = os.path.join(BASE_DIR, "ecotrack.db")
UPLOAD_DIR  = os.path.join(BASE_DIR, "uploads")
ALLOWED_EXT = {"png", "jpg", "jpeg", "webp", "gif"}
MAX_FILE_MB = 10

os.makedirs(UPLOAD_DIR, exist_ok=True)

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = MAX_FILE_MB * 1024 * 1024

# ── CORS (manual, no flask-cors needed) ──────────
@app.after_request
def add_cors(response):
    response.headers["Access-Control-Allow-Origin"]  = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
    return response

@app.route("/api/<path:path>", methods=["OPTIONS"])
def options_handler(path):
    return "", 204

# ── DB helpers ─────────────────────────────────────
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA journal_mode=WAL")
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db

@app.teardown_appcontext
def close_db(exc=None):
    db = g.pop("db", None)
    if db: db.close()

def init_db():
    with app.app_context():
        db = get_db()
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id          TEXT PRIMARY KEY,
            name        TEXT NOT NULL,
            email       TEXT UNIQUE NOT NULL,
            password    TEXT NOT NULL,
            role        TEXT DEFAULT 'user',
            avatar      TEXT,
            created_at  TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS requests (
            id           TEXT PRIMARY KEY,
            user_id      TEXT NOT NULL REFERENCES users(id),
            device_type  TEXT NOT NULL,
            brand_model  TEXT,
            quantity     TEXT NOT NULL,
            condition    TEXT,
            location     TEXT NOT NULL,
            notes        TEXT,
            status       TEXT DEFAULT 'pending',
            weight_kg    REAL,
            photo_url    TEXT,
            created_at   TEXT DEFAULT (datetime('now')),
            updated_at   TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS activity (
            id          TEXT PRIMARY KEY,
            user_id     TEXT REFERENCES users(id),
            request_id  TEXT REFERENCES requests(id),
            action      TEXT NOT NULL,
            detail      TEXT,
            created_at  TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS sessions (
            token      TEXT PRIMARY KEY,
            user_id    TEXT NOT NULL REFERENCES users(id),
            expires_at TEXT NOT NULL
        );
        """)
        db.commit()

        # Seed demo admin if no users exist
        row = db.execute("SELECT id FROM users LIMIT 1").fetchone()
        if not row:
            uid = str(uuid.uuid4())
            pw  = hash_pw("password")
            db.execute("INSERT INTO users (id,name,email,password,role) VALUES (?,?,?,?,?)",
                       (uid, "Admin", "admin@ecotrack.in", pw, "admin"))
            # seed sample requests
            samples = [
                (str(uuid.uuid4()), uid, "Laptop",  "Dell Inspiron", "3", "Not Working", "Pune",    "pending",  12.0),
                (str(uuid.uuid4()), uid, "Phone",   "Samsung S21",   "7", "Working",     "Mumbai",  "complete", 28.0),
                (str(uuid.uuid4()), uid, "Monitor", "LG 24\"",       "2", "Not Working", "Delhi",   "payment",  6.0),
                (str(uuid.uuid4()), uid, "Laptop",  "HP Pavilion",   "5", "Working",     "Pune",    "pending",  19.0),
                (str(uuid.uuid4()), uid, "Tablet",  "iPad Air",      "4", "Partially",   "Bengaluru","transit", 15.0),
            ]
            for s in samples:
                db.execute("""INSERT INTO requests
                    (id,user_id,device_type,brand_model,quantity,condition,location,status,weight_kg)
                    VALUES (?,?,?,?,?,?,?,?,?)""", s)
            db.commit()
            print("✅ Seeded demo admin + 5 sample requests")

# ── Auth helpers ───────────────────────────────────
def hash_pw(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()

def make_token(user_id: str) -> str:
    token = str(uuid.uuid4())
    exp   = (datetime.datetime.utcnow() + datetime.timedelta(days=7)).isoformat()
    db    = get_db()
    db.execute("INSERT INTO sessions (token,user_id,expires_at) VALUES (?,?,?)",
               (token, user_id, exp))
    db.commit()
    return token

def require_auth(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        auth = request.headers.get("Authorization", "")
        token = auth.replace("Bearer ", "").strip()
        if not token:
            return jsonify({"error": "Missing token"}), 401
        db  = get_db()
        row = db.execute("""
            SELECT u.* FROM sessions s
            JOIN users u ON u.id=s.user_id
            WHERE s.token=? AND s.expires_at > datetime('now')
        """, (token,)).fetchone()
        if not row:
            return jsonify({"error": "Invalid or expired token"}), 401
        g.user = dict(row)
        return f(*args, **kwargs)
    return wrapper

def log_activity(user_id, action, detail="", request_id=None):
    db = get_db()
    db.execute("INSERT INTO activity (id,user_id,request_id,action,detail) VALUES (?,?,?,?,?)",
               (str(uuid.uuid4()), user_id, request_id, action, detail))
    db.commit()

# ── Validation ─────────────────────────────────────
def valid_email(e):
    return re.match(r"[^@]+@[^@]+\.[^@]+", e)

# ── File helpers ────────────────────────────────────
def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXT

def safe_filename(filename):
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
    return f"{uuid.uuid4().hex}.{ext}"

# ════════════════════════════════════════════════════
#  AUTH ROUTES
# ════════════════════════════════════════════════════

@app.route("/api/auth/register", methods=["POST"])
def register():
    data  = request.get_json(silent=True) or {}
    name  = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    pw    = data.get("password", "")

    if not name or not email or not pw:
        return jsonify({"error": "Name, email and password are required"}), 400
    if not valid_email(email):
        return jsonify({"error": "Invalid email address"}), 400
    if len(pw) < 6:
        return jsonify({"error": "Password must be at least 6 characters"}), 400

    db = get_db()
    if db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone():
        return jsonify({"error": "Email already registered"}), 409

    uid = str(uuid.uuid4())
    db.execute("INSERT INTO users (id,name,email,password) VALUES (?,?,?,?)",
               (uid, name, email, hash_pw(pw)))
    db.commit()
    log_activity(uid, "register", f"New user: {email}")
    token = make_token(uid)
    return jsonify({"token": token, "user": {"id": uid, "name": name, "email": email, "role": "user"}}), 201


@app.route("/api/auth/login", methods=["POST"])
def login():
    data  = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    pw    = data.get("password", "")

    if not email or not pw:
        return jsonify({"error": "Email and password required"}), 400

    db  = get_db()
    row = db.execute("SELECT * FROM users WHERE email=? AND password=?",
                     (email, hash_pw(pw))).fetchone()
    if not row:
        return jsonify({"error": "Invalid email or password"}), 401

    log_activity(row["id"], "login", f"Login from {request.remote_addr}")
    token = make_token(row["id"])
    return jsonify({
        "token": token,
        "user": {"id": row["id"], "name": row["name"], "email": row["email"],
                 "role": row["role"], "avatar": row["avatar"]}
    })


@app.route("/api/auth/me", methods=["GET"])
@require_auth
def me():
    u = g.user
    return jsonify({"id": u["id"], "name": u["name"], "email": u["email"],
                    "role": u["role"], "avatar": u["avatar"], "created_at": u["created_at"]})


@app.route("/api/auth/logout", methods=["POST"])
@require_auth
def logout():
    auth  = request.headers.get("Authorization", "")
    token = auth.replace("Bearer ", "").strip()
    db    = get_db()
    db.execute("DELETE FROM sessions WHERE token=?", (token,))
    db.commit()
    return jsonify({"message": "Logged out"})

# ════════════════════════════════════════════════════
#  REQUESTS ROUTES
# ════════════════════════════════════════════════════

@app.route("/api/requests", methods=["GET"])
@require_auth
def list_requests():
    db     = get_db()
    status = request.args.get("status")
    search = request.args.get("search", "")
    uid    = g.user["id"]
    role   = g.user["role"]

    query  = "SELECT r.*, u.name as user_name FROM requests r JOIN users u ON u.id=r.user_id"
    params = []

    # Admins see all, users see only theirs
    if role != "admin":
        query += " WHERE r.user_id=?"
        params.append(uid)
        if status:
            query += " AND r.status=?"
            params.append(status)
        if search:
            query += " AND (r.device_type LIKE ? OR r.location LIKE ? OR r.id LIKE ?)"
            like = f"%{search}%"
            params += [like, like, like]
    else:
        conditions = []
        if status:
            conditions.append("r.status=?")
            params.append(status)
        if search:
            conditions.append("(r.device_type LIKE ? OR r.location LIKE ? OR r.id LIKE ?)")
            like = f"%{search}%"
            params += [like, like, like]
        if conditions:
            query += " WHERE " + " AND ".join(conditions)

    query += " ORDER BY r.created_at DESC"
    rows   = db.execute(query, params).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/requests", methods=["POST"])
@require_auth
def create_request():
    data = request.get_json(silent=True) or {}
    device_type = (data.get("device_type") or "").strip()
    quantity    = (data.get("quantity") or "").strip()
    location    = (data.get("location") or "").strip()

    if not device_type or not quantity or not location:
        return jsonify({"error": "device_type, quantity and location are required"}), 400

    rid = str(uuid.uuid4())[:8].upper()
    db  = get_db()
    db.execute("""INSERT INTO requests
        (id,user_id,device_type,brand_model,quantity,condition,location,notes,weight_kg,photo_url)
        VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (rid, g.user["id"], device_type,
         data.get("brand_model",""), quantity,
         data.get("condition",""), location,
         data.get("notes",""),
         data.get("weight_kg"), data.get("photo_url")))
    db.commit()
    log_activity(g.user["id"], "create_request", f"Request #{rid} created", rid)

    row = db.execute("SELECT * FROM requests WHERE id=?", (rid,)).fetchone()
    return jsonify(dict(row)), 201


@app.route("/api/requests/<rid>", methods=["GET"])
@require_auth
def get_request(rid):
    db  = get_db()
    row = db.execute("""
        SELECT r.*, u.name as user_name, u.email as user_email
        FROM requests r JOIN users u ON u.id=r.user_id
        WHERE r.id=?
    """, (rid,)).fetchone()
    if not row:
        return jsonify({"error": "Request not found"}), 404
    if g.user["role"] != "admin" and row["user_id"] != g.user["id"]:
        return jsonify({"error": "Forbidden"}), 403
    return jsonify(dict(row))


@app.route("/api/requests/<rid>", methods=["PUT"])
@require_auth
def update_request(rid):
    db  = get_db()
    row = db.execute("SELECT * FROM requests WHERE id=?", (rid,)).fetchone()
    if not row:
        return jsonify({"error": "Request not found"}), 404
    if g.user["role"] != "admin" and row["user_id"] != g.user["id"]:
        return jsonify({"error": "Forbidden"}), 403

    data = request.get_json(silent=True) or {}
    ALLOWED = ["device_type","brand_model","quantity","condition","location","notes","status","weight_kg","photo_url"]
    updates, params = [], []
    for field in ALLOWED:
        if field in data:
            updates.append(f"{field}=?")
            params.append(data[field])

    if not updates:
        return jsonify({"error": "Nothing to update"}), 400

    updates.append("updated_at=datetime('now')")
    params.append(rid)
    db.execute(f"UPDATE requests SET {', '.join(updates)} WHERE id=?", params)
    db.commit()
    log_activity(g.user["id"], "update_request", f"Request #{rid} updated — {list(data.keys())}", rid)

    row = db.execute("SELECT * FROM requests WHERE id=?", (rid,)).fetchone()
    return jsonify(dict(row))


@app.route("/api/requests/<rid>", methods=["DELETE"])
@require_auth
def delete_request(rid):
    db  = get_db()
    row = db.execute("SELECT * FROM requests WHERE id=?", (rid,)).fetchone()
    if not row:
        return jsonify({"error": "Request not found"}), 404
    if g.user["role"] != "admin" and row["user_id"] != g.user["id"]:
        return jsonify({"error": "Forbidden"}), 403

    db.execute("DELETE FROM requests WHERE id=?", (rid,))
    db.commit()
    log_activity(g.user["id"], "delete_request", f"Request #{rid} deleted")
    return jsonify({"message": "Deleted"})

# ════════════════════════════════════════════════════
#  UPLOAD ROUTE
# ════════════════════════════════════════════════════

@app.route("/api/upload", methods=["POST"])
@require_auth
def upload_photo():
    if "file" not in request.files:
        return jsonify({"error": "No file part"}), 400
    file = request.files["file"]
    if file.filename == "":
        return jsonify({"error": "No file selected"}), 400
    if not allowed_file(file.filename):
        return jsonify({"error": f"Allowed types: {', '.join(ALLOWED_EXT)}"}), 400

    filename = safe_filename(file.filename)
    path     = os.path.join(UPLOAD_DIR, filename)
    file.save(path)

    # Get file size
    size_kb = round(os.path.getsize(path) / 1024, 1)
    url     = f"/uploads/{filename}"
    log_activity(g.user["id"], "upload", f"Uploaded {filename} ({size_kb} KB)")
    return jsonify({"url": url, "filename": filename, "size_kb": size_kb}), 201


@app.route("/uploads/<filename>")
def serve_upload(filename):
    return send_from_directory(UPLOAD_DIR, filename)

# ════════════════════════════════════════════════════
#  STATS ROUTE
# ════════════════════════════════════════════════════

@app.route("/api/stats", methods=["GET"])
@require_auth
def stats():
    db  = get_db()
    uid = g.user["id"]
    admin = g.user["role"] == "admin"

    base = "" if admin else f" WHERE user_id='{uid}'"

    total      = db.execute(f"SELECT COUNT(*) FROM requests{base}").fetchone()[0]

    def count(status):
        if admin:
            return db.execute("SELECT COUNT(*) FROM requests WHERE status=?", (status,)).fetchone()[0]
        return db.execute("SELECT COUNT(*) FROM requests WHERE user_id=? AND status=?", (uid,status)).fetchone()[0]

    def wsum():
        if admin:
            return db.execute("SELECT COALESCE(SUM(weight_kg),0) FROM requests WHERE status='complete'").fetchone()[0]
        return db.execute("SELECT COALESCE(SUM(weight_kg),0) FROM requests WHERE user_id=? AND status='complete'", (uid,)).fetchone()[0]

    users_count = db.execute("SELECT COUNT(*) FROM users").fetchone()[0] if admin else None

    result = {
        "total_requests"  : total,
        "pending"         : count("pending"),
        "complete"        : count("complete"),
        "in_transit"      : count("transit"),
        "payment_due"     : count("payment"),
        "kg_collected"    : round(wsum(), 1),
        "active_users"    : users_count,
        "items_recycled"  : count("complete"),
    }
    return jsonify(result)

# ════════════════════════════════════════════════════
#  ACTIVITY LOG
# ════════════════════════════════════════════════════

@app.route("/api/activity", methods=["GET"])
@require_auth
def activity_log():
    db    = get_db()
    uid   = g.user["id"]
    admin = g.user["role"] == "admin"
    limit = min(int(request.args.get("limit", 20)), 100)

    if admin:
        rows = db.execute("""
            SELECT a.*, u.name as user_name FROM activity a
            LEFT JOIN users u ON u.id=a.user_id
            ORDER BY a.created_at DESC LIMIT ?
        """, (limit,)).fetchall()
    else:
        rows = db.execute("""
            SELECT a.*, u.name as user_name FROM activity a
            LEFT JOIN users u ON u.id=a.user_id
            WHERE a.user_id=?
            ORDER BY a.created_at DESC LIMIT ?
        """, (uid, limit)).fetchall()

    return jsonify([dict(r) for r in rows])

# ════════════════════════════════════════════════════
#  USERS (admin only)
# ════════════════════════════════════════════════════

@app.route("/api/users", methods=["GET"])
@require_auth
def list_users():
    if g.user["role"] != "admin":
        return jsonify({"error": "Admin only"}), 403
    db   = get_db()
    rows = db.execute("SELECT id,name,email,role,created_at FROM users ORDER BY created_at DESC").fetchall()
    return jsonify([dict(r) for r in rows])

# ════════════════════════════════════════════════════
#  SERVE FRONTEND (index.html at root)
# ════════════════════════════════════════════════════

@app.route("/")
def serve_index():
    return send_from_directory(BASE_DIR, "index.html")

# ── Run ────────────────────────────────────────────
if __name__ == "__main__":
    init_db()
    print("\n🌱 EcoTrack backend running at http://localhost:5000")
    print("   Default login: admin@ecotrack.in / password\n")
    app.run(debug=True, host="0.0.0.0", port=5000)

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
有云转晴播放器 (YouYun Player)
一个可以自部署的网页音乐播放器:前台悬浮播放器(可嵌入任意网页) + 完整管理后台。
- 歌曲存 SQLite,支持「远程地址」和「上传文件」两种来源
- 歌词支持 LRC 文本(粘贴或上传 .lrc)
- 首次启动自动导入 data/seed.json(如果存在且歌单为空)
- 账号体系:首次访问后台需初始化管理员账号(用户名+邮箱+密码),密码 scrypt 哈希存库
环境变量:
  SITE_NAME       播放器名字(默认 有云转晴播放器)
  PORT            监听端口(默认 8080)
数据目录 DATA_DIR(默认 ./data):app.db 数据库、uploads/ 上传文件、.secret 会话密钥
"""
import os, json, sqlite3, secrets, functools, time
from werkzeug.security import generate_password_hash, check_password_hash
from flask import (Flask, request, session, jsonify, redirect, url_for,
                   send_from_directory, abort, g)

BASE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(BASE, "data"))
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "app.db")
SITE_NAME = os.environ.get("SITE_NAME", "有云转晴播放器")

app = Flask(__name__, static_folder=os.path.join(BASE, "static"))

@app.after_request
def add_cors_headers(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    return response



_secret_file = os.path.join(DATA_DIR, ".secret")
if os.path.exists(_secret_file):
    app.secret_key = open(_secret_file).read().strip()
else:
    app.secret_key = secrets.token_hex(32)
    with open(_secret_file, "w") as f:
        f.write(app.secret_key)


def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def _close_db(exc):
    d = g.pop("db", None)
    if d is not None:
        d.close()


def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""CREATE TABLE IF NOT EXISTS songs(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        artist TEXT DEFAULT '',
        album TEXT DEFAULT '',
        url TEXT NOT NULL,
        lrc TEXT DEFAULT '',
        sort INTEGER DEFAULT 0,
        created_at TEXT DEFAULT (datetime('now','localtime')))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS settings(
        k TEXT PRIMARY KEY, v TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        email TEXT DEFAULT '',
        password_hash TEXT NOT NULL,
        created_at TEXT DEFAULT (datetime('now','localtime')))""")
    cols = [r[1] for r in conn.execute("PRAGMA table_info(songs)").fetchall()]
    if "cover" not in cols:
        conn.execute("ALTER TABLE songs ADD COLUMN cover TEXT DEFAULT ''")
    conn.commit()
    n = conn.execute("SELECT COUNT(*) FROM songs").fetchone()[0]
    seed = os.path.join(DATA_DIR, "seed.json")
    if not os.path.exists(seed):
        seed = os.path.join(BASE, "data", "seed.json")
    if n == 0 and os.path.exists(seed):
        try:
            songs = json.load(open(seed, encoding="utf-8"))
            for i, s in enumerate(songs):
                conn.execute(
                    "INSERT INTO songs(title,artist,album,url,lrc,cover,sort) VALUES(?,?,?,?,?,?,?)",
                    (s.get("t", ""), s.get("a", ""), s.get("al", ""),
                     s.get("u", ""), s.get("l", ""),
                     s.get("cover", "") or s.get("c", ""), i))
            conn.commit()
            print(f"[seed] imported {len(songs)} songs")
        except Exception as e:
            print("[seed] failed:", e)
    conn.close()


init_db()


def get_setting(k, default=""):
    row = db().execute("SELECT v FROM settings WHERE k=?", (k,)).fetchone()
    return row["v"] if row else default


def set_setting(k, v):
    db().execute("INSERT INTO settings(k,v) VALUES(?,?) "
                 "ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, v))
    db().commit()


def is_auth_enabled():
    """users 表非空 = 已完成初始化(管理员账号已创建)"""
    return db().execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0


def get_admin_user():
    return db().execute("SELECT * FROM users ORDER BY id LIMIT 1").fetchone()


# ---------------- 前台 ----------------

@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/player.js")
def player_js():
    return send_from_directory(app.static_folder, "player.js",
                               mimetype="application/javascript")


THEMES = ("dark", "light", "mint", "grape")
POSITIONS = ("bl", "br", "tl", "tr")


@app.route("/api/config")
def api_config():
    bg_img = get_setting("bg_image", "")
    if not bg_img:
        bg_img = "https://picsum.photos/800/600"
    return jsonify({"name": get_setting("site_name", SITE_NAME),
                    "theme": get_setting("theme", "dark"),
                    "auth_enabled": is_auth_enabled(),
                    "bg_image": bg_img,
                    "bg_dim": int(get_setting("bg_dim", "45") or 45),
                    "lrc_bar": get_setting("lrc_bar", "1") == "1",
                    "lrc_font_size": int(get_setting("lrc_font_size", "14") or 14),
                    "lrc_color": get_setting("lrc_color", ""),
                    "lrc_font_family": get_setting("lrc_font_family", "inherit"),
                    "lrc_glow_color": get_setting("lrc_glow_color", ""),
                    "lrc_glow_size": int(get_setting("lrc_glow_size", "0") or 0),
                    "lrc_bold": get_setting("lrc_bold", "0") == "1",
                    "lrc_bg_transparent": get_setting("lrc_bg_transparent", "0") == "1",
                    "position": get_setting("position", "bl"),
                    "autoplay": get_setting("autoplay", "0") == "1"})


@app.route("/api/playlist")
def api_playlist():
    rows = db().execute(
        "SELECT id,title,artist,album,url,lrc,cover FROM songs ORDER BY sort,id"
    ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/uploads/<path:name>")
def uploads(name):
    return send_from_directory(UPLOAD_DIR, name)

# ---------------- 后台 ----------------


def login_required(f):
    @functools.wraps(f)
    def wrap(*a, **kw):
        if not session.get("admin"):
            if not is_auth_enabled():
                return redirect(url_for("setup"))
            if request.path.startswith("/api/admin"):
                return jsonify({"error": "unauthorized"}), 401
            return redirect(url_for("admin_login"))
        return f(*a, **kw)
    return wrap


@app.route("/setup", methods=["GET", "POST"])
def setup():
    """首次初始化:创建管理员账号。已初始化则跳登录。"""
    if is_auth_enabled():
        return redirect(url_for("admin_login"))
    if request.method == "POST":
        data = request.get_json(silent=True) or request.form
        username = (data.get("username") or "").strip()
        email = (data.get("email") or "").strip()
        pw = data.get("password") or ""
        if not username or len(username) > 40:
            return jsonify({"error": "用户名不能为空且不超过40字符"}), 400
        if email and (email.count("@") != 1 or "." not in email.split("@")[-1]):
            return jsonify({"error": "邮箱格式不正确"}), 400
        if len(pw) < 6:
            return jsonify({"error": "密码至少6位"}), 400
        db().execute(
            "INSERT INTO users(username,email,password_hash) VALUES(?,?,?)",
            (username, email, generate_password_hash(pw)))
        db().commit()
        session["admin"] = True
        return jsonify({"ok": True})
    return send_from_directory(app.static_folder, "setup.html")


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if not is_auth_enabled():
        return redirect(url_for("setup"))
    if request.method == "POST":
        data = request.get_json(silent=True) or request.form
        username = (data.get("username") or "").strip()
        pw = data.get("password") or ""
        row = db().execute(
            "SELECT * FROM users WHERE username=?", (username,)).fetchone()
        if row and check_password_hash(row["password_hash"], pw):
            session["admin"] = True
            if request.get_json(silent=True) is not None:
                return jsonify({"ok": True})
            return redirect(url_for("admin_page"))
        if request.get_json(silent=True) is not None:
            return jsonify({"error": "用户名或密码错误"}), 401
        return send_from_directory(app.static_folder, "login.html"), 401
    return send_from_directory(app.static_folder, "login.html")


@app.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("admin_login"))


@app.route("/admin")
@login_required
def admin_page():
    return send_from_directory(app.static_folder, "admin.html")


@app.route("/api/account", methods=["GET", "POST"])
@login_required
def api_account():
    """管理员账号资料:用户名/邮箱/改密码(单一管理员)"""
    row = get_admin_user()
    if request.method == "POST":
        data = request.get_json(force=True)
        username = (data.get("username") or "").strip()
        email = (data.get("email") or "").strip()
        if not username or len(username) > 40:
            return jsonify({"error": "username_invalid"}), 400
        if email and (email.count("@") != 1 or "." not in email.split("@")[-1]):
            return jsonify({"error": "email_invalid"}), 400
        # 用户名唯一性(排除自己)
        dup = db().execute(
            "SELECT id FROM users WHERE username=? AND id!=?",
            (username, row["id"])).fetchone()
        if dup:
            return jsonify({"error": "username_taken"}), 400
        db().execute("UPDATE users SET username=?, email=? WHERE id=?",
                     (username, email, row["id"]))
        db().commit()
        # 改密码(可选)
        if data.get("new_password"):
            np = data.get("new_password")
            if len(np) < 6:
                return jsonify({"error": "password_short"}), 400
            old = data.get("old_password") or ""
            if not check_password_hash(row["password_hash"], old):
                return jsonify({"error": "old_password_wrong"}), 400
            db().execute("UPDATE users SET password_hash=? WHERE id=?",
                         (generate_password_hash(np), row["id"]))
            db().commit()
        return jsonify({"ok": True})
    return jsonify({"username": row["username"], "email": row["email"] or ""})


@app.route("/api/admin/songs")
@login_required
def admin_songs():
    rows = db().execute("SELECT * FROM songs ORDER BY sort,id").fetchall()
    return jsonify([dict(r) for r in rows])


def _save_upload(file_storage, kind):
    if not file_storage or not file_storage.filename:
        return ""
    ext = os.path.splitext(file_storage.filename)[1].lower()
    allow = {".mp3", ".flac", ".m4a", ".ogg", ".wav"} if kind == "audio" else {".lrc", ".txt"}
    if ext not in allow:
        abort(400, f"不支持的文件类型 {ext}")
    name = secrets.token_hex(8) + ext
    file_storage.save(os.path.join(UPLOAD_DIR, name))
    return "/uploads/" + name


@app.route("/api/admin/songs", methods=["POST"])
@login_required
def admin_add_song():
    d = request.form if request.form else {}
    url = (d.get("url") or "").strip()
    if "audio_file" in request.files and request.files["audio_file"].filename:
        url = _save_upload(request.files["audio_file"], "audio")
    if not url:
        return jsonify({"error": "歌曲地址和上传文件至少填一个"}), 400
    lrc = d.get("lrc") or ""
    if "lrc_file" in request.files and request.files["lrc_file"].filename:
        p = _save_upload(request.files["lrc_file"], "lrc")
        lrc = open(os.path.join(UPLOAD_DIR, os.path.basename(p)),
                   encoding="utf-8", errors="ignore").read()
    cover = (d.get("cover") or "").strip()
    if "cover_file" in request.files and request.files["cover_file"].filename:
        f = request.files["cover_file"]
        ext = os.path.splitext(f.filename)[1].lower()
        if ext not in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
            return jsonify({"error": "封面只支持 jpg/png/webp/gif"}), 400
        cname = "cover-" + secrets.token_hex(6) + ext
        f.save(os.path.join(UPLOAD_DIR, cname))
        cover = "/uploads/" + cname
    mx = db().execute("SELECT COALESCE(MAX(sort),-1) FROM songs").fetchone()[0]
    cur = db().execute(
        "INSERT INTO songs(title,artist,album,url,lrc,cover,sort) VALUES(?,?,?,?,?,?,?)",
        ((d.get("title") or "").strip() or "未命名",
         (d.get("artist") or "").strip(), (d.get("album") or "").strip(),
         url, lrc, cover, mx + 1))
    db().commit()
    return jsonify({"id": cur.lastrowid})


@app.route("/api/admin/songs/<int:sid>", methods=["PUT"])
@login_required
def admin_edit_song(sid):
    data = request.get_json(force=True)
    fields = {k: data[k] for k in ("title", "artist", "album", "url", "lrc", "cover")
              if k in data}
    if not fields:
        return jsonify({"error": "nothing to update"}), 400
    sets = ",".join(f"{k}=?" for k in fields)
    db().execute(f"UPDATE songs SET {sets} WHERE id=?",
                 (*fields.values(), sid))
    db().commit()
    return jsonify({"ok": True})


@app.route("/api/admin/songs/<int:sid>", methods=["DELETE"])
@login_required
def admin_del_song(sid):
    row = db().execute("SELECT url FROM songs WHERE id=?", (sid,)).fetchone()
    if row and row["url"].startswith("/uploads/"):
        p = os.path.join(UPLOAD_DIR, os.path.basename(row["url"]))
        if os.path.exists(p):
            os.remove(p)
    db().execute("DELETE FROM songs WHERE id=?", (sid,))
    db().commit()
    return jsonify({"ok": True})


@app.route("/api/admin/reorder", methods=["POST"])
@login_required
def admin_reorder():
    ids = request.get_json(force=True).get("ids", [])
    for i, sid in enumerate(ids):
        db().execute("UPDATE songs SET sort=? WHERE id=?", (i, sid))
    db().commit()
    return jsonify({"ok": True})


@app.route("/api/admin/settings", methods=["GET", "POST"])
@login_required
def admin_settings():
    if request.method == "POST":
        data = request.get_json(force=True)
        if "site_name" in data:
            set_setting("site_name", str(data["site_name"])[:40])
        if "theme" in data and data["theme"] in THEMES:
            set_setting("theme", data["theme"])
        if "bg_image" in data:
            set_setting("bg_image", str(data["bg_image"])[:500])
        if "bg_dim" in data:
            try:
                set_setting("bg_dim", str(max(0, min(85, int(data["bg_dim"])))))
            except (TypeError, ValueError):
                pass
        if "lrc_bar" in data:
            set_setting("lrc_bar", "1" if data["lrc_bar"] else "0")
        if "lrc_font_size" in data:
            try:
                set_setting("lrc_font_size", str(max(10, min(32, int(data["lrc_font_size"])))))
            except (TypeError, ValueError):
                pass
        if "lrc_color" in data:
            set_setting("lrc_color", str(data["lrc_color"])[:100])
        if "lrc_font_family" in data:
            set_setting("lrc_font_family", str(data["lrc_font_family"])[:40])
        if "lrc_glow_color" in data:
            set_setting("lrc_glow_color", str(data["lrc_glow_color"])[:20])
        if "lrc_glow_size" in data:
            try:
                set_setting("lrc_glow_size", str(max(0, min(10, int(data["lrc_glow_size"])))))
            except (TypeError, ValueError):
                pass
        if "lrc_bold" in data:
            set_setting("lrc_bold", "1" if data["lrc_bold"] else "0")
        if "lrc_bg_transparent" in data:
            set_setting("lrc_bg_transparent", "1" if data["lrc_bg_transparent"] else "0")
        if "position" in data and data["position"] in POSITIONS:
            set_setting("position", data["position"])
        if "autoplay" in data:
            set_setting("autoplay", "1" if data["autoplay"] else "0")
        return jsonify({"ok": True})
    return jsonify({"site_name": get_setting("site_name", SITE_NAME),
                    "theme": get_setting("theme", "dark"),
                    "bg_image": get_setting("bg_image", ""),
                    "bg_dim": int(get_setting("bg_dim", "45") or 45),
                    "lrc_bar": get_setting("lrc_bar", "1") == "1",
                    "lrc_font_size": int(get_setting("lrc_font_size", "14") or 14),
                    "lrc_color": get_setting("lrc_color", ""),
                    "lrc_font_family": get_setting("lrc_font_family", "inherit"),
                    "lrc_glow_color": get_setting("lrc_glow_color", ""),
                    "lrc_glow_size": int(get_setting("lrc_glow_size", "0") or 0),
                    "lrc_bold": get_setting("lrc_bold", "0") == "1",
                    "lrc_bg_transparent": get_setting("lrc_bg_transparent", "0") == "1",
                    "position": get_setting("position", "bl"),
                    "autoplay": get_setting("autoplay", "0") == "1"})


@app.route("/api/admin/bg-upload", methods=["POST"])
@login_required
def admin_bg_upload():
    f = request.files.get("bg_file")
    if not f or not f.filename:
        return jsonify({"error": "没有文件"}), 400
    ext = os.path.splitext(f.filename)[1].lower()
    if ext not in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
        return jsonify({"error": "只支持 jpg/png/webp/gif 图片"}), 400
    name = "bg-" + secrets.token_hex(6) + ext
    f.save(os.path.join(UPLOAD_DIR, name))
    path = "/uploads/" + name
    set_setting("bg_image", path)
    return jsonify({"bg_image": path})


@app.route("/api/admin/import", methods=["POST"])
@login_required
def admin_import():
    """批量导入:JSON 数组 [{t,a,al,u,l}] 或 [{title,artist,album,url,lrc}]"""
    data = request.get_json(force=True)
    items = data.get("songs", [])
    mx = db().execute("SELECT COALESCE(MAX(sort),-1) FROM songs").fetchone()[0]
    n = 0
    seen = {(r["title"], r["artist"]) for r in
            db().execute("SELECT title,artist FROM songs").fetchall()}
    for s in items:
        t = s.get("title") or s.get("t") or ""
        a = s.get("artist") or s.get("a") or ""
        if not t or (t, a) in seen:
            continue
        seen.add((t, a))
        mx += 1
        db().execute(
            "INSERT INTO songs(title,artist,album,url,lrc,cover,sort) VALUES(?,?,?,?,?,?,?)",
            (t, a, s.get("album") or s.get("al") or "",
             s.get("url") or s.get("u") or "", s.get("lrc") or s.get("l") or "",
             s.get("cover") or s.get("pic") or "", mx))
        n += 1
    db().commit()
    return jsonify({"imported": n})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))

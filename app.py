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
import os, json, sqlite3, secrets, functools, time, io, base64, datetime, threading, ipaddress, hashlib
from werkzeug.security import generate_password_hash, check_password_hash
from flask import (Flask, request, session, jsonify, redirect, url_for,
                   send_from_directory, abort, g)
import pyotp
import qrcode
try:
    from mutagen import File as MutagenFile
    from mutagen.id3 import ID3
    from mutagen.flac import FLAC
    from mutagen.mp4 import MP4
except Exception:
    MutagenFile = None
    ID3 = FLAC = MP4 = None

BASE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(BASE, "data"))
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "app.db")
SITE_NAME = os.environ.get("SITE_NAME", "有云转晴播放器")
# 版本号:优先读构建时写入的 VERSION 文件(固定不变), 其次环境变量, 最后兜底启动时间
def _detect_version():
    for p in (os.path.join(BASE, "VERSION"), "/app/VERSION"):
        try:
            if os.path.exists(p):
                v = open(p, encoding="utf-8").read().strip()
                if v:
                    return v
        except Exception:
            pass
    v = os.environ.get("APP_VERSION", "") or os.environ.get("VERSION", "")
    if v:
        return v
    return "v" + datetime.datetime.now().strftime("%Y%m%d-%H%M")


VERSION = _detect_version()
# 本地音乐库目录:挂载的自定义目录,一键扫描从这里递归读取
MUSIC_DIR = os.environ.get("MUSIC_DIR", "")
AUDIO_EXTS = {".mp3", ".flac", ".m4a", ".ogg", ".wav", ".aac", ".wma", ".opus", ".ape"}

# ---------------- 离线 IP 地理位置(ip2region) ----------------
# 数据文件随镜像打包在 /app/geo/, 查不到(文件缺失/内网/保留地址)就返回空
GEO_DIR = os.environ.get("GEOIP_DIR", os.path.join(BASE, "geo"))
_geo_searchers = {}
try:
    from ip2region import searcher as _ip2r_searcher, util as _ip2r_util
    for _ver, _fname in ((4, "ip2region_v4.xdb"), (6, "ip2region_v6.xdb")):
        _p = os.path.join(GEO_DIR, _fname)
        if os.path.exists(_p):
            try:
                _geo_searchers[_ver] = _ip2r_searcher.new_with_file_only(
                    _ip2r_util.IPv4 if _ver == 4 else _ip2r_util.IPv6, _p)
            except Exception as _e:  # noqa: BLE001
                print(f"[geo] 加载 {_fname} 失败:", _e)
except Exception as _e:  # noqa: BLE001
    print("[geo] ip2region 不可用:", _e)


def _geo_lookup(ip):
    """返回 (国家, 省/州, 城市); 查不到返回空字符串。"""
    if not _geo_searchers or not ip:
        return ("", "", "")
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return ("", "", "")
    s = _geo_searchers.get(addr.version)
    if not s:
        return ("", "", "")
    try:
        raw = s.search(str(addr)) or ""
    except Exception:  # noqa: BLE001
        return ("", "", "")
    parts = raw.split("|")
    if len(parts) < 3:
        return ("", "", "")

    def _clean(x):
        x = (x or "").strip()
        return "" if x in ("0", "-", "内网IP", "局域网", "保留地址") else x

    return (_clean(parts[0]), _clean(parts[1]), _clean(parts[2]))

app = Flask(__name__, static_folder=os.path.join(BASE, "static"))

# ---------------- 安全基线配置 ----------------
app.config.update(
    # 单次请求体上限(multipart 上传音频可能较大, 可用 MAX_UPLOAD_MB 调整)
    MAX_CONTENT_LENGTH=int(os.environ.get("MAX_UPLOAD_MB", "300")) * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    # 反代 https 部署时设 COOKIE_SECURE=1, 会话 cookie 就只在 https 下发送
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
)

# JSON 接口单独收得更紧(登录/设置等不需要大 body), 防未登录接口被超大 body 打爆内存
_JSON_BODY_LIMIT = int(os.environ.get("MAX_JSON_KB", "256")) * 1024

# 只有这些公开只读路径需要跨域: 嵌入站点会从自己域名 fetch 播放器接口
_CORS_PATHS = ("/api/config", "/api/check-auth", "/api/playlist", "/player.js",
               "/uploads/", "/music/", "/api/now-playing", "/api/play-event")


@app.before_request
def _limit_json_body():
    if request.is_json:
        try:
            n = int(request.headers.get("Content-Length") or 0)
        except (TypeError, ValueError):
            n = 0
        # 批量导入歌单允许更大(JSON 里带歌词), 其他 JSON 接口一律收紧
        limit = 8 * 1024 * 1024 if request.path == "/api/admin/import" else _JSON_BODY_LIMIT
        if n > limit:
            return jsonify({"error": "payload_too_large",
                            "msg": f"请求体不能超过 {limit // 1024}KB"}), 413


@app.after_request
def add_security_headers(response):
    path = request.path
    # 跨域只开给公开只读接口; 不带 Allow-Credentials, 管理接口不参与 CORS
    if path.startswith(_CORS_PATHS):
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = (
            "POST, OPTIONS" if path in ("/api/now-playing", "/api/play-event") else "GET, OPTIONS")
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    # 动态接口禁止 CDN/浏览器缓存: 避免白名单 403 被缓存后投毒给正常站点
    if path in ("/api/config", "/api/check-auth", "/api/playlist"):
        response.headers.setdefault("Cache-Control", "no-store")
    # 基础安全头
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    proto = (request.headers.get("X-Forwarded-Proto") or request.scheme or "").lower()
    if proto == "https":
        response.headers.setdefault("Strict-Transport-Security", "max-age=15552000")
    # 后台页面禁止被 iframe 嵌套; CSP 用 unsafe-inline 兼容现有的内联脚本/样式
    if path.startswith("/admin") or path.startswith("/api/admin"):
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data: https: http:; media-src 'self' https:; "
            "style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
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
    # WAL: 多 worker 并发读写时减少 "database is locked", 统计写入更稳
    try:
        conn.execute("PRAGMA journal_mode=WAL")
    except Exception:
        pass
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
        totp_secret TEXT DEFAULT '',
        created_at TEXT DEFAULT (datetime('now','localtime')))""")
    # 嵌入站点统计: 记录哪些外部域名加载了播放器(纯统计, 不作为授权依据)
    conn.execute("""CREATE TABLE IF NOT EXISTS embed_sites(
        host TEXT PRIMARY KEY,
        first_seen TEXT DEFAULT (datetime('now','localtime')),
        last_seen TEXT DEFAULT (datetime('now','localtime')),
        hits INTEGER DEFAULT 0,
        last_url TEXT DEFAULT '',
        ua TEXT DEFAULT '',
        last_authorized INTEGER DEFAULT 1)""")
    # 实时收听: player.js 上报"哪个站点正在听哪首歌", 5 分钟无心跳自动过期
    conn.execute("""CREATE TABLE IF NOT EXISTS now_playing(
        host TEXT NOT NULL,
        cid TEXT NOT NULL,
        page TEXT DEFAULT '',
        song_id INTEGER DEFAULT 0,
        title TEXT DEFAULT '',
        artist TEXT DEFAULT '',
        pos REAL DEFAULT 0,
        dur REAL DEFAULT 0,
        playing INTEGER DEFAULT 0,
        updated_at REAL DEFAULT 0,
        PRIMARY KEY(host, cid))""")
    # 播放事件: 数据报表用(歌曲/歌手排行, 24h/7d/30d/全部)
    conn.execute("""CREATE TABLE IF NOT EXISTS play_events(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        host TEXT NOT NULL,
        cid TEXT NOT NULL,
        song_id INTEGER DEFAULT 0,
        title TEXT DEFAULT '',
        artist TEXT DEFAULT '',
        ts REAL NOT NULL,
        country TEXT DEFAULT '',
        province TEXT DEFAULT '',
        city TEXT DEFAULT '')""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_play_events_ts ON play_events(ts)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_play_events_song ON play_events(song_id)")
    # 老库升级: 补上地理位置列
    pe_cols = [r[1] for r in conn.execute("PRAGMA table_info(play_events)").fetchall()]
    for _col in ("country", "province", "city"):
        if _col not in pe_cols:
            conn.execute(f"ALTER TABLE play_events ADD COLUMN {_col} TEXT DEFAULT ''")
    # 登录限频表(暴力破解防护):按 IP 或用户名记录失败次数与锁定时间
    conn.execute("""CREATE TABLE IF NOT EXISTS login_attempts(
        key TEXT PRIMARY KEY,
        fails INTEGER DEFAULT 0,
        locked_until REAL DEFAULT 0,
        updated_at REAL DEFAULT 0)""")
    # 站点歌单:与 embed_sites 观测表完全独立, 不走老表, 升级/清理互不影响
    #  - playlists.host 为绑定域名(唯一), aliases 为逗号分隔的别名(如 www / 备用域名)
    #  - playlist_songs 保存歌单内歌曲与排序; 未配置歌单的站点继续使用全部歌曲
    conn.execute("""CREATE TABLE IF NOT EXISTS playlists(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        host TEXT NOT NULL,
        aliases TEXT DEFAULT '',
        name TEXT DEFAULT '',
        enabled INTEGER DEFAULT 1,
        start_collapsed INTEGER DEFAULT 0,
        created_at TEXT DEFAULT (datetime('now','localtime')),
        updated_at TEXT DEFAULT (datetime('now','localtime')))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS playlist_songs(
        playlist_id INTEGER NOT NULL,
        song_id INTEGER NOT NULL,
        sort INTEGER DEFAULT 0,
        PRIMARY KEY(playlist_id, song_id))""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_playlist_songs_song ON playlist_songs(song_id)")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_playlists_host ON playlists(host)")
    # 老库平滑升级: 站点歌单新增「首次加载收起为图标」字段
    pcols = [r[1] for r in conn.execute("PRAGMA table_info(playlists)").fetchall()]
    if "start_collapsed" not in pcols:
        conn.execute("ALTER TABLE playlists ADD COLUMN start_collapsed INTEGER DEFAULT 0")
    cols = [r[1] for r in conn.execute("PRAGMA table_info(songs)").fetchall()]
    if "cover" not in cols:
        conn.execute("ALTER TABLE songs ADD COLUMN cover TEXT DEFAULT ''")
    ucols = [r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()]
    if "totp_secret" not in ucols:
        conn.execute("ALTER TABLE users ADD COLUMN totp_secret TEXT DEFAULT ''")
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


# ---------------- 暴力破解防护 ----------------

MAX_FAILS = 5          # 同一 key 连续失败 5 次锁定
LOCK_SECONDS = 300     # 锁定 5 分钟
ATTEMPT_WINDOW = 60    # 失败计数窗口(秒), 超时自动重置


def _trusted_proxy(ip):
    """判断来源是不是我们自己的反代。

    默认信任本机 + 内网(docker 网桥 / 本机 nginx);
    如果反代在另一台公网机器上(例如边缘 nginx 反代到本机端口),
    需要把它的 IP/CIDR 加到环境变量 TRUSTED_PROXIES 里, 例如:
      TRUSTED_PROXIES=154.201.92.39/32
    """
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(a in n for n in _TRUSTED_NETS)


_TRUSTED_NETS = [ipaddress.ip_network(x) for x in
                 ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
for _s in os.environ.get("TRUSTED_PROXIES", "").replace(";", ",").split(","):
    _s = _s.strip()
    if _s:
        try:
            _TRUSTED_NETS.append(ipaddress.ip_network(_s, strict=False))
        except ValueError:
            print("[proxy] 忽略无效的 TRUSTED_PROXIES 条目:", _s)


def _valid_ip(s):
    try:
        ipaddress.ip_address(s)
        return True
    except ValueError:
        return False


def _client_ip():
    """取客户端真实 IP。

    优先用反代覆盖写入的 X-Real-IP(nginx `proxy_set_header X-Real-IP $remote_addr`
    会覆盖客户端自带的值, 无法伪造); 没有再用 X-Forwarded-For 的最后一跳。
    只信任来自本机/内网反代的这两个头——直接暴露公网时一律忽略, 用 remote_addr。
    """
    ra = (request.remote_addr or "").strip()
    if ra and _trusted_proxy(ra):
        real = (request.headers.get("X-Real-IP") or "").strip()
        if real and _valid_ip(real):
            return real[:64]
        fwd = request.headers.get("X-Forwarded-For", "")
        if fwd:
            parts = [p.strip() for p in fwd.split(",") if p.strip()]
            # 从右往左取第一个合法公网 IP(跳过内网/回环的反代地址)
            for p in reversed(parts):
                if _valid_ip(p) and not _trusted_proxy(p):
                    return p[:64]
            if parts:
                return parts[-1][:64]
    return ra or "unknown"


# 用户不存在时也跑一次哈希, 避免"用户名是否存在"的响应耗时差异
_DUMMY_HASH = generate_password_hash(secrets.token_hex(16))
_last_attempt_prune = 0


def _pw_ver(password_hash):
    """会话指纹: 哈希串的摘要前 16 位。
    注意不能直接截 password_hash 前缀——werkzeug 的 scrypt 串前缀是一样的
    ("scrypt:32768:8:1"), 截前缀会导致改密后旧会话仍然有效。"""
    return hashlib.sha256((password_hash or "").encode()).hexdigest()[:16]


def _login_key(username):
    return "u:" + (username or "").strip().lower()


def _is_locked(key):
    row = db().execute("SELECT locked_until FROM login_attempts WHERE key=?",
                       (key,)).fetchone()
    if row and row["locked_until"] > time.time():
        return row["locked_until"]
    return 0


def _prune_attempts(now):
    """定期清掉过期记录并限制总行数, 防止 login_attempts 无限增长。"""
    global _last_attempt_prune
    if now - _last_attempt_prune < 600:
        return
    _last_attempt_prune = now
    db().execute("DELETE FROM login_attempts WHERE updated_at < ?", (now - 86400,))
    n = db().execute("SELECT COUNT(*) FROM login_attempts").fetchone()[0]
    if n > 5000:
        db().execute(
            "DELETE FROM login_attempts WHERE key NOT IN "
            "(SELECT key FROM login_attempts ORDER BY updated_at DESC LIMIT 5000)")


def _record_fail(key):
    now = time.time()
    _prune_attempts(now)
    row = db().execute("SELECT fails, updated_at FROM login_attempts WHERE key=?",
                       (key,)).fetchone()
    if not row:
        db().execute("INSERT INTO login_attempts(key,fails,updated_at) VALUES(?,1,?)",
                     (key, now))
    else:
        # 超过窗口则重置计数
        fails = row["fails"] if (now - row["updated_at"]) < ATTEMPT_WINDOW else 0
        fails += 1
        locked_until = (now + LOCK_SECONDS) if fails >= MAX_FAILS else 0
        db().execute("UPDATE login_attempts SET fails=?, locked_until=?, updated_at=? WHERE key=?",
                     (fails, locked_until, now, key))
    db().commit()


def _reset_attempts(key):
    db().execute("DELETE FROM login_attempts WHERE key=?", (key,))
    db().commit()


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


def _unauthorized_audio_path():
    """未授权语音路径:优先用户上传到 uploads 的自定义语音, 否则用内置 static 语音。"""
    if os.path.exists(os.path.join(UPLOAD_DIR, "unauthorized.mp3")):
        return "/uploads/unauthorized.mp3"
    return "/static/audio/unauthorized.mp3"


@app.route("/api/config")
def api_config():
    bg_img = get_setting("bg_image", "")
    return jsonify({"name": get_setting("site_name", SITE_NAME),
                    "version": VERSION,
                    "theme": get_setting("theme", "dark"),
                    "auth_enabled": is_auth_enabled(),
                    "logo_square": get_setting("logo_square", "") or "/static/logo-square.jpg",
                    "logo_wide": get_setting("logo_wide", "") or "/static/logo-wide.jpg",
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
                    "lrc_karaoke": get_setting("lrc_karaoke", "1") == "1",
                    "lrc_karaoke_speed": int(get_setting("lrc_karaoke_speed", "180") or 180),
                    "position": get_setting("position", "bl"),
                    "autoplay": get_setting("autoplay", "0") == "1",
                    "unauthorized_audio": _unauthorized_audio_path()})


def _domain_authorized(host):
    """判断域名是否在白名单。白名单为空 = 不限制(开放)。
    匹配规则:
      - 精确条目(如 ywsj365.com)  → 只有 host 完全等于该域名才通过(不含子域)
      - 通配条目(如 *.ywsj365.com) → 匹配该域名下的所有子域(home.xxx 等), 不含主域本身
    """
    allowed = get_setting("allowed_domains", "").strip()
    if not allowed:
        return True
    host = (host or "").lower().strip()
    if not host:
        return False
    # 支持逗号/换行分隔, 每项支持裸域名或带端口
    for d in allowed.replace("\n", ",").split(","):
        d = d.strip().lower()
        if not d:
            continue
        # 去掉可能的协议前缀和路径
        if "://" in d:
            d = d.split("://", 1)[1]
        d = d.split("/", 1)[0].split(":", 1)[0].strip()
        if not d:
            continue
        if d.startswith("*."):
            # 通配: *.example.com 匹配 example.com 的所有子域(不含主域本身)
            base = d[2:]
            if base and host.endswith("." + base):
                return True
        else:
            # 精确匹配: 必须完全相等
            if host == d:
                return True
    return False


# ---------------- 嵌入站点统计 ----------------
# 说明: player.js 每次加载都会带 location.hostname 请求 /api/check-auth,
# 借此把"谁在用播放器"落到 embed_sites 表。仅观测用途, 不参与授权判断。
_EMBED_SKIP_HOSTS = {"", "-", "localhost", "127.0.0.1", "0.0.0.0", "::1", "[::1]"}
_EMBED_MAX_ROWS = 500      # 最多保留 500 个站点, 防未登录接口被刷爆数据库/后台页面
_EMBED_TTL_DAYS = 180      # 半年没再出现过的站点自动清理
_EMBED_DEBOUNCE = 5        # 同一站点 5 秒内重复加载只记一次(4 个 worker 各自计数)
_embed_seen = {}           # host -> 上次写入时间(仅本进程)
_embed_last_cleanup = 0
_rl_buckets = {}           # 轻量限频: key -> [窗口起点, 次数]
_now_playing_cleanup = [0.0]
_play_events_cleanup = [0.0]


def _norm_host(h):
    """把 'https://a.com:8080/x' 规整成 'a.com'; 含有非法字符返回空串。"""
    h = (h or "").strip().lower()
    if "://" in h:
        h = h.split("://", 1)[1]
    h = h.split("/", 1)[0].split(":")[0].strip("[]")[:190]
    if not h or not all(c.isalnum() or c in ".-_" for c in h):
        return ""
    return h


def _playlist_hosts(row):
    """一个歌单绑定的所有域名: 主域名 + 别名(逗号/换行分隔)。"""
    out = []
    if row["host"]:
        out.append(row["host"].strip().lower())
    for x in (row["aliases"] or "").replace("\n", ",").split(","):
        x = x.strip().lower()
        if x and x not in out:
            out.append(x)
    return out


def _norm_alias_list(raw):
    """规整别名输入, 去重并丢弃非法域名。"""
    out = []
    for x in str(raw or "").replace("\n", ",").split(","):
        h = _norm_host(x)
        if h and h not in out:
            out.append(h)
    return out


def _find_site_playlist(host):
    """按访客所在域名找启用的站点歌单; 没配就返回 None(调用方回退全部歌曲)。"""
    host = _norm_host(host)
    if not host:
        return None
    for row in db().execute(
            "SELECT id,host,aliases,name,enabled,start_collapsed FROM playlists WHERE enabled=1"):
        if host in _playlist_hosts(row):
            return row
    return None


def _playlist_conflict(hosts, exclude_id=None):
    """域名是否已被别的歌单占用(含别名); 返回冲突歌单行或 None。"""
    want = set(hosts)
    for row in db().execute("SELECT id,host,aliases,name FROM playlists"):
        if exclude_id and row["id"] == exclude_id:
            continue
        if want & set(_playlist_hosts(row)):
            return row
    return None


def _clean_song_ids(raw):
    """把前端传来的 ID 列表清洗成「存在且不重复」的整数列表, 保持顺序。"""
    if not isinstance(raw, list):
        return []
    valid = {r[0] for r in db().execute("SELECT id FROM songs")}
    out, seen = [], set()
    for x in raw:
        try:
            sid = int(x)
        except (TypeError, ValueError):
            continue
        if sid in valid and sid not in seen:
            seen.add(sid)
            out.append(sid)
    return out


def _rate_limited(key, limit, window=60):
    """进程内滑动窗口限频(够用即可, 4 个 worker 各自计数)。"""
    now = time.time()
    if len(_rl_buckets) > 20000:
        _rl_buckets.clear()
    st = _rl_buckets.get(key)
    if not st or now - st[0] >= window:
        _rl_buckets[key] = [now, 1]
        return False
    st[1] += 1
    return st[1] > limit


def _record_embed(host, authorized):
    """记录一次播放器加载来源; 任何异常都吞掉, 绝不影响播放器本身。"""
    global _embed_last_cleanup
    host = (host or "").strip().lower().split(":")[0].strip("[]")[:190]
    if host in _EMBED_SKIP_HOSTS:
        return
    # host 来自 query 参数, 可被伪造: 只允许域名安全字符, 挡住 XSS 注入尝试
    if not all(c.isalnum() or c in ".-_" for c in host):
        return
    # 内网/回环地址只在自己调试时出现, 不计入统计
    try:
        _ip = ipaddress.ip_address(host)
        if _ip.is_private or _ip.is_loopback or _ip.is_link_local:
            return
    except ValueError:
        pass
    now = time.time()
    # 去抖: /api/check-auth 是未登录公开接口, 不做去抖会被刷成写库放大器
    if now - _embed_seen.get(host, 0) < _EMBED_DEBOUNCE:
        return
    if len(_embed_seen) > 4000:
        _embed_seen.clear()
    _embed_seen[host] = now
    ref = (request.headers.get("Referer") or "")[:300]
    ua = (request.headers.get("User-Agent") or "")[:200]
    try:
        cur = db()
        cur.execute(
            "INSERT INTO embed_sites(host,first_seen,last_seen,hits,last_url,ua,last_authorized) "
            "VALUES(?,datetime('now','localtime'),datetime('now','localtime'),1,?,?,?) "
            "ON CONFLICT(host) DO UPDATE SET "
            "  last_seen=datetime('now','localtime'),"
            "  hits=hits+1,"
            "  last_url=CASE WHEN excluded.last_url<>'' THEN excluded.last_url ELSE last_url END,"
            "  ua=CASE WHEN excluded.ua<>'' THEN excluded.ua ELSE ua END,"
            "  last_authorized=excluded.last_authorized",
            (host, ref, ua, 1 if authorized else 0))
        # 容量 / 过期清理
        n = cur.execute("SELECT COUNT(*) FROM embed_sites").fetchone()[0]
        if n > _EMBED_MAX_ROWS:
            cur.execute(
                "DELETE FROM embed_sites WHERE host NOT IN "
                "(SELECT host FROM embed_sites ORDER BY last_seen DESC LIMIT ?)",
                (_EMBED_MAX_ROWS,))
        if now - _embed_last_cleanup > 600:
            _embed_last_cleanup = now
            cur.execute("DELETE FROM embed_sites WHERE last_seen < "
                        "datetime('now','localtime',?)", (f"-{_EMBED_TTL_DAYS} days",))
        cur.commit()
    except Exception as e:  # noqa: BLE001
        print("[embed] record failed:", e)


def _header_host():
    """从 Origin / Referer 取来源域名(不含端口); 取不到返回空串。"""
    for k in ("Origin", "Referer"):
        v = request.headers.get(k) or ""
        if "://" in v:
            try:
                return v.split("://", 1)[1].split("/", 1)[0].split(":")[0].lower()
            except Exception:
                continue
    return ""


def _embed_domain_blocked():
    """白名单非空时, 拒绝其它站点通过浏览器直接拉歌单/音频。

    说明: 这只能挡住"浏览器里的盗用"——HTTP 头本身可以伪造, 挡不住 curl。
    放行: 白名单内域名、本站自身、已登录后台(管理页会加载封面/背景图)、
    没有任何 Origin/Referer 的请求(普通直接访问)。
    """
    allowed = get_setting("allowed_domains", "").strip()
    if not allowed or session.get("admin"):
        return None
    h = _header_host()
    if not h:
        return None
    self_host = (request.host or "").split(":")[0].lower()
    if h == self_host or _domain_authorized(h):
        return None
    return jsonify({"error": "domain_not_authorized", "host": h}), 403


@app.route("/api/check-auth")
def api_check_auth():
    """前端播放器校验当前页面域名是否获授权。
    返回 {authorized: bool, domains: [...]}。用 Origin/Referer 判断。"""
    host = None
    origin = request.headers.get("Origin", "")
    referer = request.headers.get("Referer", "")
    if origin:
        # Origin 形如 https://example.com:8080
        try:
            host = origin.split("://", 1)[1].split("/", 1)[0].split(":", 1)[0]
        except Exception:
            host = None
    if not host and referer:
        try:
            host = referer.split("://", 1)[1].split("/", 1)[0].split(":", 1)[0]
        except Exception:
            host = None
    # 允许显式传 host 参数(前端传 location.hostname)
    q = request.args.get("host", "")
    if q:
        host = q
    allowed = get_setting("allowed_domains", "").strip()
    authorized = _domain_authorized(host) if allowed else True
    # 顺带记录嵌入站点(统计用途, 不影响授权结果); 每 IP 每分钟最多记 120 次,
    # 防止有人拿这个未登录接口当写库放大器
    if not _rate_limited("embed:" + _client_ip(), 120):
        _record_embed(host, authorized)
    return jsonify({"authorized": authorized,
                    "host": host,
                    "restricted": bool(allowed),
                    "unauthorized_audio": _unauthorized_audio_path()})


@app.route("/api/playlist")
def api_playlist():
    blocked = _embed_domain_blocked()
    if blocked:
        return blocked
    # 来源域名: 播放器显式传 host(最可靠, 不受 Referrer-Policy 影响), 否则回退 Origin/Referer
    host = _norm_host(request.args.get("host")) or _norm_host(_header_host())
    pl = None
    if get_setting("playlists_enabled", "1") == "1":
        pl = _find_site_playlist(host)
    if pl:
        rows = db().execute(
            "SELECT s.id,s.title,s.artist,s.album,s.url,s.lrc,s.cover FROM playlist_songs ps "
            "JOIN songs s ON s.id=ps.song_id WHERE ps.playlist_id=? "
            "ORDER BY ps.sort, s.id", (pl["id"],)).fetchall()
    else:
        rows = db().execute(
            "SELECT id,title,artist,album,url,lrc,cover FROM songs ORDER BY sort,id"
        ).fetchall()
    songs = [dict(r) for r in rows]
    # meta=1 给播放器返回歌单名/是否命中自定义歌单; 默认仍返回数组, 保持旧接口兼容
    if request.args.get("meta") == "1":
        return jsonify({"name": (pl["name"] or "") if pl else "",
                        "custom": bool(pl),
                        "collapsed": bool(pl["start_collapsed"]) if pl else False,
                        "host": host,
                        "songs": songs})
    return jsonify(songs)


@app.route("/api/now-playing", methods=["POST"])
def api_now_playing():
    """播放器实时上报: 哪个站点正在听哪首歌。公开接口, 只做短时实况(5 分钟过期)。"""
    blocked = _embed_domain_blocked()
    if blocked:
        return blocked
    d = request.get_json(silent=True) or {}
    host = _norm_host(d.get("host")) or _norm_host(_header_host())
    cid = "".join(c for c in str(d.get("cid") or "")[:32] if c.isalnum())
    if not host or not cid:
        return jsonify({"ok": False}), 400
    # 本机 / 内网调试不计入
    if host in _EMBED_SKIP_HOSTS:
        return ("", 204)
    try:
        _ip = ipaddress.ip_address(host)
        if _ip.is_private or _ip.is_loopback or _ip.is_link_local:
            return ("", 204)
    except ValueError:
        pass
    # 每 IP 限频, 防止公开接口被刷成写库放大器
    if _rate_limited("np:" + _client_ip(), 300):
        return ("", 204)
    try:
        pos = max(0.0, min(float(d.get("pos") or 0), 86400.0))
        dur = max(0.0, min(float(d.get("dur") or 0), 86400.0))
        sid = int(d.get("song_id") or 0)
    except (TypeError, ValueError):
        pos, dur, sid = 0.0, 0.0, 0
    now = time.time()
    try:
        cur = db()
        cur.execute(
            "INSERT INTO now_playing(host,cid,page,song_id,title,artist,pos,dur,playing,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(host,cid) DO UPDATE SET "
            "page=excluded.page,song_id=excluded.song_id,title=excluded.title,"
            "artist=excluded.artist,pos=excluded.pos,dur=excluded.dur,"
            "playing=excluded.playing,updated_at=excluded.updated_at",
            (host, cid, str(d.get("page") or "")[:300], sid,
             str(d.get("title") or "")[:120], str(d.get("artist") or "")[:120],
             pos, dur, 1 if d.get("playing") else 0, now))
        if now - _now_playing_cleanup[0] > 60:
            _now_playing_cleanup[0] = now
            cur.execute("DELETE FROM now_playing WHERE updated_at < ?", (now - 300,))
            n = cur.execute("SELECT COUNT(*) FROM now_playing").fetchone()[0]
            if n > 2000:
                cur.execute("DELETE FROM now_playing WHERE (host,cid) NOT IN "
                            "(SELECT host,cid FROM now_playing ORDER BY updated_at DESC LIMIT 2000)")
        cur.commit()
    except Exception as e:  # noqa: BLE001
        print("[now-playing] failed:", e)
    return ("", 204)


@app.route("/api/play-event", methods=["POST"])
def api_play_event():
    """播放事件(报表用): 播放器每开始播一首上报一次; 10 秒内同人同歌去重。"""
    blocked = _embed_domain_blocked()
    if blocked:
        return blocked
    d = request.get_json(silent=True) or {}
    host = _norm_host(d.get("host")) or _norm_host(_header_host())
    cid = "".join(c for c in str(d.get("cid") or "")[:32] if c.isalnum())
    if not host or not cid:
        return jsonify({"ok": False}), 400
    if host in _EMBED_SKIP_HOSTS:
        return ("", 204)
    try:
        _ip = ipaddress.ip_address(host)
        if _ip.is_private or _ip.is_loopback or _ip.is_link_local:
            return ("", 204)
    except ValueError:
        pass
    if _rate_limited("pe:" + _client_ip(), 120):
        return ("", 204)
    try:
        sid = int(d.get("song_id") or 0)
    except (TypeError, ValueError):
        sid = 0
    title = str(d.get("title") or "")[:120]
    artist = str(d.get("artist") or "")[:120]
    now = time.time()
    try:
        cur = db()
        dup = cur.execute(
            "SELECT 1 FROM play_events WHERE host=? AND cid=? AND song_id=? AND ts>? LIMIT 1",
            (host, cid, sid, now - 10)).fetchone()
        if not dup:
            g_country, g_prov, g_city = _geo_lookup(_client_ip())
            cur.execute(
                "INSERT INTO play_events(host,cid,song_id,title,artist,ts,country,province,city) "
                "VALUES(?,?,?,?,?,?,?,?,?)",
                (host, cid, sid, title, artist, now, g_country, g_prov, g_city))
            if now - _play_events_cleanup[0] > 600:
                _play_events_cleanup[0] = now
                cur.execute("DELETE FROM play_events WHERE ts < ?", (now - 400 * 86400,))
                n = cur.execute("SELECT COUNT(*) FROM play_events").fetchone()[0]
                if n > 1500000:
                    cur.execute("DELETE FROM play_events WHERE id IN "
                                "(SELECT id FROM play_events ORDER BY ts ASC LIMIT 200000)")
        cur.commit()
    except Exception as e:  # noqa: BLE001
        print("[play-event] failed:", e)
    return ("", 204)


@app.route("/uploads/<path:name>")
def uploads(name):
    blocked = _embed_domain_blocked()
    if blocked:
        return blocked
    try:
        name2 = name.encode("latin-1").decode("utf-8")
        if os.path.exists(os.path.join(UPLOAD_DIR, name2)):
            name = name2
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass
    return send_from_directory(UPLOAD_DIR, name)


@app.route("/music/<path:name>")
def music(name):
    """本地音乐库文件的静态访问(仅当配置了 MUSIC_DIR)。
    WSGI 会用 latin-1 解码 PATH_INFO, 中文文件名需还原为 UTF-8。"""
    if not MUSIC_DIR:
        abort(404)
    blocked = _embed_domain_blocked()
    if blocked:
        return blocked
    try:
        # 若已是正常 unicode(含中文)则直接用; 否则尝试 latin-1->utf-8 还原
        name2 = name.encode("latin-1").decode("utf-8")
        if os.path.exists(os.path.join(MUSIC_DIR, name2)):
            name = name2
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass
    return send_from_directory(MUSIC_DIR, name)

# ---------------- 后台 ----------------


def login_required(f):
    @functools.wraps(f)
    def wrap(*a, **kw):
        if not session.get("admin"):
            if not is_auth_enabled():
                return redirect(url_for("setup"))
            if request.path.startswith("/api/"):
                return jsonify({"error": "unauthorized"}), 401
            return redirect(url_for("admin_login"))
        # 密码一旦被修改(password_hash 变化), 所有旧会话立即失效, 防被盗 cookie 长期有效
        row = get_admin_user()
        if row and session.get("pv") != _pw_ver(row["password_hash"]):
            session.clear()
            if request.path.startswith("/api/"):
                return jsonify({"error": "session_expired", "msg": "密码已变更,请重新登录"}), 401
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
        if len(pw) > 256:
            return jsonify({"error": "密码不能超过256位"}), 400
        ph = generate_password_hash(pw)
        db().execute(
            "INSERT INTO users(username,email,password_hash) VALUES(?,?,?)",
            (username, email, ph))
        db().commit()
        session["admin"] = True
        session["pv"] = _pw_ver(ph)
        return jsonify({"ok": True})
    return send_from_directory(app.static_folder, "setup.html")


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if not is_auth_enabled():
        return redirect(url_for("setup"))
    if request.method == "POST":
        data = request.get_json(silent=True) or request.form
        is_json = request.get_json(silent=True) is not None

        # 阶段2: TOTP 验证码
        pending = session.get("_2fa_pending")
        if pending and data.get("code") is not None:
            # 验证码错误计数也按 IP 维度区分: 别人在别的 IP 上撞验证码不会锁住你
            totp_key = "totp:u:%s|ip:%s" % (pending.get("user_id"), _client_ip())
            locked_until = _is_locked(totp_key)
            if locked_until:
                # 跨会话累计错误: 光换新会话重新输密码也绕不过去
                session.pop("_2fa_pending", None)
                return jsonify({"error": "login.locked",
                                "msg": f"验证码错误次数过多,请 {int(locked_until - time.time())} 秒后再试"}), 429
            try:
                exp = float(pending.get("expire", 0))
                if exp < time.time():
                    session.pop("_2fa_pending", None)
                    return jsonify({"error": "login.expired", "msg": "验证已超时,请重新登录"}), 401
                row = db().execute("SELECT * FROM users WHERE id=?",
                                   (pending.get("user_id"),)).fetchone()
                code = (data.get("code") or "").strip()
                if row and pyotp.TOTP(row["totp_secret"]).verify(code, valid_window=1):
                    session.pop("_2fa_pending", None)
                    session["admin"] = True
                    session["pv"] = _pw_ver(row["password_hash"])
                    _reset_attempts(_login_key(row["username"]))
                    _reset_attempts(totp_key)
                    if is_json:
                        return jsonify({"ok": True})
                    return redirect(url_for("admin_page"))
                # 验证码错误: 会话内最多 5 次, 同时按用户累计(5 次锁 5 分钟)
                _record_fail(totp_key)
                attempts = int(pending.get("attempts", 0)) + 1
                pending["attempts"] = attempts
                session["_2fa_pending"] = pending
                if attempts >= 5:
                    session.pop("_2fa_pending", None)
                    return jsonify({"error": "login.locked", "msg": "验证码错误次数过多,请重新登录"}), 401
                return jsonify({"error": "login.totp_error", "msg": "验证码错误"}), 401
            except (ValueError, TypeError):
                session.pop("_2fa_pending", None)
                return jsonify({"error": "login.expired", "msg": "验证已超时,请重新登录"}), 401

        # 阶段1: 用户名密码
        username = (data.get("username") or "").strip()
        pw = data.get("password") or ""
        ukey = _login_key(username)
        if len(pw) > 256 or len(username) > 64:
            return jsonify({"error": "用户名或密码错误"}), 401
        ip = _client_ip()
        # 锁定维度: 「IP」+「用户名&IP 组合」。不再对用户名做全局锁定,
        # 别人在别的 IP 上乱试不会把你锁在门外。
        ckey = "%s|ip:%s" % (ukey, ip)
        locked = _is_locked(ckey) or _is_locked("ip:" + ip)
        if locked:
            wait = int(locked - time.time())
            return jsonify({"error": "login.locked",
                            "msg": f"尝试次数过多,请 {wait} 秒后再试"}), 429

        row = db().execute("SELECT * FROM users WHERE username=?",
                           (username,)).fetchone()
        # 用户不存在时也做一次同代价的哈希校验, 消除"用户名是否存在"的耗时差异
        pw_ok = check_password_hash(row["password_hash"] if row else _DUMMY_HASH, pw)
        if row and pw_ok:
            _reset_attempts(ckey)
            _reset_attempts("ip:" + ip)
            # 已启用 2FA → 进入验证码阶段
            if row["totp_secret"]:
                token = secrets.token_hex(32)
                session["_2fa_pending"] = {
                    "token": token, "user_id": row["id"],
                    "expire": time.time() + 300, "attempts": 0}
                if is_json:
                    return jsonify({"twofa": True, "pending_token": token})
                return send_from_directory(app.static_folder, "login.html")
            session["admin"] = True
            session["pv"] = _pw_ver(row["password_hash"])
            if is_json:
                return jsonify({"ok": True})
            return redirect(url_for("admin_page"))

        # 密码错误: 记录失败(组合键 + IP 维度)
        _record_fail(ckey)
        _record_fail("ip:" + ip)
        if is_json:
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
        # 先校验密码再落库, 避免"旧密码是错的但用户名/邮箱已经被改掉"
        newpw = data.get("new_password") or ""
        if newpw:
            if len(newpw) < 6:
                return jsonify({"error": "password_short"}), 400
            if len(newpw) > 256:
                return jsonify({"error": "password_too_long"}), 400
            old = data.get("old_password") or ""
            if not check_password_hash(row["password_hash"], old):
                return jsonify({"error": "old_password_wrong"}), 400
        # 用户名唯一性(排除自己)
        dup = db().execute(
            "SELECT id FROM users WHERE username=? AND id!=?",
            (username, row["id"])).fetchone()
        if dup:
            return jsonify({"error": "username_taken"}), 400
        db().execute("UPDATE users SET username=?, email=? WHERE id=?",
                     (username, email, row["id"]))
        if newpw:
            ph = generate_password_hash(newpw)
            db().execute("UPDATE users SET password_hash=? WHERE id=?",
                         (ph, row["id"]))
            # 当前会话跟着更新, 其他旧会话因 pv 不匹配自动失效
            session["pv"] = _pw_ver(ph)
        db().commit()
        return jsonify({"ok": True})
    return jsonify({"username": row["username"], "email": row["email"] or ""})


# ---------------- 2FA 二步验证 ----------------


@app.route("/api/2fa/status")
@login_required
def api_2fa_status():
    row = get_admin_user()
    return jsonify({"enabled": bool(row["totp_secret"])})


@app.route("/api/2fa/setup", methods=["POST"])
@login_required
def api_2fa_setup():
    """生成 TOTP secret + otpauth URI + 二维码(用户扫码后在 enable 阶段确认)"""
    row = get_admin_user()
    secret = pyotp.random_base32()
    uri = pyotp.totp.TOTP(secret).provisioning_uri(
        name=row["username"], issuer_name="YouYunPlayer")
    img = qrcode.make(uri)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    qr_b64 = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    # 临时把 secret 存 session, 供 enable 阶段校验(不落库, 避免半启用状态)
    session["_2fa_setup_secret"] = secret
    return jsonify({"secret": secret, "uri": uri, "qr": qr_b64})


@app.route("/api/2fa/enable", methods=["POST"])
@login_required
def api_2fa_enable():
    secret = session.get("_2fa_setup_secret")
    if not secret:
        return jsonify({"error": "请先获取二维码"}), 400
    data = request.get_json(force=True)
    code = (data.get("code") or "").strip()
    if not pyotp.TOTP(secret).verify(code, valid_window=1):
        return jsonify({"error": "验证码错误"}), 400
    row = get_admin_user()
    db().execute("UPDATE users SET totp_secret=? WHERE id=?",
                 (secret, row["id"]))
    db().commit()
    session.pop("_2fa_setup_secret", None)
    return jsonify({"ok": True})


@app.route("/api/2fa/disable", methods=["POST"])
@login_required
def api_2fa_disable():
    data = request.get_json(force=True)
    pw = data.get("password") or ""
    row = get_admin_user()
    if not check_password_hash(row["password_hash"], pw):
        return jsonify({"error": "密码错误"}), 400
    db().execute("UPDATE users SET totp_secret='' WHERE id=?", (row["id"],))
    db().commit()
    return jsonify({"ok": True})


@app.route("/api/admin/songs")
@login_required
def admin_songs():
    try:
        page = int(request.args.get("page", 1))
        limit = int(request.args.get("limit", 20))
    except (ValueError, TypeError):
        page, limit = 1, 20
    offset = (page - 1) * limit

    total = db().execute("SELECT COUNT(*) FROM songs").fetchone()[0]
    rows = db().execute(
        "SELECT * FROM songs ORDER BY sort,id LIMIT ? OFFSET ?",
        (limit, offset)).fetchall()
    return jsonify({
        "songs": [dict(r) for r in rows],
        "total": total,
        "page": page,
        "limit": limit,
        "pages": (total + limit - 1) // limit if limit else 1
    })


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
    # 同步清理站点歌单里的引用(只动新表, 老表不受影响)
    db().execute("DELETE FROM playlist_songs WHERE song_id=?", (sid,))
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
        if "logo_square" in data:
            set_setting("logo_square", str(data["logo_square"])[:500])
        if "logo_wide" in data:
            set_setting("logo_wide", str(data["logo_wide"])[:500])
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
        if "lrc_karaoke" in data:
            set_setting("lrc_karaoke", "1" if data["lrc_karaoke"] else "0")
        if "lrc_karaoke_speed" in data:
            try:
                set_setting("lrc_karaoke_speed", str(max(80, min(600, int(data["lrc_karaoke_speed"])))))
            except (TypeError, ValueError):
                pass
        if "position" in data and data["position"] in POSITIONS:
            set_setting("position", data["position"])
        if "autoplay" in data:
            set_setting("autoplay", "1" if data["autoplay"] else "0")
        if "allowed_domains" in data:
            set_setting("allowed_domains", str(data["allowed_domains"])[:2000])
        if "playlists_enabled" in data:
            set_setting("playlists_enabled", "1" if data["playlists_enabled"] else "0")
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
                    "lrc_karaoke": get_setting("lrc_karaoke", "1") == "1",
                    "lrc_karaoke_speed": int(get_setting("lrc_karaoke_speed", "180") or 180),
                    "position": get_setting("position", "bl"),
                    "autoplay": get_setting("autoplay", "0") == "1",
                    "allowed_domains": get_setting("allowed_domains", ""),
                    "playlists_enabled": get_setting("playlists_enabled", "1") == "1"})


# ---------------- 站点歌单(后台管理) ----------------
# 只操作 playlists / playlist_songs 两张新表, 不触碰 songs / settings / embed_sites 等老表

def _playlist_conflict_msg(hosts, conflict):
    overlap = sorted(set(hosts) & set(_playlist_hosts(conflict)))
    name = conflict["name"] or conflict["host"]
    return "域名 %s 已被歌单「%s」使用（含别名）" % ("、".join(overlap), name)


@app.route("/api/admin/playlists")
@login_required
def admin_playlists():
    rows = db().execute(
        "SELECT p.*, (SELECT COUNT(*) FROM playlist_songs ps WHERE ps.playlist_id=p.id) "
        "AS song_count FROM playlists p ORDER BY p.id DESC").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["enabled"] = bool(d["enabled"])
        d["hosts"] = _playlist_hosts(r)
        d["song_ids"] = [x[0] for x in db().execute(
            "SELECT song_id FROM playlist_songs WHERE playlist_id=? ORDER BY sort, song_id",
            (r["id"],))]
        out.append(d)
    sites = [x[0] for x in db().execute(
        "SELECT host FROM embed_sites ORDER BY last_seen DESC LIMIT 300")]
    return jsonify({"playlists": out,
                    "sites": sites,
                    "total_songs": db().execute("SELECT COUNT(*) FROM songs").fetchone()[0],
                    "enabled": get_setting("playlists_enabled", "1") == "1"})


def _playlist_payload(data, row=None):
    """从请求体解析并校验歌单字段; 返回 (fields, error)。"""
    host = _norm_host(data.get("host", row["host"] if row else ""))
    if not host:
        return None, "请填写有效域名，例如 blog.example.com"
    aliases = _norm_alias_list(data.get("aliases", row["aliases"] if row else ""))
    name = str(data.get("name", row["name"] if row else "") or "").strip()[:60]
    enabled = 1 if data.get("enabled", bool(row["enabled"]) if row else True) else 0
    start_collapsed = 1 if data.get("start_collapsed", bool(row["start_collapsed"]) if row else False) else 0
    return {"host": host, "aliases": ",".join(a for a in aliases if a != host),
            "name": name, "enabled": enabled, "start_collapsed": start_collapsed}, None


@app.route("/api/admin/playlists", methods=["POST"])
@login_required
def admin_playlist_create():
    d = request.get_json(force=True, silent=True) or {}
    fields, err = _playlist_payload(d)
    if err:
        return jsonify({"error": err}), 400
    hosts = [fields["host"]] + _norm_alias_list(fields["aliases"])
    conflict = _playlist_conflict(hosts)
    if conflict:
        return jsonify({"error": _playlist_conflict_msg(hosts, conflict)}), 409
    cur = db().execute(
        "INSERT INTO playlists(host,aliases,name,enabled,start_collapsed) VALUES(?,?,?,?,?)",
        (fields["host"], fields["aliases"], fields["name"], fields["enabled"],
         fields["start_collapsed"]))
    pid = cur.lastrowid
    for i, sid in enumerate(_clean_song_ids(d.get("song_ids"))):
        db().execute("INSERT INTO playlist_songs(playlist_id,song_id,sort) VALUES(?,?,?)",
                     (pid, sid, i))
    db().commit()
    return jsonify({"ok": True, "id": pid})


@app.route("/api/admin/playlists/<int:pid>", methods=["PUT"])
@login_required
def admin_playlist_update(pid):
    row = db().execute("SELECT * FROM playlists WHERE id=?", (pid,)).fetchone()
    if not row:
        return jsonify({"error": "歌单不存在"}), 404
    d = request.get_json(force=True, silent=True) or {}
    fields, err = _playlist_payload(d, row)
    if err:
        return jsonify({"error": err}), 400
    hosts = [fields["host"]] + _norm_alias_list(fields["aliases"])
    conflict = _playlist_conflict(hosts, exclude_id=pid)
    if conflict:
        return jsonify({"error": _playlist_conflict_msg(hosts, conflict)}), 409
    db().execute("UPDATE playlists SET host=?,aliases=?,name=?,enabled=?,start_collapsed=?,"
                 "updated_at=datetime('now','localtime') WHERE id=?",
                 (fields["host"], fields["aliases"], fields["name"], fields["enabled"],
                  fields["start_collapsed"], pid))
    if "song_ids" in d:
        db().execute("DELETE FROM playlist_songs WHERE playlist_id=?", (pid,))
        for i, sid in enumerate(_clean_song_ids(d.get("song_ids"))):
            db().execute("INSERT INTO playlist_songs(playlist_id,song_id,sort) VALUES(?,?,?)",
                         (pid, sid, i))
    db().commit()
    return jsonify({"ok": True})


@app.route("/api/admin/playlists/<int:pid>", methods=["DELETE"])
@login_required
def admin_playlist_delete(pid):
    db().execute("DELETE FROM playlist_songs WHERE playlist_id=?", (pid,))
    db().execute("DELETE FROM playlists WHERE id=?", (pid,))
    db().commit()
    return jsonify({"ok": True})


@app.route("/api/admin/embeds")
@login_required
def admin_embeds():
    """嵌入站点统计: 哪些域名加载过播放器。纯观测数据, 不能当授权依据。"""
    rows = db().execute(
        "SELECT host,first_seen,last_seen,hits,last_url,ua,last_authorized "
        "FROM embed_sites ORDER BY last_seen DESC").fetchall()
    allowed_raw = get_setting("allowed_domains", "").strip()
    self_host = (request.host or "").split(":")[0].lower()
    sites, unauth = [], 0
    for r in rows:
        h = r["host"]
        ok = _domain_authorized(h) if allowed_raw else True
        if not ok:
            unauth += 1
        sites.append({"host": h,
                      "first_seen": r["first_seen"],
                      "last_seen": r["last_seen"],
                      "hits": r["hits"],
                      "last_url": r["last_url"],
                      "ua": r["ua"],
                      "last_authorized": bool(r["last_authorized"]),
                      "allowed": ok,
                      "is_self": h == self_host})
    stats = {
        "total": len(sites),
        "today": db().execute(
            "SELECT COUNT(*) FROM embed_sites "
            "WHERE date(last_seen)=date('now','localtime')").fetchone()[0],
        "unauthorized": unauth,
        "hits": db().execute(
            "SELECT COALESCE(SUM(hits),0) FROM embed_sites").fetchone()[0],
    }
    return jsonify({"sites": sites, "stats": stats, "restricted": bool(allowed_raw)})


@app.route("/api/admin/now-playing")
@login_required
def admin_now_playing():
    """实时收听: 按「站点 → 歌曲」聚合, 同一站点不同人听不同歌会分行显示。"""
    now = time.time()
    db().execute("DELETE FROM now_playing WHERE updated_at < ?", (now - 300,))
    db().commit()
    rows = db().execute("SELECT * FROM now_playing ORDER BY updated_at DESC").fetchall()
    self_host = (request.host or "").split(":")[0].lower()
    sites = {}
    for r in rows:
        s = sites.get(r["host"])
        if s is None:
            s = sites[r["host"]] = {"host": r["host"], "listeners": 0, "playing": 0,
                                    "is_self": r["host"] == self_host, "tracks": {}}
        s["listeners"] += 1
        if r["playing"]:
            s["playing"] += 1
        key = (r["song_id"], r["title"])
        t = s["tracks"].get(key)
        if t is None:
            s["tracks"][key] = {"song_id": r["song_id"], "title": r["title"],
                                "artist": r["artist"], "page": r["page"],
                                "listeners": 1, "playing": 1 if r["playing"] else 0,
                                "pos": r["pos"], "dur": r["dur"],
                                "updated": r["updated_at"], "_rep": bool(r["playing"])}
        else:
            t["listeners"] += 1
            if r["playing"]:
                t["playing"] += 1
            # 代表行: 优先正在播放的最新一条, 否则取最新一条
            newer = bool(r["playing"]) == t["_rep"] and r["updated_at"] > t["updated"]
            better = bool(r["playing"]) and not t["_rep"]
            if better or newer:
                t.update(artist=r["artist"], page=r["page"], pos=r["pos"],
                         dur=r["dur"], updated=r["updated_at"], _rep=bool(r["playing"]))
    out = []
    for s in sites.values():
        tracks = list(s.pop("tracks").values())
        for t in tracks:
            t.pop("_rep", None)
        tracks.sort(key=lambda x: (1 if x["playing"] else 0, x["listeners"], x["updated"]),
                    reverse=True)
        s["tracks"] = tracks
        s["updated"] = max((t["updated"] for t in tracks), default=0)
        out.append(s)
    out.sort(key=lambda x: (1 if x["playing"] else 0, x["updated"]), reverse=True)
    return jsonify({"sites": out, "ts": int(now)})


@app.route("/api/admin/stats")
@login_required
def admin_stats():
    """数据报表: 歌曲 Top100 / 热门歌手 / 地域排行 / 播放趋势, 支持 24h、7d、30d、全部。"""
    w = (request.args.get("window") or "24h").lower()
    if w not in ("24h", "7d", "30d", "all"):
        w = "24h"
    now = time.time()
    spans = {"24h": 86400, "7d": 7 * 86400, "30d": 30 * 86400}
    since = now - spans[w] if w in spans else 0
    where = "WHERE ts>=?" if since else ""
    args = (since,) if since else ()
    cur = db()

    t = cur.execute(f"SELECT COUNT(*) plays, COUNT(DISTINCT song_id) songs, "
                    f"COUNT(DISTINCT host) hosts, COUNT(DISTINCT cid) listeners "
                    f"FROM play_events {where}", args).fetchone()
    totals = {"plays": t["plays"], "songs": t["songs"],
              "hosts": t["hosts"], "listeners": t["listeners"]}

    song_rows = cur.execute(
        f"SELECT song_id, MAX(title) title, MAX(artist) artist, COUNT(*) plays, "
        f"COUNT(DISTINCT host) hosts, MAX(ts) last_ts FROM play_events {where} "
        f"GROUP BY song_id ORDER BY plays DESC, last_ts DESC LIMIT 100", args).fetchall()
    songs = [{"song_id": r["song_id"], "title": r["title"] or "未知歌曲",
              "artist": r["artist"] or "未知歌手", "plays": r["plays"],
              "hosts": r["hosts"], "last_ts": r["last_ts"]} for r in song_rows]

    artist_rows = cur.execute(
        f"SELECT CASE WHEN TRIM(artist)='' THEN '未知歌手' ELSE artist END name, "
        f"COUNT(*) plays, COUNT(DISTINCT song_id) songs, COUNT(DISTINCT host) hosts "
        f"FROM play_events {where} GROUP BY name ORDER BY plays DESC LIMIT 30", args).fetchall()
    artists = [{"name": r["name"], "plays": r["plays"], "songs": r["songs"],
                "hosts": r["hosts"]} for r in artist_rows]

    # 地域排行: 国内按省, 国外按国家
    region_rows = cur.execute(
        f"SELECT CASE WHEN country IN ('中国','China') AND TRIM(province)<>'' THEN province "
        f"WHEN TRIM(country)<>'' AND country NOT IN ('中国','China') THEN country "
        f"WHEN TRIM(province)<>'' THEN province "
        f"ELSE '未知' END name, "
        f"COUNT(*) plays, COUNT(DISTINCT cid) listeners, COUNT(DISTINCT host) hosts "
        f"FROM play_events {where} GROUP BY name ORDER BY plays DESC LIMIT 20", args).fetchall()
    regions = [{"name": r["name"], "plays": r["plays"], "listeners": r["listeners"],
                "hosts": r["hosts"]} for r in region_rows]

    # 趋势: 24h 按小时, 7d/30d 按天, all 按最近 12 个月
    trend = []
    if w == "24h":
        rows = cur.execute("SELECT strftime('%Y-%m-%d %H', ts,'unixepoch','localtime') k, "
                           "COUNT(*) c FROM play_events WHERE ts>=? GROUP BY k",
                           (now - 86400,)).fetchall()
        m = {r["k"]: r["c"] for r in rows}
        base = datetime.datetime.now().replace(minute=0, second=0, microsecond=0)
        for i in range(23, -1, -1):
            d = base - datetime.timedelta(hours=i)
            trend.append({"label": d.strftime("%H:00"),
                          "plays": m.get(d.strftime("%Y-%m-%d %H"), 0)})
    elif w in ("7d", "30d"):
        days = 7 if w == "7d" else 30
        rows = cur.execute("SELECT strftime('%Y-%m-%d', ts,'unixepoch','localtime') k, "
                           "COUNT(*) c FROM play_events WHERE ts>=? GROUP BY k",
                           (now - days * 86400,)).fetchall()
        m = {r["k"]: r["c"] for r in rows}
        base = datetime.date.today()
        for i in range(days - 1, -1, -1):
            d = base - datetime.timedelta(days=i)
            trend.append({"label": d.strftime("%m-%d"),
                          "plays": m.get(d.strftime("%Y-%m-%d"), 0)})
    else:
        rows = cur.execute("SELECT strftime('%Y-%m', ts,'unixepoch','localtime') k, "
                           "COUNT(*) c FROM play_events GROUP BY k").fetchall()
        m = {r["k"]: r["c"] for r in rows}
        y, mo = datetime.date.today().year, datetime.date.today().month
        items = []
        for _ in range(12):
            key = f"{y:04d}-{mo:02d}"
            items.append({"label": key, "plays": m.get(key, 0)})
            mo -= 1
            if mo == 0:
                mo, y = 12, y - 1
        trend = list(reversed(items))

    return jsonify({"window": w, "since": since, "ts": int(now),
                    "totals": totals, "songs": songs, "artists": artists,
                    "regions": regions, "trend": trend,
                    "geo_enabled": bool(_geo_searchers)})


@app.route("/api/admin/embeds/clear", methods=["POST"])
@login_required
def admin_embeds_clear():
    db().execute("DELETE FROM embed_sites")
    db().commit()
    return jsonify({"ok": True})


@app.route("/api/admin/embeds/<path:host>", methods=["DELETE"])
@login_required
def admin_embeds_delete(host):
    db().execute("DELETE FROM embed_sites WHERE host=?", (host,))
    db().commit()
    return jsonify({"ok": True})


@app.route("/api/admin/logo-upload", methods=["POST"])
@login_required
def admin_logo_upload():
    f = request.files.get("logo_file")
    kind = request.form.get("kind", "square")  # square 或 wide
    if not f or not f.filename:
        return jsonify({"error": "没有文件"}), 400
    ext = os.path.splitext(f.filename)[1].lower()
    if ext not in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".ico"):
        return jsonify({"error": "只支持常用图片格式"}), 400
    name = f"logo-{kind}-" + secrets.token_hex(6) + ext
    f.save(os.path.join(UPLOAD_DIR, name))
    path = "/uploads/" + name
    if kind == "wide":
        set_setting("logo_wide", path)
        return jsonify({"logo_wide": path})
    else:
        set_setting("logo_square", path)
        return jsonify({"logo_square": path})


@app.route("/api/admin/bg-upload", methods=["POST"])
@login_required
def admin_bg_upload():
    """上传播放器背景图(设置页「上传背景图」用)。"""
    f = request.files.get("bg_file")
    if not f or not f.filename:
        return jsonify({"error": "没有文件"}), 400
    ext = os.path.splitext(f.filename)[1].lower()
    if ext not in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
        return jsonify({"error": "背景图只支持 jpg/png/webp/gif"}), 400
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
        if not isinstance(s, dict):
            continue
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


# ---------------- 本地音乐库一键扫描 ----------------


def _extract_tags(path):
    """提取音频元数据(标题/歌手/专辑) + 内嵌封面。失败返回空。"""
    title = artist = album = ""
    cover_data = None
    if not MutagenFile:
        return title, artist, album, cover_data
    try:
        mf = MutagenFile(path)
        if mf is None:
            return title, artist, album, cover_data
        tags = getattr(mf, "tags", None)
        # 通用尝试: title / artist / album
        def _get(t, *keys):
            for k in keys:
                try:
                    v = t.get(k)
                    if v:
                        if isinstance(v, list):
                            v = v[0]
                        return str(v)
                except Exception:
                    continue
            return ""
        if tags:
            title = _get(tags, "title", "TIT2", "\xa9nam", "©nam", "TITLE")
            artist = _get(tags, "artist", "TPE1", "\xa9ART", "©ART", "ARTIST", "performer")
            album = _get(tags, "album", "TALB", "\xa9alb", "©alb", "ALBUM")
        # 内嵌封面提取
        try:
            if isinstance(mf, MP4):
                covs = getattr(mf, "tags", {}).get("covr", [])
                if covs:
                    cover_data = bytes(covs[0])
            elif isinstance(mf, FLAC):
                pics = getattr(mf, "pictures", [])
                if pics:
                    cover_data = pics[0].data
            else:  # mp3 等 ID3
                id3 = ID3(path)
                apic = id3.getall("APIC")
                if apic:
                    cover_data = apic[0].data
        except Exception:
            cover_data = None
    except Exception:
        pass
    return title, artist, album, cover_data


def _find_lrc(audio_path):
    """在同目录查找同名 .lrc 歌词文件。"""
    base = os.path.splitext(audio_path)[0]
    for ext in (".lrc", ".LRC"):
        if os.path.exists(base + ext):
            try:
                with open(base + ext, encoding="utf-8", errors="ignore") as f:
                    return f.read()
            except Exception:
                pass
    return ""


def _scan_music_dir():
    """递归扫描 MUSIC_DIR, 返回统计。进度写入 DATA_DIR/scan_progress.json。
    注意:后台线程执行, 无 Flask app context, 必须用独立 sqlite 连接而非 db()。"""
    progress_file = os.path.join(DATA_DIR, "scan_progress.json")
    def _set_progress(pct, msg, done=False):
        try:
            with open(progress_file, "w", encoding="utf-8") as f:
                json.dump({"progress": pct, "msg": msg, "done": done,
                           "time": time.time()}, f)
        except Exception:
            pass

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        # 先统计音频文件总数, 用于计算百分比
        audio_files = []
        for root, dirs, files in os.walk(MUSIC_DIR):
            for fn in sorted(files):
                ext = os.path.splitext(fn)[1].lower()
                if ext in AUDIO_EXTS:
                    audio_files.append(os.path.join(root, fn))
        total = len(audio_files)

        added = skipped = failed = 0
        seen = {(r["title"], r["artist"]) for r in
                conn.execute("SELECT title,artist FROM songs").fetchall()}
        mx = conn.execute("SELECT COALESCE(MAX(sort),-1) FROM songs").fetchone()[0]
        cover_dir = os.path.join(UPLOAD_DIR, "covers")
        os.makedirs(cover_dir, exist_ok=True)

        _set_progress(0, f"开始扫描，共发现 {total} 个音频文件", False)

        for idx, full in enumerate(audio_files):
            fn = os.path.basename(full)
            rel = os.path.relpath(full, MUSIC_DIR).replace(os.sep, "/")
            try:
                title, artist, album, cover_data = _extract_tags(full)
                if not title:
                    title = os.path.splitext(fn)[0]
                if (title, artist) in seen:
                    skipped += 1
                else:
                    seen.add((title, artist))
                    lrc = _find_lrc(full)
                    cover = ""
                    if cover_data:
                        try:
                            cname = "cover-" + secrets.token_hex(6) + ".jpg"
                            with open(os.path.join(cover_dir, cname), "wb") as cf:
                                cf.write(cover_data)
                            cover = "/uploads/covers/" + cname
                        except Exception:
                            cover = ""
                    mx += 1
                    conn.execute(
                        "INSERT INTO songs(title,artist,album,url,lrc,cover,sort) "
                        "VALUES(?,?,?,?,?,?,?)",
                        (title, artist, album, "/music/" + rel, lrc, cover, mx))
                    added += 1
            except Exception:
                failed += 1
            pct = int((idx + 1) / total * 100) if total else 100
            _set_progress(pct, f"已处理 {idx + 1}/{total} · {fn}", False)

        conn.commit()
        _set_progress(100, f"扫描完成：新增 {added}，跳过 {skipped}，失败 {failed}", True)
        return {"added": added, "skipped": skipped, "failed": failed,
                "total": total, "music_dir": MUSIC_DIR}
    finally:
        conn.close()


@app.route("/api/admin/scan", methods=["POST"])
@login_required
def admin_scan():
    if not MUSIC_DIR or not os.path.isdir(MUSIC_DIR):
        return jsonify({"error": "未配置音乐库目录(MUSIC_DIR),或目录不存在"}), 400
    # 避免重复扫描
    progress_file = os.path.join(DATA_DIR, "scan_progress.json")
    if os.path.exists(progress_file):
        try:
            st = json.load(open(progress_file, encoding="utf-8"))
            if not st.get("done", True):
                return jsonify({"error": "已有扫描任务进行中"}), 409
        except Exception:
            pass
    # 后台线程执行, 立即返回
    t = threading.Thread(target=_scan_music_dir, daemon=True)
    t.start()
    return jsonify({"ok": True, "started": True})


@app.route("/api/admin/scan/progress")
@login_required
def admin_scan_progress():
    progress_file = os.path.join(DATA_DIR, "scan_progress.json")
    if not os.path.exists(progress_file):
        return jsonify({"progress": 0, "msg": "尚未扫描", "done": True})
    try:
        st = json.load(open(progress_file, encoding="utf-8"))
        return jsonify(st)
    except Exception:
        return jsonify({"progress": 0, "msg": "读取进度失败", "done": True})


@app.route("/api/admin/scan/status")
@login_required
def admin_scan_status():
    return jsonify({"music_dir": MUSIC_DIR,
                    "configured": bool(MUSIC_DIR and os.path.isdir(MUSIC_DIR))})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))

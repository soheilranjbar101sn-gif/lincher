#!/usr/bin/env python3
"""OTT Roleplay - player panel + admin panel. Python 3.10+, no third-party packages."""
import base64, getpass, hashlib, hmac, json, os, re, secrets, socket, sqlite3, struct, sys, threading, time
import urllib.error, urllib.parse, urllib.request
from contextlib import contextmanager
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.environ.get("OTT_CONFIG", os.path.join(BASE, "config.json"))
DEFAULTS = {"bind": "127.0.0.1", "port": 8080, "database": "ott.db", "insecure_http": False,
            "trust_proxy": False, "providers": {}, "myket": {}}
CFG = dict(DEFAULTS)
SESSION_TTL = {"player": 7 * 86400, "admin": 2 * 3600}
NAME_RE = re.compile(r"^[A-Za-z0-9_]{3,16}$")
HOST_RE = re.compile(r"^[A-Za-z0-9.\-]{1,100}(:\d{1,5})?$")
IDENT_RE = re.compile(r"^[A-Za-z0-9\-]{1,64}$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL COLLATE NOCASE,
  pw TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'player', coins INTEGER NOT NULL DEFAULT 0 CHECK(coins>=0),
  banned INTEGER NOT NULL DEFAULT 0, totp TEXT, totp_last INTEGER NOT NULL DEFAULT 0, created INTEGER);
CREATE TABLE IF NOT EXISTS sessions(hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, csrf TEXT NOT NULL, expires INTEGER);
CREATE TABLE IF NOT EXISTS servers(id INTEGER PRIMARY KEY, name TEXT NOT NULL, address TEXT NOT NULL,
  provider TEXT NOT NULL DEFAULT '', remote_id TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
  price INTEGER NOT NULL CHECK(price>=0), command TEXT NOT NULL DEFAULT '', server_id INTEGER, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, user_id INTEGER, item_id INTEGER, title TEXT, price INTEGER,
  status TEXT, created INTEGER);
CREATE TABLE IF NOT EXISTS sections(id INTEGER PRIMARY KEY, name TEXT NOT NULL, icon TEXT NOT NULL DEFAULT '🎮',
  description TEXT NOT NULL DEFAULT '', address TEXT NOT NULL, announcement TEXT NOT NULL DEFAULT '',
  position INTEGER NOT NULL DEFAULT 0, enabled INTEGER NOT NULL DEFAULT 1, maintenance INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS ledger(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, delta INTEGER NOT NULL,
  reason TEXT NOT NULL, ref TEXT UNIQUE, at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, user_id INTEGER, text TEXT NOT NULL, at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, at INTEGER, who TEXT, ip TEXT, action TEXT);
"""
SETTINGS = {"server_name": "OTT Roleplay", "server_address": "", "mc_version": "1.21.1",
            "announcement": "", "voice_host": "", "voice_port": ""}


class Fail(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


@contextmanager
def db(write=False):
    con = sqlite3.connect(CFG["database"], timeout=10, isolation_level=None)
    con.row_factory = sqlite3.Row
    try:
        con.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield con
        con.execute("COMMIT")
    except BaseException:
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise
    finally:
        con.close()


def load_config():
    CFG.clear(); CFG.update(DEFAULTS)
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, encoding="utf-8") as f:
            CFG.update(json.load(f))
    if not os.path.isabs(CFG["database"]):
        CFG["database"] = os.path.join(BASE, CFG["database"])
    con = sqlite3.connect(CFG["database"])
    con.executescript(SCHEMA)
    if "image" not in [r[1] for r in con.execute("PRAGMA table_info(items)")]:
        con.execute("ALTER TABLE items ADD COLUMN image TEXT NOT NULL DEFAULT ''")
    con.commit(); con.close()
    os.chmod(CFG["database"], 0o600)


# ---------- crypto ----------
def hash_pw(pw, salt=None):
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return salt.hex() + "$" + dk.hex()


def check_pw(pw, stored):
    return hmac.compare_digest(hash_pw(pw, bytes.fromhex(stored.split("$")[0])), stored)


DUMMY_HASH = hash_pw("dummy-password")


def totp_at(secret, counter):
    mac = hmac.new(base64.b32decode(secret), struct.pack(">Q", counter), hashlib.sha1).digest()
    off = mac[-1] & 15
    return "%06d" % ((struct.unpack(">I", mac[off:off + 4])[0] & 0x7FFFFFFF) % 1_000_000)


# ---------- rate limit ----------
_hits, _lock = {}, threading.Lock()


def limit(key, count, window):
    now = time.time()
    with _lock:
        if len(_hits) > 10000:
            for k in [k for k, v in _hits.items() if not v or v[-1] < now - 900]:
                del _hits[k]
        q = [t for t in _hits.get(key, []) if t > now - window]
        if len(q) >= count:
            raise Fail(429, "تعداد تلاش‌ها زیاد است؛ چند دقیقه صبر کنید")
        q.append(now)
        _hits[key] = q


# ---------- input ----------
def text(body, key, maximum=200, required=True):
    v = body.get(key, "")
    if not isinstance(v, str):
        raise Fail(400, "ورودی نامعتبر: " + key)
    v = v.strip()
    if (required and not v) or len(v) > maximum or any(ord(c) < 32 and c != "\n" for c in v):
        raise Fail(400, "ورودی نامعتبر: " + key)
    return v


def number(body, key, low=0, high=1_000_000_000):
    v = body.get(key)
    if isinstance(v, bool) or not isinstance(v, int) or not low <= v <= high:
        raise Fail(400, "عدد نامعتبر: " + key)
    return v


# ---------- Minecraft ping ----------
def _varint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _read_varint(f):
    n = 0
    for i in range(5):
        b = f.read(1)
        if not b:
            raise OSError("closed")
        n |= (b[0] & 0x7F) << (7 * i)
        if not b[0] & 0x80:
            return n
    raise OSError("bad varint")


_pings = {}


def ping(address):
    cached = _pings.get(address)
    if cached and cached[0] > time.time() - 15:
        return cached[1]
    host, _, port = address.partition(":")
    port = int(port or 25565)
    result = {"online": False}
    try:
        with socket.create_connection((host, port), timeout=3) as s:
            h = host.encode()
            packet = b"\x00" + _varint(767) + _varint(len(h)) + h + struct.pack(">H", port) + b"\x01"
            s.sendall(_varint(len(packet)) + packet + b"\x01\x00")
            f = s.makefile("rb")
            _read_varint(f); _read_varint(f)
            size = _read_varint(f)
            if size > 200_000:
                raise OSError("too big")
            data = json.loads(f.read(size))
            p = data.get("players", {})
            result = {"online": True, "players": int(p.get("online", 0)), "max": int(p.get("max", 0))}
    except (OSError, ValueError, OverflowError, TypeError, AttributeError):
        pass
    _pings[address] = (time.time(), result)
    return result


# ---------- hosting providers ----------
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None


def provider_call(server, kind, value):
    """kind: 'power' (start/stop/restart) or 'command'. URLs and tokens come only from config.json."""
    p = CFG["providers"].get(server["provider"])
    if not p:
        raise Fail(400, "برای این سرور API تنظیم نشده است")
    base = p["url"].rstrip("/")
    if p.get("type") == "pterodactyl":
        rid = server["remote_id"]
        if not IDENT_RE.match(rid):
            raise Fail(400, "شناسه سرور نامعتبر است")
        url = f"{base}/api/client/servers/{rid}/{kind}"
        payload = {"signal": value} if kind == "power" else {"command": value}
    elif p.get("type") == "falix":  # url = https://client.falixnodes.net/api/v2
        rid = server["remote_id"]
        if not IDENT_RE.match(rid):
            raise Fail(400, "شناسه سرور نامعتبر است")
        url = f"{base}/servers/{rid}/" + ("power" if kind == "power" else "commands")
        payload = {"signal": value} if kind == "power" else {"command": value}
    else:  # webhook
        url, payload = base, {"server": server["remote_id"], "type": kind, "value": value}
    req = urllib.request.Request(url, json.dumps(payload).encode(), method="POST", headers={
        "Authorization": "Bearer " + p["token"], "Content-Type": "application/json",
        "Accept": "application/json", "User-Agent": "OTT-Panel/1"})
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=8):
            pass
    except urllib.error.HTTPError as e:
        if e.code == 403 and b"verification_required" in e.read(4096):
            raise Fail(502, "Falix تأیید می‌خواهد؛ این بار از سایت خود Falix روشن کنید")
        raise Fail(502, f"هاست درخواست را رد کرد (کد {e.code})")
    except (urllib.error.URLError, OSError):
        raise Fail(502, "هاست به درخواست پاسخ درست نداد")


# ---------- handlers ----------
ROUTES = []


def route(method, pattern, role=None):
    def wrap(fn):
        ROUTES.append((method, re.compile("^" + pattern + "$"), role, fn))
        return fn
    return wrap


def audit(con, req, who, action):
    con.execute("INSERT INTO audit(at,who,ip,action) VALUES(?,?,?,?)", (int(time.time()), who, req.ip, action[:200]))


def ledger(con, user_id, delta, reason, ref=None):
    con.execute("INSERT INTO ledger(user_id,delta,reason,ref,at) VALUES(?,?,?,?,?)",
                (user_id, delta, reason, ref, int(time.time())))


def settings(con):
    out = dict(SETTINGS)
    out.update({r["key"]: r["value"] for r in con.execute("SELECT * FROM settings")})
    return out


def open_session(con, req, user):
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
    ttl = SESSION_TTL[user["role"]]
    con.execute("DELETE FROM sessions WHERE expires<?", (int(time.time()),))
    con.execute("INSERT INTO sessions VALUES(?,?,?,?)",
                (hashlib.sha256(token.encode()).hexdigest(), user["id"], csrf, int(time.time()) + ttl))
    secure = "" if CFG["insecure_http"] else "; Secure"
    req.cookie = f"ott={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={ttl}{secure}"
    return {"csrf": csrf, "role": user["role"], "name": user["name"], "coins": user["coins"]}


@route("POST", "/api/register")
def register(req, body):
    limit(("reg", req.ip), 5, 3600)
    name, pw = text(body, "name", 16), body.get("password")
    if not NAME_RE.match(name):
        raise Fail(400, "نام باید ۳ تا ۱۶ حرف انگلیسی، عدد یا _ باشد")
    if not isinstance(pw, str) or not 8 <= len(pw) <= 128:
        raise Fail(400, "رمز باید حداقل ۸ کاراکتر باشد")
    stored = hash_pw(pw)
    with db(True) as con:
        try:
            con.execute("INSERT INTO users(name,pw,created) VALUES(?,?,?)", (name, stored, int(time.time())))
        except sqlite3.IntegrityError:
            raise Fail(409, "این نام قبلاً ثبت شده است")
        return open_session(con, req, con.execute("SELECT * FROM users WHERE name=?", (name,)).fetchone())


@route("POST", "/api/login")
def login(req, body):
    name, pw, code = text(body, "name", 16), body.get("password"), body.get("code", "")
    if not isinstance(pw, str) or len(pw) > 128 or not isinstance(code, str):
        raise Fail(400, "ورودی نامعتبر")
    limit(("login-ip", req.ip), 10, 600)
    limit(("login-user", req.ip, name.lower()), 5, 600)
    with db() as con:
        user = con.execute("SELECT * FROM users WHERE name=?", (name,)).fetchone()
    ok = check_pw(pw, user["pw"] if user else DUMMY_HASH) and user is not None and not user["banned"]
    with db(True) as con:
        counter = 0
        if ok and user["role"] == "admin":
            last = con.execute("SELECT totp_last FROM users WHERE id=?", (user["id"],)).fetchone()[0]
            now = int(time.time()) // 30
            counter = next((c for c in (now - 1, now, now + 1)
                            if c > last and hmac.compare_digest(totp_at(user["totp"], c).encode(), code.encode())), 0)
            ok = counter > 0
        if ok:
            if counter:
                con.execute("UPDATE users SET totp_last=? WHERE id=?", (counter, user["id"]))
                audit(con, req, user["name"], "login")
            return open_session(con, req, user)
        audit(con, req, name, "login failed")
    raise Fail(401, "نام، رمز یا کد دومرحله‌ای اشتباه است")


@route("POST", "/api/logout", "any")
def logout(req, body):
    with db(True) as con:
        con.execute("DELETE FROM sessions WHERE hash=?", (req.session["hash"],))
    req.cookie = "ott=; Path=/; Max-Age=0"
    return {}


@route("GET", "/api/me", "any")
def me(req, body):
    u = req.user
    return {"csrf": req.session["csrf"], "role": u["role"], "name": u["name"], "coins": u["coins"]}


@route("GET", "/api/public/config")
def public_config(req, body):
    with db() as con:
        return settings(con)


@route("GET", "/api/public/servers")
def public_servers(req, body):
    limit(("status", req.ip), 60, 60)
    with db() as con:
        rows = [dict(r) for r in con.execute("SELECT id,name,address FROM servers")]
    return [{**r, **ping(r["address"])} for r in rows[:20]]


@route("GET", "/api/shop", "any")
def shop(req, body):
    with db() as con:
        return {"items": [dict(r) for r in con.execute("SELECT id,title,description,price,image FROM items WHERE active=1")],
                "notes": [dict(r) for r in con.execute(
                    "SELECT text,at FROM notes WHERE user_id IS NULL OR user_id=? ORDER BY id DESC LIMIT 20",
                    (req.user["id"],))],
                "orders": [dict(r) for r in con.execute(
                    "SELECT id,title,price,status,created FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 50",
                    (req.user["id"],))],
                "history": [dict(r) for r in con.execute(
                    "SELECT delta,reason,at FROM ledger WHERE user_id=? ORDER BY id DESC LIMIT 50", (req.user["id"],))],
                "myket": sorted(CFG["myket"].get("products", {}))}


@route("POST", r"/api/shop/(\d{1,9})/buy", "player")
def buy(req, body, item_id):
    limit(("buy", req.user["id"]), 10, 60)
    with db(True) as con:
        item = con.execute("SELECT * FROM items WHERE id=? AND active=1", (item_id,)).fetchone()
        if not item:
            raise Fail(404, "آیتم پیدا نشد")
        if con.execute("UPDATE users SET coins=coins-? WHERE id=? AND coins>=?",
                       (item["price"], req.user["id"], item["price"])).rowcount != 1:
            raise Fail(400, "سکه کافی نیست")
        oid = con.execute("INSERT INTO orders(user_id,item_id,title,price,status,created) VALUES(?,?,?,?,?,?)",
                          (req.user["id"], item["id"], item["title"], item["price"], "pending", int(time.time()))).lastrowid
        server = con.execute("SELECT * FROM servers WHERE id=?", (item["server_id"],)).fetchone()
        ledger(con, req.user["id"], -item["price"], f"خرید {item['title']} (سفارش {oid})")
        audit(con, req, req.user["name"], f"buy item {item['id']} order {oid}")
    status = "pending"
    if item["command"] and server and NAME_RE.match(req.user["name"]):
        try:
            provider_call(server, "command", item["command"].replace("{player}", req.user["name"]))
            status = "sent"  # the host accepted the command; it cannot confirm the in-game result
            with db(True) as con:
                con.execute("UPDATE orders SET status=? WHERE id=?", (status, oid))
        except Fail:
            pass  # stays pending so the admin can deliver or refund
    return {"order": oid, "status": status}


@route("GET", "/api/admin/data", "admin")
def admin_data(req, body):
    with db() as con:
        q = lambda sql: [dict(r) for r in con.execute(sql)]
        return {"settings": settings(con), "providers": sorted(CFG["providers"]),
                "servers": q("SELECT * FROM servers"), "items": q("SELECT * FROM items"),
                "users": q("SELECT id,name,coins,banned FROM users WHERE role='player' ORDER BY id DESC LIMIT 500"),
                "orders": q("SELECT o.*,u.name FROM orders o JOIN users u ON u.id=o.user_id ORDER BY o.id DESC LIMIT 200")}


def admin_write(req, action, sql, args):
    with db(True) as con:
        cur = con.execute(sql, args)
        if cur.rowcount == 0:
            raise Fail(404, "پیدا نشد")
        audit(con, req, req.user["name"], action)
        return {"id": cur.lastrowid}


@route("POST", "/api/admin/settings", "admin")
def save_settings(req, body):
    values = {k: text(body, k, 500, required=False) for k in SETTINGS if k in body}
    if values.get("server_address") and not HOST_RE.match(values["server_address"]):
        raise Fail(400, "آدرس سرور نامعتبر است")
    with db(True) as con:
        con.executemany("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        list(values.items()))
        audit(con, req, req.user["name"], "settings")
    return {}


@route("POST", "/api/admin/servers", "admin")
def add_server(req, body):
    name, address = text(body, "name", 60), text(body, "address", 110)
    provider, rid = text(body, "provider", 60, False), text(body, "remote_id", 64, False)
    host, _, port = address.partition(":")
    if not HOST_RE.match(address) or not 0 < int(port or 25565) < 65536:
        raise Fail(400, "آدرس سرور نامعتبر است")
    if (provider and provider not in CFG["providers"]) or (rid and not IDENT_RE.match(rid)):
        raise Fail(400, "تنظیم API نامعتبر است")
    return admin_write(req, "add server " + name, "INSERT INTO servers(name,address,provider,remote_id) VALUES(?,?,?,?)",
                       (name, address, provider, rid))


@route("POST", r"/api/admin/servers/(\d{1,9})/delete", "admin")
def del_server(req, body, sid):
    return admin_write(req, "delete server " + sid, "DELETE FROM servers WHERE id=?", (sid,))


@route("POST", r"/api/admin/servers/(\d{1,9})/power", "admin")
def power(req, body, sid):
    action = text(body, "action", 10)
    if action not in ("start", "stop", "restart"):
        raise Fail(400, "دستور نامعتبر")
    with db(True) as con:
        server = con.execute("SELECT * FROM servers WHERE id=?", (sid,)).fetchone()
        if not server:
            raise Fail(404, "پیدا نشد")
        audit(con, req, req.user["name"], f"{action} server {sid}")
    provider_call(server, "power", action)
    return {}


@route("POST", "/api/admin/items", "admin")
def add_item(req, body):
    sid = number(body, "server_id") if body.get("server_id") else None
    command = text(body, "command", 200, False)
    if "\n" in command:
        raise Fail(400, "دستور باید یک خط باشد")
    image = text(body, "image", 28000, False)
    if image and not re.fullmatch(r"data:image/jpeg;base64,[A-Za-z0-9+/]+={0,2}", image):
        raise Fail(400, "تصویر نامعتبر است")
    return admin_write(req, "add item", "INSERT INTO items(title,description,price,command,server_id,image) VALUES(?,?,?,?,?,?)",
                       (text(body, "title", 60), text(body, "description", 300, False), number(body, "price"), command,
                        sid, image))


@route("POST", r"/api/admin/items/(\d{1,9})/delete", "admin")
def del_item(req, body, iid):
    return admin_write(req, "delete item " + iid, "DELETE FROM items WHERE id=?", (iid,))


@route("POST", r"/api/admin/users/(\d{1,9})/coins", "admin")
def coins(req, body, uid):
    delta = number(body, "delta", -1_000_000_000, 1_000_000_000)
    with db(True) as con:
        if not con.execute("UPDATE users SET coins=coins+? WHERE id=? AND role='player' AND coins+?>=0",
                           (delta, uid, delta)).rowcount:
            raise Fail(404, "پلیر پیدا نشد یا موجودی منفی می‌شود")
        ledger(con, uid, delta, "تغییر توسط مدیر")
        audit(con, req, req.user["name"], f"coins {delta} user {uid}")
    return {}


@route("POST", r"/api/admin/users/(\d{1,9})/ban", "admin")
def ban(req, body, uid):
    value = number(body, "banned", 0, 1)
    with db(True) as con:
        if not con.execute("UPDATE users SET banned=? WHERE id=? AND role='player'", (value, uid)).rowcount:
            raise Fail(404, "پیدا نشد")
        con.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
        audit(con, req, req.user["name"], f"ban={value} user {uid}")
    return {}


@route("POST", r"/api/admin/orders/(\d{1,9})/(deliver|refund)", "admin")
def order_action(req, body, oid, action):
    with db(True) as con:
        o = con.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
        if not o or o["status"] in ("delivered", "refunded") and not (action == "refund" and o["status"] == "delivered"):
            raise Fail(400, "این سفارش قابل تغییر نیست")
        if action == "refund":
            con.execute("UPDATE users SET coins=coins+? WHERE id=?", (o["price"], o["user_id"]))
            ledger(con, o["user_id"], o["price"], f"برگشت سفارش {oid}")
        con.execute("UPDATE orders SET status=? WHERE id=?",
                    ("refunded" if action == "refund" else "delivered", oid))
        con.execute("INSERT INTO notes(user_id,text,at) VALUES(?,?,?)", (o["user_id"], "سفارش «{}» {}".format(
            o["title"], "برگشت خورد و سکه‌اش برگشت" if action == "refund" else "تحویل شد"), int(time.time())))
        audit(con, req, req.user["name"], f"{action} order {oid}")
    return {}


SKU_RE = re.compile(r"^[A-Za-z0-9._\-]{1,100}$")


@route("GET", "/api/public/sections")
def public_sections(req, body):
    limit(("sections", req.ip), 60, 60)
    with db() as con:
        rows = [dict(r) for r in con.execute(
            "SELECT id,name,icon,description,address,announcement,maintenance FROM sections "
            "WHERE enabled=1 ORDER BY position,id LIMIT 20")]
    return [{**r, **({"online": False} if r["maintenance"] else ping(r["address"]))} for r in rows]


@route("GET", "/api/admin/sections", "admin")
def all_sections(req, body):
    with db() as con:
        return [dict(r) for r in con.execute("SELECT * FROM sections ORDER BY position,id")]


@route("POST", "/api/admin/sections", "admin")
def save_section(req, body):
    address = text(body, "address", 110)
    if not HOST_RE.match(address) or not 0 < int(address.partition(":")[2] or 25565) < 65536:
        raise Fail(400, "آدرس نامعتبر است")
    values = (text(body, "name", 40), text(body, "icon", 8, False) or "🎮", text(body, "description", 200, False),
              address, text(body, "announcement", 200, False), number(body, "position", 0, 999),
              number(body, "enabled", 0, 1), number(body, "maintenance", 0, 1))
    if body.get("id"):
        return admin_write(req, "edit section", "UPDATE sections SET name=?,icon=?,description=?,address=?,"
                           "announcement=?,position=?,enabled=?,maintenance=? WHERE id=?",
                           values + (number(body, "id"),))
    return admin_write(req, "add section", "INSERT INTO sections(name,icon,description,address,announcement,"
                       "position,enabled,maintenance) VALUES(?,?,?,?,?,?,?,?)", values)


@route("POST", r"/api/admin/sections/(\d{1,9})/delete", "admin")
def del_section(req, body, sid):
    return admin_write(req, "delete section " + sid, "DELETE FROM sections WHERE id=?", (sid,))


@route("GET", "/api/admin/stats", "admin")
def stats(req, body):
    with db() as con:
        one = lambda sql, *a: con.execute(sql, a).fetchone()[0]
        servers = [r["address"] for r in con.execute("SELECT address FROM servers LIMIT 20")]
        out = {"users": one("SELECT COUNT(*) FROM users WHERE role='player'"),
               "logged_in": one("SELECT COUNT(DISTINCT user_id) FROM sessions WHERE expires>?", int(time.time())),
               "servers": len(servers),
               "purchases": one("SELECT COUNT(*) FROM orders WHERE status!='refunded'"),
               "coins_spent": one("SELECT COALESCE(SUM(price),0) FROM orders WHERE status!='refunded'"),
               "pending": one("SELECT COUNT(*) FROM orders WHERE status='pending'")}
    out["running"] = sum(ping(a)["online"] for a in servers)
    return out


@route("POST", "/api/admin/users", "admin")
def add_user(req, body):
    name, pw = text(body, "name", 16), body.get("password")
    if not NAME_RE.match(name) or not isinstance(pw, str) or not 8 <= len(pw) <= 128:
        raise Fail(400, "نام ۳ تا ۱۶ حرف انگلیسی و رمز حداقل ۸ کاراکتر")
    stored = hash_pw(pw)
    with db(True) as con:
        try:
            con.execute("INSERT INTO users(name,pw,created) VALUES(?,?,?)", (name, stored, int(time.time())))
        except sqlite3.IntegrityError:
            raise Fail(409, "این نام قبلاً ثبت شده است")
        audit(con, req, req.user["name"], "create user " + name)
    return {}


@route("POST", "/api/password", "player")
def change_password(req, body):
    limit(("pw", req.user["id"]), 5, 600)
    old, new = body.get("old"), body.get("new")
    if not isinstance(old, str) or len(old) > 128 or not isinstance(new, str) or not 8 <= len(new) <= 128:
        raise Fail(400, "رمز جدید باید ۸ تا ۱۲۸ کاراکتر باشد")
    if not check_pw(old, req.user["pw"]):
        raise Fail(400, "رمز فعلی اشتباه است")
    stored = hash_pw(new)
    with db(True) as con:
        con.execute("UPDATE users SET pw=? WHERE id=?", (stored, req.user["id"]))
        con.execute("DELETE FROM sessions WHERE user_id=? AND hash!=?", (req.user["id"], req.session["hash"]))
        audit(con, req, req.user["name"], "password changed")
    return {}


@route("GET", "/api/admin/logs", "admin")
def logs(req, body):
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(req.path).query)
    search = q.get("q", [""])[0][:60]
    page = q.get("page", ["0"])[0]
    page = int(page) if page.isdigit() and len(page) < 6 else 0
    like = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    with db() as con:
        rows = [dict(r) for r in con.execute(
            "SELECT * FROM audit WHERE who||' '||ip||' '||action LIKE ? ESCAPE '\\' ORDER BY id DESC LIMIT 51 OFFSET ?",
            (like, page * 50))]
    return {"rows": rows[:50], "more": len(rows) > 50}


def myket_lookup(sku, token):
    m = CFG["myket"]
    # https://myket.ir/kb/en/pages/verification-of-in-app-purchases-on-the-server
    url = "{}/api/applications/{}/purchases/products/{}/tokens/{}".format(
        m.get("url", "https://developer.myket.ir"), m["package"], sku, urllib.parse.quote(token, safe=""))
    request = urllib.request.Request(url, headers={"X-Access-Token": m["token"], "Accept": "application/json"})
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=8) as r:
            return json.loads(r.read(65536))
    except (urllib.error.URLError, OSError, ValueError):
        raise Fail(502, "تأیید پرداخت از مایکت ممکن نشد")


@route("POST", "/api/myket/verify", "player")
def myket_verify(req, body):
    limit(("myket", req.user["id"]), 10, 60)
    sku, token = text(body, "sku", 100), text(body, "token", 500)
    coins = CFG["myket"].get("products", {}).get(sku)
    if not SKU_RE.match(sku) or not isinstance(coins, int) or coins <= 0 or token in (".", ".."):
        raise Fail(400, "محصول نامعتبر است")
    data = myket_lookup(sku, token)
    # developerPayload must be the buyer's account name, so a stolen token is useless to others
    if (not isinstance(data, dict) or type(data.get("purchaseState")) is not int or data["purchaseState"] != 0
            or str(data.get("developerPayload", "")).lower() != req.user["name"].lower()):
        raise Fail(400, "این خرید تأیید نشد")
    ref = "myket:" + hashlib.sha256(token.encode()).hexdigest()
    with db(True) as con:
        try:
            ledger(con, req.user["id"], coins, "خرید مایکت " + sku, ref)
        except sqlite3.IntegrityError:
            raise Fail(409, "این خرید قبلاً ثبت شده است")
        con.execute("UPDATE users SET coins=coins+? WHERE id=?", (coins, req.user["id"]))
        audit(con, req, req.user["name"], f"myket {sku} +{coins}")
    return {"added": coins}


@route("POST", "/api/admin/notify", "admin")
def notify(req, body):
    return admin_write(req, "notify all", "INSERT INTO notes(user_id,text,at) VALUES(NULL,?,?)",
                       (text(body, "text", 300), int(time.time())))


@route("POST", r"/api/admin/users/(\d{1,9})/password", "admin")
def reset_password(req, body, uid):
    new = body.get("new")
    if not isinstance(new, str) or not 8 <= len(new) <= 128:
        raise Fail(400, "رمز باید ۸ تا ۱۲۸ کاراکتر باشد")
    stored = hash_pw(new)
    with db(True) as con:
        if not con.execute("UPDATE users SET pw=? WHERE id=? AND role='player'", (stored, uid)).rowcount:
            raise Fail(404, "پیدا نشد")
        con.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
        audit(con, req, req.user["name"], "reset password user " + uid)
    return {}


@route("POST", r"/api/admin/servers/(\d{1,9})/command", "admin")
def console_command(req, body, sid):
    command = text(body, "command", 200)
    if "\n" in command:
        raise Fail(400, "دستور باید یک خط باشد")
    with db(True) as con:
        server = con.execute("SELECT * FROM servers WHERE id=?", (sid,)).fetchone()
        if not server:
            raise Fail(404, "پیدا نشد")
        audit(con, req, req.user["name"], f"command server {sid}: {command}")
    provider_call(server, "command", command)
    return {}


@route("GET", "/api/admin/logs/export", "admin")
def export_logs(req, body):
    def cell(v):
        s = str(v)
        if s[:1] in ("=", "+", "-", "@", "\t", "\r"):
            s = "'" + s  # spreadsheet programs must not run it as a formula
        return '"' + s.replace('"', '""') + '"'
    with db() as con:
        rows = con.execute("SELECT at,who,ip,action FROM audit ORDER BY id DESC LIMIT 5000").fetchall()
    lines = ["time,who,ip,action"] + [",".join(cell(v) for v in (
        time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(r["at"])), r["who"], r["ip"], r["action"])) for r in rows]
    return {"csv": "\n".join(lines)}


# ---------- HTTP ----------
STATIC = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css")}


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version, timeout = "OTT", "", 20

    def reply(self, status, data, ctype="application/json"):
        self.send_response(status)
        for k, v in (("Content-Type", ctype + "; charset=utf-8"), ("Content-Length", str(len(data))),
                     ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                     ("Cache-Control", "no-store"),
                     ("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")):
            self.send_header(k, v)
        if not CFG["insecure_http"]:
            self.send_header("Strict-Transport-Security", "max-age=31536000")
        if self.cookie:
            self.send_header("Set-Cookie", self.cookie)
        self.end_headers()
        self.wfile.write(data)

    def handle_request(self, method):
        self.cookie, self.session, self.user = None, None, None
        self.ip = self.client_address[0]
        if CFG["trust_proxy"]:  # only enable when the port is reachable solely through your proxy
            fwd = self.headers.get("CF-Connecting-IP") or self.headers.get("X-Forwarded-For", "").split(",")[-1]
            self.ip = fwd.strip()[:45] or self.ip
        path = urllib.parse.urlsplit(self.path).path
        try:
            if method == "GET" and path in STATIC:
                name, ctype = STATIC[path]
                with open(os.path.join(BASE, "static", name), "rb") as f:
                    return self.reply(200, f.read(), ctype)
            for m, pattern, role, fn in ROUTES:
                match = pattern.match(path)
                if m != method or not match:
                    continue
                if role:
                    self.authenticate(role, method)
                body = self.read_body() if method == "POST" else {}
                return self.reply(200, json.dumps(fn(self, body, *match.groups()), ensure_ascii=False).encode())
            raise Fail(404, "پیدا نشد")
        except Fail as e:
            self.reply(e.status, json.dumps({"error": e.message}, ensure_ascii=False).encode())
        except Exception as e:
            print("error:", type(e).__name__, e, file=sys.stderr)
            self.reply(500, b'{"error":"server error"}')

    def authenticate(self, role, method):
        jar = SimpleCookie(self.headers.get("Cookie", ""))
        token = jar["ott"].value if "ott" in jar else ""
        h = hashlib.sha256(token.encode()).hexdigest()
        with db() as con:
            s = con.execute("SELECT * FROM sessions WHERE hash=? AND expires>?", (h, int(time.time()))).fetchone()
            u = s and con.execute("SELECT * FROM users WHERE id=? AND banned=0", (s["user_id"],)).fetchone()
        if not u:
            raise Fail(401, "وارد حساب شوید")
        if role != "any" and u["role"] != role:
            raise Fail(403, "دسترسی ندارید")
        if method == "POST" and not hmac.compare_digest(self.headers.get("X-CSRF", "").encode(), s["csrf"].encode()):
            raise Fail(403, "درخواست نامعتبر (CSRF)")
        self.session, self.user = s, u

    def read_body(self):
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            raise Fail(415, "JSON لازم است")
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 <= size <= 32768:
                raise Fail(413, "درخواست بزرگ است")
            body = json.loads(self.rfile.read(size) or b"{}")
        except (ValueError, RecursionError):
            raise Fail(400, "JSON خراب است")
        if not isinstance(body, dict):
            raise Fail(400, "JSON خراب است")
        return body

    def do_GET(self):
        self.handle_request("GET")

    def do_POST(self):
        self.handle_request("POST")


def create_admin(name, password):
    if not NAME_RE.match(name) or len(password) < 12:
        raise SystemExit("نام ۳ تا ۱۶ حرف انگلیسی و رمز حداقل ۱۲ کاراکتر")
    secret = base64.b32encode(secrets.token_bytes(20)).decode()
    with db(True) as con:
        con.execute("INSERT INTO users(name,pw,role,totp,created) VALUES(?,?, 'admin',?,?)",
                    (name, hash_pw(password), secret, int(time.time())))
    return secret


def list_servers(name):
    p = CFG["providers"].get(name)
    if not p or p.get("type") != "falix":
        raise SystemExit("یک provider از نوع falix در config.json لازم است")
    req = urllib.request.Request(p["url"].rstrip("/") + "/servers", headers={
        "Authorization": "Bearer " + p["token"], "Accept": "application/json", "User-Agent": "OTT-Panel/1"})
    with urllib.request.build_opener(_NoRedirect).open(req, timeout=10) as r:
        print(json.dumps(json.load(r), indent=2, ensure_ascii=False))


def main():
    os.umask(0o077)
    load_config()
    if sys.argv[1:2] == ["create-admin"] and len(sys.argv) == 3:
        secret = create_admin(sys.argv[2], getpass.getpass("Password (12+): "))
        print("این کلید را در Google Authenticator وارد کن (Enter a setup key):", secret)
        return
    if sys.argv[1:2] == ["falix-servers"] and len(sys.argv) == 3:
        return list_servers(sys.argv[2])
    print(f"OTT panel on http://{CFG['bind']}:{CFG['port']}")
    ThreadingHTTPServer((CFG["bind"], CFG["port"]), Handler).serve_forever()


if __name__ == "__main__":
    main()

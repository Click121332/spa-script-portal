"""SPA Script Portal server. Run: python3 server.py   (needs only Python 3.8+)

Accounts are kept in data/portal.db, which git ignores. Passwords are stored
as salted scrypt hashes, never as text.
"""
import hashlib, hmac, json, os, re, secrets, sqlite3, sys, threading, time
import urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import starters

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("PORTAL_DATA", ROOT / "data"))
PORT = int(os.environ.get("PORT", 8080))
SESSION_SECONDS = 12 * 3600
MAX_FAILS, FAIL_WINDOW = 8, 300
NAME = re.compile(r"[A-Za-z0-9_]{3,20}")
ROLES = ("staff", "admin")
SECTIONS = {"flight": "Flight Deck", "cabin": "Cabin Crew", "security": "Security", "ground": "Ground Crew"}
LOCK = threading.RLock()
fails = {}  # username -> times of recent wrong passwords


def hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return salt.hex() + ":" + key.hex()


def password_matches(password, stored):
    salt = bytes.fromhex(stored.split(":")[0])
    return hmac.compare_digest(hash_password(password, salt), stored)


# Checked when a username does not exist, so both cases take the same time.
DUMMY = hash_password(secrets.token_hex(16))


def open_db():
    DATA.mkdir(mode=0o700, exist_ok=True)
    con = sqlite3.connect(DATA / "portal.db", check_same_thread=False, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.executescript("""
      PRAGMA foreign_keys=ON;
      CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY, name TEXT UNIQUE COLLATE NOCASE NOT NULL,
        password TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'staff',
        active INTEGER NOT NULL DEFAULT 1, last_seen INTEGER);
      CREATE TABLE IF NOT EXISTS sessions(
        token TEXT PRIMARY KEY, expires INTEGER NOT NULL,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE);
      CREATE TABLE IF NOT EXISTS scripts(
        id INTEGER PRIMARY KEY, section TEXT NOT NULL, title TEXT NOT NULL,
        text TEXT NOT NULL, position INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS shared(id INTEGER PRIMARY KEY CHECK(id=1), flight TEXT NOT NULL);
    """)
    # Older copies of the database don't have this column yet.
    if "quals" not in [c["name"] for c in con.execute("PRAGMA table_info(users)")]:
        con.execute("ALTER TABLE users ADD COLUMN quals TEXT NOT NULL DEFAULT ''")
    if "phase" not in [c["name"] for c in con.execute("PRAGMA table_info(scripts)")]:
        con.execute("ALTER TABLE scripts ADD COLUMN phase INTEGER")
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name='phases'").fetchone():
        con.executescript("""CREATE TABLE phases(id INTEGER PRIMARY KEY, section TEXT NOT NULL,
                             name TEXT NOT NULL, position INTEGER NOT NULL);""")
        for section, names in starters.PHASES.items():
            for i, name in enumerate(names, 1):
                con.execute("INSERT INTO phases(section,name,position) VALUES(?,?,?)", (section, name, i))
    return con


# ---- weather, from open-meteo.com (free for non-commercial use, no key) ----
weather_cache = {}


def fetch_json(url, **params):
    with urllib.request.urlopen(url + "?" + urllib.parse.urlencode(params), timeout=8) as r:
        return json.loads(r.read(500000))


def weather_for(place, pick):
    key = (place.lower(), pick)
    hit = weather_cache.get(key)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    found = fetch_json("https://geocoding-api.open-meteo.com/v1/search", name=place, count=6).get("results") or []
    if not found:
        return {"options": []}
    spot = found[pick if pick < len(found) else 0]
    data = fetch_json("https://api.open-meteo.com/v1/forecast", latitude=spot["latitude"], longitude=spot["longitude"],
                      current="temperature_2m,weather_code,is_day,wind_speed_10m", timezone="auto")
    now = data["current"]
    result = {"options": [", ".join(dict.fromkeys(filter(None, (f.get("name"), f.get("admin1"), f.get("country"))))) for f in found],
              "pick": found.index(spot), "celsius": now["temperature_2m"], "code": now["weather_code"],
              "day": bool(now["is_day"]), "kmh": now["wind_speed_10m"], "offset": data["utc_offset_seconds"]}
    if len(weather_cache) > 500:
        weather_cache.clear()
    weather_cache[key] = (time.time(), result)
    return result


def sections_for(user):
    """The sections this person may open. Admins may open all of them."""
    if user["role"] == "admin":
        return list(SECTIONS)
    return [s for s in SECTIONS if s in user["quals"].split(",")]


def problem_with_password(p):
    if not isinstance(p, str) or not 4 <= len(p) <= 128:
        return "Use a password of 4 to 128 characters."


def first_admin(con):
    if con.execute("SELECT 1 FROM users WHERE role='admin'").fetchone():
        return
    name = os.environ.get("PORTAL_ADMIN", "Andrew")
    # Starter password. This repo is public, so change it in the admin portal
    # before you make the port public.
    password = os.environ.get("PORTAL_ADMIN_PASSWORD", "1234")
    if problem_with_password(password):
        sys.exit(problem_with_password(password))
    con.execute("INSERT INTO users(name,password,role) VALUES(?,?,'admin')", (name, hash_password(password)))
    print(f"Admin account '{name}' is ready. Change its starter password before you share the link.\n")


class Oops(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


class Portal(BaseHTTPRequestHandler):
    server_version, sys_version = "SPA", ""

    def log_message(self, fmt, *args):
        print(self.log_date_time_string(), fmt % args)

    # ---- replies ----
    def reply(self, status, body=b"", kind="text/html; charset=utf-8", **headers):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        for k, v in headers.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()
        self.wfile.write(body)

    def json(self, data, status=200, **headers):
        self.reply(status, json.dumps(data).encode(), "application/json", **headers)

    def cookie(self, token, age):
        secure = "; Secure" if self.headers.get("X-Forwarded-Proto", "").startswith("https") else ""
        return f"spa_session={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={age}{secure}"

    # ---- who is asking ----
    def token(self):
        m = re.search(r"(?:^|;\s*)spa_session=([\w-]+)", self.headers.get("Cookie", ""))
        return hashlib.sha256(m[1].encode()).hexdigest() if m else ""

    def me(self):
        with LOCK:
            return DB.execute(
                "SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id "
                "WHERE s.token=? AND s.expires>? AND u.active=1", (self.token(), time.time())).fetchone()

    def admin(self):
        me = self.me()
        if not me:
            raise Oops(401, "Your sign-in ended. Sign in again.")
        if me["role"] != "admin":
            raise Oops(403, "Only admins can do that.")
        return me

    # ---- pages ----
    def do_GET(self):
        path, me = self.path.split("?")[0], self.me()
        home = "/admin" if me and me["role"] == "admin" else "/home"
        if path == "/api/me":
            if not me:
                return self.json({"error": "Your sign-in ended. Sign in again."}, 401)
            mine = sections_for(me)
            return self.json({"name": me["name"], "role": me["role"],
                              "sections": [{"id": k, "name": v, "open": k in mine} for k, v in SECTIONS.items()]})
        if path == "/api/users":
            try:
                me = self.admin()
            except Oops as e:
                return self.json({"error": e.message}, e.status)
            with LOCK:
                rows = DB.execute("SELECT id,name,role,active,last_seen,quals FROM users ORDER BY role,name").fetchall()
            return self.json({"me": me["id"], "sections": SECTIONS,
                              "users": [{**dict(r), "quals": sections_for(r)} for r in rows]})
        if path.startswith("/api/scripts/") and path[13:] in SECTIONS:
            if not me:
                return self.json({"error": "Your sign-in ended. Sign in again."}, 401)
            if path[13:] not in sections_for(me):
                return self.json({"error": "You aren't qualified for this section."}, 403)
            with LOCK:
                rows = DB.execute("SELECT id,section,phase,title,text FROM scripts WHERE section=? ORDER BY position,id",
                                  (path[13:],)).fetchall()
                phases = DB.execute("SELECT id,name FROM phases WHERE section=? ORDER BY position,id", (path[13:],)).fetchall()
            return self.json({"scripts": [dict(r) for r in rows], "phases": [dict(r) for r in phases]})
        if path in ("/api/weather", "/api/flight", "/api/backup"):
            if not me:
                return self.json({"error": "Your sign-in ended. Sign in again."}, 401)
            return {"/api/weather": self.weather, "/api/flight": self.flight, "/api/backup": self.backup}[path](me)
        # Only the pages named here are ever served, so data/ can't be reached.
        if path in ("/", "/index.html"):
            return self.reply(303, Location=home) if me else self.page("index.html")
        if path in ("/home", "/admin", "/scripts"):
            if not me:
                return self.reply(303, Location="/")
            if path != "/home" and me["role"] != "admin":
                return self.reply(303, Location="/home")
            return self.page(path[1:] + ".html")
        if path.startswith("/section/") and path[9:] in SECTIONS:
            if not me:
                return self.reply(303, Location="/")
            if path[9:] not in sections_for(me):
                return self.reply(303, Location="/home")
            return self.page("section.html")
        self.reply(404, b"Page not found")

    def page(self, name):
        self.reply(200, (ROOT / name).read_bytes())

    # ---- actions ----
    def do_POST(self):
        try:
            # Other websites can't send this header, so they can't act as a signed-in person.
            if self.headers.get("X-Portal") != "1":
                raise Oops(403, "That request did not come from the portal.")
            try:
                size = int(self.headers.get("Content-Length") or 0)
                # A backup file can be large, so only admins may send one that big.
                me = self.me() if self.path == "/api/import" else None
                if not 0 <= size <= (5000000 if me and me["role"] == "admin" else 150000):
                    raise ValueError
                body = json.loads(self.rfile.read(size) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                raise Oops(400, "That request could not be read.")
            action = {"/api/login": self.login, "/api/logout": self.logout, "/api/users/add": self.add,
                      "/api/users/change": self.change, "/api/users/remove": self.remove,
                      "/api/scripts/save": self.save_script, "/api/scripts/move": self.move_script,
                      "/api/scripts/remove": self.remove_script, "/api/scripts/starters": self.add_starters,
                      "/api/phases/save": self.save_phase, "/api/phases/move": self.move_phase,
                      "/api/phases/remove": self.remove_phase, "/api/flight": self.share_flight,
                      "/api/import": self.import_backup}.get(self.path)
            if not action:
                raise Oops(404, "Not found.")
            action(body)
        except Oops as e:
            self.json({"error": e.message}, e.status)

    def login(self, b):
        name, password = b.get("username"), b.get("password")
        if not isinstance(name, str) or not isinstance(password, str) or len(password) > 128:
            raise Oops(401, "That username or password isn't right.")
        name = name.strip()
        key, now = name.lower()[:40], time.time()
        with LOCK:
            for k in [k for k, v in fails.items() if now - v[-1] > FAIL_WINDOW]:
                del fails[k]
            recent = [t for t in fails.get(key, []) if now - t < FAIL_WINDOW]
            if len(recent) >= MAX_FAILS:
                raise Oops(429, "Too many tries. Wait 5 minutes, then try again.")
            # Counted before the check, so many tries at once can't slip past.
            fails[key] = recent + [now]
            user = DB.execute("SELECT * FROM users WHERE name=?", (name,)).fetchone()
        ok = password_matches(password, user["password"] if user else DUMMY)
        if not (ok and user):
            raise Oops(401, "That username or password isn't right.")
        if not user["active"]:
            raise Oops(403, "This account is grounded. Ask an admin to clear it.")
        token = secrets.token_urlsafe(32)
        with LOCK:
            fails.pop(key, None)
            DB.execute("DELETE FROM sessions WHERE expires<?", (now,))
            DB.execute("INSERT INTO sessions VALUES(?,?,?)",
                       (hashlib.sha256(token.encode()).hexdigest(), int(now + SESSION_SECONDS), user["id"]))
            DB.execute("UPDATE users SET last_seen=? WHERE id=?", (int(now), user["id"]))
        self.json({"name": user["name"], "role": user["role"],
                   "next": "/admin" if user["role"] == "admin" else "/home"},
                  Set_Cookie=self.cookie(token, SESSION_SECONDS))

    def logout(self, b):
        with LOCK:
            DB.execute("DELETE FROM sessions WHERE token=?", (self.token(),))
        self.json({"ok": True}, Set_Cookie=self.cookie("", 0))

    def add(self, b):
        self.admin()
        name, role = b.get("name"), b.get("role", "staff")
        if not isinstance(name, str) or not NAME.fullmatch(name.strip()):
            raise Oops(400, "Usernames are 3 to 20 letters, numbers or underscores.")
        bad = problem_with_password(b.get("password"))
        if bad or role not in ROLES:
            raise Oops(400, bad or "Pick staff or admin.")
        quals = b.get("quals", [])
        if not isinstance(quals, list) or any(q not in list(SECTIONS) for q in quals):
            raise Oops(400, "Pick sections from the list.")
        hashed = hash_password(b["password"])
        try:
            with LOCK:
                DB.execute("INSERT INTO users(name,password,role,quals) VALUES(?,?,?,?)",
                           (name.strip(), hashed, role, ",".join(quals)))
        except sqlite3.IntegrityError:
            raise Oops(409, "That username is already on the list.")
        self.json({"ok": True})

    def target(self, b):
        user = DB.execute("SELECT * FROM users WHERE id=?", (b.get("id"),)).fetchone() if type(b.get("id")) is int else None
        if not user:
            raise Oops(404, "That person is no longer on the list.")
        return user

    def change(self, b):
        me = self.admin()
        hashed = None
        if "password" in b:
            bad = problem_with_password(b["password"])
            if bad:
                raise Oops(400, bad)
            hashed = hash_password(b["password"])
        with LOCK:
            user = self.target(b)
            role, active = b.get("role", user["role"]), b.get("active", bool(user["active"]))
            if role not in ROLES or not isinstance(active, bool):
                raise Oops(400, "That change isn't allowed.")
            if user["id"] == me["id"] and (role != "admin" or not active):
                raise Oops(400, "You can't ground or demote yourself.")
            quals = {q for q in user["quals"].split(",") if q}
            if "section" in b:
                if b["section"] not in list(SECTIONS) or not isinstance(b.get("qualified"), bool):
                    raise Oops(400, "Pick a section from the list.")
                (quals.add if b["qualified"] else quals.discard)(b["section"])
            DB.execute("UPDATE users SET role=?,active=?,password=?,quals=? WHERE id=?",
                       (role, int(active), hashed or user["password"], ",".join(sorted(quals)), user["id"]))
            if hashed or not active:  # sign them out everywhere, but keep this browser signed in
                DB.execute("DELETE FROM sessions WHERE user_id=? AND token<>?", (user["id"], self.token()))
        self.json({"ok": True})

    def remove(self, b):
        me = self.admin()
        with LOCK:
            user = self.target(b)
            if user["id"] == me["id"]:
                raise Oops(400, "You can't remove yourself.")
            DB.execute("DELETE FROM users WHERE id=?", (user["id"],))
        self.json({"ok": True})

    # ---- scripts ----
    def script(self, b):
        row = DB.execute("SELECT * FROM scripts WHERE id=?", (b.get("id"),)).fetchone() if type(b.get("id")) is int else None
        if not row:
            raise Oops(404, "That script is no longer there.")
        return row

    def save_script(self, b):
        self.admin()
        section, title, text = b.get("section"), b.get("title"), b.get("text")
        if section not in list(SECTIONS):
            raise Oops(400, "Pick a section from the list.")
        if not isinstance(title, str) or not 1 <= len(title.strip()) <= 80:
            raise Oops(400, "Give the script a title of up to 80 characters.")
        if not isinstance(text, str) or not text.strip() or len(text) > 20000:
            raise Oops(400, "Write the script. It can be up to 20,000 characters.")
        phase = b.get("phase")
        with LOCK:
            if phase is not None and (type(phase) is not int or not DB.execute(
                    "SELECT 1 FROM phases WHERE id=? AND section=?", (phase, section)).fetchone()):
                raise Oops(400, "That phase is no longer there. Pick another one.")
            old = self.script(b) if "id" in b else None
            if old and old["section"] == section:
                position = old["position"]
            else:
                position = DB.execute("SELECT COALESCE(MAX(position),0)+1 FROM scripts WHERE section=?", (section,)).fetchone()[0]
            if old:
                DB.execute("UPDATE scripts SET section=?,phase=?,title=?,text=?,position=? WHERE id=?",
                           (section, phase, title.strip(), text, position, old["id"]))
            else:
                DB.execute("INSERT INTO scripts(section,phase,title,text,position) VALUES(?,?,?,?,?)",
                           (section, phase, title.strip(), text, position))
        self.json({"ok": True})

    def move_script(self, b):
        self.admin()
        with LOCK:
            row = self.script(b)
            above = DB.execute("SELECT * FROM scripts WHERE section=? AND phase IS ? AND position<? ORDER BY position DESC LIMIT 1",
                               (row["section"], row["phase"], row["position"])).fetchone()
            if above:
                DB.execute("UPDATE scripts SET position=? WHERE id=?", (above["position"], row["id"]))
                DB.execute("UPDATE scripts SET position=? WHERE id=?", (row["position"], above["id"]))
        self.json({"ok": True})

    def remove_script(self, b):
        self.admin()
        with LOCK:
            DB.execute("DELETE FROM scripts WHERE id=?", (self.script(b)["id"],))
        self.json({"ok": True})

    # ---- phases, such as Preflight or Boarding ----
    def phase(self, b):
        row = DB.execute("SELECT * FROM phases WHERE id=?", (b.get("id"),)).fetchone() if type(b.get("id")) is int else None
        if not row:
            raise Oops(404, "That phase is no longer there.")
        return row

    def save_phase(self, b):
        self.admin()
        name = b.get("name")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 30:
            raise Oops(400, "Give the phase a name of up to 30 characters.")
        name = name.strip()
        with LOCK:
            old = self.phase(b) if "id" in b else None
            section = old["section"] if old else b.get("section")
            if section not in list(SECTIONS):
                raise Oops(400, "Pick a section from the list.")
            there = DB.execute("SELECT id,name FROM phases WHERE section=?", (section,)).fetchall()
            if any(p["name"].lower() == name.lower() and not (old and p["id"] == old["id"]) for p in there):
                raise Oops(409, "This section already has a phase with that name.")
            if old:
                DB.execute("UPDATE phases SET name=? WHERE id=?", (name, old["id"]))
            elif len(there) >= 20:
                raise Oops(400, "A section can have up to 20 phases.")
            else:
                self.new_phase(section, name)
        self.json({"ok": True})

    def new_phase(self, section, name):
        return DB.execute("INSERT INTO phases(section,name,position) SELECT ?,?,COALESCE(MAX(position),0)+1 "
                          "FROM phases WHERE section=?", (section, name, section)).lastrowid

    def move_phase(self, b):
        self.admin()
        with LOCK:
            row = self.phase(b)
            above = DB.execute("SELECT * FROM phases WHERE section=? AND position<? ORDER BY position DESC LIMIT 1",
                               (row["section"], row["position"])).fetchone()
            if above:
                DB.execute("UPDATE phases SET position=? WHERE id=?", (above["position"], row["id"]))
                DB.execute("UPDATE phases SET position=? WHERE id=?", (row["position"], above["id"]))
        self.json({"ok": True})

    def remove_phase(self, b):
        self.admin()
        with LOCK:
            row = self.phase(b)
            DB.execute("UPDATE scripts SET phase=NULL WHERE phase=?", (row["id"],))  # its scripts are kept
            DB.execute("DELETE FROM phases WHERE id=?", (row["id"],))
        self.json({"ok": True})

    # ---- starter scripts and backups ----
    def bring_in(self, items):
        """Adds scripts, skipping any that are already there word for word. Returns how many were added."""
        added = 0
        with LOCK:
            DB.execute("BEGIN")
            try:
                for s in items:
                    section, name = s["section"], (s.get("phase") or "").strip()
                    if DB.execute("SELECT 1 FROM scripts WHERE section=? AND title=? AND text=?",
                                  (section, s["title"], s["text"])).fetchone():
                        continue
                    phase = None
                    if name:
                        row = DB.execute("SELECT id FROM phases WHERE section=? AND name=? COLLATE NOCASE", (section, name)).fetchone()
                        phase = row["id"] if row else self.new_phase(section, name)
                    DB.execute("INSERT INTO scripts(section,phase,title,text,position) SELECT ?,?,?,?,COALESCE(MAX(position),0)+1 "
                               "FROM scripts WHERE section=?", (section, phase, s["title"], s["text"], section))
                    added += 1
                DB.execute("COMMIT")
            except BaseException:
                DB.execute("ROLLBACK")
                raise
        return added

    def add_starters(self, b):
        self.admin()
        if b.get("section") not in list(SECTIONS):
            raise Oops(400, "Pick a section from the list.")
        self.json({"added": self.bring_in([s for s in starters.SCRIPTS if s["section"] == b["section"]])})

    def backup(self, me):
        if me["role"] != "admin":
            return self.json({"error": "Only admins can do that."}, 403)
        with LOCK:
            rows = DB.execute("SELECT s.section,p.name AS phase,s.title,s.text FROM scripts s LEFT JOIN phases p ON p.id=s.phase "
                              "ORDER BY s.section,p.position,s.position").fetchall()
        self.json({"kind": "spa-scripts", "scripts": [dict(r) for r in rows]})

    def import_backup(self, b):
        self.admin()
        items = b.get("scripts")
        ok = b.get("kind") == "spa-scripts" and isinstance(items, list) and len(items) <= 2000 and all(
            isinstance(s, dict) and s.get("section") in list(SECTIONS)
            and isinstance(s.get("title"), str) and 1 <= len(s["title"].strip()) <= 80
            and isinstance(s.get("text"), str) and s["text"].strip() and len(s["text"]) <= 20000
            and (s.get("phase") is None or isinstance(s["phase"], str) and len(s["phase"]) <= 30) for s in items)
        if not ok:
            raise Oops(400, "That isn't a script backup from this portal.")
        self.json({"added": self.bring_in(items)})

    # ---- flight details ----
    def weather(self, me):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        place, pick = q.get("place", [""])[0].strip(), q.get("pick", ["0"])[0]
        if not 2 <= len(place) <= 80 or pick not in list("012345"):
            return self.json({"options": []})
        try:
            self.json(weather_for(place, int(pick)))
        except (OSError, ValueError, KeyError, TypeError) as e:
            print("Weather lookup failed:", repr(e))
            self.json({"error": "The weather service isn't answering."}, 502)

    def flight(self, me):
        with LOCK:
            row = DB.execute("SELECT flight FROM shared").fetchone()
        shared = json.loads(row["flight"]) if row else None
        if shared and time.time() - shared["at"] > 12 * 3600:
            shared = None
        self.json({"shared": shared})

    def share_flight(self, b):
        me = self.me()
        if not me:
            raise Oops(401, "Your sign-in ended. Sign in again.")
        if not sections_for(me):
            raise Oops(403, "You need a section before you can share a flight.")
        v = b.get("values")
        if not isinstance(v, dict) or len(v) > 40 or any(
                not re.fullmatch(r"[a-z][a-z0-9 ]{0,29}", k) or not isinstance(x, str) or len(x) > 80 for k, x in v.items()):
            raise Oops(400, "Those flight details can't be shared.")
        flight = {"by": me["name"], "at": time.time(), "values": v}
        with LOCK:
            DB.execute("INSERT OR REPLACE INTO shared VALUES(1,?)", (json.dumps(flight),))
        self.json({"shared": flight})


if __name__ == "__main__":
    DB = open_db()
    try:
        first_admin(DB)
        print(f"SPA Script Portal is running on port {PORT}. Press Ctrl+C to stop.")
        ThreadingHTTPServer(("0.0.0.0", PORT), Portal).serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")

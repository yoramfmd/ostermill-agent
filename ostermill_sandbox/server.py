"""One small HTTP service: the pages behind the passcode, the test door behind its token, and the Mac's registration."""
from datetime import datetime, timezone
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import sys
import threading
import time
from urllib.parse import parse_qs, unquote, urlsplit

from . import door, ui
from .core import Agent
from .desk import Desk, DeskError

COOKIE = "ostermill_sandbox"
SESSION_SECONDS = 30 * 86400
MAX_BODY = 256 * 1024
TRIES, TRY_WINDOW = 10, 300
TUNNEL = re.compile(r"https://[a-z0-9-]{1,63}\.trycloudflare\.com")  # only a quick tunnel's own host


class App:
    def __init__(self, settings):
        self.settings = settings
        settings.data.mkdir(parents=True, exist_ok=True)
        self.desk = Desk(settings.data / "desk.sqlite")
        self.trials = door.Trials(settings.data / "trials.sqlite")
        self.agent = Agent(settings, lambda: self.desk.setting("local_base_url"))
        self.misses, self.lock = [], threading.Lock()

    def sign(self, expires):
        key = hashlib.sha256(b"ostermill-sandbox-session:" + self.settings.passcode.encode()).digest()
        return f"{expires}." + hmac.new(key, str(expires).encode(), hashlib.sha256).hexdigest()

    def signed_in(self, cookie):
        found = re.search(rf"(?:^|;\s*){COOKIE}=((\d{{1,12}})\.[0-9a-f]{{64}})(?:;|$)", cookie or "")
        return bool(self.settings.passcode and found and int(found[2]) > time.time()
                    and hmac.compare_digest(found[1], self.sign(found[2])))

    def try_passcode(self, given):
        """True, False, or None when there were too many wrong tries."""
        now = time.time()
        with self.lock:
            self.misses = [t for t in self.misses if t > now - TRY_WINDOW]
            if len(self.misses) >= TRIES:
                return None
            if self.settings.passcode and hmac.compare_digest(given.encode(), self.settings.passcode.encode()):
                return True
            self.misses.append(now)
            return False

    def health(self):
        s = self.settings
        return {"ok": True, "build_id": self.agent.build_id, "build": s.build_name, "model": s.model,
                "local_model_address": bool(s.base_url or self.desk.setting("local_base_url")),
                "door_token_set": bool(s.test_token), "passcode_set": bool(s.passcode)}


class Handler(BaseHTTPRequestHandler):
    protocol_version, server_version, sys_version, timeout = "HTTP/1.1", "ostermill-sandbox", "", 60
    app: App

    def log_message(self, fmt, *args):
        """Method, path and status. Never a header, a query or a body."""
        path = "".join(c if c.isprintable() else "?" for c in getattr(self, "path", "").partition("?")[0][:120])
        sys.stderr.write(f"{getattr(self, 'command', None) or '-'} {path} {args[1] if len(args) > 1 else ''}\n")

    def reply(self, code, body, kind="text/html; charset=utf-8", **headers):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        for name, value in {"Content-Type": kind, "Content-Length": str(len(data)), "Cache-Control": "no-store",
                            "X-Robots-Tag": "noindex, nofollow", "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                            "Referrer-Policy": "same-origin",
                            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; "
                                                       "base-uri 'none'; frame-ancestors 'none'",
                            **{k.replace("_", "-"): v for k, v in headers.items()}}.items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def reply_json(self, code, value, kind="application/json", **headers):
        self.reply(code, json.dumps(value), kind, **headers)

    def go(self, where, **headers):
        self.reply(303, "", Location=where, **headers)

    def body(self):
        size = self.headers.get("Content-Length", "")
        if not size.isdigit() or int(size) > MAX_BODY:
            self.close_connection = True
            return None
        return self.rfile.read(int(size))

    def bearer(self, wanted):
        given = self.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        return bool(wanted) and hmac.compare_digest(given.encode(), wanted.encode())

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        app, path = self.app, urlsplit(self.path).path
        if path == "/healthz":
            return self.reply_json(200, app.health())
        if path == "/robots.txt":
            return self.reply(200, "User-agent: *\nDisallow: /\n", "text/plain")
        if path == "/.well-known/agent-card.json":
            origin = app.settings.public_url or f"http://{self.headers.get('Host', 'localhost')}"
            return self.reply_json(200, door.agent_card(app.agent, origin))
        if path.startswith(door.BASE + "/"):
            return self.at_door(path, None)
        if path == "/login":
            return self.reply(200, ui.login(app.agent))
        if not app.signed_in(self.headers.get("Cookie")):
            return self.go("/login")
        if path == "/":
            return self.show_queue()
        row = app.desk.row(unquote(path.removeprefix("/account/"))) if path.startswith("/account/") else None
        if row is None:
            return self.reply(404, ui.page("Not found", '<p><a href="/">Back to the queue</a></p>', app.agent))
        self.reply(200, ui.account(app.agent, row))

    def show_queue(self, code=200, error=""):
        self.reply(code, ui.queue(self.app.agent, self.app.desk.rows(), self.app.desk.outbox(), error))

    def do_POST(self):
        app, path = self.app, urlsplit(self.path).path
        raw = self.body()
        if raw is None:
            return self.reply(413, "Send a Content-Length of at most 256 KB", "text/plain", Connection="close")
        if path.startswith(door.BASE + "/"):
            return self.at_door(path, raw)
        if path == "/api/local-endpoint":
            return self.register(raw)
        origin = self.headers.get("Origin")
        if self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin" or (
                origin and urlsplit(origin).netloc != self.headers.get("Host")):
            return self.reply(403, "Cross-site form post refused", "text/plain")
        form = {k: v[0] for k, v in parse_qs(raw.decode("utf-8", "replace")).items()}
        if path == "/login":
            return self.sign_in(form.get("passcode", ""))
        if not app.signed_in(self.headers.get("Cookie")):
            return self.reply(401, "Sign in required", "text/plain")
        self.act(path, form)

    def sign_in(self, given):
        app = self.app
        if not app.settings.passcode:
            return self.reply(503, ui.login(app.agent, "No passcode is set on this service yet."))
        known = app.try_passcode(given)
        if not known:
            text = "Too many wrong tries. Wait five minutes." if known is None else "The passcode did not match."
            return self.reply(429 if known is None else 403, ui.login(app.agent, text))
        secure = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
        cookie = f"{COOKIE}={app.sign(int(time.time()) + SESSION_SECONDS)}; Max-Age={SESSION_SECONDS}; Path=/; HttpOnly; SameSite=Lax{secure}"
        self.go("/", Set_Cookie=cookie)

    def act(self, path, form):
        app = self.app
        if path == "/run":
            threading.Thread(target=app.desk.run_waiting, args=(app.agent,), daemon=True).start()
            time.sleep(0.2)  # so that the page that follows shows the first account being read
            return self.go("/")
        if path == "/accounts":
            try:
                return self.go("/account/" + app.desk.add(form.get("fixture", "")))
            except DeskError as exc:
                return self.show_queue(400, "Not added. " + str(exc))
        found = re.fullmatch(r"/account/([A-Za-z0-9-]{1,40})/(run|release|hold)", path)
        if not found or not app.desk.row(found[1]):
            return self.reply(404, "Not found", "text/plain")
        account_id, action = found.groups()
        try:
            if action == "run":
                app.desk.run(app.agent, account_id)
            else:
                app.desk.review(app.agent, account_id, form.get("run_id", ""), form.get("draft_hash", ""),
                                "approve" if action == "release" else "reject", form.get("reason", ""))
        except DeskError as exc:
            return self.reply(409, ui.account(app.agent, app.desk.row(account_id), str(exc)))
        self.go("/account/" + account_id)

    def register(self, raw):
        """The Mac tells this service where its tunnel is now. Its own token, and closed when none is set."""
        if not self.bearer(self.app.settings.register_token):
            return self.reply(401, "Unauthorized", "text/plain")
        try:
            url = str(json.loads(raw).get("url", "")).rstrip("/")
        except (ValueError, AttributeError):
            url = ""
        if not TUNNEL.fullmatch(url):
            return self.reply_json(400, {"ok": False, "error": "a Cloudflare quick tunnel address is required"})
        changed = self.app.desk.setting("local_base_url") != url
        self.app.desk.setting("local_base_url", url)
        self.app.desk.setting("local_registered_at", datetime.now(timezone.utc).isoformat(timespec="seconds"))
        self.reply_json(200, {"ok": True, "changed": changed})

    def at_door(self, path, raw):
        app = self.app
        if not door.authorized(app.settings, self.headers):
            error = door.DoorError(401, "A bearer token is required")
            return self.reply_json(401, error.body(), door.MEDIA, WWW_Authenticate="Bearer")
        try:
            if path != door.BASE + "/message:send" or raw is None:
                raise door.DoorError(400, "This agent only offers POST /message:send", "UNSUPPORTED_OPERATION",
                                     "FAILED_PRECONDITION")
            query = parse_qs(urlsplit(self.path).query).get("A2A-Version", [""])[0]
            value = door.send_message(app.agent, app.trials, self.headers, query, raw)
        except door.DoorError as exc:
            return self.reply_json(exc.code, exc.body(), door.MEDIA)
        except Exception as exc:  # the caller sees a failure, never a guess; the log names the kind and nothing else
            sys.stderr.write(f"door failure: {type(exc).__name__}\n")
            return self.reply_json(500, door.DoorError(500, "The sandbox failed").body(), door.MEDIA)
        self.reply_json(200, value, door.MEDIA)


class Server(ThreadingHTTPServer):
    daemon_threads = True


def serve(settings, host="127.0.0.1", port=8000):
    """Return a server that is bound and not yet running."""
    handler = type("SandboxHandler", (Handler,), {"app": App(settings)})
    return Server((host, port), handler)

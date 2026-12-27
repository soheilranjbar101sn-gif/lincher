import json, os, tempfile, threading, time, unittest, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
tmp = tempfile.mkdtemp()
calls = []

class Host(BaseHTTPRequestHandler):
    def do_POST(self):
        calls.append((self.path, self.headers["Authorization"], json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
        self.send_response(204); self.end_headers()
    def log_message(self, *a): pass

def serve(handler):
    s = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s

host = serve(Host)
os.environ["OTT_CONFIG"] = os.path.join(tmp, "c.json")
json.dump({"database": os.path.join(tmp, "t.db"), "insecure_http": True, "providers": {
    "h": {"type": "pterodactyl", "url": f"http://127.0.0.1:{host.server_port}", "token": "SECRET"},
    "f": {"type": "falix", "url": f"http://127.0.0.1:{host.server_port}/api/v2", "token": "FKEY"}}},
    open(os.environ["OTT_CONFIG"], "w"))
import ott_panel as p
p.load_config()
p.Handler.log_message = lambda *a: None
web = serve(p.Handler)

class Client:
    cookie = csrf = ""
    def call(self, path, body=None, headers=None):
        h = {"Cookie": self.cookie, "X-CSRF": self.csrf, "Content-Type": "application/json", **(headers or {})}
        req = urllib.request.Request(f"http://127.0.0.1:{web.server_port}{path}",
                                     None if body is None else json.dumps(body).encode(), h)
        try:
            r = urllib.request.urlopen(req)
        except urllib.error.HTTPError as e:
            r = e
        if r.headers.get("Set-Cookie"): self.cookie = r.headers["Set-Cookie"].split(";")[0]
        data = json.loads(r.read())
        if isinstance(data, dict) and data.get("csrf"): self.csrf = data["csrf"]
        return r.status, data

class PanelTest(unittest.TestCase):
    def test_flow(self):
        secret = p.create_admin("boss", "a-very-long-password")
        a, u = Client(), Client()
        cred = {"name": "boss", "password": "a-very-long-password"}
        self.assertEqual(a.call("/api/login", cred)[0], 401)  # no 2FA code
        code = p.totp_at(secret, int(time.time()) // 30)
        self.assertEqual(a.call("/api/login", {**cred, "code": code})[0], 200)
        self.assertEqual(Client().call("/api/login", {**cred, "code": code})[0], 401)  # replay
        self.assertEqual(u.call("/api/register", {"name": "a b;op", "password": "12345678"})[0], 400)
        self.assertEqual(u.call("/api/register", {"name": "Player_1", "password": "12345678"})[0], 200)
        self.assertEqual(u.call("/api/admin/data")[0], 403)
        self.assertEqual(Client().call("/api/admin/data")[0], 401)
        self.assertEqual(a.call("/api/admin/settings", {"announcement": "x"}, {"X-CSRF": "bad"})[0], 403)
        self.assertEqual(a.call("/api/admin/settings", {"server_address": "play.test.ir"})[0], 200)
        self.assertEqual(u.call("/api/public/config")[1]["server_address"], "play.test.ir")
        sid = a.call("/api/admin/servers", {"name": "rp", "address": "127.0.0.1:1", "provider": "h", "remote_id": "abc123"})[1]["id"]
        self.assertEqual(a.call(f"/api/admin/servers/{sid}/power", {"action": "start"})[0], 200)
        self.assertEqual(calls[-1], ("/api/client/servers/abc123/power", "Bearer SECRET", {"signal": "start"}))
        self.assertNotIn("SECRET", json.dumps(a.call("/api/admin/data")[1]))
        fid = a.call("/api/admin/servers", {"name": "fx", "address": "127.0.0.1:1", "provider": "f", "remote_id": "123"})[1]["id"]
        self.assertEqual(a.call(f"/api/admin/servers/{fid}/power", {"action": "start"})[0], 200)
        self.assertEqual(calls[-1], ("/api/v2/servers/123/power", "Bearer FKEY", {"signal": "start"}))
        iid = a.call("/api/admin/items", {"title": "VIP", "price": 50, "command": "rank {player} vip", "server_id": sid})[1]["id"]
        self.assertEqual(u.call(f"/api/shop/{iid}/buy", {})[0], 400)  # no coins
        uid = a.call("/api/admin/data")[1]["users"][0]["id"]
        self.assertEqual(a.call(f"/api/admin/users/{uid}/coins", {"delta": 60})[0], 200)
        results = []
        threads = [threading.Thread(target=lambda: results.append(u.call(f"/api/shop/{iid}/buy", {})[0])) for _ in range(5)]
        [t.start() for t in threads]; [t.join() for t in threads]
        self.assertEqual(sorted(results), [200, 400, 400, 400, 400])  # no double spend
        self.assertEqual(calls[-1][2], {"command": "rank Player_1 vip"})
        oid = a.call("/api/admin/data")[1]["orders"][0]["id"]
        self.assertEqual(a.call(f"/api/admin/orders/{oid}/refund", {})[0], 200)
        self.assertEqual(a.call(f"/api/admin/orders/{oid}/refund", {})[0], 400)
        self.assertEqual(u.call("/api/me")[1]["coins"], 60)
        # sections
        mode = {"name": "Prison", "address": "127.0.0.1:1", "position": 1, "enabled": 1, "maintenance": 0}
        self.assertEqual(u.call("/api/admin/sections", mode)[0], 403)
        mid = a.call("/api/admin/sections", mode)[1]["id"]
        self.assertEqual(Client().call("/api/public/sections")[1][0]["name"], "Prison")
        self.assertEqual(a.call("/api/admin/sections", {**mode, "id": mid, "enabled": 0})[0], 200)
        self.assertEqual(Client().call("/api/public/sections")[1], [])
        self.assertEqual(a.call("/api/admin/stats")[1]["users"], 1)
        self.assertEqual(sum(h["delta"] for h in u.call("/api/shop")[1]["history"]), 60)
        self.assertTrue(a.call("/api/admin/logs?q=coins")[1]["rows"])
        self.assertEqual(a.call("/api/admin/logs?q=%25")[1]["rows"], [])
        # notifications, images, console, password reset, export
        self.assertTrue(u.call("/api/shop")[1]["notes"])
        self.assertEqual(a.call("/api/admin/notify", {"text": "=HYPERLINK(1)"})[0], 200)
        self.assertEqual(a.call("/api/admin/items", {"title": "x", "price": 1, "image": "javascript:1"})[0], 400)
        self.assertEqual(a.call("/api/admin/items", {"title": "x", "price": 1, "image": "data:image/jpeg;base64,AAAA"})[0], 200)
        self.assertEqual(a.call(f"/api/admin/servers/{sid}/command", {"command": "say hi"})[0], 200)
        self.assertEqual(calls[-1][2], {"command": "say hi"})
        self.assertEqual(u.call(f"/api/admin/servers/{sid}/command", {"command": "op me"})[0], 403)
        self.assertIn("command server", a.call("/api/admin/logs/export")[1]["csv"])
        self.assertEqual(a.call(f"/api/admin/users/{uid}/password", {"new": "resetpass1"})[0], 200)
        self.assertEqual(u.call("/api/me")[0], 401)
        self.assertEqual(u.call("/api/login", {"name": "Player_1", "password": "resetpass1"})[0], 200)
        # myket
        p.CFG["myket"] = {"url": f"http://127.0.0.1:{host.server_port}", "package": "ir.ott.roleplay",
                          "token": "MK", "products": {"gold100": 100}}
        buy = {"sku": "gold100", "token": "tok1"}
        real = p.myket_lookup
        p.myket_lookup = lambda s, t: {"purchaseState": 0, "developerPayload": "someone_else"}
        self.assertEqual(u.call("/api/myket/verify", buy)[0], 400)
        p.myket_lookup = lambda s, t: {"purchaseState": 0, "developerPayload": "Player_1"}
        self.assertEqual(u.call("/api/myket/verify", buy)[1], {"added": 100})
        self.assertEqual(u.call("/api/myket/verify", buy)[0], 409)
        p.myket_lookup = real
        self.assertEqual(u.call("/api/me")[1]["coins"], 160)
        self.assertEqual(u.call("/api/password", {"old": "resetpass1", "new": "newpassword"})[0], 200)
        self.assertEqual(a.call(f"/api/admin/users/{uid}/ban", {"banned": 1})[0], 200)
        self.assertEqual(u.call("/api/me")[0], 401)
        self.assertEqual([Client().call("/api/login", {"name": "x_x", "password": "wrongwrong"})[0] for _ in range(6)][-1], 429)

if __name__ == "__main__":
    unittest.main()

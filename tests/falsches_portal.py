"""Nachgebildetes Portal samt Anmeldeserver (zwei Ports) für die Tests."""

import io
import json
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit


def als_zip(satz):
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w") as z:
        z.writestr("daten.json", json.dumps(satz))
    return puffer.getvalue()


class FalschesPortal:
    def __init__(self, vin, pakete, art="auth0"):
        self.vin, self.art = vin, art           # auth0 | signin | unbekannt | werbung | agb
        self.pakete = pakete                    # {name: (createdOn, satz)}
        self.passwort, self.auftrag = "richtig", True
        self.passwort_posts, self.abgelaufen = 0, False
        self.server = [self._server(self._identity), self._server(self._portal)]
        self.identity, self.portal = (f"http://127.0.0.1:{s.server_address[1]}" for s in self.server)

    def _server(self, bedienen):
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                bedienen(self, {})

            def do_POST(self):
                roh = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
                bedienen(self, {k: v[0] for k, v in parse_qs(roh).items()})

        s = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        return s

    def stop(self):
        for s in self.server:
            s.shutdown()
            s.server_close()

    @staticmethod
    def antwort(h, code=200, inhalt=b"", kopf=()):
        if not isinstance(inhalt, bytes):
            inhalt = (inhalt if isinstance(inhalt, str) else json.dumps(inhalt)).encode()
        h.send_response(code)
        for n, w in kopf:
            h.send_header(n, w)
        h.send_header("Content-Length", str(len(inhalt)))
        h.end_headers()
        h.wfile.write(inhalt)

    def weiter(self, h, ziel, kopf=()):
        self.antwort(h, 302, kopf=[("Location", ziel), *kopf])

    def _identity(self, h, daten):
        pfad = urlsplit(h.path).path
        ziel = f"{self.portal}/login?code=abc"
        if pfad == "/oidc/v1/authorize":
            return self.weiter(h, "/u/login?state=s1" if self.art != "signin" else "/signin/identifier")
        if self.art == "unbekannt":
            return self.antwort(h, 200, "<html><div id=app></div></html>")
        if pfad == "/u/login":
            if h.command == "GET":
                return self.antwort(h, 200, '<form><input name="state" value="s1"><input name="username">'
                                            '<input name="password" type="password"></form>')
            self.passwort_posts += 1
            if daten.get("password") != self.passwort:
                return self.antwort(h, 400, '<form><input name="username"><input name="password"></form>')
            if self.art == "werbung":
                return self.weiter(h, "/v2/login/ui/marketing-consent?relayState=r&state=s")
            if self.art == "agb":
                return self.weiter(h, "/terms-and-conditions?x=1")
            return self.weiter(h, ziel)
        if pfad == "/v2/login/ui/marketing-consent/skip":
            return self.weiter(h, ziel)
        if pfad in ("/v2/login/ui/marketing-consent", "/terms-and-conditions"):
            return self.antwort(h, 200, "<html>Zustimmung</html>")
        if pfad == "/signin/identifier":
            if h.command == "GET":
                return self.antwort(h, 200, '<form action="/signin/identifier"><input name="_csrf" value="c">'
                                            '<input name="hmac" value="h"><input name="email"></form>')
            return self.weiter(h, "/signin/authenticate?relayState=r")
        if pfad == "/signin/authenticate":
            if h.command == "GET":
                return self.antwort(h, 200, "<script>window._IDK={templateModel:{\"hmac\":\"h2\",\"relayState\":\"r\","
                                            "\"postAction\":\"login/authenticate\"},csrf_token:'c2'}</script>")
            self.passwort_posts += 1
            if daten.get("password") == self.passwort and daten.get("hmac") == "h2":
                return self.weiter(h, ziel)
            return self.weiter(h, "/signin/identifier")
        self.antwort(h, 404)

    def _portal(self, h, daten):
        pfad = urlsplit(h.path).path
        if pfad == "/login":
            return self.weiter(h, "/services/callbacklogin?code=abc")
        if pfad == "/services/callbacklogin":
            self.abgelaufen = False
            return self.weiter(h, "/content/user.html", [("Set-Cookie", "access_token=t1; Path=/")])
        if "access_token=t1" not in h.headers.get("Cookie", "") or self.abgelaufen:
            self.abgelaufen = False
            return self.antwort(h, 401)
        if pfad == "/proxy_api/consent/me/vehicles":
            return self.antwort(h, 200, {"vehicles": [{"vin": self.vin}]})
        if pfad.startswith("/proxy_api/vum/"):
            return self.antwort(h, 200, {"relation": {"vehicleNickname": "Testwagen"}})
        if pfad.endswith("/metadata/partial"):
            return self.antwort(h, 200, {"Identifier": "id-1"}) if self.auftrag else self.antwort(h, 404)
        if pfad.endswith("/id-1/list"):
            return self.antwort(h, 200, [{"name": n, "createdOn": c} for n, (c, _) in self.pakete.items()])
        if pfad.endswith("/id-1/download"):
            return self.antwort(h, 200, als_zip(self.pakete[h.headers["filename"]][1]))
        self.antwort(h, 404)

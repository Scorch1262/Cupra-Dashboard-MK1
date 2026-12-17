"""Sehr einfacher MQTT-Broker-Ersatz für Tests: nimmt Verbindungen an und merkt sich
alle empfangenen PUBLISH-Nachrichten (Topic -> letzte Nutzlast)."""

import socket
import struct
import threading


class FakeBroker:
    def __init__(self, benutzer=None, passwort=None):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(5)
        self.port = self.sock.getsockname()[1]
        self.nachrichten = {}
        self.retained = {}
        self.verbindungen = 0
        self.benutzer, self.passwort = benutzer, passwort
        self.lock = threading.Lock()
        self._aus = False
        threading.Thread(target=self._annehmen, daemon=True).start()

    def stop(self):
        self._aus = True
        try:
            self.sock.close()
        except OSError:
            pass

    def _annehmen(self):
        while not self._aus:
            try:
                c, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._client, args=(c,), daemon=True).start()

    @staticmethod
    def _lesen(c, n):
        b = b""
        while len(b) < n:
            x = c.recv(n - len(b))
            if not x:
                raise ConnectionError
            b += x
        return b

    def _paket(self, c):
        kopf = self._lesen(c, 1)[0]
        mult, laenge = 1, 0
        while True:
            d = self._lesen(c, 1)[0]
            laenge += (d & 0x7F) * mult
            mult *= 128
            if not d & 0x80:
                break
        return kopf, self._lesen(c, laenge) if laenge else b""

    def _client(self, c):
        try:
            kopf, body = self._paket(c)
            if kopf >> 4 != 1:
                return
            code = 0
            if self.benutzer is not None:
                # Benutzer/Passwort sehr vereinfacht prüfen
                code = 0 if (self.benutzer.encode() in body and (self.passwort or "").encode() in body) else 4
            c.sendall(bytes([0x20, 2, 0, code]))
            if code:
                return
            with self.lock:
                self.verbindungen += 1
            while True:
                kopf, body = self._paket(c)
                typ = kopf >> 4
                if typ == 3:
                    tl = struct.unpack(">H", body[:2])[0]
                    topic = body[2:2 + tl].decode()
                    nutz = body[2 + tl:].decode()
                    with self.lock:
                        self.nachrichten[topic] = nutz
                        if kopf & 1:
                            self.retained[topic] = nutz
                elif typ == 12:
                    c.sendall(b"\xd0\x00")
                elif typ == 14:
                    return
        except (ConnectionError, OSError):
            pass
        finally:
            try:
                c.close()
            except OSError:
                pass

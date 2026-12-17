"""Zugriff auf das EU-Data-Act-Portal des VW-Konzerns (nur lesend, nur Standardbibliothek).

Anmeldeablauf und Adressen nach CarConnectivity-connector-vw-eu-data-act
(MIT-Lizenz, Copyright (c) 2026 Jernej Fijacko), siehe LIZENZEN.md.

Regeln: Das Passwort geht nur an den Anmeldeserver und je Anmeldung nur einmal.
Rechtliche Zustimmungen werden nie automatisch erteilt.
"""

import io
import json
import re
import uuid
import zipfile
from html.parser import HTMLParser
from http.client import HTTPException
from http.cookiejar import CookieJar
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit
from urllib.request import HTTPCookieProcessor, HTTPRedirectHandler, Request, build_opener

from . import APP_NAME, APP_VERSION

PORTAL = "https://eu-data-act.vwgroup-datahub.com"
# Früherer Name des Portals; VW leitet von dort noch weiter.
PORTAL_ALT = "https://eu-data-act.drivesomethinggreater.com"
IDENTITY = "https://identity.vwgroup.io"
CLIENT_ID = "f85e5b69-e3b2-43aa-9c0d-1b7d0e0b576f@apps_vw-dilab_com"   # Cupra/SEAT
MAX_JSON = 30 * 1024 * 1024
MAX_ANTWORT = 40 * 1024 * 1024


class PortalFehler(Exception):
    """art: netz | zugang | zustimmung | ablauf | limit | portal"""

    def __init__(self, art, text, warten=None, status=None):
        super().__init__(text)
        self.art, self.warten, self.status = art, warten, status


class _KeineUmleitung(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Antwort:
    def __init__(self, url, status, kopf, inhalt):
        self.url, self.status, self.kopf, self.inhalt = url, status, kopf, inhalt

    @property
    def text(self):
        return self.inhalt.decode("utf-8", errors="replace")


# ------------------------------------------------------------------ Anmeldeseiten
class _Formular(HTMLParser):
    """Aktion und Felder des ersten Formulars."""

    def __init__(self):
        super().__init__()
        self.aktion, self.felder, self.drin, self.fertig = None, {}, False, False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if self.fertig:
            return
        if tag == "form":
            self.drin, self.aktion = True, a.get("action")
        elif tag == "input" and self.drin and a.get("name"):
            self.felder[a["name"]] = a.get("value") or ""

    def handle_endtag(self, tag):
        if tag == "form" and self.drin:
            self.drin, self.fertig = False, True


def _vorlage(html):
    """Das JSON-Objekt templateModel aus den Seiten des VW-Anmeldedienstes."""
    start = html.find("templateModel")
    start = html.find("{", start) if start >= 0 else -1
    if start < 0:
        return {}
    try:
        wert, _ = json.JSONDecoder().raw_decode(html[start:])
    except ValueError:
        return {}
    return wert if isinstance(wert, dict) else {}


def anmeldeformular(url, html):
    """Erkennt das Anmeldeformular am Inhalt. None, wenn keines da ist.

    Rückgabe: (Ziel-Adresse, Felder, Namen der E-Mail-Felder, fragt_passwort)
    """
    f = _Formular()
    f.feed(html)
    felder, vorlage = dict(f.felder), _vorlage(html)
    for name in ("hmac", "relayState"):
        if vorlage.get(name):
            felder[name] = vorlage[name]
    csrf = re.search(r"csrf_token\s*[:=]\s*['\"]([^'\"]+)['\"]", html)
    if csrf:
        felder.setdefault("_csrf", csrf.group(1))
    hinweise = " ".join((f.aktion or "", urlsplit(url).path, str(vorlage.get("postAction") or ""),
                         str(vorlage.get("template") or ""))).lower()
    if "register" in hinweise or "signup" in hinweise:
        return None                       # Kontoerstellung: dort nie Zugangsdaten senden
    if "hmac" in felder and "_csrf" in felder:          # VW signin-service
        passwort = "authenticate" in hinweise
        ziel = urljoin(url, f.aktion) if f.aktion else (url.split("?", 1)[0] if passwort else url)
        return ziel, felder, ("email",), passwort
    namen = tuple(n for n in ("username", "email") if n in felder)
    if not namen and "password" not in felder:
        return None
    return urljoin(url, f.aktion) if f.aktion else url, felder, namen, "password" in felder


# ------------------------------------------------------------------ Client
class Portal:
    def __init__(self, email, passwort, portal=PORTAL, identity=IDENTITY, timeout=40):
        self.email, self.passwort = email, passwort
        self.portal, self.identity, self.timeout = portal.rstrip("/"), identity.rstrip("/"), timeout
        self.angemeldet = False
        self._neue_sitzung()

    def _neue_sitzung(self):
        self.cookies = CookieJar()
        self.oeffner = build_opener(_KeineUmleitung, HTTPCookieProcessor(self.cookies))

    def _anfrage(self, url, daten=None, kopf=None):
        alle = {"User-Agent": f"{APP_NAME}/{APP_VERSION}",
                "Accept": "text/html,application/json,*/*;q=0.8",
                "Accept-Language": "de-DE,de;q=0.9,en;q=0.8", **(kopf or {})}
        if daten is not None:
            daten = urlencode(daten).encode()
        try:
            try:
                r = self.oeffner.open(Request(url, daten, alle), timeout=self.timeout)
            except HTTPError as fehler:           # auch 3xx landet hier
                r = fehler
            with r:
                inhalt = r.read(MAX_ANTWORT + 1)
                if len(inhalt) > MAX_ANTWORT:
                    raise PortalFehler("portal", "Die Antwort des Portals ist unerwartet groß.")
                return Antwort(url, r.status, r.headers, inhalt)
        except (URLError, HTTPException, OSError, ValueError) as fehler:
            grund = getattr(fehler, "reason", fehler)
            raise PortalFehler("netz", f"Keine Verbindung zum Portal ({grund}).") from fehler

    def _host_erlaubt(self, url):
        ziel = urlsplit(url)
        for basis in (self.portal, self.identity, PORTAL_ALT):
            b = urlsplit(basis)
            if (ziel.scheme, ziel.netloc.lower()) == (b.scheme, b.netloc.lower()):
                return True
        return False

    def _ist_identity(self, url):
        a, b = urlsplit(url), urlsplit(self.identity)
        return (a.scheme, a.netloc.lower()) == (b.scheme, b.netloc.lower())

    def _pruefe_status(self, r, was):
        if r.status == 429:
            roh = (r.kopf.get("Retry-After") or "").strip()
            raise PortalFehler("limit", "Das Portal bremst: zu viele Anfragen.",
                               int(roh) if roh.isdigit() else 900, 429)
        if r.status >= 500:
            raise PortalFehler("portal", f"Das Portal ist gestört ({was}, HTTP {r.status}).", status=r.status)

    def _ist_callback(self, url):
        a = urlsplit(url)
        return (a.netloc.lower() == urlsplit(self.portal).netloc.lower()
                and a.path.startswith("/services/callbacklogin"))

    def _folgen(self, r):
        """Umleitungen der Anmeldung von Hand verfolgen, nur zu Portal und Anmeldeserver."""
        ueberspringen_erlaubt = True
        for _ in range(12):
            if self._ist_callback(r.url):
                return r
            teile = urlsplit(r.url)
            q = parse_qs(teile.query)
            # Freiwillige Werbe-Einwilligung: überspringen, ohne zuzustimmen.
            if (ueberspringen_erlaubt and r.status < 400 and self._ist_identity(r.url)
                    and teile.path.rstrip("/").endswith("/login/ui/marketing-consent")
                    and q.get("relayState") and q.get("state")):
                ueberspringen_erlaubt = False
                ziel = f"{teile.scheme}://{teile.netloc}{teile.path.rstrip('/')}/skip"
                r = self._anfrage(ziel, {"relayState": q["relayState"][0], "state": q["state"][0]},
                                  {"Referer": r.url, "Origin": self.identity})
                continue
            if r.status not in (301, 302, 303, 307, 308) or not r.kopf.get("Location"):
                return r
            ziel = urljoin(r.url, r.kopf["Location"])
            z = urlsplit(ziel)
            if "/consent/marketing/" in z.path and self._ist_identity(ziel):
                zurueck = (parse_qs(z.query).get("callback") or [""])[0].replace(" ", "%20")
                if self._ist_identity(zurueck):
                    ziel = zurueck
            if not self._host_erlaubt(ziel):
                raise PortalFehler("ablauf", f"Die Anmeldung leitet an eine unerwartete Adresse ({urlsplit(ziel).netloc}).")
            r = self._anfrage(ziel, kopf={"Referer": r.url})
        raise PortalFehler("ablauf", "Die Anmeldung dreht sich im Kreis (zu viele Umleitungen).")

    def anmelden(self):
        self.angemeldet = False
        self._neue_sitzung()
        parameter = urlencode({"client_id": CLIENT_ID, "response_type": "code", "scope": "openid cars profile",
                               "state": "de__de__CUPRA", "redirect_uri": f"{self.portal}/login",
                               "prompt": "login"})
        r = self._folgen(self._anfrage(f"{self.identity}/oidc/v1/authorize?{parameter}"))
        self._pruefe_status(r, "Anmeldeseite")
        email_gesendet = False
        for _ in range(3):
            form = anmeldeformular(r.url, r.text)
            if form is None or (email_gesendet and not form[3]):
                if email_gesendet:
                    raise PortalFehler("zugang", "Anmeldung abgelehnt: bitte die E-Mail-Adresse prüfen.")
                raise PortalFehler("ablauf", "Die Anmeldeseite wurde nicht erkannt. Vermutlich hat VW sie geändert.")
            ziel, felder, namen, fragt_passwort = form
            if not self._ist_identity(ziel):
                raise PortalFehler("ablauf", "Das Anmeldeformular zeigt auf eine unerwartete Adresse.")
            daten = dict(felder)
            for name in namen:
                daten[name] = self.email
            if fragt_passwort:
                daten["password"] = self.passwort
            r = self._folgen(self._anfrage(ziel, daten, {"Referer": r.url}))
            self._pruefe_status(r, "Anmeldung")
            if fragt_passwort or self._ist_callback(r.url):
                return self._abschluss(r)
            email_gesendet = True
        raise PortalFehler("ablauf", "Die Anmeldung kam nicht bis zum Passwort.")

    def _abschluss(self, r):
        if self._ist_callback(r.url):
            if r.status < 400 and any(c.name == "access_token" for c in self.cookies):
                self.angemeldet = True
                return
            raise PortalFehler("ablauf", f"Das Portal hat keine Sitzung angelegt (HTTP {r.status}).")
        pfad = urlsplit(r.url).path.lower()
        if "terms-and-conditions" in pfad or "consent" in pfad:
            raise PortalFehler("zustimmung", "VW verlangt eine Zustimmung (Nutzungsbedingungen oder Einwilligung). "
                                             "Bitte einmal im Browser am Portal anmelden und dort entscheiden.")
        if self._ist_identity(r.url) and (anmeldeformular(r.url, r.text) or "signin-service" in pfad or "error" in pfad):
            raise PortalFehler("zugang", "Anmeldung abgelehnt: bitte E-Mail und Passwort prüfen.")
        raise PortalFehler("ablauf", "Die Anmeldung wurde nicht abgeschlossen.")

    # -------------------------------------------------------------- Daten
    def _holen(self, pfad, kopf=None):
        if not self.angemeldet:
            self.anmelden()
        for versuch in (1, 2):
            r = self._anfrage(self.portal + pfad, kopf=kopf)
            if r.status in (401, 403) and versuch == 1:
                self.anmelden()
                continue
            self._pruefe_status(r, "Daten")
            if r.status >= 300:
                raise PortalFehler("portal", f"Das Portal antwortet mit HTTP {r.status}.", status=r.status)
            return r

    def _json(self, pfad, kopf=None):
        try:
            return json.loads(self._holen(pfad, kopf).inhalt)
        except ValueError as fehler:
            raise PortalFehler("portal", "Das Portal hat keine lesbaren Daten geliefert.") from fehler

    def fahrzeuge(self):
        """Liste der VINs, die im Portal freigegeben sind."""
        gefunden = []

        def suche(knoten):
            if isinstance(knoten, dict):
                vin = knoten.get("vin") or knoten.get("vehicleIdentificationNumber")
                if isinstance(vin, str) and re.fullmatch(r"[A-Z0-9]{17}", vin) and vin not in gefunden:
                    gefunden.append(vin)
                knoten = list(knoten.values())
            if isinstance(knoten, list):
                for teil in knoten:
                    suche(teil)

        suche(self._json("/proxy_api/consent/me/vehicles?viewPosition=FRONT_LEFT"))
        return gefunden

    def spitzname(self, vin):
        d = self._json(f"/proxy_api/vum/v2/users/me/relations/{vin}",
                       {"traceid": f"vehicle-relation-fetch-{uuid.uuid4()}"})
        name = (d.get("relation") or {}).get("vehicleNickname") if isinstance(d, dict) else None
        return name if isinstance(name, str) else None

    def datenauftrag(self, vin):
        """Kennung der laufenden Datenanforderung oder None."""
        try:
            d = self._json(f"/proxy_api/euda-apim/datarequest/vehicles/{vin}/metadata/partial")
        except PortalFehler as fehler:
            if fehler.status == 404:
                return None
            raise
        kennung = (d.get("Identifier") or d.get("identifier")) if isinstance(d, dict) else None
        return kennung if isinstance(kennung, str) and re.fullmatch(r"[A-Za-z0-9_\-]{1,100}", kennung) else None

    def liste(self, vin, kennung):
        """Verfügbare Datenpakete: [{name, createdOn}]."""
        try:
            d = self._json(f"/proxy_api/euda-apim/datadelivery/vehicles/{vin}/{kennung}/list", {"type": "partial"})
        except PortalFehler as fehler:
            if fehler.status == 404:
                return []
            raise
        if isinstance(d, dict):
            d = d.get("files") or []
        return [e for e in d if isinstance(e, dict) and re.fullmatch(r"[\w.\- ]{1,200}", str(e.get("name", "")))]

    def laden(self, vin, kennung, name):
        r = self._holen(f"/proxy_api/euda-apim/datadelivery/vehicles/{vin}/{kennung}/download",
                        {"filename": name, "type": "partial"})
        return entpacken(r.inhalt, name)


def entpacken(roh, name):
    """Datensätze (dict mit 'Data') aus einer ZIP- oder JSON-Datei."""
    try:
        if not zipfile.is_zipfile(io.BytesIO(roh)):
            if len(roh) > MAX_JSON:
                raise PortalFehler("portal", f"{name} ist zu groß.")
            return [_datensatz(json.loads(roh.decode("utf-8-sig")), name)]
        saetze, summe = [], 0
        with zipfile.ZipFile(io.BytesIO(roh)) as z:
            for eintrag in sorted(z.infolist(), key=lambda e: e.filename)[:500]:
                if not eintrag.filename.lower().endswith(".json"):
                    continue
                summe += eintrag.file_size
                if summe > MAX_JSON:
                    raise PortalFehler("portal", f"{name} ist entpackt zu groß.")
                saetze.append(_datensatz(json.loads(z.read(eintrag).decode("utf-8-sig")), name))
        if not saetze:
            raise PortalFehler("portal", f"In {name} ist keine JSON-Datei.")
        return saetze
    except (zipfile.BadZipFile, ValueError, RuntimeError, NotImplementedError, RecursionError) as fehler:
        raise PortalFehler("portal", f"{name} konnte nicht gelesen werden.") from fehler


def _datensatz(d, name):
    if not isinstance(d, dict) or not isinstance(d.get("Data"), list):
        raise PortalFehler("portal", f"{name} ist kein Datenpaket des EU-Data-Act-Portals.")
    return d

"""Datenpakete des Portals zusammenführen und für die Anzeige aufbereiten.

Ein Paket ist eine flache Liste {key, dataFieldName, value[, timestampUtc]}. Das
Auto meldet ereignisweise, deshalb enthält ein Paket oft nur einen Teil der
Werte. Je Schlüssel wird der neueste Wert behalten.
"""

import re
from datetime import datetime, timezone

SENTINEL = {2**31 - 1, 2**32 - 2, 2**32 - 1}      # „kein Messwert“
# Kopien aus Ladeauftrags-Berichten: gelten nur, wenn der laufende Wert fehlt.
KOPIEN = {
    "93b55324-6628-36df-8f76-8eba797fc59c", "7bddd5e7-43a4-3878-bd63-9502782f77a5",
    "bd4b6d50-b574-31e6-8141-8787ca5fec8c", "44ed0d61-98c4-36df-b860-b077929a5797",
    "8087d3b7-03bd-350a-95ef-bd8cb3ba20fa", "885d1abd-799d-344a-bf02-0d07c6d6eebf",
    "9e366e14-a8ce-30b4-a204-b573596d1dbf", "0c60a14f-116d-3ccd-b551-940a0814364e",
    "1edd4c7f-90b3-3ca4-a748-3b78132aab1d", "f01dccee-9a1a-3db6-8a99-4e483c604b4c",
    "9ca09c8a-0b43-323c-8ce1-d757480c928c", "1f9c6e86-b4d5-3eb9-8bb2-886298c24a06",
    "cad65f6f-17c5-377b-b030-821ffaf27dd5", "7b149fa0-1cae-35e3-9f81-49656d2393b8",
    "c32ae9c8-b3c1-3334-865e-ddce83159935", "96c211b4-f8fb-3f40-b7cf-6a1cd12cce6d",
    "3581f1e0-580b-3f18-aa73-6fbf037b841e", "0811aa96-26d8-3d5f-8bd7-77be06612d85",
    "f994c025-a69f-39ae-8860-9cb9a2ea9ed8", "b942e990-6a4e-351b-81ce-84e27d13d97a",
    "33bb1490-adbb-3a14-9abf-e68417d46f0b",
}
REICHWEITE_SCHLUESSEL = "0ca40e18-0564-3eda-bcc0-7aee9ef44f04"   # bloßes „value“, immer km
MEILE = 1.609344


def zeitstempel(roh):
    """ISO-Text oder Epoche in Millisekunden -> Unix-Zeit (Sekunden) oder None."""
    s = str(roh or "").strip()
    try:
        if re.fullmatch(r"\d{12,14}", s):
            t = int(s) / 1000
        else:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
            t = (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp()
    except (ValueError, OverflowError, OSError):
        return None
    return t if t > 946_684_800 else None       # 1970er Platzhalter verwerfen


def paketzeit(datensatz, ersatz=None):
    """Jüngste Messzeit im Paket, sonst der Ersatz (Lieferzeit)."""
    zeiten = []
    for e in datensatz.get("Data") or []:
        if not isinstance(e, dict):
            continue
        name = str(e.get("dataFieldName") or "")
        if name.endswith("car_captured_time"):
            zeiten.append(zeitstempel(e.get("value")))
        zeiten.append(zeitstempel(e.get("timestampUtc")))
    return max((z for z in zeiten if z), default=ersatz)


def einfuegen(werte, datensatz, zeit):
    """Trägt ein Paket in werte ein: {key: [name, wert, paketzeit, eigene_zeit]}."""
    for e in datensatz.get("Data") or []:
        if not isinstance(e, dict):
            continue
        key, roh = e.get("key"), e.get("value")
        if not isinstance(key, str) or not key or roh is None or isinstance(roh, (dict, list)):
            continue
        roh = str(roh).lower() if isinstance(roh, bool) else str(roh)
        name = str(e.get("dataFieldName") or key)[:200]
        alt = werte.get(key)
        if alt is None or zeit >= alt[2]:
            werte[key[:80]] = [name, roh[:500], zeit, zeitstempel(e.get("timestampUtc")) or 0]
    return werte


def _typ(s):
    s = s.strip()
    if s.lower() in ("true", "false"):
        return s.lower() == "true"
    if re.fullmatch(r"-?\d{1,15}(\.\d+)?s", s):
        s = s[:-1]
    if re.fullmatch(r"-?\d{1,15}", s):
        return int(s)
    if re.fullmatch(r"-?\d{1,15}\.\d+", s):
        return float(s)
    return s or None


class Felder:
    """Zugriff auf die zusammengeführten Werte über den Feldnamen."""

    def __init__(self, werte):
        self.werte, self.nach_name = werte, {}
        for key, (name, roh, zeit, eigen) in werte.items():
            wert = _typ(roh)
            if wert is None or (not isinstance(wert, (bool, str)) and wert in SENTINEL):
                continue
            rang = (key not in KOPIEN, zeit, eigen)
            self.nach_name.setdefault(name, []).append((rang, key, wert))

    def __call__(self, *namen):
        """Erster vorhandene Name gewinnt."""
        for name in namen:
            liste = self.nach_name.get(name)
            if liste:
                bester = max(r for r, _, _ in liste)
                return min((k, w) for r, k, w in liste if r == bester)[1]
        return None

    def zahl(self, *namen):
        for name in namen:
            w = self(name)
            if isinstance(w, (int, float)) and not isinstance(w, bool):
                return w
        return None

    def hoechste(self, name):
        liste = [(r, w) for r, _, w in self.nach_name.get(name, []) if isinstance(w, (int, float))]
        if not liste:
            return None
        bester = max(r for r, _ in liste)
        return max(w for r, w in liste if r == bester)

    def mit_anfang(self, anfang):
        for name in sorted(self.nach_name):
            if name.startswith(anfang):
                w = self.zahl(name)
                if w is not None:
                    return w
        return None


LADEZUSTAND = {
    "CHARGING_HV_BATTERY": "Lädt", "CHARGINGHVBATTERY": "Lädt", "CHARGING": "Lädt",
    "NOT_READY_FOR_CHARGING": "Nicht ladebereit", "NOTREADYFORCHARGING": "Nicht ladebereit",
    "READY_FOR_CHARGING": "Bereit zum Laden", "READYFORCHARGING": "Bereit zum Laden",
    "DISCHARGING": "Entlädt", "CONSERVATION_CHARGING": "Erhaltungsladen", "CONSERVATIONCHARGING": "Erhaltungsladen",
    "CHARGE_PURPOSE_REACHED_AND_NOT_CONSERVATION_CHARGING": "Ladeziel erreicht",
    "CHARGE_PURPOSE_REACHED_AND_CONSERVATION": "Ladeziel erreicht (wird gehalten)",
    "COMPLETED": "Ladeziel erreicht", "CHARGING_ERROR": "Ladefehler", "ERROR": "Ladefehler",
}
LAEDT = {"Lädt"}
KLIMA = {"OFF": "Aus", "HEATING": "Heizt", "HEATINGAUXILIARY": "Heizt", "HEATING_AUXILIARY": "Heizt",
         "COOLING": "Kühlt", "VENTILATION": "Lüftet"}
TUEREN = {
    "vl": ("FIRST_ROW_LEFT", "open_state_front_left_door", "locked_state_front_left_door"),
    "vr": ("FIRST_ROW_RIGHT", "open_state_front_right_door", "locked_state_front_right_door"),
    "hl": ("SECOND_ROW_LEFT", "open_state_rear_left_door", "locked_state__rear_left_door"),
    "hr": ("SECOND_ROW_RIGHT", "open_state_rear_right_door", "locked_state_rear_right_door"),
}
FENSTER = {
    "vl": ("FIRST_ROW_LEFT", "front_left"), "vr": ("FIRST_ROW_RIGHT", "front_right"),
    "hl": ("SECOND_ROW_LEFT", "rear_left"), "hr": ("SECOND_ROW_RIGHT", "rear_right"),
}


def _marke(wert, *vorsilben):
    if not isinstance(wert, str):
        return None
    w = wert.strip().upper()
    for v in vorsilben:
        w = w.removeprefix(v)
    return w


def _ja(wert):
    return wert if isinstance(wert, bool) else None


def _code(wert, ja, nein):
    return True if wert == ja else False if wert == nein else None


def _km(wert, einheit):
    if wert is None:
        return None
    meilen = isinstance(einheit, str) and "MILE" in einheit.upper()
    return round(wert * MEILE) if meilen else round(wert)


def _liste(f, gruppe, positionen):
    """Listenformat seit 15.12.2026: gruppe.[n].blatt -> {Position: {Blatt: Wert}}."""
    ergebnis = {}
    for n in range(8):
        anfang = f"{gruppe}.[{n}]."
        blaetter = {name[len(anfang):]: f(name) for name in f.nach_name if name.startswith(anfang)}
        if not blaetter:
            continue
        position = _marke(blaetter.get("position"), "POSITION_") or (positionen[n] if n < len(positionen) else str(n))
        ergebnis[position] = blaetter
    return ergebnis


def _alle(werte, erwartet=True):
    """True/False, wenn etwas bekannt ist, sonst None. True nur, wenn alle bekannten passen."""
    bekannt = [w for w in werte if w is not None]
    if not bekannt:
        return None
    return all(w == erwartet for w in bekannt)


def ansicht(werte):
    """Aufbereitung für Webseite und MQTT. Jeder Wert darf None sein."""
    f = Felder(werte)
    reihen = [p for p, *_ in TUEREN.values()]

    # Türen und Fenster
    tueren_neu = _liste(f, "doors", reihen)
    offen, zu_verriegelt = [], []
    for position, offen_alt, schloss_alt in TUEREN.values():
        neu = tueren_neu.get(position, {})
        offen.append(_ja(neu.get("open")) if "open" in neu else _code(f(offen_alt), 2, 3))
        zu_verriegelt.append(_ja(neu.get("locked")) if "locked" in neu else _code(f(schloss_alt), 2, 3))
    fenster_neu = _liste(f, "windows", reihen)
    fenster = []
    for position, alt in FENSTER.values():
        neu = fenster_neu.get(position, {})
        prozent = f.zahl(f"position_{alt}_door_window_lifter")
        if "open" in neu:
            fenster.append(_ja(neu.get("open")))
        elif prozent is not None and 0 <= prozent <= 100:
            fenster.append(prozent > 0)
        else:
            fenster.append(_code(f(f"state_{alt}_door_window_lifter"), 2, 3))

    verriegelt = _ja(f("locked"))
    if verriegelt is None:
        verriegelt = {"LOCKED": True, "UNLOCKED": False}.get(_marke(f("lock_state")))
    if verriegelt is None:
        verriegelt = _alle(zu_verriegelt)

    # Akku und Reichweite
    soc = f.zahl("battery_state_report.soc", "state_of_charge", "battery_level_HV.value",
                 "battery_level_HV.battery_level_HV.value")
    bereich = "battery_state_report.cruising_ranges.[0]."
    reichweite = _km(f.zahl(bereich + "range"), f(bereich + "unit"))
    if reichweite is None:
        reichweite = _km(f.zahl("estimatedcruisingrangeprimary.value"), f("estimatedcruisingrangeprimary.unit"))
    if reichweite is None and REICHWEITE_SCHLUESSEL in werte:
        reichweite = _km(_typ(werte[REICHWEITE_SCHLUESSEL][1]) if re.fullmatch(
            r"\d{1,5}(\.\d+)?", werte[REICHWEITE_SCHLUESSEL][1]) else None, None)
    if reichweite is None:
        reichweite = _km(f.zahl("cruising_range_primary_engine", "range"), None)
    km_stand = _km(f.hoechste("mileage.value"), f("mileage.unit"))
    if km_stand is None:
        km_stand = _km(f.hoechste("mileage"), f("mileage.unit"))

    # Laden
    roh = _marke(f("charging_state_report.current_charge_state", "charging_state"), "CHARGE_STATE_")
    zustand = LADEZUSTAND.get(roh, roh.replace("_", " ").capitalize() if roh else None)
    art = _marke(f("charging_state_report.charge_type", "charging_mode"), "CHARGE_TYPE_")
    leistung = f.zahl("battery_state_report.charge_power")
    if leistung is None and f.zahl("charging_power") is not None:
        leistung = f.zahl("charging_power") / 10
    tempo, einheit = f.zahl("battery_state_report.charge_rate"), str(f("battery_state_report.charge_rate_unit") or "")
    if tempo is not None:
        tempo = _km(tempo * (60 if einheit.endswith("PER_MIN") else 1), einheit)
    rest = f.zahl("battery_state_report.remaining_charging_time_complete")     # Sekunden
    rest = round(rest / 60) if rest is not None and rest >= 0 else f.zahl("remaining_charging_time")
    if rest is not None and not 0 <= rest < 65535:
        rest = None
    stecker = _marke(f("plug_states.[0].plug_connection_state", "plug_state"), "PLUG_CONNECTION_STATE_")
    stecker_zu = _marke(f("plug_states.[0].lock_state"), "PLUG_LOCK_STATE_")

    # Klima
    klima = _marke(f("climatisation_state"), "CLIMATISATION_STATE_")
    innen = f.zahl("in_cabin_temperature.temperature")
    if _marke(f("in_cabin_temperature.measurement_state"), "MEASUREMENT_STATE_") not in (None, "VALID"):
        innen = None
    aussen = f.zahl("outside_temperature")
    aussen = round(aussen / 10 - 273.15, 1) if aussen is not None else f.zahl(
        "outdoor_temperature", "outdoor_temperature.outdoor_temperature")
    scheibe = _marke(f("window_heating_state"), "WINDOW_HEATING_STATE_")

    energie = f.mit_anfang("energy_contents.current_energy_content")
    maximal = f.mit_anfang("energy_contents.maximal_energy_content")
    schutz = _marke(f("setting.bcam_activation"), "BCAM_ACTIVATION_")
    inspektion = f.zahl("maintenance_interval__time_until_inspection",
                        "service_maintenances.[0].due_in_time.current_value")
    inspektion_km = f.zahl("maintenance_interval_distance_until_inspection",
                           "service_maintenances.[0].due_in_distance.current_value")

    if zustand and zustand not in LAEDT:       # alte Ladewerte nicht stehen lassen
        leistung, tempo, rest = 0 if leistung is not None else None, 0 if tempo is not None else None, None

    return {
        "soc": round(soc) if soc is not None and 0 <= soc <= 100 else None,
        "reichweite_km": reichweite,
        "km_stand": km_stand,
        "stand_fahrzeug": max((z for _, _, z, _ in werte.values()), default=None),
        "laden": {
            "zustand": zustand,
            "laeuft": zustand in LAEDT,
            "leistung_kw": leistung,
            "tempo_kmh": tempo,
            "restzeit_min": rest,
            "art": art if art in ("AC", "DC") else None,
            "stecker": _code(stecker, "CONNECTED", "DISCONNECTED"),
            "stecker_verriegelt": _code(stecker_zu, "LOCKED", "UNLOCKED"),
            "ziel": f.zahl("settings.target_soc"),
            "schonmodus": _code(schutz, "ACTIVATED", "DEACTIVATED"),
            "schonziel": f.zahl("battery_care_mode.charge_bcam_threshold"),
        },
        "schloss": {
            "verriegelt": verriegelt,
            "tueren_zu": _alle(offen, False),
            "fenster_zu": _alle(fenster, False),
            "kofferraum_zu": _code(f("open_state_tailgate"), 3, 2),
            "haube_zu": _code(f("open_state_front_engine_bonnet"), 3, 2),
        },
        "klima": {
            "zustand": KLIMA.get(klima),
            "innen": innen,
            "aussen": aussen,
            "heckscheibe": _code(_marke(f("window_heating_state_rear")), "ON", "OFF"),
            "scheiben": _code(scheibe, "ON", "OFF"),
        },
        "akku": {
            "temp_min": f.zahl("min_temperature", "hvbatterytemperature.min_temperature"),
            "temp_max": f.zahl("max_temperature", "hvbatterytemperature.max_temperature"),
            "energie_kwh": energie / 10 if energie is not None else None,
            "maximal_kwh": maximal / 10 if maximal is not None else None,
            "bordnetz_v": f.zahl("boardnetBatteryVoltageIndication"),
        },
        "wartung": {"inspektion_tage": abs(inspektion) if inspektion is not None else None,
                    "inspektion_km": abs(inspektion_km) if inspektion_km is not None else None},
    }


def alle_werte(werte):
    """Alle Rohwerte für den Reiter „Alle Werte“, nach Name sortiert."""
    return [{"name": n, "wert": w, "zeit": z} for n, w, z, _ in sorted(werte.values(), key=lambda e: (e[0], -e[2]))
            if n not in ("vin", "user_id")]

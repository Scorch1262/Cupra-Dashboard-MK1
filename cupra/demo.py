"""Erfundene Daten im Format des Portals (Demo und Selbsttest)."""

import time
from datetime import datetime, timezone

DEMO_VIN = "VSSDEM00000000001"


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def paket(soc=62, laedt=True, t=None, km=4821, vin=DEMO_VIN):
    t = t or time.time()
    felder = {
        "car_captured_time": iso(t),
        "battery_state_report.soc": soc,
        "battery_state_report.charge_power": 10.8 if laedt else 0.0,
        "battery_state_report.charge_rate": 68 if laedt else 0,
        "battery_state_report.charge_rate_unit": "CHARGE_RATE_UNIT_KM_PER_H",
        "battery_state_report.remaining_charging_time_complete": f"{max(0, 80 - soc) * 180 if laedt else 0}s",
        "charging_state_report.current_charge_state":
            "CHARGE_STATE_CHARGING_HV_BATTERY" if laedt else "CHARGE_STATE_NOT_READY_FOR_CHARGING",
        "charging_state_report.charge_type": "CHARGE_TYPE_AC" if laedt else "CHARGE_TYPE_OFF",
        "plug_states.[0].plug_connection_state":
            "PLUG_CONNECTION_STATE_CONNECTED" if laedt else "PLUG_CONNECTION_STATE_DISCONNECTED",
        "plug_states.[0].lock_state": "PLUG_LOCK_STATE_LOCKED" if laedt else "PLUG_LOCK_STATE_UNLOCKED",
        "settings.target_soc": 80,
        "setting.bcam_activation": "BCAM_ACTIVATION_ACTIVATED",
        "battery_care_mode.charge_bcam_threshold": 80,
        "estimatedcruisingrangeprimary.value": round(soc * 4.0),
        "estimatedcruisingrangeprimary.unit": "KM",
        "mileage.value": km,
        "mileage.unit": "KM",
        "locked": "true",
        "open_state_tailgate": 3,
        "open_state_front_engine_bonnet": 3,
        "climatisation_state": "CLIMATISATION_STATE_OFF",
        "in_cabin_temperature.temperature": 17,
        "outdoor_temperature": 4.5,
        "window_heating_state": "WINDOW_HEATING_STATE_OFF",
        "hvbatterytemperature.min_temperature": 14.0,
        "hvbatterytemperature.max_temperature": 16.0,
        "energy_contents.current_energy_content.physical_value": round(soc * 5.2),
        "maintenance_interval__time_until_inspection": 412,
        "maintenance_interval_distance_until_inspection": 25200,
    }
    for n, reihe in enumerate(("FIRST_ROW_LEFT", "FIRST_ROW_RIGHT", "SECOND_ROW_LEFT", "SECOND_ROW_RIGHT")):
        felder.update({f"doors.[{n}].position": reihe, f"doors.[{n}].open": "false",
                       f"doors.[{n}].locked": "true", f"windows.[{n}].position": reihe,
                       f"windows.[{n}].open": "false"})
    return {"vin": vin, "user_id": "demo",
            "Data": [{"key": f"demo-{n}", "dataFieldName": n, "value": str(w)} for n, w in felder.items()]}


def pakete(jetzt=None):
    """Sieben erfundene Tage: tagsüber fahren, nachts laden."""
    jetzt = jetzt or time.time()
    ergebnis, soc, km = [], 70.0, 4500
    for i in range(7 * 24 * 2, -1, -1):
        t = jetzt - i * 1800
        stunde = datetime.fromtimestamp(t).hour
        laedt = (stunde < 5 and soc < 80) or (i == 0)
        if i == 0:
            soc = 62
        elif laedt:
            soc = min(80, soc + 9)
        elif stunde in (7, 17):
            soc -= 3.5
            km += 11
        ergebnis.append((paket(round(soc), laedt, t, km), None, "demo"))
    return ergebnis

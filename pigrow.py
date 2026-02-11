import time
import os
import csv
import smbus2
import bme280
import yaml
import requests  # NEU: Für die HTTP-Steuerung der Steckdose
from influxdb import InfluxDBClient

# =================================================================
#  KONFIGURATION LADEN
# =================================================================

def load_config(file_path='config.yaml'):
    with open(file_path, 'r') as f:
        return yaml.safe_load(f)

config = load_config()

# Variablen aus der Config zuweisen
LOG_DIR = config['system']['log_dir']
MESS_INTERVALL = config['system']['mess_intervall']

INFLUX_HOST = config['influxdb']['host']
INFLUX_PORT = config['influxdb']['port']
INFLUX_DB = config['influxdb']['database']
MEASUREMENT = config['influxdb']['measurement_name']

BME_CONFIG = config['bme_sensors']
DS_CONFIG = config['ds_sensors']

# NEU: Heizungs-Konfiguration laden
HEIZUNG_CONFIG = config.get('heizung', {'aktiv': False}) 

# =================================================================
#  SYSTEM SETUP
# =================================================================

try:
    bus_nr = BME_CONFIG[0]['bus'] if BME_CONFIG else 1
    bus = smbus2.SMBus(bus_nr)
except Exception:
    print("ACHTUNG: I2C Bus Fehler.")

os.system('modprobe w1-gpio')
os.system('modprobe w1-therm')
base_dir = '/sys/bus/w1/devices/'

if not os.path.exists(LOG_DIR):
    os.makedirs(LOG_DIR)

db_client = None
try:
    db_client = InfluxDBClient(host=INFLUX_HOST, port=INFLUX_PORT)
    dbs = db_client.get_list_database()
    if not any(db['name'] == INFLUX_DB for db in dbs):
        db_client.create_database(INFLUX_DB)
    db_client.switch_database(INFLUX_DB)
    print("Verbindung zu InfluxDB hergestellt.")
except Exception as e:
    print(f"ACHTUNG: InfluxDB Fehler: {e}")

# =================================================================
#  FUNKTIONEN
# =================================================================

def get_current_filename():
    datum = time.strftime("%Y-%m-%d")
    return f"{LOG_DIR}/messwerte_{datum}.csv"

def check_and_write_header(filename):
    if not os.path.exists(filename):
        header = ['Timestamp']
        for sens in BME_CONFIG:
            if sens['active']:
                header.extend([f"{sens['name']}_Temp", f"{sens['name']}_Hum", f"{sens['name']}_Press"])
        for sens in DS_CONFIG:
            if sens['active']:
                header.append(f"{sens['name']}_Temp")
        # Optional: Status der Heizung auch in CSV aufnehmen? Hier header.append("Heizung")
        with open(filename, 'w', newline='') as f:
            writer = csv.writer(f, delimiter=';')
            writer.writerow(header)

def write_to_influx(sensor_name, temp=None, hum=None, press=None):
    if db_client is None: return
    json_body = [{
        "measurement": MEASUREMENT,
        "tags": {"sensor": sensor_name},
        "fields": {}
    }]
    if temp is not None: json_body[0]["fields"]["temperature"] = float(temp)
    if hum is not None: json_body[0]["fields"]["humidity"] = float(hum)
    if press is not None: json_body[0]["fields"]["pressure"] = float(press)
    if json_body[0]["fields"]:
        try:
            db_client.write_points(json_body)
        except Exception as e:
            print(f"  -> DB Upload Fehler: {e}")

def get_bme280_value(address):
    try:
        calibration_params = bme280.load_calibration_params(bus, address)
        data = bme280.sample(bus, address, calibration_params)
        return data.temperature, data.humidity, data.pressure
    except: return None, None, None

def get_ds18b20_value(sensor_id):
    device_file = f"{base_dir}{sensor_id}/w1_slave"
    try:
        if not os.path.exists(device_file): return None
        with open(device_file, 'r') as f: lines = f.readlines()
        if "YES" not in lines[0]: return None
        equals_pos = lines[1].find('t=')
        if equals_pos != -1:
            return float(lines[1][equals_pos+2:]) / 1000.0
    except: return None
    return None

# NEU: Funktion zum Schalten der Steckdose
def switch_socket(ip, type, turn_on):
    try:
        if type == "shelly":
            cmd = "on" if turn_on else "off"
            url = f"http://{ip}/relay/0?turn={cmd}"
        elif type == "tasmota":
            cmd = "On" if turn_on else "Off"
            url = f"http://{ip}/cm?cmnd=Power%20{cmd}"
        else:
            return False

        requests.get(url, timeout=2) # Fire and forget, kurzer Timeout
        return True
    except Exception as e:
        print(f"  -> FEHLER Steckdose ({ip}): {e}")
        return False

# =================================================================
#  HAUPTPROGRAMM
# =================================================================

print(f"Starte System mit Intervall: {MESS_INTERVALL}s")
print(f"Heizungssteuerung: {'AKTIV' if HEIZUNG_CONFIG['aktiv'] else 'INAKTIV'}")

# Status-Variable für die Heizung (False = Aus, True = An, None = Unbekannt)
heizung_status = None 

while True:
    try:
        aktuelle_datei = get_current_filename()
        check_and_write_header(aktuelle_datei)
        
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        csv_row = [timestamp]
        
        print("-" * 60)
        print(f"Messung: {timestamp}")

        # 1. BME280
        for sens in BME_CONFIG:
            if sens['active']:
                t, h, p = get_bme280_value(sens['addr'])
                if t is not None:
                    print(f"  > {sens['name']:<15}: {t:>5.1f}°C  {h:>3.0f}%  {p:>4.0f}hPa")
                    csv_row.extend([f"{t:.1f}".replace('.', ','), f"{h:.0f}".replace('.', ','), f"{p:.0f}".replace('.', ',')])
                    write_to_influx(sens['name'], temp=t, hum=h, press=p)
                else:
                    print(f"  > {sens['name']:<15}: -- Fehler --")
                    csv_row.extend(["", "", ""])

# 2. DS18B20 & HEIZUNGSLOGIK
        for sens in DS_CONFIG:
            if sens['active']:
                t = get_ds18b20_value(sens['id'])
                
                # WICHTIG: Alles Folgende darf nur passieren, wenn t NICHT None ist!
                if t is not None:
                    print(f"  > {sens['name']:<15}: {t:>5.1f}°C")
                    csv_row.append(f"{t:.1f}".replace('.', ','))
                    write_to_influx(sens['name'], temp=t)

                    # --- HEIZUNGSLOGIK (Priorität: Zieltemperatur erreichen) ---
                    # Prüfen, ob dies der Sensor für die Heizung ist UND ob Heizung aktiv ist
                    if HEIZUNG_CONFIG.get('aktiv') and sens['name'] == HEIZUNG_CONFIG['sensor_name']:
                        
                        limit_an = HEIZUNG_CONFIG['grenzwerte']['an_unter']    # 19.5
                        limit_aus = HEIZUNG_CONFIG['grenzwerte']['aus_ueber']   # 21.0
                        
                        # Wir ermitteln den GEWÜNSCHTEN Zustand
                        soll_status = heizung_status # Standard: Nichts ändern

                        if t < limit_an:
                            # Wasser ist kalt (< 19.5) -> Auf jeden Fall HEIZEN
                            soll_status = True
                            
                        elif t > limit_aus:
                            # Wasser ist warm genug (> 21.0) -> Auf jeden Fall AUS
                            soll_status = False
                            
                        else:
                            # Wasser ist im "Mittelbereich" (z.B. 20.0 Grad)
                            if heizung_status is None:
                                # ERSTER START DES SKRIPTS
                                # Deine Logik: Wir wollen bis 21°C heizen. 
                                # Da wir noch nicht bei 21°C sind (sonst wären wir im elif oben),
                                # schalten wir ein!
                                print(f"  -> Start im Mittelbereich ({t}°C): Heizen fortsetzen bis {limit_aus}°C.")
                                soll_status = True
                            else:
                                # NORMALBETRIEB
                                # Wir behalten den Zustand bei (Hysterese).
                                # Wenn er heizt, heizt er weiter. Wenn er aus ist, bleibt er aus.
                                soll_status = heizung_status

                        # SCHALTVORGANG DURCHFÜHREN
                        # Wir schalten nur, wenn sich der Wunsch vom aktuellen Status unterscheidet
                        # (ODER wenn wir den Status noch gar nicht kennen, also bei None)
                        if heizung_status is None or soll_status != heizung_status:
                            
                            befehl = "AN" if soll_status else "AUS"
                            print(f"  -> AKTION: Schalte Heizung {befehl} (Temp: {t}°C)")
                            
                            erfolg = switch_socket(HEIZUNG_CONFIG['steckdose_ip'], HEIZUNG_CONFIG['steckdose_typ'], soll_status)
                            
                            if erfolg:
                                heizung_status = soll_status
                                # Kurze Pause, damit die Hardware Zeit hat zu reagieren
                                time.sleep(0.5) 
                            else:
                                print("  -> FEHLER: Steckdose konnte nicht geschaltet werden.")
                        else:
                            zustand_text = "AN" if heizung_status else "AUS"
                            print(f"  -> Heizung bleibt {zustand_text}")
                    # # ----------------------------------

        # CSV speichern
        with open(aktuelle_datei, 'a', newline='') as f:
            csv.writer(f, delimiter=';').writerow(csv_row)
        print("  -> Daten archiviert.")

    except Exception as e:
        print(f"HAUPTFEHLER: {e}")

    time.sleep(MESS_INTERVALL)
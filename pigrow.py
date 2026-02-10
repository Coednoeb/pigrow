import time
import os
import csv
import smbus2
import bme280
from influxdb import InfluxDBClient
import requests
import yaml

# =================================================================
#  KONFIGURATION LADEN
# =================================================================

def load_config(config_file='config.yaml'):
    """Lädt die YAML-Konfigurationsdatei."""
    try:
        with open(config_file, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
        print(f"✓ Konfiguration aus '{config_file}' geladen.")
        return config
    except FileNotFoundError:
        print(f"FEHLER: Konfigurationsdatei '{config_file}' nicht gefunden!")
        exit(1)
    except yaml.YAMLError as e:
        print(f"FEHLER: Fehler beim Parsen der YAML-Datei: {e}")
        exit(1)

# Konfiguration laden
config = load_config()

# Kurzvariablen für einfachere Nutzung
LOG_DIR = config['system']['log_dir']
MESS_INTERVALL = config['system']['mess_intervall']
INFLUX_HOST = config['influxdb']['host']
INFLUX_PORT = config['influxdb']['port']
INFLUX_DB = config['influxdb']['database']
BME_CONFIG = config['bme280_sensoren']
DS_CONFIG = config['ds18b20_sensoren']
WIRELESS_PLUG = config['wireless_plug']

# Wireless Plug Variablen
WIRELESS_PLUG_IP = WIRELESS_PLUG['ip']
WIRELESS_PLUG_PORT = WIRELESS_PLUG['port']
WIRELESS_PLUG_TIMEOUT = WIRELESS_PLUG['timeout']
plug_is_on = False  # Aktueller Zustand der Steckdose

# =================================================================
#  SYSTEM SETUP
# =================================================================

# I2C Bus initialisieren
try:
    bus = smbus2.SMBus(1)
except Exception:
    print("ACHTUNG: I2C Bus Fehler.")

# 1-Wire Setup
os.system('modprobe w1-gpio')
os.system('modprobe w1-therm')
base_dir = '/sys/bus/w1/devices/'

if not os.path.exists(LOG_DIR):
    os.makedirs(LOG_DIR)

# Verbindung zur Datenbank herstellen
db_client = None
try:
    db_client = InfluxDBClient(host=INFLUX_HOST, port=INFLUX_PORT)
    dbs = db_client.get_list_database()
    if not any(db['name'] == INFLUX_DB for db in dbs):
        db_client.create_database(INFLUX_DB)
        print(f"Datenbank '{INFLUX_DB}' erstellt.")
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
                header.append(f"{sens['name']}_Temp")
                header.append(f"{sens['name']}_Hum")
                header.append(f"{sens['name']}_Press")
        for sens in DS_CONFIG:
            if sens['active']:
                header.append(f"{sens['name']}_Temp")
        with open(filename, 'w', newline='') as f:
            writer = csv.writer(f, delimiter=';')
            writer.writerow(header)

def write_to_influx(sensor_name, temp=None, hum=None, press=None):
    """Sendet die Daten an InfluxDB."""
    if db_client is None:
        return

    json_body = [
        {
            "measurement": "klima_daten",
            "tags": {
                "sensor": sensor_name,
            },
            "fields": {}
        }
    ]

    if temp is not None:
        json_body[0]["fields"]["temperature"] = float(temp)
    if hum is not None:
        json_body[0]["fields"]["humidity"] = float(hum)
    if press is not None:
        json_body[0]["fields"]["pressure"] = float(press)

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
    except Exception:
        return None, None, None

def get_ds18b20_value(sensor_id):
    device_file = base_dir + sensor_id + '/w1_slave'
    try:
        if not os.path.exists(device_file): return None
        with open(device_file, 'r') as f: lines = f.readlines()
        if lines[0].strip()[-3:] != 'YES': return None
        equals_pos = lines[1].find('t=')
        if equals_pos != -1:
            return float(lines[1][equals_pos+2:]) / 1000.0
    except: return None
    return None

def control_wireless_plug(state):
    """Schaltet den Wireless Plug ein oder aus."""
    if state not in ['on', 'off']:
        print(f"FEHLER: Ungültiger Zustand '{state}'.")
        return False
    
    try:
        url = f"http://{WIRELESS_PLUG_IP}:{WIRELESS_PLUG_PORT}/cm"
        params = {'cmnd': f'Power {"ON" if state == "on" else "OFF"}'}
        response = requests.get(url, params=params, timeout=WIRELESS_PLUG_TIMEOUT)
        
        if response.status_code == 200:
            print(f"  -> Wireless Plug {'EIN' if state == 'on' else 'AUS'}.")
            return True
        else:
            print(f"  -> FEHLER: HTTP {response.status_code}")
            return False
    except requests.exceptions.ConnectionError:
        print(f"  -> FEHLER: Verbindung zu Plug fehlgeschlagen.")
        return False
    except requests.exceptions.Timeout:
        print(f"  -> FEHLER: Timeout bei Plug-Verbindung.")
        return False
    except Exception as e:
        print(f"  -> FEHLER: {e}")
        return False

# =================================================================
#  HAUPTPROGRAMM
# =================================================================

print("Starte System (CSV + InfluxDB + YAML-Config)...")
print(f"Intervall: {MESS_INTERVALL} Sekunden")

while True:
    try:
        aktuelle_datei = get_current_filename()
        check_and_write_header(aktuelle_datei)
        
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        csv_row = [timestamp]
        
        print("-" * 60)
        print(f"Messung: {timestamp}")

        # 1. BME280 (I2C)
        for sens in BME_CONFIG:
            if sens['active']:
                t, h, p = get_bme280_value(sens['addr'])
                if t is not None:
                    print(f"  > {sens['name']:<15}: {t:>5.1f}°C  {h:>3.0f}%  {p:>4.0f}hPa")
                    csv_row.append(f"{t:.1f}".replace('.', ','))
                    csv_row.append(f"{h:.0f}".replace('.', ','))
                    csv_row.append(f"{p:.0f}".replace('.', ','))
                    write_to_influx(sens['name'], temp=t, hum=h, press=p)
                else:
                    print(f"  > {sens['name']:<15}: -- Fehler --")
                    csv_row.append(""); csv_row.append(""); csv_row.append("")

        # 2. DS18B20 (Wasser)
        for sens in DS_CONFIG:
            if sens['active']:
                t = get_ds18b20_value(sens['id'])
                if t is not None:
                    print(f"  > {sens['name']:<15}: {t:>5.1f}°C")
                    csv_row.append(f"{t:.1f}".replace('.', ','))
                    write_to_influx(sens['name'], temp=t)
                    
                    # --- Temperaturgesteuerte Steckdose ---
                    if WIRELESS_PLUG['temperatur_control']['enabled']:
                        control_sensor = WIRELESS_PLUG['temperatur_control']['sensor']
                        temp_on = WIRELESS_PLUG['temperatur_control']['einschalten_bei']
                        temp_off = WIRELESS_PLUG['temperatur_control']['ausschalten_bei']
                        
                        if sens['name'] == control_sensor:
                            global plug_is_on
                            if t <= temp_on and not plug_is_on:
                                print(f"  -> Steckdose EIN ({t}°C ≤ {temp_on}°C)")
                                control_wireless_plug('on')
                                plug_is_on = True
                            elif t >= temp_off and plug_is_on:
                                print(f"  -> Steckdose AUS ({t}°C ≥ {temp_off}°C)")
                                control_wireless_plug('off')
                                plug_is_on = False
                else:
                    print(f"  > {sens['name']:<15}: -- Fehler --")
                    csv_row.append("")

        # Speichern CSV
        with open(aktuelle_datei, 'a', newline='') as f:
            writer = csv.writer(f, delimiter=';')
            writer.writerow(csv_row)
        print("  -> CSV & DB aktualisiert.")

    except Exception as e:
        print(f"HAUPTFEHLER: {e}")

    time.sleep(MESS_INTERVALL)

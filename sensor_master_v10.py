import time
import os
import csv
import smbus2
import bme280
from influxdb import InfluxDBClient # NEU: Die Bibliothek laden

# =================================================================
#  KONFIGURATION
# =================================================================

LOG_DIR = 'logs'
MESS_INTERVALL = 60 # Wir erhöhen auf 60 Sekunden (Pi Zero schonen)

# --- NEU: InfluxDB Einstellungen ---
INFLUX_HOST = 'localhost'
INFLUX_PORT = 8086
INFLUX_DB   = 'hydro' # Den Namen haben wir vorhin angelegt

# --- 1. BME280 Sensoren (I2C) ---
BME_CONFIG = [
    {'name': 'Terrarium_Innen', 'addr': 0x76, 'bus': 1, 'active': True},  
    {'name': 'Zweiter_BME',     'addr': 0x77, 'bus': 1, 'active': False},
]

# --- 2. DS18B20 Sensoren (Wasserdicht) ---
    # HIER DEINE ID EINTRAGEN:
DS_CONFIG = [
    {'name': 'Wasser_1', 'id': '28-0000003409c8', 'active': True}, 
    {'name': 'Wasser_2', 'id': '28-00000036562b', 'active': True}, 
    {'name': 'Wasser_3', 'id': '28-00000035b0fc', 'active': True}, 
    {'name': 'Wasser_4', 'id': '28-000000388e89', 'active': True}, 
]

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

# NEU: Verbindung zur Datenbank herstellen
db_client = None
try:
    db_client = InfluxDBClient(host=INFLUX_HOST, port=INFLUX_PORT)
    # Wir prüfen, ob die DB existiert, sonst erstellen wir sie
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
    """
    Sendet die Daten an InfluxDB.
    Formatiert die Daten so, dass Grafana sie versteht.
    """
    if db_client is None:
        return

    # Wir bauen das Datenpaket ("JSON Body")
    json_body = [
        {
            "measurement": "klima_daten", # So heißt die Tabelle in der DB
            "tags": {
                "sensor": sensor_name,    # Damit wir in Grafana filtern können
            },
            "fields": {}
        }
    ]

    # Nur Werte einfügen, die auch da sind (Lücken sind okay!)
    if temp is not None:
        json_body[0]["fields"]["temperature"] = float(temp)
    if hum is not None:
        json_body[0]["fields"]["humidity"] = float(hum)
    if press is not None:
        json_body[0]["fields"]["pressure"] = float(press)

    # Wenn wir mindestens einen Wert haben, senden wir ihn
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

# =================================================================
#  HAUPTPROGRAMM
# =================================================================

print("Starte System (CSV + InfluxDB)...")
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
                    
                    # NEU: An InfluxDB senden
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
                    
                    # NEU: An InfluxDB senden (nur Temp)
                    write_to_influx(sens['name'], temp=t)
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

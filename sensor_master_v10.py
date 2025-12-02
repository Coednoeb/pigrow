import time
import os
import csv
import smbus2
import bme280

# =================================================================
#  KONFIGURATION
# =================================================================

LOG_DIR = 'logs'
MESS_INTERVALL = 30 

# --- 1. BME280 Sensoren (I2C) ---
# Adresse ist meist 0x76 oder 0x77 (mit 'i2cdetect -y 1' prüfen)
# SDA (Data): Pin 3 (GPIO 2)
# SCL (Clock): Pin 5 (GPIO 3)

BME_CONFIG = [
    {'name': 'Terrarium_Innen', 'addr': 0x76, 'active': True},  
    {'name': 'Zweiter_BME',     'addr': 0x77, 'active': False}, # Platzhalter
]

# --- 2. DS18B20 Sensoren (Wasserdicht / 1-Wire) --- GPIO 17 (Pin 11)
# mit ls /sys/bus/w1/devices/
DS_CONFIG = [
    # HIER DEINE ID EINTRAGEN:
    {'name': 'Wasser_1', 'id': '28-0000003409c8', 'active': True}, 
    {'name': 'Wasser_2',  'id': '28-00000036562b',     'active': True},
    {'name': 'Wasser_3',  'id': '28-00000035b0fc',     'active': True},
    {'name': 'Wasser_4',  'id': '28-000000388e89',     'active': True},
]

# =================================================================
#  SYSTEM SETUP
# =================================================================

# I2C Bus initialisieren (Port 1 ist Standard beim Pi)
try:
    bus = smbus2.SMBus(1)
except Exception:
    print("ACHTUNG: I2C Bus konnte nicht geöffnet werden. (raspi-config geprüft?)")

# 1-Wire Setup (für DS18B20)
os.system('modprobe w1-gpio')
os.system('modprobe w1-therm')
base_dir = '/sys/bus/w1/devices/'

if not os.path.exists(LOG_DIR):
    os.makedirs(LOG_DIR)

# =================================================================
#  FUNKTIONEN
# =================================================================

def get_current_filename():
    datum = time.strftime("%Y-%m-%d")
    return f"{LOG_DIR}/messwerte_{datum}.csv"

def check_and_write_header(filename):
    if not os.path.exists(filename):
        header = ['Timestamp']
        
        # Header für BME280 (Temp + Hum + Druck)
        for sens in BME_CONFIG:
            if sens['active']:
                header.append(f"{sens['name']}_Temp")
                header.append(f"{sens['name']}_Hum")
                header.append(f"{sens['name']}_Press")
        
        # Header für DS18B20 (Nur Temp)
        for sens in DS_CONFIG:
            if sens['active']:
                header.append(f"{sens['name']}_Temp")
                
        with open(filename, 'w', newline='') as f:
            writer = csv.writer(f, delimiter=';')
            writer.writerow(header)

def get_bme280_value(address):
    """Liest den BME280 über I2C aus"""
    try:
        # Kalibrierungsdaten laden (sollte man eigentlich cachen, aber so ist es sicherer bei Wechseln)
        calibration_params = bme280.load_calibration_params(bus, address)
        
        # Messen
        data = bme280.sample(bus, address, calibration_params)
        
        # Werte extrahieren
        return data.temperature, data.humidity, data.pressure
    except Exception:
        return None, None, None

def get_ds18b20_value(sensor_id):
    """Liest den wasserdichten Sensor aus dem System-Pfad"""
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

print("Starte Master-System (BME280 + DS18B20)...")
print(f"Log-Ordner: {LOG_DIR}/")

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
                else:
                    print(f"  > {sens['name']:<15}: -- Fehler --")
                    csv_row.append("")

        # Speichern
        with open(aktuelle_datei, 'a', newline='') as f:
            writer = csv.writer(f, delimiter=';')
            writer.writerow(csv_row)
        print("  -> Gespeichert.")

    except Exception as e:
        print(f"HAUPTFEHLER: {e}")

    time.sleep(MESS_INTERVALL)

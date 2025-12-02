import time
import os
import csv
import smbus2
import bme280

# =================================================================
#  KONFIGURATION
# =================================================================

LOG_DIR = 'logs'
MESS_INTERVALL = 20  # Wie oft wir MESSEN (und im Terminal anzeigen)

# --- NEU: Delta-Logging Einstellungen ---
# Nur speichern, wenn sich Werte um mindestens so viel ändern:
DELTA_TEMP = 0.5   # Grad Celsius
DELTA_HUM  = 2.0   # Prozent
DELTA_PRESS = 2.0  # hPa

# Zwangsspeichern (Heartbeat):
# Auch ohne Änderung speichern nach X Sekunden (3600 = 1 Stunde)
FORCE_LOG_INTERVAL = 3600 

# --- Sensoren ---
BME_CONFIG = [
    {'name': 'Terrarium_Innen', 'addr': 0x76, 'active': True},  
    {'name': 'Zweiter_BME',     'addr': 0x77, 'active': False},
]

DS_CONFIG = [
    {'name': 'Aquarium_Wasser', 'id': '28-3c01d6076e0a', 'active': True}, 
    {'name': 'Reserve_Wasser',  'id': 'PLATZHALTER',     'active': False},
]

# =================================================================
#  SYSTEM SETUP & VARS
# =================================================================

try:
    bus = smbus2.SMBus(1)
except Exception:
    print("ACHTUNG: I2C Bus Fehler.")

os.system('modprobe w1-gpio')
os.system('modprobe w1-therm')
base_dir = '/sys/bus/w1/devices/'

if not os.path.exists(LOG_DIR):
    os.makedirs(LOG_DIR)

# Speicher für Delta-Vergleich
letzte_werte = {} 
letzter_speicher_zeitpunkt = 0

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

def get_bme280_value(address):
    try:
        cal = bme280.load_calibration_params(bus, address)
        data = bme280.sample(bus, address, cal)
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

def check_delta(name, wert, typ):
    """Prüft, ob sich der Wert signifikant geändert hat"""
    global letzte_werte
    
    key = f"{name}_{typ}" # Z.B. "Terrarium_Innen_Temp"
    alt = letzte_werte.get(key)
    
    # Update den letzten Wert immer für den nächsten Vergleich
    if wert is not None:
        # Wenn wir noch gar keinen alten Wert haben -> Änderung!
        if alt is None:
            return True
            
        diff = abs(wert - alt)
        
        if typ == 'Temp' and diff >= DELTA_TEMP: return True
        if typ == 'Hum' and diff >= DELTA_HUM: return True
        if typ == 'Press' and diff >= DELTA_PRESS: return True
        
    return False

def update_letzte_werte(aktuelle_messung):
    """Speichert die aktuellen Werte als 'Alt' für die nächste Runde"""
    global letzte_werte
    # Wir kopieren einfach alles ins Gedächtnis
    for key, value in aktuelle_messung.items():
        if value is not None:
            letzte_werte[key] = value

# =================================================================
#  HAUPTPROGRAMM
# =================================================================

print("Starte Delta-Logging System...")
print(f"Log-Ordner: {LOG_DIR}/")
print(f"Schwellwerte: {DELTA_TEMP}°C | {DELTA_HUM}% | {DELTA_PRESS}hPa")

while True:
    try:
        aktuelle_datei = get_current_filename()
        check_and_write_header(aktuelle_datei)
        
        jetzt = time.time()
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        
        # Datensammler für diese Runde
        csv_row = [timestamp]
        messwerte_dieser_runde = {} # Zum Vergleich nötig
        
        speichern_noetig = False
        grund_fuer_save = ""

        print("-" * 60)
        print(f"Messung: {timestamp}")

        # --- 1. MESSEN (BME280) ---
        for sens in BME_CONFIG:
            if sens['active']:
                t, h, p = get_bme280_value(sens['addr'])
                
                # Terminal Ausgabe
                if t is not None:
                    print(f"  > {sens['name']:<15}: {t:>5.1f}°C  {h:>3.0f}%  {p:>4.0f}hPa")
                    csv_row.append(f"{t:.1f}".replace('.', ','))
                    csv_row.append(f"{h:.0f}".replace('.', ','))
                    csv_row.append(f"{p:.0f}".replace('.', ','))
                    
                    # Werte merken für Delta Check
                    messwerte_dieser_runde[f"{sens['name']}_Temp"] = t
                    messwerte_dieser_runde[f"{sens['name']}_Hum"] = h
                    messwerte_dieser_runde[f"{sens['name']}_Press"] = p
                    
                    # Checken ob Änderung groß genug
                    if check_delta(sens['name'], t, 'Temp'): speichern_noetig = True
                    if check_delta(sens['name'], h, 'Hum'):  speichern_noetig = True
                    
                else:
                    print(f"  > {sens['name']:<15}: -- Fehler --")
                    csv_row.append(""); csv_row.append(""); csv_row.append("")

        # --- 2. MESSEN (DS18B20) ---
        for sens in DS_CONFIG:
            if sens['active']:
                t = get_ds18b20_value(sens['id'])
                
                if t is not None:
                    print(f"  > {sens['name']:<15}: {t:>5.1f}°C")
                    csv_row.append(f"{t:.1f}".replace('.', ','))
                    
                    messwerte_dieser_runde[f"{sens['name']}_Temp"] = t
                    if check_delta(sens['name'], t, 'Temp'): speichern_noetig = True
                    
                else:
                    print(f"  > {sens['name']:<15}: -- Fehler --")
                    csv_row.append("")

        # --- 3. ENTSCHEIDUNG: SPEICHERN? ---
        
        # Heartbeat Check (Ist die letzte Speicherung lange her?)
        zeit_seit_save = jetzt - letzter_speicher_zeitpunkt
        if zeit_seit_save >= FORCE_LOG_INTERVAL:
            speichern_noetig = True
            grund_fuer_save = "(Zeitablauf)"
        elif speichern_noetig:
            grund_fuer_save = "(Delta erkannt)"

        if speichern_noetig:
            # Ab in die CSV
            with open(aktuelle_datei, 'a', newline='') as f:
                writer = csv.writer(f, delimiter=';')
                writer.writerow(csv_row)
            
            print(f"  -> [GESPEICHERT] {grund_fuer_save}")
            
            # Gedächtnis updaten & Timer resetten
            update_letzte_werte(messwerte_dieser_runde)
            letzter_speicher_zeitpunkt = jetzt
        else:
            print(f"  -> [Nicht gespeichert] Änderungen zu klein.")

    except Exception as e:
        print(f"HAUPTFEHLER: {e}")

    time.sleep(MESS_INTERVALL)
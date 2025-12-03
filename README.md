piGrow

Monitoring von Hydroponischen Systemen.

Features:   +Deltalogging, 
            +Hybridlogging: InfluxDB für die Echtzeitabfrage über Grafana.
                            lokale csv-Logdateien werden parallel gespeichert.
            +Auslesen von: Temperatursensor (DS18b20) 
                          Luftfeuchtigkeit (BME280)

HW: RaspberryPi Zero 2W 
    DS18b20 (1Wire)
    BME280 (I2C)

SW: Python3
    InfluxDB (1.8)
    Grafana
^
```mermaid
graph TD
    Sensors["Sensoren (BME280 / DS18B20)"] -->|I2C & 1-Wire| Pi("Raspberry Pi Zero 2W")
    
    Pi -->|"Python Skript"| Influx[("InfluxDB")]
    Pi -->|"Python Skript"| CSV{{"Tägliche CSV Datei"}}
    
    Influx -->|Echtzeitabfrage| Grafana["Grafana Dashboard"]
    CSV -.->|"Langzeitspeicherung / Backup"| User(("Du"))
    Grafana -->|Browser| User
```
```markdown
### Pin-Belegung (I2C & 1-Wire)

Hier sind die **physischen Pins** am Raspberry Pi Header, die du verbinden musst.
*(Zählung: Pin 1 ist der eckige Lötpunkt, ungerade Zahlen innen, gerade außen).*

| Schnittstelle | Physischer Pin | GPIO Name | Funktion | Kabel-Farbe (Üblich) |
| :--- | :---: | :---: | :--- | :--- |
| **I2C** | **3** | GPIO 2 | **SDA** (Daten BME280) | 🔵 Blau/Grün |
| **I2C** | **5** | GPIO 3 | **SCL** (Takt BME280) | 🟡 Gelb |
| **GND** | **6** | Ground | Masse (-) | ⚫ Schwarz |
| **1-Wire** | **11** | GPIO 17 | **Data** (DS18B20) | ⚪ Weiß/Gelb |

> **Hinweis:** Der 4.7kΩ Widerstand für den DS18B20 muss zwischen **Pin 1 (3.3V)**
```
**Installation (Repository klonen):**	
```bash    		
git clone [https://github.com/DEIN_USER/pigrow.git](https://github.com/DEIN_USER/pigrow.git)
cd pigrow
```

**Umgebung einrichten:**
```bash
python3 -m venv myenv
source myenv/bin/activate
pip install -r requirements.txt
```
**Datenbank vorbereiten (InfluxDB installieren (siehe Wiki) und DB anlegen):**
```bash
influx -execute 'CREATE DATABASE terrarium'
```

**Service installieren:**
```bash
sudo cp wetterstation.service.example /etc/systemd/system/wetterstation.service
sudo systemctl enable --now wetterstation.service
```

**Grafana Import:**
Importiere die Datei dashboard.json in Grafana, um das fertige Layout zu erhalten.

**1Wire Setup**
```bash
   sudo nano /boot/firmware/config.txt
```
# Beispiel für GPIO 17 (Pin 11):
dtoverlay=w1-gpio,gpiopin=17 

**I2C Setup**
```bash
   sudo raspi-config
```
(3) Interface Options
|__(I5) I2C -> Enable
# **piGrow**

Monitoring von hydroponischen Systemen. 

Features:   
* Deltalogging  
* Hybridlogging: 
    * InfluxDB für die Echtzeitabfrage über Grafana. 
    * lokale csv-Logdateien werden parallel gespeichert. 
* Auslesen von: 
    * Temperatursensor (DS18b20) 
    * Luftfeuchtigkeit (BME280) 


HW: 
* RaspberryPi Zero 2W 
* DS18b20 (1Wire) 
* BME280 (I2C) 


SW: 
* Python3 
* InfluxDB (1.8) 
* Grafana


```mermaid
graph LR
    A[BME280 Sensor] -->|I2C| B(Raspberry Pi Zero 2W)
    C[DS18B20 Sensor] -->|1-Wire| B
    B -->|Python Skript| D(Daten)
    D --> E{InfluxDB} 
    D --> F(CSV-backup)
    E --> G[Grafana Dashboard]
    User((User)) -->|Browser| G
```

```markdown
### Pin-Belegung (I2C & 1-Wire) 
PIN 06  ->  GND     ->  Ground
PIN 11  ->  1Wire   ->  GPIO17 
PIN 03  ->  I2C     ->  GPIO2-SDA
PIN 05  ->  I2C     ->  GPIO3-SDL
> **Hinweis:** Der 4.7kΩ Widerstand für den DS18B20 muss zwischen **Vcc (3.3V)** und **Datenpin** 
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

**1Wire Setup(*)**
```bash
sudo nano /boot/firmware/config.txt 
``` 
Beispiel für GPIO 17 (Pin 11): 

```
dtoverlay=w1-gpio,gpiopin=17 
```

**I2C Setup(*)**
```bash
sudo raspi-config
```
```
(3) Interface Options 
|__(I5) I2C -> Enable
```

**(*)Reboot durchführen**
```bash
sudo reboot 
``` 
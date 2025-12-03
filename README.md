piGrow

Monitoring von Hydroponischen Systemen.
HW: RaspberryPi Zero 2W 
    DS18b20 (1Wire)
    BME280 (I2C)

SW: Python3
    InfluxDB (1.8)
    Grafana
^
Pinbelegung:
PIN 11 - DS18b20 (1Wire)
PIN YX - BME280 (I2C)

```mermaid
graph LR
    A[BME280 Sensor] -->|I2C| B(Raspberry Pi Zero 2W)
    C[DS18B20 Sensor] -->|1-Wire| B
    B -->|Python Skript| D{InfluxDB}
    D -->|Daten| E[Grafana Dashboard]
    User((Du)) -->|Browser| E
```

Installation (Repository klonen):	
    		
git clone [https://github.com/DEIN_USER/pigrow.git](https://github.com/DEIN_USER/pigrow.git)
cd pigrow


Umgebung einrichten:

python3 -m venv myenv
source myenv/bin/activate
pip install -r requirements.txt

Datenbank vorbereiten (InfluxDB installieren (siehe Wiki) und DB anlegen):

influx -execute 'CREATE DATABASE terrarium'


Service installieren:

sudo cp wetterstation.service.example /etc/systemd/system/wetterstation.service
sudo systemctl enable --now wetterstation.service


Grafana Import:

Importiere die Datei dashboard.json in Grafana, um das fertige Layout zu erhalten.
hier stehen bald schlaue sachen
kleine änderung



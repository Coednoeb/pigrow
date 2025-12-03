piGrow

Monitoring von Hydroponischen Systemen.
Features:   Deltalogging, 
            Hybridlogging: InfluxDB für die Echtzeitabfrage über Grafana.
                           lokale csv-Logdateien werden parallel gespeichert.

            Auslesen von: Temperatursensor (DS18b20) 
                          Luftfeuchtigkeit (BME280)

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
graph TD
    Sensors[Sensoren (BME280 / DS18B20)] -->|I2C & 1-Wire| Pi(Raspberry Pi Zero 2W)
    
    Pi -->|Python Skript| Influx[(InfluxDB)]
    Pi -->|Python Skript| CSV{{Tägliche CSV Datei}}
    
    Influx -->|Echtzeitabfrage| Grafana[Grafana Dashboard]
    CSV -.->|tägliche Erstellung / Backup| User((User))
    Grafana -->|Browser| User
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



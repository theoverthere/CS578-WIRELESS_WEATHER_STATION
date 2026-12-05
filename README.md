Wireless Weather Station — CS578

Overview:
A Raspberry Pi-based wireless weather station that uses Bluetooth Low Energy (BLE) to transmit live weather measurements and respond to historical data requests.

Current Implementation:
Custom 20-byte binary weather packet.
Packet serialization and deserialization.
Sequence numbers for packet loss detection.
Mock temperature, humidity, and pressure measurements.
Custom BLE GATT service and characteristics.
Live weather notifications at one-second intervals.
BLE advertising and adapter discovery.
Mock historical report request and response.

Requirements:
Raspberry Pi with BLE support
Raspberry Pi OS
Python 3
BlueZ
D-Bus
PyGObject / GLib

Install system dependencies on Raspberry Pi OS:
sudo apt update
sudo apt install bluez python3-dbus python3-gi

Running the Server:
bluetoothctl power on
python3 main.py

Total packet size: 20 bytes.
Python struct format: <HIfffH



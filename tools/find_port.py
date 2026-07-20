# tools/find_port.py — หา COM port ของ ESP32
import serial.tools.list_ports

ports = list(serial.tools.list_ports.comports())
if not ports:
    print("ไม่พบ COM port ใดเลย")
else:
    print("COM ports ที่พบ:\n")
    for p in ports:
        print(f"  {p.device:12}  {p.description}")
    print("\nนำ port ไปใส่ใน config.py → COM_PORT")

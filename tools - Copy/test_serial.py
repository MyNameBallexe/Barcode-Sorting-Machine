# tools/test_serial.py — ทดสอบส่งคำสั่งไป ESP32 และรับ LDR
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import time
import config
from serial_comm import SerialComm

comm = SerialComm(config.COM_PORT, config.BAUD_RATE)
time.sleep(1)

print("=== Test Serial ===")
for cmd in ["L", "R", "L", "PING"]:
    print(f"ส่ง: {cmd}")
    comm.send(cmd)
    time.sleep(0.3)
    for _ in range(10):
        r = comm.read_response()
        if r:
            print(f"  ESP32: {r}")
        time.sleep(0.05)
    time.sleep(0.8)

print("\nรอ LDR 3 วินาที...")
end = time.time() + 3
while time.time() < end:
    comm.read_response()   # ดักจับ LDR:xxx
    time.sleep(0.1)

print(f"LDR ล่าสุด: {comm.ldr_value}")
comm.close()

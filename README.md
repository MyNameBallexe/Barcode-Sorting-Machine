# Barcode Sorting System — v2.0

ESP32-S3 + กล้อง USB + LDR + Web Dashboard

## โครงสร้างไฟล์

```
barcode_sorter/
│
├── main.py                ← รันตัวนี้เพื่อเริ่มระบบ
├── app.py                 ← Flask Web Server  (รันแยก)
├── config.py              ← ตั้งค่าทุกอย่างที่นี่
├── camera.py              ← จัดการกล้อง (Thread)
├── barcode_reader.py      ← decode บาร์โค้ด (9 variants)
├── serial_comm.py         ← ส่ง/รับ Serial + อ่าน LDR
├── logger.py              ← บันทึก Excel + แจ้ง Web
├── esp32_s3_sorter.ino    ← อัพโหลดลง ESP32-S3
│
├── templates/
│   ├── index.html         ← Dashboard + LDR gauge
│   └── products.html      ← จัดการสินค้า
│
└── tools/
    ├── find_camera.py
    ├── find_roi.py
    ├── find_port.py
    └── test_serial.py
```

---

## ขั้นตอนติดตั้ง

### 1. ติดตั้ง Python Libraries
```bash
pip install opencv-python pyzbar pyserial flask openpyxl pandas requests
# Linux เพิ่ม: sudo apt install libzbar0
# Mac เพิ่ม: brew install zbar
```

### 2. หา index กล้อง
```bash
python tools/find_camera.py
```
→ ใส่ใน `config.py → CAMERA_INDEX`

### 3. หา COM Port ESP32
```bash
python tools/find_port.py
```
→ ใส่ใน `config.py → COM_PORT`

### 4. อัพโหลดโค้ดลง ESP32-S3
- เปิด `esp32_s3_sorter.ino` ใน Arduino IDE
- Board: **ESP32S3 Dev Module**
- ติดตั้ง Library: **ESP32Servo**
- อัพโหลด

### 5. เดินสาย
| ESP32-S3 Pin | อุปกรณ์ |
|---|---|
| GPIO 16 | Servo ซ้าย (Signal) |
| GPIO 17 | Servo ขวา (Signal) |
| GPIO 4 | LDR (ต่อ voltage divider 10kΩ ลง GND) |
| GND | GND ทุกตัว |
| 5V / VIN | Servo power (แนะนำ power supply แยก) |

วงจร LDR:
```
3.3V ──┬── LDR ──── GPIO 4
       └── 10kΩ ─── GND
```

### 6. เลือก ROI
```bash
python tools/find_roi.py
```
→ ใส่ค่าใน `config.py → ROI_X, ROI_Y, ROI_W, ROI_H`

### 7. เพิ่มสินค้า
รัน app.py แล้วเปิด http://localhost:5050/products

### 8. รันระบบ
Terminal 1 (Flask):
```bash
python app.py
```
Terminal 2 (Scanner):
```bash
python main.py
```

---

## Protocol ESP32 Serial

| ทิศทาง | ข้อความ | ความหมาย |
|---|---|---|
| PC → ESP32 | `L\n` | เปิด lane ซ้าย |
| PC → ESP32 | `R\n` | เปิด lane ขวา |
| PC → ESP32 | `UNKNOWN\n` | บาร์โค้ดไม่รู้จัก |
| ESP32 → PC | `LDR:xxx\n` | ค่าแสง 0–4095 (ทุก 500ms) |
| ESP32 → PC | `OK:L\n` | ยืนยันรับคำสั่ง L |
| ESP32 → PC | `OK:R\n` | ยืนยันรับคำสั่ง R |

## Delay รวม

| ขั้นตอน | เวลา |
|---|---|
| Camera Thread | ~33ms |
| Decode บาร์โค้ด | ~10ms |
| Serial send | < 1ms |
| **รวม** | **~44ms** |

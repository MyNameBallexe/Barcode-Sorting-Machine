# ============================================================
#  config.py  —  ตั้งค่า Hardware เท่านั้น
#  ข้อมูลสินค้าทั้งหมดอยู่ใน inventory.xlsx (sheet: Products)
# ============================================================

# --- กล้อง ---
CAMERA_INDEX = 1
FRAME_WIDTH  = 720
FRAME_HEIGHT = 480
FRAME_FPS    = 30

# --- พื้นที่แสกน ---
ROI_X = 150
ROI_Y = 100
ROI_W = 340
ROI_H = 280

# --- Serial / ESP32 ---
COM_PORT  = "COM10"
BAUD_RATE = 115200

# --- Cooldown (วินาที) กันสแกนซ้ำ ---
SCAN_COOLDOWN = 3.0

# --- คำสั่งเมื่อสแกนบาร์โค้ดที่ไม่อยู่ใน Products ---
UNKNOWN_COMMAND = "UNKNOWN"

# --- Web Dashboard ---
WEB_HOST = "localhost"
WEB_PORT = 5050

# --- LDR ---
LDR_ENABLED = True

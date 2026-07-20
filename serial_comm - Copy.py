# ============================================================
#  serial_comm.py  —  ส่ง/รับข้อมูลกับ ESP32 ผ่าน Serial
#
#  LDR protocol: ESP32 ส่ง "LDR:1\n" (สว่าง) หรือ "LDR:0\n" (มืด)
#  คำสั่ง: "123\n" (ซ้าย), "456\n" (ขวา), "UNKNOWN\n", "PING\n"
# ============================================================

import threading
import time
import serial
import serial.tools.list_ports


class SerialComm:
    def __init__(self, port: str, baud: int = 115200):
        self._port    = port
        self._baud    = baud
        self._ser     = None
        self._lock    = threading.Lock()

        # LDR state: True=สว่าง, False=มืด, None=ยังไม่มีข้อมูล
        self._ldr_on : bool | None = None
        # timestamp ล่าสุดที่รับ LDR (ใช้ตรวจ timeout)
        self._ldr_ts : float = 0.0

        self._connect()

    # ----------------------------------------------------------
    def _connect(self):
        try:
            self._ser = serial.Serial(
                self._port,
                self._baud,
                timeout=0.05,
            )
            print(f"[Serial] เชื่อมต่อ {self._port} @ {self._baud} baud สำเร็จ")
        except serial.SerialException as e:
            print(f"[Serial] ⚠️  เปิด {self._port} ไม่ได้: {e}")
            print("[Serial]    ระบบจะรันต่อโดยไม่มี Serial (mock mode)")
            self._ser = None

    # ----------------------------------------------------------
    def send(self, command: str):
        """ส่ง command ไป ESP32 เช่น '123', '456', 'UNKNOWN'"""
        if not self._ser:
            print(f"[Serial-Mock] ส่ง: {command}")
            return
        try:
            with self._lock:
                self._ser.write((command + "\n").encode())
        except Exception as e:
            print(f"[Serial] ส่งไม่ได้: {e}")

    # ----------------------------------------------------------
    def read_response(self) -> str | None:
        """
        อ่านข้อความจาก ESP32 (non-blocking)
        - "LDR:1" → เก็บ ldr_on=True  (สว่าง) → คืน None
        - "LDR:0" → เก็บ ldr_on=False (มืด)   → คืน None
        - อื่นๆ   → คืน string ให้ main.py พิมพ์
        """
        if not self._ser:
            return None
        try:
            with self._lock:
                if self._ser.in_waiting == 0:
                    return None
                line = self._ser.readline().decode("utf-8", errors="ignore").strip()
            if not line:
                return None
            if line.startswith("LDR:"):
                val = line[4:].strip()
                if val == "1":
                    self._ldr_on = True
                    self._ldr_ts = time.monotonic()
                elif val == "0":
                    self._ldr_on = False
                    self._ldr_ts = time.monotonic()
                return None   # ไม่ต้องแสดงใน console
            return line
        except Exception:
            return None

    # ----------------------------------------------------------
    @property
    def ldr_on(self) -> bool | None:
        """
        True  = สว่าง
        False = มืด
        None  = ยังไม่ได้รับสัญญาณ หรือ timeout (>5 วิ ไม่มีข้อมูล)
        """
        if self._ldr_ts > 0 and (time.monotonic() - self._ldr_ts) > 5.0:
            return None   # ESP32 หายไป
        return self._ldr_on

    # compat กับโค้ดเก่าที่อ่าน ldr_value (คืน 1/0/None)
    @property
    def ldr_value(self) -> int | None:
        v = self.ldr_on
        if v is None:
            return None
        return 1 if v else 0

    # ----------------------------------------------------------
    def close(self):
        if self._ser and self._ser.is_open:
            self._ser.close()
        print("[Serial] ปิด Serial แล้ว")


# ----------------------------------------------------------
def list_ports():
    ports = serial.tools.list_ports.comports()
    if not ports:
        print("[Serial] ไม่พบ COM port")
        return
    for p in ports:
        print(f"  {p.device:10}  {p.description}")

# ============================================================
#  camera.py  —  Background capture thread (anti-freeze edition)
#
#  ปัญหาที่แก้:
#  1. _update loop ไม่มี throttle → CPU 100% → กล้อง driver timeout → ค้าง
#     แก้: ใส่ time.sleep เล็กน้อยตาม target fps
#  2. get_frame() คืน reference เดิม → draw_ui วาดทับ frame ที่ thread กำลังเขียน
#     แก้: copy frame ก่อนคืน (thread-safe)
#  3. cap.read() ค้างนาน (กล้อง disconnect, USB glitch)
#     แก้: นับ fail_count → reconnect อัตโนมัติ
#  4. __init__ ไม่มี timeout → ค้างตั้งแต่เริ่ม
#     แก้: เปิดกล้องใน thread แยก + timeout 5 วิ
#  5. MSMF backend ค้างเป็นครั้งคราวบน Windows
#     แก้: fallback ลำดับ MSMF → DSHOW → default
# ============================================================

import cv2
import time
import threading
import numpy as np
import config


class CameraStream:
    # จำนวน frame ที่อ่านไม่ได้ติดกันก่อน reconnect
    MAX_FAIL = 30
    # หน่วงระหว่าง reconnect (วิ)
    RECONNECT_DELAY = 2.0

    def __init__(self, src=0, width=720, height=480, fps=30):
        self._src    = src
        self._width  = width
        self._height = height
        self._fps    = fps

        self._lock     = threading.Lock()
        self._ret      = False
        self._frame    = None
        self._running  = True
        self._fail_cnt = 0

        # blank frame กันโปรแกรมพังตอน get_frame() ก่อนกล้องพร้อม
        self._blank = np.zeros((height, width, 3), dtype=np.uint8)
        cv2.putText(self._blank, "Camera initializing...",
                    (20, height // 2),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (100, 100, 100), 2)

        self._cap = None
        self._open_camera()   # เปิดครั้งแรก

        # เริ่ม capture thread
        self._thread = threading.Thread(target=self._update, daemon=True, name="CamThread")
        self._thread.start()

    # ----------------------------------------------------------
    def _open_camera(self) -> bool:
        """เปิดกล้อง — ลอง backend ตามลำดับ คืน True ถ้าสำเร็จ"""
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None
            time.sleep(0.3)

        # ลำดับ backend: MSMF (Win native) → DSHOW → default
        backends = []
        try:
            backends.append(("MSMF",    cv2.CAP_MSMF))
        except AttributeError:
            pass
        try:
            backends.append(("DSHOW",   cv2.CAP_DSHOW))
        except AttributeError:
            pass
        backends.append(("DEFAULT", cv2.CAP_ANY))

        for bname, backend in backends:
            try:
                cap = cv2.VideoCapture(self._src, backend)
            except Exception:
                continue

            if not cap.isOpened():
                cap.release()
                continue

            cap.set(cv2.CAP_PROP_FRAME_WIDTH,  self._width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self._height)
            cap.set(cv2.CAP_PROP_FPS,          self._fps)
            # buffer=1 → ได้ frame ล่าสุดเสมอ ไม่มีคิวค้าง
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

            # optional camera tuning จาก config
            for attr, prop in [
                ("CAM_BRIGHTNESS", cv2.CAP_PROP_BRIGHTNESS),
                ("CAM_CONTRAST",   cv2.CAP_PROP_CONTRAST),
                ("CAM_EXPOSURE",   cv2.CAP_PROP_EXPOSURE),
            ]:
                if hasattr(config, attr):
                    cap.set(prop, getattr(config, attr))

            # ทดสอบอ่าน frame จริง (timeout ผ่าน thread)
            result = [False, None]
            def _try_read():
                result[0], result[1] = cap.read()
            t = threading.Thread(target=_try_read, daemon=True)
            t.start()
            t.join(timeout=4.0)   # รอไม่เกิน 4 วิ

            if not t.is_alive() and result[0] and result[1] is not None:
                self._cap = cap
                rw  = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                rh  = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                rfps = cap.get(cv2.CAP_PROP_FPS)
                print(f"[Camera] ✅ {bname}  index={self._src}  {rw}x{rh} @ {rfps:.0f}fps")
                with self._lock:
                    self._ret   = result[0]
                    self._frame = result[1].copy()
                self._fail_cnt = 0
                return True
            else:
                if t.is_alive():
                    print(f"[Camera] ⚠️  {bname} timeout — ลอง backend ถัดไป")
                cap.release()

        print(f"[Camera] ❌ เปิดกล้อง index {self._src} ไม่ได้ (ทุก backend)")
        return False

    # ----------------------------------------------------------
    def _update(self):
        """
        Capture loop — วิ่งใน background thread
        - throttle ตาม fps เพื่อไม่ให้ CPU ทำงานเต็ม
        - นับ fail → reconnect อัตโนมัติ
        """
        interval = 1.0 / max(self._fps, 15)   # ช่วงเวลาต่ำสุดระหว่าง frame

        while self._running:
            t0 = time.monotonic()

            if self._cap is None or not self._cap.isOpened():
                print("[Camera] กล้องหาย — รอ reconnect...")
                time.sleep(self.RECONNECT_DELAY)
                self._open_camera()
                continue

            ret, frame = self._cap.read()

            if ret and frame is not None:
                with self._lock:
                    self._ret      = True
                    self._frame    = frame   # เก็บ raw (copy ทำใน get_frame)
                    self._fail_cnt = 0
            else:
                self._fail_cnt += 1
                if self._fail_cnt >= self.MAX_FAIL:
                    print(f"[Camera] อ่าน frame ไม่ได้ {self._fail_cnt} ครั้งติด → reconnect")
                    self._fail_cnt = 0
                    self._open_camera()
                    continue

            # throttle: หน่วงเพื่อให้ loop ไม่เกิน target fps
            elapsed = time.monotonic() - t0
            sleep_t = interval - elapsed
            if sleep_t > 0:
                time.sleep(sleep_t)

    # ----------------------------------------------------------
    def get_frame(self):
        """
        คืน (ret, frame) — frame เป็น copy ใหม่เสมอ
        ป้องกัน race condition เมื่อ main loop วาดทับ
        คืน blank frame ถ้ากล้องยังไม่พร้อม
        """
        with self._lock:
            if self._ret and self._frame is not None:
                return True, self._frame.copy()
        return False, self._blank.copy()

    # ----------------------------------------------------------
    @property
    def is_opened(self) -> bool:
        return self._cap is not None and self._cap.isOpened()

    # ----------------------------------------------------------
    def stop(self):
        self._running = False
        self._thread.join(timeout=3)
        if self._cap is not None:
            self._cap.release()
            self._cap = None
        print("[Camera] ปิดกล้องแล้ว")

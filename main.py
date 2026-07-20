# ============================================================
#  main.py  —  โปรแกรมหลัก รันตัวนี้อย่างเดียวพอ
#  ข้อมูลสินค้าโหลดจาก Excel (reload อัตโนมัติทุก 10 วิ)
# ============================================================

import cv2
import time
import threading
import config

from camera         import CameraStream
from barcode_reader import decode
from serial_comm    import SerialComm
from logger         import log_scan, get_product_map, get_product_info


# ================================================================
#  Product cache — reload จาก Excel ทุก RELOAD_INTERVAL วินาที
# ================================================================
RELOAD_INTERVAL = 10   # วินาที

_product_map  : dict = {}   # {barcode: esp32_command}
_product_info : dict = {}   # {barcode: {product_name, category, lane_label, esp32_command}}
_cache_lock   = threading.Lock()


def _reload_products():
    global _product_map, _product_info
    pm = get_product_map()
    pi = get_product_info()
    with _cache_lock:
        _product_map  = pm
        _product_info = pi
    return len(pm)


def _reload_loop():
    """background thread — reload product ทุก RELOAD_INTERVAL วิ"""
    while True:
        time.sleep(RELOAD_INTERVAL)
        try:
            n = _reload_products()
            print(f"[Reload] โหลด {n} สินค้าจาก Excel")
        except Exception as e:
            print(f"[Reload] ⚠️  {e}")


# ================================================================
def classify(barcode_data: str) -> tuple[str, str]:
    """
    คืน (esp32_command, lane_label)
    ถ้าไม่พบใน Products → ("UNKNOWN", "-")
    """
    with _cache_lock:
        info = _product_info.get(barcode_data)
    if info:
        return info["esp32_command"], info["lane_label"]
    return config.UNKNOWN_COMMAND, "-"


# ================================================================
def draw_ui(frame, results, roi_x, roi_y, roi_w, roi_h, last_info, ldr_val=None):
    h, w = frame.shape[:2]

    # กรอบ ROI
    cv2.rectangle(frame,
                  (roi_x, roi_y),
                  (roi_x + roi_w, roi_y + roi_h),
                  (255, 130, 0), 2)
    cv2.putText(frame, "SCAN ZONE",
                (roi_x, roi_y - 8),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 130, 0), 2)

    # กรอบบาร์โค้ดที่เจอ
    for r in results:
        cv2.rectangle(frame, (r.x, r.y), (r.x + r.w, r.y + r.h), (0, 255, 0), 2)
        cv2.putText(frame, r.data, (r.x, r.y - 8),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 0), 2)

    # สถานะล่าสุด
    cv2.putText(frame, last_info, (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 210, 255), 2)

    # LDR
    if ldr_val is not None:
        txt = f"LDR: {ldr_val}"
        (tw, _), _ = cv2.getTextSize(txt, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
        cv2.putText(frame, txt, (w - tw - 10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 180), 2)

    # จำนวนสินค้าในระบบ
    with _cache_lock:
        n = len(_product_map)
    cv2.putText(frame, f"Products: {n}  |  Q=quit",
                (10, h - 10),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (160, 160, 160), 1)
    return frame


# ================================================================
def main():
    print("=" * 52)
    print("  Barcode Sorting System  v3.0")
    print("=" * 52)

    # โหลดสินค้าครั้งแรก
    n = _reload_products()
    if n == 0:
        print("[Warning] ยังไม่มีสินค้าใน Excel — เพิ่มได้ที่ http://localhost:5050/products")
    else:
        print(f"[Excel] โหลด {n} สินค้า")

    # เริ่ม background reload thread
    t = threading.Thread(target=_reload_loop, daemon=True)
    t.start()

    # เปิดกล้อง
    cam = CameraStream(
        src    = config.CAMERA_INDEX,
        width  = config.FRAME_WIDTH,
        height = config.FRAME_HEIGHT,
        fps    = config.FRAME_FPS,
    )
    time.sleep(1)

    # เปิด Serial
    comm = SerialComm(config.COM_PORT, config.BAUD_RATE)

    last_barcode   = ""
    last_scan_time = 0.0
    last_info      = "รอสแกน..."

    print("\nระบบพร้อม! เริ่มแสกน...\n")

    try:
        while True:
            ret, frame = cam.get_frame()
            if not ret or frame is None:
                time.sleep(0.01)
                continue

            results = decode(
                frame,
                roi_x = config.ROI_X,
                roi_y = config.ROI_Y,
                roi_w = config.ROI_W,
                roi_h = config.ROI_H,
            )

            now = time.time()

            for r in results:
                if r.data == last_barcode and (now - last_scan_time) < config.SCAN_COOLDOWN:
                    continue

                cmd, lane_label = classify(r.data)
                comm.send(cmd)

                last_barcode   = r.data
                last_scan_time = now

                # ดึงข้อมูลสินค้า
                with _cache_lock:
                    info = _product_info.get(r.data, {})
                pname    = info.get("product_name", r.data)
                category = info.get("category",     "-")

                if cmd == config.UNKNOWN_COMMAND:
                    last_info = f"[UNKNOWN] {r.data}"
                    print(f"[{time.strftime('%H:%M:%S')}] ⚠️  ไม่พบสินค้า: {r.data}")
                else:
                    last_info = f"CMD:{cmd}  {pname}  [{lane_label}]"
                    print(f"[{time.strftime('%H:%M:%S')}] "
                          f"{r.data} → {pname} | lane:{lane_label} | cmd:{cmd}")

                log_scan(
                    barcode      = r.data,
                    product_name = pname,
                    category     = category,
                    lane         = lane_label,
                    esp32_cmd    = cmd,
                )

            # อ่าน response / LDR
            resp = comm.read_response()
            if resp:
                print(f"[ESP32] {resp}")

            ldr = comm.ldr_value if config.LDR_ENABLED else None
            frame = draw_ui(frame, results,
                            config.ROI_X, config.ROI_Y,
                            config.ROI_W, config.ROI_H,
                            last_info, ldr)

            cv2.imshow("Barcode Sorting System", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

    finally:
        cam.stop()
        comm.close()
        cv2.destroyAllWindows()
        print("\nปิดระบบเรียบร้อย")


if __name__ == "__main__":
    main()

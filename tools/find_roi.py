# tools/find_roi.py — ลากเลือก ROI แล้วคัดลอกค่าใส่ config.py
import cv2, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import config

cap = cv2.VideoCapture(config.CAMERA_INDEX)
ret, frame = cap.read()
cap.release()
if not ret:
    print("เปิดกล้องไม่ได้ — ตรวจสอบ CAMERA_INDEX ใน config.py")
    sys.exit(1)

print("ลากเลือก ROI แล้วกด ENTER หรือ SPACE เพื่อยืนยัน (ESC = ยกเลิก)")
roi = cv2.selectROI("Select ROI", frame, fromCenter=False, showCrosshair=True)
cv2.destroyAllWindows()

x, y, w, h = roi
if w and h:
    print(f"\nใส่ค่าต่อไปนี้ใน config.py:")
    print(f"  ROI_X = {x}")
    print(f"  ROI_Y = {y}")
    print(f"  ROI_W = {w}")
    print(f"  ROI_H = {h}")
else:
    print("ยกเลิก")

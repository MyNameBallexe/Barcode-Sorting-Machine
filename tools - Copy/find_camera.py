# tools/find_camera.py — หา index กล้องที่ใช้ได้
import cv2

print("กำลังค้นหากล้อง (index 0–5)...\n")
for i in range(6):
    cap = cv2.VideoCapture(i, cv2.CAP_MSMF)
    if cap.isOpened():
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        print(f"  ✅ index {i}  —  {w}x{h} @ {fps:.0f}fps")
        cap.release()
    else:
        print(f"  ❌ index {i}  —  ไม่พบ")
print("\nนำ index ไปใส่ใน config.py → CAMERA_INDEX")

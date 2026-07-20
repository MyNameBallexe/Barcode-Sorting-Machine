# ============================================================
#  logger.py  —  Excel เป็น source of truth เดียว
#
#  Sheet "Log"      — ประวัติการสแกนทุกครั้ง
#  Sheet "Products" — ทะเบียนสินค้า (เพิ่ม/แก้/ลบได้ผ่านเว็บ)
#
#  ไม่มี default data ใดๆ ทั้งสิ้น
# ============================================================

import os
import threading
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from datetime import datetime

import config

DB_FILE = "inventory.xlsx"

# คอลัมน์ sheet Log
LOG_HEADERS = ["timestamp", "barcode", "product_name", "category", "lane", "esp32_cmd"]
# คอลัมน์ sheet Products
PROD_HEADERS = ["barcode", "product_name", "category", "lane_label", "esp32_command"]

_lock = threading.Lock()

HDR_FONT  = Font(bold=True, color="FFFFFF")
HDR_FILL  = PatternFill("solid", start_color="1A2B4A")
HDR_ALIGN = Alignment(horizontal="center", vertical="center")
CELL_ALIGN = Alignment(horizontal="center", vertical="center")


# ================================================================
#  สร้าง / ซ่อมแซม Excel
# ================================================================
def _ensure_excel():
    """
    สร้างไฟล์ใหม่ถ้ายังไม่มี
    ถ้ามีอยู่แล้วตรวจว่า sheet ครบ ถ้าขาดก็เพิ่ม
    ไม่ใส่ข้อมูลใด ๆ ลงไป นอกจาก header
    """
    if not os.path.exists(DB_FILE):
        wb = openpyxl.Workbook()
        # sheet แรกที่ openpyxl สร้างอัตโนมัติ → เปลี่ยนชื่อเป็น Log
        ws_log = wb.active
        ws_log.title = "Log"
        _write_header(ws_log, LOG_HEADERS, [22, 18, 25, 15, 12, 12])

        ws_prod = wb.create_sheet("Products")
        _write_header(ws_prod, PROD_HEADERS, [22, 28, 18, 14, 16])

        wb.save(DB_FILE)
        print(f"[Excel] สร้าง {DB_FILE} ใหม่ (ว่างเปล่า)")
        return

    # ไฟล์มีอยู่แล้ว — ตรวจ sheet
    wb = openpyxl.load_workbook(DB_FILE)
    changed = False

    if "Log" not in wb.sheetnames:
        ws_log = wb.create_sheet("Log", 0)
        _write_header(ws_log, LOG_HEADERS, [22, 18, 25, 15, 12, 12])
        changed = True

    if "Products" not in wb.sheetnames:
        ws_prod = wb.create_sheet("Products")
        _write_header(ws_prod, PROD_HEADERS, [22, 28, 18, 14, 16])
        changed = True

    if changed:
        wb.save(DB_FILE)


def _write_header(ws, headers: list, widths: list):
    ws.append(headers)
    for cell in ws[1]:
        cell.font      = HDR_FONT
        cell.fill      = HDR_FILL
        cell.alignment = HDR_ALIGN
    for col_letter, w in zip("ABCDEFGH", widths):
        ws.column_dimensions[col_letter].width = w


# ================================================================
#  Log sheet — บันทึกการสแกน
# ================================================================
def _write_log_row(record: dict):
    with _lock:
        try:
            wb = openpyxl.load_workbook(DB_FILE)
            ws = wb["Log"]
            row = [
                record["timestamp"],
                record["barcode"],
                record.get("product_name", "Unknown"),
                record.get("category",     "-"),
                record.get("lane",         "-"),
                record.get("esp32_cmd",    "-"),
            ]
            ws.append(row)
            last_row   = ws.max_row
            fill_color = "EFF6FF" if last_row % 2 == 0 else "FFFFFF"
            for cell in ws[last_row]:
                cell.fill      = PatternFill("solid", start_color=fill_color)
                cell.alignment = CELL_ALIGN
            wb.save(DB_FILE)
        except Exception as e:
            print(f"[Excel] บันทึก Log ไม่ได้: {e}")


def log_scan(
    barcode:      str,
    product_name: str = "Unknown",
    category:     str = "-",
    lane:         str = "-",      # label เช่น "ซ้าย", "ขวา"
    esp32_cmd:    str = "-",      # คำสั่งจริงที่ส่ง เช่น "123", "456"
):
    """บันทึกประวัติการสแกน (เรียกจาก main.py)"""
    record = {
        "timestamp":    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "barcode":      barcode,
        "product_name": product_name,
        "category":     category,
        "lane":         lane,
        "esp32_cmd":    esp32_cmd,
    }
    threading.Thread(target=_write_log_row, args=(record,), daemon=True).start()
    return record   # คืนให้ app.py ใช้ push ไป websocket ถ้าต้องการ


# ================================================================
#  Products sheet — CRUD
# ================================================================
def read_products() -> list[dict]:
    """อ่านสินค้าทั้งหมดจาก sheet Products"""
    _ensure_excel()
    try:
        wb = openpyxl.load_workbook(DB_FILE, read_only=True)
        ws = wb["Products"]
        result = []
        for row in ws.iter_rows(min_row=2, values_only=True):
            bc = row[0]
            if bc is None or str(bc).strip() == "":
                continue
            result.append({
                "barcode":       str(bc).strip(),
                "product_name":  str(row[1] or "").strip(),
                "category":      str(row[2] or "-").strip(),
                "lane_label":    str(row[3] or "-").strip(),
                "esp32_command": str(row[4] or "UNKNOWN").strip(),
            })
        wb.close()
        return result
    except Exception as e:
        print(f"[Excel] อ่าน Products ไม่ได้: {e}")
        return []


def _save_all_products(products: list[dict]):
    """เขียน Products sheet ใหม่ทั้งหมด (ใช้ภายใน)"""
    with _lock:
        wb = openpyxl.load_workbook(DB_FILE)
        ws = wb["Products"]
        # ลบข้อมูลเก่าทิ้ง (เก็บแค่ header row)
        if ws.max_row > 1:
            ws.delete_rows(2, ws.max_row - 1)
        # เขียนใหม่
        for p in products:
            ws.append([
                p.get("barcode",       ""),
                p.get("product_name",  ""),
                p.get("category",      "-"),
                p.get("lane_label",    "-"),
                p.get("esp32_command", "UNKNOWN"),
            ])
        # จัด style แถวข้อมูล
        for row_idx in range(2, ws.max_row + 1):
            fill_color = "EFF6FF" if row_idx % 2 == 0 else "FFFFFF"
            for cell in ws[row_idx]:
                cell.fill      = PatternFill("solid", start_color=fill_color)
                cell.alignment = CELL_ALIGN
        wb.save(DB_FILE)


def upsert_product(product: dict):
    """เพิ่มหรืออัปเดตสินค้า (ถ้า barcode ซ้ำ จะแทนที่)"""
    products = read_products()
    products = [p for p in products if p["barcode"] != product["barcode"]]
    products.append(product)
    _save_all_products(products)


def delete_product(barcode: str):
    """ลบสินค้าออกจาก Products"""
    products = read_products()
    products = [p for p in products if p["barcode"] != barcode]
    _save_all_products(products)


# ================================================================
#  Helpers สำหรับ main.py
# ================================================================
def get_product_map() -> dict:
    """
    คืน {barcode: esp32_command}
    อ่านจาก Excel ทุกครั้ง เพื่อให้ main.py เห็นการแก้ไขล่าสุดเสมอ
    """
    return {p["barcode"]: p["esp32_command"] for p in read_products()}


def get_product_info() -> dict:
    """
    คืน {barcode: {"product_name", "category", "lane_label", "esp32_command"}}
    """
    return {p["barcode"]: p for p in read_products()}


# ================================================================
_ensure_excel()

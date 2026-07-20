# ============================================================
#  app.py  —  Flask Web Server
#  แหล่งข้อมูล: inventory.xlsx เท่านั้น (2 sheets: Log, Products)
#
#  GET  /                       → Dashboard
#  GET  /products               → จัดการสินค้า
#  GET  /api/today_date         → วันที่วันนี้
#  GET  /api/records/today      → log วันนี้ + seq_no
#  GET  /api/records/summary    → สรุปรายวัน
#  POST /api/add                → logger.py push log ใหม่ (realtime update)
#  GET  /api/products           → รายการสินค้าทั้งหมด
#  POST /api/products           → เพิ่มสินค้า
#  PUT  /api/products/<bc>      → แก้ไขสินค้า
#  DELETE /api/products/<bc>    → ลบสินค้า
#  GET  /api/ldr                → ค่า LDR ล่าสุด
#  POST /api/ldr                → ESP32 push ค่า LDR
# ============================================================

import os
from datetime import datetime, date

import pandas as pd
import openpyxl
from openpyxl.styles import PatternFill, Alignment
from flask import Flask, jsonify, request, render_template

import config
from logger import (
    _ensure_excel, read_products, upsert_product, delete_product,
    log_scan, DB_FILE,
    HDR_FILL, HDR_FONT, HDR_ALIGN, CELL_ALIGN,
)

app = Flask(__name__, template_folder="templates")

_ldr_latest: dict = {"value": None, "ts": None}


# ================================================================
#  Helpers
# ================================================================
def _read_log_df() -> pd.DataFrame:
    try:
        df = pd.read_excel(DB_FILE, sheet_name="Log", dtype={"barcode": str})
        if df.empty:
            return pd.DataFrame()
        df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
        return df.dropna(subset=["timestamp"]).reset_index(drop=True)
    except Exception:
        return pd.DataFrame()


def _append_log_row(data: dict):
    """เพิ่ม row ใน sheet Log โดยตรง (ใช้เมื่อ logger.py push ผ่าน /api/add)"""
    wb = openpyxl.load_workbook(DB_FILE)
    ws = wb["Log"]
    row = [
        data.get("timestamp",    datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        data.get("barcode",      ""),
        data.get("product_name", "Unknown"),
        data.get("category",     "-"),
        data.get("lane",         "-"),
        data.get("esp32_cmd",    "-"),
    ]
    ws.append(row)
    last_row   = ws.max_row
    fill_color = "EFF6FF" if last_row % 2 == 0 else "FFFFFF"
    for cell in ws[last_row]:
        cell.fill      = PatternFill("solid", start_color=fill_color)
        cell.alignment = CELL_ALIGN
    wb.save(DB_FILE)


# ================================================================
#  Pages
# ================================================================
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/products")
def products_page():
    return render_template("products.html")


# ================================================================
#  /api/today_date
# ================================================================
@app.route("/api/today_date")
def today_date():
    return jsonify({"date": date.today().isoformat()})


# ================================================================
#  /api/records/today
# ================================================================
@app.route("/api/records/today")
def records_today():
    df = _read_log_df()
    if df.empty:
        return jsonify([])
    mask     = df["timestamp"].dt.date == date.today()
    df_today = df[mask].copy().reset_index(drop=True)
    result   = []
    for i, r in df_today.iterrows():
        result.append({
            "seq_no":       i + 1,
            "timestamp":    r["timestamp"].strftime("%H:%M:%S"),
            "barcode":      str(r.get("barcode",      "")),
            "product_name": str(r.get("product_name", "")),
            "category":     str(r.get("category",     "")),
            "lane":         str(r.get("lane",         "-")),
            "esp32_cmd":    str(r.get("esp32_cmd",    "-")),
        })
    return jsonify(result)


# ================================================================
#  /api/records/summary
# ================================================================
@app.route("/api/records/summary")
def records_summary():
    df = _read_log_df()
    if df.empty:
        return jsonify([])
    df["date"] = df["timestamp"].dt.date
    g = (
        df.groupby("date")
        .agg(total_scans=("barcode", "count"),
             unique_products=("barcode", "nunique"))
        .reset_index()
        .sort_values("date", ascending=False)
    )
    g["date"] = g["date"].astype(str)
    return jsonify(g.to_dict("records"))


# ================================================================
#  /api/add  — logger.py เรียก (บันทึก log แล้ว notify web)
# ================================================================
@app.route("/api/add", methods=["POST"])
def api_add():
    data = request.json or {}
    if not data.get("barcode"):
        return jsonify({"error": "barcode required"}), 400
    if not data.get("timestamp"):
        data["timestamp"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    # logger.py เขียน Excel แล้ว ไม่ต้องเขียนซ้ำ
    # endpoint นี้ไว้รับ notification เพื่อ real-time dashboard เท่านั้น
    return jsonify({"success": True, "timestamp": data["timestamp"]})


# ================================================================
#  /api/products  CRUD
# ================================================================
@app.route("/api/products", methods=["GET"])
def api_products_get():
    return jsonify(read_products())


@app.route("/api/products", methods=["POST"])
def api_products_add():
    data = request.json or {}
    bc   = (data.get("barcode") or "").strip()
    name = (data.get("product_name") or "").strip()
    if not bc or not name:
        return jsonify({"error": "กรุณากรอก barcode และชื่อสินค้า"}), 400
    # ตรวจซ้ำ
    if any(p["barcode"] == bc for p in read_products()):
        return jsonify({"error": f"barcode '{bc}' มีอยู่ในระบบแล้ว"}), 409
    upsert_product({
        "barcode":       bc,
        "product_name":  name,
        "category":      (data.get("category") or "-").strip(),
        "lane_label":    (data.get("lane_label") or "-").strip(),
        "esp32_command": (data.get("esp32_command") or "UNKNOWN").strip(),
    })
    return jsonify({"success": True})


@app.route("/api/products/<barcode>", methods=["PUT"])
def api_products_update(barcode):
    data = request.json or {}
    data["barcode"] = barcode
    for key in ("barcode", "product_name", "category", "lane_label", "esp32_command"):
        if key in data and isinstance(data[key], str):
            data[key] = data[key].strip()
    upsert_product(data)
    return jsonify({"success": True})


@app.route("/api/products/<barcode>", methods=["DELETE"])
def api_products_delete(barcode):
    delete_product(barcode)
    return jsonify({"success": True})


# ================================================================
#  /api/ldr
# ================================================================
@app.route("/api/ldr", methods=["GET"])
def ldr_get():
    return jsonify(_ldr_latest)


@app.route("/api/ldr", methods=["POST"])
def ldr_push():
    data = request.json or {}
    val  = data.get("value")
    if val is None:
        return jsonify({"error": "value required"}), 400
    _ldr_latest["value"] = int(val)
    _ldr_latest["ts"]    = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return jsonify({"success": True})


# ================================================================
if __name__ == "__main__":
    _ensure_excel()
    print(f"[Web] http://localhost:{config.WEB_PORT}")
    app.run(debug=False, port=config.WEB_PORT, host="0.0.0.0")

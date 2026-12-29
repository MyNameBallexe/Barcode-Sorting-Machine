// ============================================================
//  esp32_s3_sorter.ino
//  Board  : ESP32-S3 Dev Module
//  Library: ESP32Servo  (ติดตั้งผ่าน Arduino Library Manager)
//
//  การเชื่อมต่อ:
//    Servo ซ้าย   → GPIO 16
//    Servo ขวา    → GPIO 17
//    LDR (Digital) → GPIO 3   (ต่อ DO/OUT ของ LDR module)
//
//  LDR Module (KY-018 หรือ LM393):
//    VCC → 3.3V,  GND → GND,  DO → GPIO 3
//    ปรับ Potentiometer บน module เพื่อตั้ง threshold
//    DO = LOW  (0) → มีแสง (สว่าง)
//    DO = HIGH (1) → ไม่มีแสง (มืด)
//    * หมายเหตุ: LDR module ส่วนใหญ่ logic กลับ (active LOW)
//               ดูข้อมูล datasheet ของ module ที่ใช้
//
//  Protocol (Serial 115200):
//    PC  → ESP32 : "123\n"     → เปิด lane ซ้าย
//                  "456\n"     → เปิด lane ขวา
//                  "UNKNOWN\n" → ไม่รู้จัก (อยู่ idle)
//                  "PING\n"    → ทดสอบ
//    ESP32 → PC  : "LDR:1\n"  → สว่าง  (DO=LOW → invert → 1)
//                  "LDR:0\n"  → มืด    (DO=HIGH → invert → 0)
//                  "OK:123\n"  → ยืนยันรับคำสั่ง
//                  "OK:456\n"
//                  "READY\n"   → บอร์ดพร้อม
// ============================================================

#include <ESP32Servo.h>

// ---- Pin ----
#define PIN_SERVO_L   16
#define PIN_SERVO_R   17
#define PIN_LDR        3    // Digital input จาก DO ของ LDR module

// ---- Servo มุม ----
#define SERVO_IDLE    90    // ตำแหน่งกลาง (ปิด)
#define SERVO_OPEN    45    // มุมเปิดช่องทาง
#define HOLD_MS     1500    // ms ที่ค้าง Servo ก่อนกลับ idle

// ---- LDR ----
#define LDR_INTERVAL  300   // ส่งสถานะ LDR ทุกกี่ ms

Servo servoL;
Servo servoR;

String       inputBuf     = "";
unsigned long servoLResetAt = 0;
unsigned long servoRResetAt = 0;
unsigned long lastLdrSend   = 0;
int          lastLdrState  = -1;   // ป้องกันส่งซ้ำเมื่อค่าไม่เปลี่ยน


// ================================================================
void setup() {
  Serial.begin(115200);
  delay(200);

  // Servo timer
  ESP32PWM::allocateTimer(0);
  ESP32PWM::allocateTimer(1);
  servoL.setPeriodHertz(50);
  servoR.setPeriodHertz(50);
  servoL.attach(PIN_SERVO_L, 500, 2400);
  servoR.attach(PIN_SERVO_R, 500, 2400);
  servoL.write(SERVO_IDLE);
  servoR.write(SERVO_IDLE);

  // LDR pin
  pinMode(PIN_LDR, INPUT);

  Serial.println("READY");
}


// ================================================================
void loop() {
  // ---- อ่านคำสั่งจาก PC ----
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      inputBuf.trim();
      if (inputBuf.length() > 0) {
        handleCommand(inputBuf);
        inputBuf = "";
      }
    } else {
      inputBuf += c;
    }
  }

  // ---- คืน Servo กลับ idle ----
  unsigned long now = millis();
  if (servoLResetAt > 0 && now >= servoLResetAt) {
    servoL.write(SERVO_IDLE);
    servoLResetAt = 0;
  }
  if (servoRResetAt > 0 && now >= servoRResetAt) {
    servoR.write(SERVO_IDLE);
    servoRResetAt = 0;
  }

  // ---- ส่งสถานะ LDR ----
  // DO ของ LDR module: LOW = สว่าง, HIGH = มืด (active LOW)
  // เราส่ง 1 = สว่าง, 0 = มืด ให้ PC เข้าใจง่าย
  if (now - lastLdrSend >= LDR_INTERVAL) {
    int raw    = digitalRead(PIN_LDR);        // 0=LOW(สว่าง), 1=HIGH(มืด)
    int light  = (raw == LOW) ? 1 : 0;       // invert: 1=สว่าง, 0=มืด

    // ส่งทุก interval (ให้ PC รู้ว่า ESP32 ยังทำงานอยู่)
    Serial.print("LDR:");
    Serial.println(light);
    lastLdrSend  = now;
    lastLdrState = light;
  }
}


// ================================================================
void handleCommand(String cmd) {
  cmd.trim();

  if (cmd == "123") {
    servoL.write(SERVO_OPEN);
    servoLResetAt = millis() + HOLD_MS;
    Serial.println("OK:123");

  } else if (cmd == "456") {
    servoR.write(SERVO_OPEN);
    servoRResetAt = millis() + HOLD_MS;
    Serial.println("OK:456");

  } else if (cmd == "UNKNOWN") {
    // บาร์โค้ดไม่รู้จัก — คง idle
    Serial.println("UNKNOWN_BARCODE");

  } else if (cmd == "PING") {
    Serial.println("PONG");

  } else {
    Serial.print("ERR:");
    Serial.println(cmd);
  }
}

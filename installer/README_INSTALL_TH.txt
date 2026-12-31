DidisTuningSuite 1.0 (1.0.0) — Windows x86

ใหม่ในรุ่นนี้
• Calibration → Live Table แยก Injector PW, Ignition Timing และ Lambda Measured ออกจากตารางจูน
• RNA MapPack แยกกลุ่ม Ignition Main, Fuel, Knock, ฯลฯ โดย Ignition Low/High และ Lambda 1–6 ไม่แสดงซ้ำ
• Import KP เป็นกลุ่มเดิม รองรับ 8-bit, 16-bit, 32-bit และสเกลทศนิยมตาม definition ที่ตรวจสอบได้
• Ctrl+O เปิด BIN ภายนอก, Ctrl+S บันทึก Draft, Ctrl+Shift+S บันทึก BIN ใหม่สำหรับตารางที่รองรับและแก้ไขได้ ไม่ทับต้นฉบับ
• Ctrl+H ดู Hexdump ของ BIN ภายนอกแบบ read only; Ignition ที่ยืนยันแล้วใช้ 0.1°
• ใช้แถบชื่อหน้าต่าง Windows ปกติ ย่อเข้า Taskbar ได้
• F3 เชื่อมต่อหรือ Disconnect; ใช้ J2534 ตาม driver และ adapter ที่เลือกใน ECU

คลังส่วนตัว
1. อัปเดตโปรแกรมเป็น 1.0 ก่อน
2. File → Import Library ZIP แล้วเลือกชุด DidisTuningSuite_1.0_Private_Library.zip หรือชุดส่วนตัว 0.7.43 เดิม ไม่ต้องแตก ZIP
3. File → ORI Library เปิด ORI อีกครั้ง จะโหลด RNA Phase 5 MapPack อัตโนมัติเมื่อไฟล์ตรง SHA-256 และ descriptor ที่ยืนยัน
4. ORI 8 เบอร์: J040, Y330, Y710, Y730, Y750, Y820, Y830, Y840; SD 8 เบอร์ยังเป็น Bench model
5. คลังเดิม 12 รายการอัปเกรดได้ถ้าทุกรายการเดิมตรงกับชุดใหม่ คลังข้อมูลและนิยามจะอยู่ใน directory โปรแกรมและเข้ารหัสแบบผูกกับบัญชี Windows
ตัวติดตั้งสาธารณะไม่รวม BIN, MapPack ส่วนตัว หรือกุญแจของคลัง การถอดรหัสในโปรแกรมไม่รับประกันป้องกันการตรวจสอบหน่วยความจำทั้งหมด

ข้อจำกัด
ตาราง Phase 5 ที่ยังไม่ยืนยันสเกลและหน้าที่เป็น read only; เปิดได้เฉพาะ ORI ตรงรุ่น
ไม่คำนวณ checksum, ไม่ปลดล็อก RAM/Flash และไม่ได้ยืนยันกับรถจริง
รุ่นทดสอบ Windows x86 แบบ unsigned: บันทึก Draft, หยุด Logging และ Disconnect ECU ก่อนอัปเดต

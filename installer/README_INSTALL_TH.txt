AlonePerfs Realtime Tuner Desktop v0.5
Windows x86 โปรแกรม Desktop จริง ไม่ต้องใช้ Browser
แถบด้านบน Modern Title Bar, File / Edit / ECU / Datalog / Tools / Settings
หากมีปัญหาแถบขอบหน้าต่าง ให้ปิด Modern borderless titlebar ใน Settings
Light/Soft Gray/Dark ปรับสี Font Heatmap Layout ได้

Demo เริ่ม RNA Y330 SD PW Low/High 16-bit 20x20 จากแกนของไฟล์ P2 LOCKED
เลือก RB7 Z530 SD PW Phase34 หรือ Stock Fuel 8-bit ได้จาก File > Demo profile
ค่า PW เริ่มเป็น 0.000 ช่องว่างสำหรับเดโม่ ไม่ใช่ค่าจูน หรือหน่วยเวลา hardware ที่ยืนยันแล้ว
Map Trace สีปรับได้ Delay 0–2000 ms Hold 100–5000 ms (เดโม่เท่านั้น)
F3 Connect/Disconnect, R Record, P Pause กราฟ, I Interpolate, PgUp/PgDn +/- Step
พิมพ์ตัวเลขลงเซลล์ เดโม่เท่านั้น; Ctrl+C/V, Ctrl+Z, Enter/Tab

ECU > ECU Programming
Open stock reference: ต้นฉบับ Y330 หรือ Z530 ตรง SHA เท่านั้น
Verify SUM8 และ Save SUM8-corrected draft: ตรวจ/แก้เฉพาะ byte 0x8400 แบบ offline
ไฟล์ที่ Boot/Header/Calibration ID ไม่ตรงจะถูกปฏิเสธ
ไฟล์ออก _SUM8_UNVERIFIED_FLASH.bin เท่านั้น ไม่ได้ยืนยัน checksum อื่น/CVN/signature
Identify / probe ECU และ Read ECU 2 passes: read-only ISO15765 ผ่าน Tactrix
ต้องทดสอบกับ Bench ที่แยกเครื่องยนต์/actuator ออก ปิดโปรแกรม J2534 อื่นทั้งหมด
CALID และ anchor ต้องตรง ถ้าปฏิเสธ/timeout ให้หยุด ไม่ปลดล็อกหรือสุ่มคำสั่ง
อ่านครบ 2 รอบข้อมูลตรงกัน จึงให้เลือก Save BIN + JSON; ยังไม่ทดสอบกล่องจริง
Recovery: ตรวจ backup เท่านั้น ยังไม่เปิดคำสั่งกู้จริง Write ECU / RAM Write ยังล็อก

ติดตั้ง official Tactrix Driver แยก ตัวติดตั้งยัง unsigned
Settings > Updates: ตรวจและดาวน์โหลดอัปเดตจาก Public GitHub อัตโนมัติ ไม่ต้อง Login หรือ GitHub CLI
ตรวจ SHA-256 แล้วติดตั้งเงียบและเปิดโปรแกรมใหม่เมื่อยืนยัน (เลือกติดตั้งอัตโนมัติได้)
ไม่ติดตั้งระหว่างต่อ ECU/Bench/Record หรือมี BIN/ตารางแก้ไข/Log ค้างอยู่
Settings > Workspace editor: ลากย้าย/ปรับขนาดแผงบน grid, เลือกเกจ, preset และบันทึก layout

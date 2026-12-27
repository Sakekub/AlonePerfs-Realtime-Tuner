AlonePerfs Realtime Tuner Desktop v0.2

ติดตั้งและเปิด EXE ได้เลยเป็นหน้าต่าง Windows ไม่ต้องใช้ Browser หรือ Localhost
ไม่ต้องติดตั้ง Python เพิ่ม ต้องติดตั้ง Tactrix Openport 2.0 Official J2534 Driver แยกต่างหาก

เริ่มจาก Demo เพื่อทดลองเลือกเซลล์ แก้ค่า ดูกราฟ 2D/3D และ Export CSV
Open BIN เปิดไฟล์ต้นฉบับ Y330/Y730 แบบอ่านอย่างเดียว; Z530 รองรับการระบุไฟล์และ RAM Bench
ไม่เดาตารางที่ยังไม่ได้ยืนยัน
ก่อนต่อ ECU ปิด HDS/i-HDS/PCMflash/WinOLS logger และเครื่องมือ J2534 อื่น
เลือก CAN profile ก่อน Connect ECU (Mode 01 read-only)

RNA RB7 RAM Bench Probe (Read Only) เปิดได้จาก Start menu หรือในโปรแกรม
ทดสอบเฉพาะ ECU ที่แยกบน Bench ไม่มีเครื่องยนต์/อุปกรณ์ควบคุมต่ออยู่
ไฟล์ BIN ต้นฉบับตรวจ SHA-256 แต่ต้องยืนยัน Calibration บน ECU จริงแยกต่างหาก
RAM write, flash และ active map cursor ยังไม่เปิดใช้; Demo ไม่ใช่ค่าจูนรถจริง

โปรแกรมและ Installer ยังไม่ได้เซ็น Digital Signature
ตรวจ SHA-256 จาก GitHub Release ก่อนติดตั้ง

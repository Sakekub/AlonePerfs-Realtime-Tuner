AlonePerfs Realtime Tuner Desktop v0.3
โปรแกรม Windows Desktop x86 ไม่ต้องเปิด Browser หรือ Localhost
มี Python/Tk ในตัว ติดตั้ง Tactrix Openport 2.0 Official J2534 Driver แยก

Settings: Light / Soft Gray / Dark, สีหลัก, Font, Heatmap, ขนาดตัวอักษร,
ตำแหน่งกราฟและความกว้าง/ซ่อนแถบด้านข้าง บันทึกการตั้งค่าได้
Title Bar ใช้สีตามธีมบน Windows ที่รองรับ
คีย์ลัด: F3 Connect/Disconnect (read-only), R Record, P Pause/Resume กราฟ
P หยุดการเลื่อนกราฟ ไม่หยุดเก็บ Log; เลื่อนดูย้อนหลังและเลือก Signals
คลิกเซลล์ Demo แล้วพิมพ์ได้เลย Enter ยืนยัน Tab ยืนยันและเลื่อน Esc ยกเลิก
Shift+ลูกศร เลือกช่วง, Ctrl+C/V คัดลอก/วาง TSV, Ctrl+Z ย้อนกลับ, I Interpolate, PgUp/PgDn เพิ่ม/ลดค่าตาม Step
Sample Rate เป็นค่าที่วัดจากการตอบกลับจริงแยกจาก UI loop; ไม่การันตี Hz

Open BIN เปิดต้นฉบับ Y330/Y730 แบบอ่านอย่างเดียว; Z530 ระบุไฟล์และ RAM Bench
Save BIN/As บันทึกสำเนาต้นฉบับที่เหมือนเดิมเท่านั้น ไม่ใช่ BIN ที่แก้ตารางแล้ว
Demo Export CSV / Edit audit ได้; Write ECU / checksum / recovery / RAM write ล็อกไว้
ก่อนต่อ ECU ปิด HDS/i-HDS/PCMflash/WinOLS logger และเครื่องมือ J2534 อื่น
RNA RB7 RAM Bench ใช้เฉพาะ Bench แยกที่ไม่มีเครื่องยนต์หรืออุปกรณ์ควบคุมต่ออยู่

Check for Updates: ต้องมี GitHub CLI และล็อกอิน gh auth login ด้วยบัญชีที่เข้าถึง Private repo
ตรวจหา Release ใหม่ ดาวน์โหลดเมื่อยืนยัน ตรวจ SHA-256 และถามก่อนติดตั้ง
หากไม่มี CLI ใช้หน้า Private Releases ดาวน์โหลดเอง ไม่มี Token ฝังในโปรแกรม
โปรแกรมและ Installer ยังไม่ได้เซ็น Digital Signature; ตรวจ SHA-256 ก่อนติดตั้ง

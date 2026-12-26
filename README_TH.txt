ALONEPERFS REALTIME TUNER v0.1
Honda CANBUS / Windows / Tactrix Openport 2.0
================================================

สถานะรุ่นนี้: LIVE DATA READ-ONLY + OFFLINE MAP WORKBENCH
ไม่ใช่ Live RAM Tuning ที่เขียน ECU ได้แล้ว และไม่มีการแฟลชกล่อง
ไม่มีการเปลี่ยนค่า ECU, เคลียร์ DTC, security access, ข้ามการล็อก หรือ checksum correction

วิธีเริ่มใช้งาน
1. แตก ZIP ทั้งโฟลเดอร์
2. ถ้าต้องการทดลองหน้าตาอย่างเดียว เปิด ui/index.html ใน Edge/Chrome
   (Demo signals / Demo maps เท่านั้น ไม่ต้องต่อ ECU)
3. หากต้องการเชื่อมกล่อง: ติดตั้ง Python 3.10 หรือใหม่กว่า แบบ Windows x86 (32-bit)
   จาก https://www.python.org/downloads/windows/
   เลือก Windows installer (32-bit) และเปิด Python launcher (py.exe)
   สคริปต์ Launch.cmd ไม่ลงโปรแกรมหรือดาวน์โหลด dependency อัตโนมัติ
4. ติดตั้ง Tactrix Openport 2.0 Official J2534 Driver จาก Tactrix ตามปกติ
   โปรแกรมต้องใช้ op20pt32.dll แบบ x86 แม้ Windows เป็น 64-bit
5. ปิด HDS, i-HDS, PCMflash, WinOLS logger หรือโปรแกรมอื่นที่กำลังจับ interface
6. คลิก Launch.cmd โปรแกรมจะเปิดหน้าจอใน browser ที่ localhost
7. ต่อ OP2.0 เข้ากับรถ จอดรถในที่ปลอดภัย ให้กุญแจ ON (เริ่มจากเครื่องยนต์ดับ)
8. เลือก CAN profile:
   - CAN 11-bit 500 kbit/s TX 7E0/RX 7E8 (ตั้งต้นสำหรับ FD; ยังไม่ทดสอบบน FD จริง)
   - CAN 11-bit functional 7DF/RX 7E8 (fallback ให้เลือกเอง)
   - CAN 29-bit TX 18DA10F1/RX 18DAF110 (แนวทางที่เคยอ่านข้อมูล FE ได้จาก log เดิม)
9. กด Connect ECU โปรแกรมจะต้องได้รับ RPM response ก่อนแสดงว่า connected
   จากนั้น Start recording -> Export CSV
10. กด Disconnect และ Exit เมื่อทดสอบเสร็จ; ปิดหน้าต่าง console
    ถ้าหน้า dashboard ไม่ poll status 15 วินาที โปรแกรมจะปิดการเชื่อมต่อ J2534

หมายเหตุสำหรับการสร้าง EXE:
Launch.cmd รันได้โดยไม่ใช้ pip หรือ dependency เสริม (ใช้ Python standard library)
หากต้องการไฟล์ EXE เดี่ยว ให้ติดตั้ง PyInstaller บน Python x86 เอง
py -3-32 -m pip install pyinstaller
คลิก Build_EXE.cmd แล้วจะได้ dist/AlonePerfs_Realtime_Tuner.exe
ยังไม่ได้ build EXE บน Windows จริงในรอบนี้

Live data:
RPM, MAP (PID 0B ค่า standard absolute kPa), TPS, Ignition advance,
STFT, LTFT, ECT, IAT, MAF, speed, engine load, loop status
ทุกค่ามาจาก Mode 01 response ที่ตรวจ ECM ID / PID ตรงกัน
หาก ECU ไม่รองรับ PID จะแสดง — ไม่สร้างค่าทดแทน
MAP: scale เฉพาะรถ/ไฟล์ยังไม่ยืนยัน; CSV เก็บ byte ดิบของ PID 0B ด้วย
ไม่แสดง Actual AFR, target Lambda, PW, knock retard หรือ VTEC mode จากข้อมูลเดา
ความถี่ขึ้นกับเวลา response ของ ECU/driver; ไม่รับประกันอัตรา sample

Map workbench:
- ตัวอย่าง R18A: Fuel Hi/Lo 8-bit, Ignition Hi/Lo 16-bit, Lambda target 6 ตาราง
  20 columns x 10 rows; แกน RPM/MAP และค่าตัวอย่างไม่ใช่ calibration สำหรับรถจริง
- เลือกด้วย mouse drag หรือ Shift+arrow; Set, +, -, +%, -%, Undo, Reset
- 2D heatmap, 3D surface, simulated RPM/MAP cursor
- Export Map CSV และ Edit audit (รายการเปลี่ยนใน simulation)
- การเขียน RAM ถูกล็อกเสมอ
- Open BIN รองรับไฟล์ที่มี SHA-256 ตรงกับ Y330/Y730 ซึ่งมี candidate definition เดิม
  เปิดตารางจริงแบบอ่านอย่างเดียว; ไม่ได้แปลค่า Ignition เป็นองศาเพราะสเกลยังไม่ยืนยัน
  Lambda candidate = 128/raw; ไม่ยืนยัน lookup จริง
  แสดง row/column index ไม่เดาแกน RPM/MAP ของ BIN
  Fuel จริงยังไม่เปิด เพราะไม่มี offset ที่ยืนยันใน profile นี้
  ชื่อและ offset จาก AlonePerfs_map_candidates(1).json (candidate_read_only)
  Y330:
    SHA256 9ec10d4500fea5fa7df89d614ae91741c0dad2e5724b829438f5241023673479
    Ignition A offset 81044; B 81484
    Lambda 1..6: 76126,76326,76526,76726,76926,77126 (offset เป็น decimal)
  Y730:
    SHA256 dfd3fa0cce5abc5f0071198fb54e939137e3ad854202446a9dea242b81017447
    Ignition A offset 81364; B 81804
    Lambda 1..6: 76446,76646,76846,77046,77246,77446
  ทั้งหมดเป็นตำแหน่งในไฟล์ ไม่ใช่ address RAM

Phase ถัดไป: ECU RAM calibration validation
1. Confirm exact firmware ID/hash, hardware target and backup/recovery path
2. Read-only trace: lookup routine, active table, axes, RAM copy/pointer, data format
3. Validate runtime calibration memory with controlled bench signals and readback
   บนกล่องสำรอง โดยไม่มีเครื่องยนต์หรือ actuator load
4. เพิ่ม write transport เฉพาะเมื่อยืนยัน protocol, address range, data format,
   bounds, read-back verification, rollback, and ECU recovery
5. ทดสอบบน bench ก่อนพิจารณาทดสอบเครื่องยนต์/ไดโน่

ข้อจำกัด: ยังไม่ได้ทดสอบกับ Windows, OP2.0 จริงหรือ ECU จริงในรอบนี้
ตัวโปรแกรมไม่ใช้บริการ cloud; browser เชื่อม localhost เท่านั้น

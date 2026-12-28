AlonePerfs Realtime Studio v0.6.5 — Windows x86 Bench Prerelease
ติดตั้งด้วยไฟล์ Setup x86 จาก GitHub Releases หรืออัปเดตในโปรแกรมผ่าน Settings > Updates
เปิดด้วย Start_Studio.bat ได้เมื่อใช้ซอร์สและ Python 3.12 32-bit
เลือก Studio บนแถบเมนู แล้วกด Load simulation
ข้อมูลจำลอง ไม่ใช่ข้อมูลรถจริง
การเขียน ECU, RAM live tuning และ hardware recovery ยังล็อกไว้
อ่าน ECU ผ่าน Tactrix ยังไม่ทดสอบบนอุปกรณ์จริง
เปิดระบบตรวจและดาวน์โหลดอัปเดตอัตโนมัติ; ติดตั้งอัตโนมัติต้องเลือกใน Settings และโปรแกรมอยู่ในสถานะปลอดภัยเท่านั้น
Installer ยังไม่ได้ลงลายเซ็นดิจิทัล; ตรวจ SHA-256 ก่อนติดตั้ง
ฐานซอร์ส v0.5.5; ร่าง 0.5.6 เดิมไม่สามารถกู้คืนได้
รายละเอียด ข้อจำกัด รูปแบบไฟล์ และคำสั่งทดสอบ: README.md

หน้า Track Hybrid: Fuel / Ignition / Lambda / Logging, เลือก Low/High ในหน้า, Split 2D+3D, พับ Runtime และ Datalog, เลือกช่อง Runtime ด้วยคลิกขวา
แก้ Axis demo ได้; BIN จริงต้องมี definition ที่ยืนยันตำแหน่งและสเกลของไฟล์จากผู้ใช้ (ดู AXIS_DEFINITION.md) ส่งออกไฟล์ใหม่ + รายงานเท่านั้น ไม่ได้แก้ checksum

Compact FHD: ลดหัวโปรแกรม ปุ่ม และ Runtime ให้เหมาะกับ 1920×1080; Runtime เหลือ Parameter List กับ Hybrid เท่านั้น คลิกขวาเพื่อเปลี่ยนแบบและเลือก channels; ตาราง 20×20 แสดงครบในการทดสอบ Full HD

Compact Workbench v0.6.0: Fuel / Ignition / Lambda แสดงตารางกะทัดรัด + 3D ด้านล่าง, กราฟแยกสัญญาณด้านขวา, Runtime ด้านล่าง และแถบ Calibration พับได้
ปรับ Cells 75/100/125/150% ได้; 2D, Stack, Split, 3D; Signals > Graph layout เลือก Auto/Stacked/Overlay
ทดสอบหน้าจอ FHD จำลองด้วย native GUI บน Linux (ไม่ใช่ Windows หรือ ECU จริง)

Track Black: พื้นหลังตาราง, 3D, Datalog และ Log Analysis สีดำสนิท #000000; เลือก Track Hybrid หรือ Light เดิมได้ใน Settings > Appearance

Datalog > Groups: สร้าง, ตั้งชื่อ, ทำซ้ำ, เพิ่ม/ลบ, จัดลำดับได้ถึง 24 กลุ่ม; เลือกสัญญาณซ้อนกันได้; คนละหน่วยแสดง normalized % พร้อมสเกลของแต่ละเส้น
Runtime > Options > Runtime designer: สร้างได้ 12 แท็บ เลือก Gauge, Horizontal/Vertical bar, Digital, Parameter, Status และขนาด Small/Medium/Large; คลิกขวาแก้เฉพาะ widget ได้
บันทึก Config อัตโนมัติ; ยังคงโหมดเดิมและระบบ ECU write locked

หน้ากลุ่มกราฟแบบใหม่: ปุ่ม Switch สีตาม Channel, คลิกได้ทั้งการ์ด, ใช้ Space/Enter, แสดงจำนวนที่เลือกและ Select all/Clear

v0.6.4 CAN: 77 PID มาตรฐาน / 102 ช่องค่า + 37 ช่อง Honda REF (ยังไม่ยืนยัน Y330/Z530)
ECU > CAN parameters / Honda profiles: เลือกโปรไฟล์อ้างอิงเองก่อน Connect CAN 29-bit, เทียบ HDS บน bench
ค้นหา PID ที่ ECU แจ้งว่ารองรับผ่าน bitmap ต่อเนื่องอัตโนมัติ; PID ที่ยังไม่มีสูตรเก็บ raw hex ไม่เดาค่า
รับ ISO-TP หลายเฟรมและตรวจ ID/ลำดับ/ความยาว; ไม่มีคำสั่งเขียน ECU
ทุกช่องที่มีสูตรเลือกได้ใน Runtime / Graph Groups / Log Analysis; CSV เก็บ sample_request / sample_fields / response_raw
จำกัด 20,000 event ต่อ record; 24 channels ต่อ graph group. Hz จริงขึ้นกับ ECU และจำนวน PID
ทดสอบ mock เท่านั้น ยังไม่ได้ต่อ Openport/ECU จริง และทดสอบ Windows GUI/Installer ด้วย CI ก่อนเผยแพร่


v0.6.5 Log Analysis: ฝั่ง Parameters แสดงชื่อสัญญาณและค่าที่ Cursor เท่านั้น ไม่มีติ๊กถูก
คลิกขวาที่ชื่อ ค่า หรือกราฟ: Show on graph / Hide from graph / Show only this parameter / Choose graph channels / Hide all graphs
หน้าต่างเลือก Channel ค้นหาได้ ใช้รายการ Available parameters / On graph และปุ่ม Show / Hide หรือดับเบิลคลิก
ซ่อนกราฟแล้วยังแสดงค่าฝั่งขวาตามปกติ; Follow recording เปลี่ยนเป็นปุ่ม ON/OFF
ทดสอบ 104 unit tests และ native GUI simulation; RAM/FLASH ยังล็อกไว้ ไม่ปลดล็อกการเขียน ECU

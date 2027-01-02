DidisTuningSuite 1.0.6 — Windows x86
• บันทึกงาน หยุดบันทึก Log และตัดการเชื่อมต่อ ECU ก่อนอัปเดต
• หลังอัปเดตให้เปิดโปรแกรมใหม่แล้วไปที่ Settings → Updates → Install Preview 30 (x64)
  ตัวติดตั้ง 2.0 แยกจาก 1.x และตรวจ SHA-256 ก่อนเปิด รองรับ Windows x64
• ถ้าใช้ Preview 23 หรือใหม่กว่าอยู่แล้ว ให้เลือก Settings → Check for updates ในรุ่น 2.0

ฟังก์ชันของ 1.x
• ปรับทศนิยมตามชนิดตารางและแกน โดยไม่แก้ข้อมูลดิบ สูตร หรือความละเอียดของ Draft/BIN

รายการปรับปรุงเดิม
• เอาหมวด Civic FD RNA-Y340 ที่เป็นตาราง RO ออกจาก Explorer และผลค้นหาทุก RNA ที่รองรับ โดยเก็บข้อมูลและลิงก์ตรวจสอบเดิมไว้
• RNA Phase 6: แกน Signed 397 จุด, ตัวคูณตาม KP, AFR 481800/raw และ Lambda 128/raw (candidate); สูตรที่ขัดกันแสดง RAW/คำเตือน ไม่เลือกเอง
• เปิด ORI BIN ตรงรุ่นแล้วโหลด MapPack อัตโนมัติ มี MAPPACK FOUND / LOADING และแสดงกลุ่มตารางทันที ไม่ต้อง Import ZIP หรือเปิด MapPack เพิ่ม
• Calibration → Live Table แยก Injector PW, Ignition Timing และ Lambda Measured ออกจากตารางจูน
• RNA MapPack แยกกลุ่ม Ignition Main, Fuel, Knock, ฯลฯ โดย Ignition Low/High และ Lambda 1–6 ไม่แสดงซ้ำ
• Import KP เป็นกลุ่มเดิม รองรับ 8-bit, 16-bit, 32-bit และสเกลทศนิยมตาม definition ที่ตรวจสอบได้
• Ctrl+O เปิด BIN ภายนอก, Ctrl+S บันทึก Draft, Ctrl+Shift+S บันทึก BIN ใหม่สำหรับตารางที่รองรับและแก้ไขได้ ไม่ทับต้นฉบับ
• Ctrl+H ดู Hexdump ของ BIN ภายนอกแบบ read only; Ignition ที่ยืนยันแล้วใช้ 0.1°
• ใช้แถบชื่อหน้าต่าง Windows ปกติ ย่อเข้า Taskbar ได้
• F3 เชื่อมต่อหรือ Disconnect; ใช้ J2534 ตาม driver และ adapter ที่เลือกใน ECU

คลังส่วนตัว
1. อัปเดตโปรแกรมเป็น 1.0.3 ก่อน
2. เฉพาะกรณีต้องการไฟล์ BIN ในคลังส่วนตัว: File → Import Library ZIP แล้วเลือกชุด DidisTuningSuite_1.0_Private_Library.zip หรือชุดส่วนตัว 0.7.43 เดิม ไม่ต้องแตก ZIP
3. File → ORI Library หรือ Ctrl+O เปิด ORI จะโหลด RNA MapPack อัตโนมัติเมื่อ SHA-256 และ descriptor ตรง
4. ORI 8 เบอร์: J040, Y330, Y710, Y730, Y750, Y820, Y830, Y840; SD 8 เบอร์ยังเป็น Bench model
5. คลังเดิม 12 รายการอัปเกรดได้ถ้าทุกรายการเดิมตรงกับชุดใหม่ คลังข้อมูลและนิยามจะอยู่ใน directory โปรแกรมและเข้ารหัสแบบผูกกับบัญชี Windows
ตัวติดตั้งสาธารณะรวมเฉพาะนิยาม MapPack แบบ AES-GCM ไม่รวม BIN, ไฟล์ KP ต้นฉบับ หรือกุญแจคลังส่วนตัว คีย์ MapPack อยู่กับโปรแกรมเพื่อให้เปิดออฟไลน์ได้ จึงป้องกันการคัดลอกแบบทั่วไปได้ แต่ไม่สามารถป้องกัน reverse engineering ได้ทั้งหมด

ข้อจำกัด
ตาราง Phase 6 ที่ยังไม่ยืนยันหน้าที่เป็น read only; เปิดได้เฉพาะ ORI ตรงรุ่น
ไม่คำนวณ checksum, ไม่ปลดล็อก RAM/Flash และไม่ได้ยืนยันกับรถจริง
รุ่นทดสอบ Windows x86 แบบ unsigned: บันทึก Draft, หยุด Logging และ Disconnect ECU ก่อนอัปเดต

AlonePerfs Realtime Tuner v0.1

ติดตั้งและเปิดโปรแกรมได้เลย ไม่ต้องติดตั้ง Python เพิ่ม
โปรแกรมจะเปิดหน้า localhost ในเบราว์เซอร์ของ Windows
สำหรับอ่าน ECU จริง ต้องติดตั้ง Tactrix Openport 2.0 Official J2534 Driver แยกต่างหาก

เริ่มจาก Demo Workspace เพื่อทดลองหน้าตาก่อน
ก่อนต่อรถจริง ปิด HDS, i-HDS, PCMflash และ logger อื่น
เปิดกุญแจ ON เครื่องยนต์ดับและรถจอดนิ่งก่อน Connect ECU
รุ่นนี้อ่าน OBD Mode 01 เท่านั้น ไม่มี real-time RAM write หรือ flash
ตาราง Demo ไม่ใช่ค่าจูนสำหรับรถจริง
ปิดด้วย Disconnect และ Exit

ตัวโปรแกรมและ Installer ยังไม่ได้เซ็น Digital Signature
ตรวจสอบ SHA-256 ที่มากับ GitHub Actions artifact ก่อนติดตั้ง

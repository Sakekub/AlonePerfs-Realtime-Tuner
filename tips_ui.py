"""Offline guided practice. The examples have no workspace, ECU or persistence handles."""
from dataclasses import dataclass
import math
import struct
import tkinter as tk
from tkinter import font as tkfont

from app_brand import BRANDING, mark, set_icon
from design_ui import map_ramp
from font_style import SPORT
from map_surface import SurfaceMesh, screen_step
from modern_ui import rounded
import studio_colors as ui


@dataclass(frozen=True)
class Tip:
    key: str
    name: str
    title: str
    lines: tuple
    prompt: str


TIPS=(
    Tip("dtc","DTC OFF","สวิตช์ตัวอย่าง ORI และ SD",
        ("รหัสในหน้านี้ใช้ฝึกเลือกเท่านั้น ลองกดสวิตช์ใต้ SD ดูครับ",
         "เปิด ECU > DTC แล้วกด 1–4 เพื่อเทียบข้อมูล RNA แบบอ่านอย่างเดียว"),
        "ลองสลับสถานะของแต่ละไฟล์"),
    Tip("ori","ORI / SD","เลือกไฟล์ตั้งต้นยังไงดี?",
        ("ถ้าอยากเริ่มใหม่จากไฟล์เดิม ให้เลือก Start from ORI ครับ",
         "ถ้าจะจูนต่อจากไฟล์ SD ที่เก็บไว้ ให้เทียบไฟล์ก่อนกด Use variant"),
        "ลองเลือกไฟล์ตั้งต้น"),
    Tip("table","2D Table","เลือกทั้งตารางด้วย Ctrl+A",
        ("คลิกช่องใดก็ได้ แล้วกด Ctrl+A เพื่อเลือกทุกช่องครับ",
         "ในหน้าจูน ใช้ Ctrl+C เพื่อคัดลอก แล้วกด Ctrl+V เพื่อวาง"),
        "ลองคลิกทีละช่อง หรือเลือกทั้งตาราง"),
    Tip("surface","3D View","หมุนกราฟแล้วเลื่อนจุดตามจอ",
        ("ลากพื้นที่ว่างเพื่อหมุนกราฟ แล้วใช้ปุ่มลูกศรเลื่อนจุดครับ",
         "ในหน้าจูน กด Shift ค้างไว้ตอนลากจุดเพื่อดูค่าโดยไม่แก้ไข"),
        "ลองหมุนกราฟแล้วกดลูกศร"),
    Tip("log","Logging","กด P เพื่อหยุดกราฟชั่วคราว",
        ("ลองกด P แล้วใช้ลูกศรซ้ายขวาไล่ดูค่าทีละจุดครับ",
         "ใน Fuel Log และ Ignition Log จุดบนตารางจะตามรอบและ MAP"),
        "ลองกด P แล้วเลื่อนเส้นอ่านค่า"),
    Tip("runtime","Runtime","อยากดูรอบเครื่องแบบไหนดี?",
        ("คลิกขวาที่แผง Runtime แล้วเลือก Runtime designer ครับ",
         "เลือกค่า RPM แล้วเปลี่ยนเป็นตัวเลข แถบ หรือเกจได้เลย"),
        "ลองเปลี่ยนรูปแบบการแสดงรอบเครื่อง"),
)
TOPICS=tuple(t.key for t in TIPS)
BG="#080a0f"
EDGE="#252c38"
MUTED="#a3b1c6"
LIGHT="#dde7f8"
BLUE=ui.BLUE
WHITE=ui.WHITE
CARD="#10141c"
W,H=940,600


def start_topic(page,view,empty=False):
    if empty:return "ori"
    if page in ("Logging","Fuel Log","Ignition Log"):return "log"
    if view=="3D":return "surface"
    return "table"


def portrait(win,scale):
    """Use the full-resolution PNG resource already in the app icon."""
    try:
        raw=(BRANDING/"DidisTuningSuite.ico").read_bytes()
        for i in range(struct.unpack_from("<H",raw,4)[0]):
            width,height,_,_,_,_,size,offset=struct.unpack_from("<BBBBHHII",raw,6+16*i)
            if width or height or raw[offset:offset+8]!=b"\x89PNG\r\n\x1a\n":continue
            image=tk.PhotoImage(master=win,data=raw[offset:offset+size],format="png")
            if scale>=1.22:return image
            if scale>=.94:return image.zoom(3).subsample(4)
            if scale>=.78:return image.zoom(5).subsample(8)
            return image.subsample(2)
    except (OSError,struct.error,tk.TclError):
        pass
    return mark(win,96)


def heat(t):
    ramp=map_ramp("Spectrum")
    p=min(1,max(0,t))*4
    i=min(3,int(p))
    return "#"+"".join(f"{round(a+(b-a)*(p-i)):02x}" for a,b in zip(ramp[i],ramp[i+1]))


class Practice:
    """Transient sample controls, including a separate representation of the two switches."""
    def __init__(self):
        self.off=[False,False]
        self.variant=False
        self.cell=8
        self.yaw=30
        self.point=(4,6)
        self.paused=False
        self.sample=54
        self.style=0

    def response(self,topic):
        if topic=="dtc":
            a,b=self.off
            if a and b:return "ตอนนี้เลือก OFF ทั้ง ORI และ SD แล้วครับ"
            if a or b:
                off,on=("ORI","SD") if a else ("SD","ORI")
                return f"เลือก OFF เฉพาะฝั่ง {off} แล้วครับ ฝั่ง {on} ยังเป็น ON"
        if topic=="table" and self.cell is None:
            return "เลือกครบทั้ง 18 ช่องแล้วครับ ลองคลิกช่องเดียวเพื่อเริ่มใหม่"
        if topic=="log" and self.paused:
            return "หยุดกราฟแล้วครับ ลองใช้ลูกศรซ้ายขวาเลื่อนเส้นอ่านค่า"
        return None

    def toggle(self,col):
        self.off[col]=not self.off[col]

    def set_both(self,value):
        self.off[:]=[value,value]

    def move_point(self,dr,dc):
        dr,dc=screen_step(self.yaw,dr,dc)
        row,col=self.point
        self.point=(max(0,min(8,row+dr)),max(0,min(12,col+dc)))

    @staticmethod
    def log_at(index):
        t=index/90
        return (round(1550+4650*math.sin(t*math.pi)**2+410*math.sin(t*math.pi*5)),
                round(37+53*math.sin(t*math.pi)**2-12*math.sin(t*math.pi*3),1))


class TipsWindow:
    running=False

    def __init__(self,parent,topic="dtc",done=None):
        self.parent=parent
        self.done=done
        self.before=parent.grab_current()
        self.previous=parent.focus_get()
        self.index=TOPICS.index(topic)
        self.demo=Practice()
        self.fonts={}
        self.actions={}
        self.focus=None
        self.hot=None
        self.drag=None
        self.popup=None
        self.timer=None
        self.closed=False
        win=self.win=tk.Toplevel(parent)
        win.withdraw()
        win.title("DidisTuningSuite    /    Tips")
        win.transient(parent)
        win.configure(bg=BG)
        win.resizable(False,False)
        set_icon(win)
        sw,sh=win.winfo_screenwidth(),win.winfo_screenheight()
        self.scale=min(1.6,max(1.,win.winfo_fpixels("1i")/96),(sw-30)/W,(sh-88)/H)
        self.thai=next((f for f in ("Leelawadee UI","Noto Sans Thai","Tahoma") if f in tkfont.families(win)),"TkDefaultFont")
        w,h=self.p(W),self.p(H)
        x=max(0,min(sw-w-10,parent.winfo_rootx()+(parent.winfo_width()-w)//2))
        y=max(0,min(sh-h-55,parent.winfo_rooty()+(parent.winfo_height()-h)//2))
        win.geometry(f"{w}x{h}+{x}+{y}")
        self.avatar=portrait(win,self.scale)
        self.c=c=tk.Canvas(win,width=w,height=h,bd=0,highlightthickness=0,bg=BG,takefocus=True)
        c.pack(fill="both",expand=True)
        c.bind("<Motion>",self.hover)
        c.bind("<Leave>",lambda e:self.highlight(None))
        c.bind("<Button-1>",self.press)
        c.bind("<B1-Motion>",self.motion)
        c.bind("<ButtonRelease-1>",self.release)
        c.bind("<Button-3>",self.context)
        win.bind("<KeyPress>",self.key)
        win.protocol("WM_DELETE_WINDOW",self.close)
        self.paint()
        self.schedule()
        win.deiconify()
        win.lift()
        win.grab_set()
        c.focus_set()

    @property
    def tip(self):return TIPS[self.index]

    def p(self,v):return round(v*self.scale)

    def box(self,x,y,x2,y2):return tuple(map(self.p,(x,y,x2,y2)))

    def font(self,size,thai=False,bold=True):
        key=size,thai,bold
        if key not in self.fonts:
            self.fonts[key]=tkfont.Font(root=self.win,family=self.thai if thai else SPORT,size=-self.p(size),
                                        weight="bold" if bold else "normal",slant="roman" if thai else "italic")
        return self.fonts[key]

    def text(self,x,y,value,size,color=WHITE,anchor="w",bold=True,limit=0):
        thai=any("\u0e00"<=s<="\u0e7f" for s in value)
        ft=self.font(size,thai,bold)
        if limit:
            while ft.measure(value)>self.p(limit) and size>10:
                size-=1
                ft=self.font(size,thai,bold)
        return self.c.create_text(self.p(x),self.p(y),text=value,font=ft,fill=color,anchor=anchor)

    def rect(self,x,y,x2,y2,fill,r=0,outline=""):
        if r:return rounded(self.c,*self.box(x,y,x2,y2),self.p(r),fill=fill,outline=outline)
        return self.c.create_rectangle(*self.box(x,y,x2,y2),fill=fill,outline=outline)

    def line(self,*xy,color=EDGE,width=1):
        self.c.create_line(*map(self.p,xy),fill=color,width=max(1,self.p(width)),capstyle="round",joinstyle="round")

    def dot(self,x,y,r,color):
        self.c.create_oval(*self.box(x-r,y-r,x+r,y+r),fill=color,outline="")

    def link(self,name,box,fn):
        self.actions[name]=(box,fn)

    def button(self,name,x,y,w,h,title,fn,active=False,primary=False):
        bg=ui.PRIMARY if primary else ui.SELECTED if active else "#1d2531"
        self.rect(x,y,x+w,y+h,bg,8,ui.ACCENT if active else "")
        self.text(x+w/2,y+h/2,title,16 if any(ord(k)>3583 for k in title) else 18,WHITE if not active else ui.PALE,
                  "center",limit=w-12)
        self.link(name,(x,y,x+w,y+h),fn)

    def paint(self):
        self.c.delete("all")
        self.actions.clear()
        self.nav()
        self.speaker()
        self.rect(26,332,914,516,CARD,15,EDGE)
        self.rect(47,346,124,374,ui.SELECTED,5)
        self.text(85,360,"TRY IT",16,BLUE,"center")
        self.text(138,360,self.tip.prompt,16,LIGHT,limit=447)
        self.text(891,360,"ตัวอย่างเท่านั้น  •  ไม่แก้ไฟล์จริง",14,MUTED,"e",False,277)
        self.line(47,387,892,387)
        self.footer()
        self.example()

    def nav(self):
        self.rect(0,0,W,69,"#101319")
        self.line(0,68,W,68)
        # Speech mark and six direct-access tabs.
        self.line(25,21,52,21,52,40,39,40,31,47,31,40,25,40,25,21,color=BLUE,width=2)
        for x in (32,39,46):self.dot(x,31,1.6,BLUE)
        self.text(65,32,"TIPS",30)
        self.line(136,19,136,49)
        for i,tip in enumerate(TIPS):
            x=150+i*113
            current=i==self.index
            if current:
                self.rect(x+3,12,x+110,56,"#112446",8)
                self.rect(x+19,65,x+94,68,ui.ACCENT,1)
            self.text(x+56,34,tip.name,18,BLUE if current else MUTED,"center")
            self.link(tip.key,(x+3,12,x+110,56),lambda i=i:self.go(i))
        self.text(871,34,"Esc",15,MUTED,"e")
        self.line(888,28,901,41,color=LIGHT,width=2)
        self.line(901,28,888,41,color=LIGHT,width=2)
        self.link("close",(840,13,918,55),self.close)

    def speaker(self):
        p=self.p
        # A tachometer framing the original portrait, with an open bottom for the label.
        cx,cy=144,203
        for r,color in ((114,"#0b1426"),(103,"#0d2244"),(89,"#11346a")):
            self.dot(cx,cy,r,color)
        for k in range(51):
            a=math.radians(146+k*4.95)
            u,v=math.cos(a),math.sin(a)
            r=107 if k%5 else 101
            self.line(cx+u*r,cy+v*r,cx+u*114,cy+v*114,color=("#508fff" if k<37 else "#2c4569"),width=2)
        self.c.create_image(p(cx),p(cy-5),image=self.avatar)
        self.rect(95,281,193,310,ui.PRIMARY,14)
        self.text(cx,295,"DIDIS",19,WHITE,"center")
        # Speech bubble
        self.rect(285,99,914,302,"#101e36",19,"#264776")
        self.c.create_polygon(*map(p,(287,179,261,199,287,204)),fill="#101e36",outline="")
        self.line(285,180,261,199,285,204,color="#264776")
        self.text(316,132,"TIP   %02d"%(self.index+1),17,BLUE)
        self.line(386,123,386,141,color="#385582")
        self.text(403,132,self.tip.name.upper(),17,BLUE)
        for i,h in enumerate((3,7,12,5,9,15,7,3)):
            self.line(843+i*5,133-h*.6,843+i*5,133+h*.6,color="#589aff",width=2)
        self.text(315,181,self.tip.title,30,WHITE,limit=564)
        self.hint=None
        self.text(316,263,self.tip.lines[1],19,LIGHT,bold=False,limit=565)

    def explain(self):
        response=self.demo.response(self.tip.key)
        line=response or self.tip.lines[0]
        if line!=self.hint:
            self.c.delete("hint")
            item=self.text(316,232,line,19,ui.PALE if response else LIGHT,bold=False,limit=565)
            self.c.addtag_withtag("hint",item)
            self.hint=line

    def footer(self):
        self.button("back",26,535,132,43,"‹    ก่อนหน้า",lambda:self.go(self.index-1))
        self.button("next",782,535,132,43,"ถัดไป    ›",lambda:self.go(self.index+1),primary=True)
        for i in range(len(TIPS)):
            x=354+i*30
            self.rect(x,554,x+23,559,ui.ACCENT if i==self.index else "#29364b",3)
        self.text(551,556,"%02d  /  %02d"%(self.index+1,len(TIPS)),17,MUTED)

    def example(self):
        self.c.delete("sample")
        for name in tuple(self.actions):
            if name.startswith("ex_"):del self.actions[name]
        self.explain()
        # Tag only the illustration so graph motion leaves the logo and text intact.
        first=len(self.c.find_all())
        getattr(self,"draw_"+self.tip.key)()
        for item in self.c.find_all()[first:]:
            self.c.addtag_withtag("sample",item)
        self.highlight(self.hot)

    def draw_dtc(self):
        self.text(50,419,"CODE",15,MUTED)
        self.text(179,419,"DESCRIPTION",15,MUTED)
        self.text(657,419,"ORI",16,MUTED,"center")
        self.text(815,419,"SD   /   DIRECT PW",16,MUTED,"center")
        self.rect(45,437,894,498,"#101f38",9)
        self.rect(45,443,49,492,ui.ACCENT,2)
        self.text(65,467,"P0101",24,BLUE)
        self.text(179,467,"Mass air flow sensor range",21,LIGHT,bold=False)
        for i,x in enumerate((657,815)):
            off=self.demo.off[i]
            self.rect(x-47,450,x+47,484,ui.PRIMARY if off else "#2c374a",17)
            self.dot(x+28 if off else x-28,467,10,WHITE if off else "#9eabc2")
            self.text(x+(-12 if off else 12),467,"OFF" if off else "ON",18,WHITE,"center")
            self.link("ex_switch"+str(i),(x-49,448,x+49,486),lambda i=i:self.toggle(i))

    def draw_ori(self):
        for i,label in enumerate(("Start from ORI","Use variant")):
            self.button("ex_src"+str(i),48+i*178,428,163,49,label,lambda i=i:self.adjust("variant",bool(i)),self.demo.variant==i)
        self.line(423,412,423,490)
        self.text(451,433,"SD   /   DIRECT PW" if self.demo.variant else "ORI   /   ORIGINAL",20,BLUE)
        self.text(451,468,"เริ่มจากไฟล์ SD ที่เลือกไว้" if self.demo.variant else "เริ่มจากไฟล์ต้นฉบับในคลัง",18,LIGHT,bold=False)

    def draw_table(self):
        for i in range(18):
            x=48+(i%6)*88
            y=403+(i//6)*32
            selected=self.demo.cell in (i,None)
            self.rect(x,y,x+86,y+30,heat(i/17))
            self.text(x+43,y+15,f"{1.18+i*.23:.3f}",16,"#08111e","center",False)
            if selected:self.c.create_rectangle(*self.box(x,y,x+86,y+30),width=self.p(2),outline=WHITE)
            self.link("ex_cell"+str(i),(x,y,x+86,y+30),lambda i=i:self.adjust("cell",i))
        self.text(628,427,"เลือกแล้ว  %d / 18  ช่อง"%(18 if self.demo.cell is None else 1),17,LIGHT)
        self.button("ex_all",628,452,232,39,"Select all    /    Ctrl+A",lambda:self.adjust("cell",None),primary=True)

    def draw_surface(self):
        d=self.demo
        values=[1+.035*(x-5)**2+.096*(8-y)**2+.44*math.sin(x) for y in range(9) for x in range(13)]
        mesh=SurfaceMesh(values,9,13)
        frame=mesh.project(440,183,d.yaw,25)
        def coords(xy):
            return [self.p(z*(1.65 if j%2==0 else .94)+(1 if j%2==0 else 356)) for j,z in enumerate(xy)]
        lo,hi=mesh.limits
        for xy,value in frame["faces"]:
            self.c.create_polygon(*coords(xy),fill=heat((value-lo)/(hi-lo)),outline="#07111a")
        x,y=coords(frame["points"][d.point][:2])
        self.c.create_oval(x-self.p(5),y-self.p(5),x+self.p(5),y+self.p(5),fill=ui.PRIMARY,outline=WHITE,width=2)
        self.text(64,431,f"{values[d.point[0]*13+d.point[1]]:.3f} ms",26,BLUE)
        self.text(64,469,"Yaw   %d°"%d.yaw,18,MUTED)
        for i,(title,step) in enumerate((("‹   Rotate",-45),("Rotate   ›",45))):
            self.button("ex_turn"+str(i),617+i*138,429,125,46,title,lambda step=step:self.adjust("yaw",(d.yaw+step)%360))

    def draw_log(self):
        d=self.demo
        a,b=256,884
        for j in range(11):
            x=a+(b-a)*j/10
            self.line(x,404,x,498)
        for y in (411,451,491):self.line(a,y,b,y)
        for i,(low,high,color) in enumerate(((900,7000,"#ffa564"),(0,110,"#b999ff"))):
            seq=[]
            for j in range(91):
                value=d.log_at(j)[i]
                seq.extend((a+(b-a)*j/90,496-90*(value-low)/(high-low)))
            self.line(*seq,color=color,width=1.4)
        x=a+(b-a)*d.sample/90
        self.line(x,401,x,501,color="#f2e091")
        rpm,kpa=d.log_at(d.sample)
        self.text(50,414,f"{rpm} rpm",20,"#ffa564")
        self.text(146,414,f"{kpa:.1f} kPa",20,"#b999ff")
        self.button("ex_pause",49,447,166,41,"Resume    /    P" if d.paused else "Pause    /    P",self.pause,primary=True)

    def draw_runtime(self):
        d=self.demo
        for i,label in enumerate(("Digital","Horizontal bar","Gauge")):
            self.button("ex_style"+str(i),48+151*i,429,139,45,label,lambda i=i:self.adjust("style",i),d.style==i)
        self.line(534,407,534,494)
        self.text(712,450 if d.style==0 else 456,"4520 rpm",32,BLUE,"center")
        if d.style==1:
            self.rect(593,483,831,491,"#313d51",4)
            self.rect(593,483,727,491,ui.ACCENT,4)
        if d.style==2:
            for angle,color in ((-232,EDGE),(-131,ui.ACCENT)):
                self.c.create_arc(*self.box(636,399,788,507),start=206,extent=angle,outline=color,style="arc",width=self.p(6))

    def adjust(self,attr,value):
        setattr(self.demo,attr,value)
        self.example()

    def toggle(self,col):
        self.demo.toggle(col)
        self.example()

    def both(self,value):
        self.demo.set_both(value)
        self.example()

    def context(self,e):
        x,y=e.x/self.scale,e.y/self.scale
        if self.tip.key!="dtc" or not(45<=x<=894 and 437<=y<=498):return
        if self.popup:self.popup.destroy()
        m=self.popup=tk.Menu(self.win,tearoff=False,font=self.font(18),bg=CARD,fg=WHITE,activebackground=ui.PRIMARY,
                             activeforeground=WHITE,bd=0,relief="flat")
        for i,label in enumerate(("ORI","SD")):
            m.add_command(label="P0101   /   "+label+("   ON" if self.demo.off[i] else "   OFF"),command=lambda i=i:self.toggle(i))
        m.add_separator()
        for value in (True,False):
            m.add_command(label="Both files   /   "+("OFF" if value else "ON"),command=lambda value=value:self.both(value))
        m.tk_popup(e.x_root,e.y_root)
        return "break"

    def pause(self):
        self.demo.paused=not self.demo.paused
        self.example()
        self.schedule()

    def schedule(self):
        if self.timer:
            self.win.after_cancel(self.timer)
            self.timer=None
        if self.tip.key=="log" and not self.demo.paused:
            self.timer=self.win.after(110,self.advance)

    def advance(self):
        self.timer=None
        if self.closed or self.tip.key!="log" or self.demo.paused:return
        self.demo.sample=(self.demo.sample+1)%91
        self.example()
        self.schedule()

    def go(self,index):
        self.index=index%len(TIPS)
        self.focus=self.hot=self.drag=None
        self.paint()
        self.schedule()

    def pick(self,e):
        x,y=e.x/self.scale,e.y/self.scale
        return next((name for name,((l,t,r,b),fn) in self.actions.items() if l<=x<=r and t<=y<=b),None)

    def highlight(self,name):
        self.hot=name
        self.c.delete("hover")
        for target,color in ((name,"#4a73ac"),(self.focus,BLUE)):
            if target in self.actions:
                self.c.create_rectangle(*self.box(*self.actions[target][0]),outline=color,width=1,tags="hover")
        self.c.config(cursor="hand2" if name else "")

    def hover(self,e):
        found=self.pick(e)
        if found!=self.hot:self.highlight(found)

    def press(self,e):
        self.c.focus_set()
        self.focus=None
        self.drag=self.pick(e)
        if not self.drag and 392<=e.y/self.scale<=510:
            if self.tip.key=="surface":self.drag=("yaw",e.x,self.demo.yaw)
            if self.tip.key=="log" and 256<=e.x/self.scale<=884:
                self.drag="scrub"
                self.demo.paused=True
                self.schedule()
                self.motion(e)

    def motion(self,e):
        if self.drag=="scrub":self.adjust("sample",max(0,min(90,round((e.x/self.scale-256)*90/628))))
        elif isinstance(self.drag,tuple):
            _,start,yaw=self.drag
            self.adjust("yaw",(yaw+round((e.x-start)/self.scale))%360)

    def release(self,e):
        name=self.drag
        self.drag=None
        if name in self.actions and self.pick(e)==name:self.actions[name][1]()
        return "break"

    def key(self,e):
        k=e.keysym
        if k=="Escape":self.close()
        elif k in ("Tab","ISO_Left_Tab"):
            names=list(self.actions)
            back=bool(e.state&1) or k=="ISO_Left_Tab"
            i=names.index(self.focus) if self.focus in names else (0 if back else -1)
            self.focus=names[(i+(-1 if back else 1))%len(names)]
            self.highlight(None)
        elif k in ("space","Return") and self.focus in self.actions:self.actions[self.focus][1]()
        elif k in ("Next","Prior"):self.go(self.index+(1 if k=="Next" else -1))
        elif self.tip.key=="table" and k.lower()=="a" and e.state&4:self.adjust("cell",None)
        elif self.tip.key=="surface" and k in ("Up","Down","Left","Right"):
            dr,dc={"Up":(-1,0),"Down":(1,0),"Left":(0,-1),"Right":(0,1)}[k]
            self.demo.move_point(dr,dc)
            self.example()
        elif self.tip.key=="log" and k.lower()=="p":self.pause()
        elif self.tip.key=="log" and k in ("Left","Right"):
            self.demo.paused=True
            self.schedule()
            self.adjust("sample",max(0,min(90,self.demo.sample+(1 if k=="Right" else -1))))
        elif k in ("Left","Right"):self.go(self.index+(1 if k=="Right" else -1))
        else:return
        return "break"

    def close(self):
        if self.closed:return
        self.closed=True
        if self.timer:self.win.after_cancel(self.timer)
        self.win.destroy()
        if self.before and self.before.winfo_exists():self.before.grab_set()
        if self.done:self.done()
        if self.previous and self.previous.winfo_exists():self.previous.focus_set()


def show_child(owner,topic):
    """Keep the current modal open and restore its grab and keyboard focus on exit."""
    current=getattr(owner,"tips",None)
    if current:
        current.win.lift()
        return current
    parent=owner.win
    if parent.grab_current() not in (None,parent):return
    owner.tips=TipsWindow(parent,topic,lambda:setattr(owner,"tips",None))
    return owner.tips

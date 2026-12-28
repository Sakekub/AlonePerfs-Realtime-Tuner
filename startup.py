"""Native startup screen. No hardware sessions or network operations."""
from math import sin, exp, pi
import tkinter as tk
from time import monotonic
from build_info import PRODUCT_NAME, VERSION, BUILD
from font_style import SPORT, register_private_fonts

INK="#080e15"
ICE="#ebf5ff"
MINT="#48e5cc"
SOFT="#98b1c8"

def mix(a,b,t):
    t=min(1.,max(t,0.))
    return "#"+"".join(f"{round(int(a[i:i+2],16)*(1-t)+int(b[i:i+2],16)*t):02x}" for i in (1,3,5))

def emblem(canvas,x,y,scale=1):
    def poly(color,coords):
        pts=[(x if i%2==0 else y)+v*scale for i,v in enumerate(coords)]
        canvas.create_polygon(pts,fill=color,outline="")
    poly(ICE,[10,0,43,0,55,11,48,29,37,36,0,36,3,27,34,27,40,22,43,14,38,9,7,9])
    poly(MINT,[6,14,28,14,25,22,3,22])

def draw_mesh(c):
    # Decorative calibration grid. No vehicle readings are represented.
    def xy(a,b):
        u=a/30;v=b/16
        peak=exp(-((u-.62)/.29)**2-((v-.61)/.43)**2)
        z=.12+.18*sin(2*pi*u+.9*v)+.98*peak+.10*sin(2*pi*v+.2)
        return 230+u*445+v*159,244-102*v+20*sin(u*4)-108*z,z
    for i in range(0,20):
        x=285+i*30
        c.create_line(x,0,x,284,fill="#0e1b28")
    for i in range(1,10):
        c.create_line(288,i*30,759,i*30,fill="#0e1b28")
    for b in reversed(range(16)):
        for a in range(30):
            nodes=[xy(a,b),xy(a+1,b),xy(a+1,b+1),xy(a,b+1)]
            z=sum(item[2] for item in nodes)/4
            t=(a/30)*.80+b/16*.12
            tone=mix("#307dec","#49f3cc",z+.15)
            line=mix(INK,tone,(t**1.8)*1.6)
            face=mix(INK,line,.22)
            c.create_polygon([q for p in nodes for q in p[:2]],fill=face,outline=line,width=1)
    pts=[]
    for i in range(8,31):pts.extend(xy(i,9)[:2])
    c.create_line(pts,fill="#65f8df",width=2)
    x,y,_=xy(19,9)
    for r,col in ((8,INK),(6,MINT),(4,ICE)):
        c.create_oval(x-r,y-r,x+r,y+r,outline=MINT,fill=col if r!=6 else INK)
    c.create_line(x,y-9,x,y-29,x+23,y-29,fill=MINT)

class Splash:
    def __init__(self,root):
        register_private_fonts()
        self.root=root
        root.withdraw()
        self.window=win=tk.Toplevel(root)
        win.withdraw();win.overrideredirect(True);win.configure(bg=INK)
        win.title(PRODUCT_NAME)
        w,h=760,366
        win.geometry(f"{w}x{h}+{max(0,(root.winfo_screenwidth()-w)//2)}+{max(0,(root.winfo_screenheight()-h)//2)}")
        c=self.canvas=tk.Canvas(win,bd=0,highlightthickness=0,bg=INK,width=w,height=h)
        c.pack(fill="both",expand=True)
        draw_mesh(c)
        c.create_rectangle(0,282,w,h,fill=INK,outline="")
        c.create_rectangle(0,0,w-1,h-1,outline="#293d51")
        emblem(c,36,35,1.14)
        def title(x,y,value,size,color=ICE,anchor="w",weight="bold italic"):
            return c.create_text(x,y,text=value,anchor=anchor,font=(SPORT,-size,weight),fill=color)
        title(36,133,PRODUCT_NAME,54)
        title(38,182,"Honda CAN  /  Calibration & datalog",22,SOFT,weight="italic")
        title(38,241,"DESKTOP    /    v"+VERSION+(f"    ·    BUILD {BUILD}" if BUILD else ""),15,MINT)
        self.message=title(38,303,"Loading workspace",18)
        self.counter=title(722,303,"",17,SOFT,"e")
        c.create_rectangle(38,330,722,335,fill="#1e3141",outline="")
        self.bar=c.create_rectangle(38,330,38,335,fill=MINT,outline="")
        self.steps=[]
        self.skipped=False
        for key in ("<Button-1>","<Escape>","<Return>"):win.bind(key,self.skip)
        win.protocol("WM_DELETE_WINDOW",self.skip)
        win.deiconify();win.lift()
        self.start=monotonic()
        self.stage(8,"Starting desktop")
    def skip(self,event=None):
        self.skipped=True
        if hasattr(self,"ready"):self.ready()
    def stage(self,n,caption):
        if not 0<=n<=100 or self.steps and n<self.steps[-1]:raise ValueError("Invalid startup progress")
        self.steps.append(n)
        self.canvas.coords(self.bar,38,330,38+6.84*n,335)
        self.canvas.itemconfigure(self.message,text=caption)
        self.canvas.itemconfigure(self.counter,text=f"{n}%")
        self.window.update_idletasks()
    def finish(self,app,after_show=None):
        self.stage(100,"Workspace ready")
        def show():
            if not hasattr(self,"ready"):return
            del self.ready
            if self.job:self.root.after_cancel(self.job)
            self.window.destroy()
            self.root.deiconify();self.root.lift()
            if app.chrome.enabled:app.chrome.taskbar()
            if app.prefs["active_page"]!="Logging":app.canvas.focus_set()
            if after_show:after_show()
        self.ready=show
        self.job=None
        wait=max(0,int(900-(monotonic()-self.start)*1000))
        if self.skipped or not wait:show()
        else:self.job=self.root.after(wait,show)

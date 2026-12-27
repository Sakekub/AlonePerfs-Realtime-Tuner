"""Native Tk chrome and flat controls; no embedded web engine."""
import tkinter as tk
from tkinter import font as tkfont, ttk
import os

def rounded(c,x1,y1,x2,y2,r,**kw):
    r=min(r,(x2-x1)/2,(y2-y1)/2)
    return c.create_polygon(x1+r,y1,x2-r,y1,x2,y1,x2,y1+r,x2,y2-r,x2,y2,x2-r,y2,x1+r,y2,x1,y2,x1,y2-r,x1,y1+r,x1,y1,smooth=True,splinesteps=12,**kw)

class FlatButton(tk.Canvas):
    def __init__(self,parent,text,command,background,foreground,hover,disabled,face="Segoe UI",size=10,primary=False):
        self._text=text;self._command=command;self._state="normal";self._color=background;self._fg=foreground;self._hover=hover;self._disabled=disabled;self._inside=False;self._focus=False
        self._font=tkfont.Font(family=face,size=size,weight="bold" if primary else "normal")
        super().__init__(parent,bg=parent.cget("bg"),bd=0,highlightthickness=0,width=max(36,self._font.measure(text)+22),height=max(32,self._font.metrics("linespace")+13),takefocus=True,cursor="hand2")
        self.bind("<Configure>",lambda e:self.paint());self.bind("<Enter>",lambda e:self.hover(True));self.bind("<Leave>",lambda e:self.hover(False))
        self.bind("<ButtonRelease-1>",self.invoke_event);self.bind("<Return>",self.invoke_event);self.bind("<space>",self.invoke_event)
        self.bind("<FocusIn>",lambda e:self.focus(True));self.bind("<FocusOut>",lambda e:self.focus(False))
    def hover(self,inside):self._inside=inside;self.paint()
    def focus(self,on):self._focus=on;self.paint()
    def invoke_event(self,e=None):
        if self._state!="disabled" and (e is None or e.type!=tk.EventType.ButtonRelease or self._inside):self._command()
        return "break"
    def invoke(self):return self.invoke_event()
    def config(self,cnf=None,**kw):
        if cnf is not None:
            if isinstance(cnf,dict):kw={**cnf,**kw}
            else:return super().config(cnf,**kw)
        if not kw:return super().config()
        for k,attr in (("text","_text"),("state","_state"),("bg","_color"),("fg","_fg"),("command","_command")):
            if k in kw:setattr(self,attr,kw.pop(k))
        if "_text" in self.__dict__:super().config(width=max(36,self._font.measure(self._text)+22),cursor="arrow" if self._state=="disabled" else "hand2",takefocus=self._state!="disabled")
        if kw:super().config(**kw)
        self.paint()
    configure=config
    def cget(self,key):
        for prop,attr in (("text","_text"),("state","_state"),("fg","_fg")):
            if key==prop:return getattr(self,attr)
        return super().cget(key)
    def paint(self):
        if not self.winfo_exists():return
        self.delete("all");w=self.winfo_width();h=self.winfo_height()
        if w<4 or h<4:return
        bg=self._color if not self._inside or self._state=="disabled" else self._hover
        rounded(self,1,1,w-1,h-1,7,fill=bg,outline=self._disabled if self._focus else bg,width=1)
        self.create_text(w/2,h/2,text=self._text,fill=self._disabled if self._state=="disabled" else self._fg,font=self._font)

class Chrome:
    """Optional custom titlebar on Windows, plus manual move/resize and native taskbar.
    No native snap promises in borderless mode. Classic caption can be enabled in Settings.
    """
    def __init__(self,root,close):
        self.root=root;self.close=close;self.enabled=False;self.maximized=False;self.restore=None;self.drag=None;self.minimizing=False
        root.bind("<Map>",self.on_map,add="+")
    def set_enabled(self,value):
        value=bool(value and os.name=="nt")
        if not value and self.maximized:self.toggle_max()
        self.enabled=value
        if not self.minimizing:
            try:self.root.overrideredirect(value);self.root.update_idletasks()
            except tk.TclError:pass
        if value:self.taskbar()
    def taskbar(self):
        if os.name!="nt":return
        try:
            import ctypes as C
            from ctypes import wintypes as W
            u=C.windll.user32
            u.GetParent.argtypes=[W.HWND];u.GetParent.restype=W.HWND
            hwnd=u.GetParent(self.root.winfo_id()) or self.root.winfo_id()
            u.GetWindowLongW.argtypes=[W.HWND,C.c_int];u.GetWindowLongW.restype=C.c_long
            u.SetWindowLongW.argtypes=[W.HWND,C.c_int,C.c_long];u.SetWindowLongW.restype=C.c_long
            style=u.GetWindowLongW(hwnd,-20)
            u.SetWindowLongW(hwnd,-20,(style|0x40000)&~0x80) # WS_EX_APPWINDOW without TOOLWINDOW
            u.SetWindowPos(hwnd,None,0,0,0,0,0x27)
        except Exception:pass
    def on_map(self,e):
        if e.widget==self.root and self.minimizing:
            self.minimizing=False
            if self.enabled:self.root.after_idle(lambda:self.set_enabled(True))
    def minimize(self):
        if self.enabled:self.minimizing=True;self.root.overrideredirect(False)
        try:self.root.iconify()
        except tk.TclError:self.minimizing=False;self.set_enabled(self.enabled)
    def workarea(self):
        if os.name=="nt":
            try:
                import ctypes as C
                from ctypes import wintypes as W
                class MI(C.Structure):
                    _fields_=[("cbSize",W.DWORD),("rcMonitor",W.RECT),("rcWork",W.RECT),("dwFlags",W.DWORD)]
                u=C.windll.user32
                u.MonitorFromWindow.argtypes=[W.HWND,W.DWORD];u.MonitorFromWindow.restype=W.HANDLE
                u.GetMonitorInfoW.argtypes=[W.HANDLE,C.POINTER(MI)];u.GetMonitorInfoW.restype=W.BOOL
                info=MI();info.cbSize=C.sizeof(info)
                if u.GetMonitorInfoW(u.MonitorFromWindow(self.root.winfo_id(),2),C.byref(info)):
                    r=info.rcWork;return r.left,r.top,r.right-r.left,r.bottom-r.top
            except Exception:pass
        return 0,0,self.root.winfo_screenwidth(),self.root.winfo_screenheight()-40
    def toggle_max(self,e=None):
        if not self.enabled:
            try:self.root.state("normal" if self.root.state()=="zoomed" else "zoomed")
            except tk.TclError:pass
            return "break"
        if self.maximized:
            self.maximized=False
            if self.restore:self.root.geometry(self.restore)
        else:
            self.restore=self.root.geometry();x,y,w,h=self.workarea();self.root.geometry(f"{w}x{h}{x:+d}{y:+d}");self.maximized=True
        return "break"
    def start_drag(self,e):
        if self.maximized:return
        self.drag=(e.x_root,e.y_root,self.root.winfo_x(),self.root.winfo_y())
    def move(self,e):
        if self.drag and not self.maximized:
            x,y,wx,wy=self.drag;self.root.geometry(f"{wx+e.x_root-x:+d}{wy+e.y_root-y:+d}")
    def end(self,e=None):self.drag=None
    def resize_begin(self,e):
        self.drag=(e.x_root,e.y_root,self.root.winfo_width(),self.root.winfo_height())
    def resize(self,e):
        if self.drag and not self.maximized:
            x,y,w,h=self.drag;mw,mh=self.root.minsize();self.root.geometry(f"{max(mw,w+e.x_root-x)}x{max(mh,h+e.y_root-y)}")
    def bind_drag(self,w):
        w.bind("<Button-1>",self.start_drag);w.bind("<B1-Motion>",self.move);w.bind("<ButtonRelease-1>",self.end);w.bind("<Double-Button-1>",self.toggle_max)

class FlatTimeline(tk.Canvas):
    """Slider with a flat track; independent of platform ttk Scale layout."""
    def __init__(self,parent,variable,command,track,accent,fg):
        super().__init__(parent,bg=parent.cget("bg"),bd=0,highlightthickness=0,height=20,takefocus=True)
        self.var=variable;self.command=command;self.track=track;self.accent=accent;self.fg=fg
        self.low=0.;self.high=1.;self.status="disabled"
        self.bind("<Configure>",lambda e:self.paint())
        self.bind("<Button-1>",self.slide);self.bind("<B1-Motion>",self.slide)
        self.bind("<Left>",lambda e:self.nudge(-1));self.bind("<Right>",lambda e:self.nudge(1))
        self.var.trace_add("write",lambda *args:self.paint() if self.winfo_exists() else None)
    def config(self,cnf=None,**kw):
        if cnf is not None:
            if isinstance(cnf,dict):kw={**cnf,**kw}
            else:return super().config(cnf,**kw)
        if "state" in kw:self.status=kw.pop("state")
        if "from_" in kw:self.low=float(kw.pop("from_"))
        if "to" in kw:self.high=float(kw.pop("to"))
        if kw:super().config(**kw)
        self.paint()
    configure=config
    def cget(self,key):
        if key=="state":return self.status
        return super().cget(key)
    def paint(self):
        self.delete("all");w=self.winfo_width()
        if w<18:return
        pos=max(0,min(1,(self.var.get()-self.low)/max(1e-9,self.high-self.low)))
        x=9+pos*(w-18)
        self.create_line(9,10,w-9,10,fill=self.track,width=4,capstyle="round")
        if self.status!="disabled":
            self.create_line(9,10,x,10,fill=self.accent,width=4,capstyle="round")
            self.create_oval(x-6,4,x+6,16,fill=self.accent,outline=self.fg,width=1)
    def slide(self,e):
        if self.status=="disabled":return
        self.focus_set();ratio=max(0,min(1,(e.x-9)/max(1,self.winfo_width()-18)))
        self.var.set(self.low+ratio*(self.high-self.low));self.command(self.var.get())
    def nudge(self,step):
        if self.status!="disabled":
            self.var.set(max(self.low,min(self.high,self.var.get()+step)));self.command(self.var.get())
        return "break"

class _Metric:
    """Tiny text adapter so existing acquisition callbacks only update changed canvas items."""
    def __init__(self,board,key,fg):
        self.board=board;self.key=key;self.text="—";self.fg=fg
    def config(self,**kw):
        text=str(kw.get("text",self.text));fg=kw.get("fg",self.fg)
        if (text,fg)==(self.text,self.fg):return
        self.text=text;self.fg=fg;self.board.update_value(self.key)
    def cget(self,key):return getattr(self,key)

class RuntimeBoard(tk.Frame):
    """Responsive, scrollable runtime tiles with size-aware text layout."""
    def __init__(self,parent,signals,palette,face="Segoe UI",size=10,scroll_style="Modern.TScrollbar"):
        from ui_geometry import telemetry_geometry
        self.geometry_for=telemetry_geometry
        self.bg,self.panel,self.card,self.line,self.fg,self.muted,self.accent,self.teal,self.red=palette
        super().__init__(parent,bg=self.panel)
        self.canvas=tk.Canvas(self,background=self.panel,bd=0,highlightthickness=0)
        self.canvas.pack(fill="both",expand=True,side="left")
        self.scrollbar=ttk.Scrollbar(self,orient="vertical",command=self.canvas.yview,style=scroll_style)
        if self.scrollbar:self.scrollbar.pack(side="right",fill="y");self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.signals=list(signals);self.views={key:_Metric(self,key,self.fg) for key,_,_,_ in signals}
        self.items={};self.fonts={};self.rects={};self.face=face;self.size=size
        self.scale=max(.85,min(1.6,float(self.winfo_fpixels("1p"))/1.3333))
        self.canvas.bind("<Configure>",lambda e:self.paint())
        self.canvas.bind("<MouseWheel>",lambda e:self.canvas.yview_scroll(-int(e.delta/120),"units"))
        self.canvas.bind("<Button-4>",lambda e:self.canvas.yview_scroll(-1,"units"))
        self.canvas.bind("<Button-5>",lambda e:self.canvas.yview_scroll(1,"units"))
    def _face(self,size,bold=False):
        key=(size,bold)
        if key not in self.fonts:self.fonts[key]=tkfont.Font(family=self.face,size=size,weight="bold" if bold else "normal")
        return self.fonts[key]
    def fit_font(self,text,width,start,minimum=7,bold=False):
        for p in range(start,minimum-1,-1):
            ft=self._face(p,bold)
            if ft.measure(text)<=width:return ft
        return self._face(minimum,bold)
    def paint(self):
        c=self.canvas;w=c.winfo_width();h=c.winfo_height()
        if w<5 or h<5:return
        c.delete("all");self.items.clear();self.rects.clear()
        rects=self.geometry_for(w,h,len(self.signals),self.scale)
        for (key,name,unit,_),(x,y,ww,hh) in zip(self.signals,rects):
            self.rects[key]=(x,y,ww,hh)
            rounded(c,x+1,y+1,x+ww-1,y+hh-1,7,fill=self.card,outline=self.line,width=1)
            color={"rpm":"#d08b24","map":"#008e9d","tps":"#9165d3"}.get(key,self.line)
            c.create_line(x+7,y+9,x+7,y+hh-9,width=3,fill=color,capstyle="round")
            label_font=self.fit_font(name,max(10,ww-25),max(8,self.size-1),7,True)
            c.create_text(x+15,y+8,text=name,anchor="nw",font=label_font,fill=self.muted,tags=("metric_label",key))
            unit_font=self._face(max(8,self.size-1))
            unit_id=c.create_text(x+ww-10,y+hh-10,text=unit,anchor="se",fill=self.muted,font=unit_font,tags=("metric_unit",key))
            val=c.create_text(x+15,y+hh-8,text="",anchor="sw",fill=self.fg,tags=("metric_value",key))
            self.items[key]=(val,unit_id,unit)
            self.update_value(key)
        self.canvas.configure(scrollregion=(0,0,w,max(h,max((y+hh for x,y,ww,hh in rects),default=h))),yscrollincrement=20)
    def update_value(self,key):
        if key not in self.items:return
        val,unit_id,unit=self.items[key];x,y,w,h=self.rects[key];view=self.views[key]
        unit_width=self._face(max(8,self.size-1)).measure(unit)+4 if unit else 0
        max_size=min(24,max(12,int(h/self.scale*.30)+self.size-10))
        ft=self.fit_font(view.text,max(12,w-27-unit_width),max_size,8,True)
        # Fit vertically too so the name and value never collide.
        available=h-23-self._face(max(8,self.size-1)).metrics("linespace")
        size=int(ft.cget("size"))
        while size>8 and ft.metrics("linespace")>available:size-=1;ft=self._face(size,True)
        self.canvas.itemconfigure(val,text=view.text,fill=view.fg,font=ft)
    def geometry_ok(self):
        """Check text bounds inside tile and label/value non-overlap for CI."""
        for key,(x,y,w,h) in self.rects.items():
            c=self.canvas;value,unit_id,_=self.items[key]
            for tag in ("metric_label","metric_value","metric_unit"):
                for item in c.find_withtag(tag):
                    if key not in c.gettags(item):continue
                    b=c.bbox(item)
                    if b and c.itemcget(item,"text") and not(x<=b[0] and b[2]<=x+w and y<=b[1] and b[3]<=y+h):return False
            labels=[i for i in c.find_withtag("metric_label") if key in c.gettags(i)]
            if labels and c.bbox(labels[0])[3]>c.bbox(value)[1]:return False
        return bool(self.rects)

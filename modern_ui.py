"""Native Tk chrome and flat controls; no embedded web engine."""
import tkinter as tk
from tkinter import font as tkfont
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

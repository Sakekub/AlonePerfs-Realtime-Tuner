"""Native Tk chrome and flat controls; no embedded web engine."""
import tkinter as tk
from tkinter import font as tkfont, ttk
from font_style import SPORT, new_font
import os, math
from display_config import fraction,limits,channel_color

def rounded(c,x1,y1,x2,y2,r,**kw):
    r=min(r,(x2-x1)/2,(y2-y1)/2)
    return c.create_polygon(x1+r,y1,x2-r,y1,x2,y1,x2,y1+r,x2,y2-r,x2,y2,x2-r,y2,x1+r,y2,x1,y2,x1,y2-r,x1,y1+r,x1,y1,smooth=True,splinesteps=12,**kw)

class FlatButton(tk.Canvas):
    compact=True
    def __init__(self,parent,text,command,background,foreground,hover,disabled,face=SPORT,size=10,primary=False):
        self._text=text;self._command=command;self._state="normal";self._color=background;self._fg=foreground;self._hover=hover;self._disabled=disabled;self._inside=False;self._focus=False
        self._font=new_font(size,parent)
        super().__init__(parent,bg=parent.cget("bg"),bd=0,highlightthickness=0,width=max(28 if self.compact else 36,self._font.measure(text)+(16 if self.compact else 22)),height=max(26 if self.compact else 32,self._font.metrics("linespace")+(9 if self.compact else 13)),takefocus=True,cursor="hand2")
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
        if "_text" in self.__dict__:super().config(width=max(28 if self.compact else 36,self._font.measure(self._text)+(16 if self.compact else 22)),cursor="arrow" if self._state=="disabled" else "hand2",takefocus=self._state!="disabled")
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

def blend_color(base,accent,amount):
    """Mix palette colors for restrained hover/selection surfaces."""
    a=tuple(int(base[i:i+2],16) for i in (1,3,5))
    b=tuple(int(accent[i:i+2],16) for i in (1,3,5))
    t=max(0.,min(1.,amount))
    return "#"+"".join(f"{round(x+(y-x)*t):02x}" for x,y in zip(a,b))

class ChannelSwitch(tk.Canvas):
    """Native full-card toggle with a clear non-color state and keyboard focus."""
    def __init__(self,parent,variable,title,detail,color,palette,face=SPORT,*,large=False):
        self.variable=variable;self.title=title;self.detail=detail;self.color=color
        self.bg,self.panel,self.card,self.line,self.fg,self.muted,self.accent,_,_=palette
        self.hovering=False;self.focused=False
        self.title_font=new_font(18 if large else 10,parent)
        self.detail_font=new_font(13 if large else 9,parent)
        self.scale=max(.85,min(2.,float(parent.winfo_fpixels("1p"))/(96/72)))
        height=max(round((72 if large else 51)*self.scale),self.title_font.metrics("linespace")+self.detail_font.metrics("linespace")+16)
        if large:self.scale*=1.5
        super().__init__(parent,bg=parent.cget("bg"),height=height,width=205,highlightthickness=0,bd=0,cursor="hand2",takefocus=True)
        self._trace=self.variable.trace_add("write",self.changed)
        self.bind("<Configure>",lambda e:self.paint())
        self.bind("<Enter>",lambda e:self.hover(True));self.bind("<Leave>",lambda e:self.hover(False))
        self.bind("<FocusIn>",lambda e:self.focus_changed(True));self.bind("<FocusOut>",lambda e:self.focus_changed(False))
        self.bind("<Button-1>",self.press)
        self.bind("<space>",self.toggle);self.bind("<Return>",self.toggle)
        self.bind("<Destroy>",self.cleanup,add="+")
    def cleanup(self,e):
        if e.widget==self:
            try:self.variable.trace_remove("write",self._trace)
            except tk.TclError:pass
    def changed(self,*args):
        if self.winfo_exists():self.paint()
    def hover(self,on):self.hovering=on;self.paint()
    def focus_changed(self,on):self.focused=on;self.paint()
    def press(self,e=None):self.focus_set();return self.toggle(e)
    def toggle(self,e=None):
        self.variable.set(not self.variable.get());return "break"
    def invoke(self):return self.toggle()
    def _fit(self,text,font,width):
        if font.measure(text)<=width:return text
        while text and font.measure(text+"…")>width:text=text[:-1]
        return text+"…" if text else ""
    def paint(self):
        if not self.winfo_exists():return
        w,h=self.winfo_width(),self.winfo_height()
        if w<65 or h<25:return
        self.delete("all");active=bool(self.variable.get())
        surface=blend_color(self.card,self.color,.10 if active else 0)
        if self.hovering:surface=blend_color(surface,self.fg,.055)
        border=self.accent if self.focused else blend_color(self.line,self.color,.46) if active else blend_color(self.card,self.line,.55)
        rounded(self,1,1,w-1,h-1,9,fill=surface,outline=border,width=1)
        cy=h/2;r=max(3,round(4*self.scale));dotx=round(13*self.scale)
        self.create_oval(dotx-r,cy-r,dotx+r,cy+r,fill=self.color,outline="")
        tw=max(28,round(39*self.scale));th=max(17,round(22*self.scale))
        right=w-max(8,round(11*self.scale));left=right-tw;top=cy-th/2
        track=self.color if active else blend_color(self.line,self.muted,.19)
        self.create_rectangle(left+th/2,top,right-th/2,top+th,fill=track,outline="")
        self.create_oval(left,top,left+th,top+th,fill=track,outline="")
        self.create_oval(right-th,top,right,top+th,fill=track,outline="")
        radius=max(5,th/2-3);cx=right-th/2 if active else left+th/2
        knob="#101317" if active else self.fg
        self.create_oval(cx-radius,cy-radius,cx+radius,cy+radius,fill=knob,outline="")
        # Label and scale occupy independent lines, away from the switch.
        x=round(25*self.scale);available=max(5,left-x-7)
        title_y=cy-(self.detail_font.metrics("linespace")+2)/2
        range_y=cy+(self.title_font.metrics("linespace")+2)/2
        self.create_text(x,title_y,text=self._fit(self.title,self.title_font,available),font=self.title_font,fill=self.fg,anchor="w",tags=("channel_name",))
        self.create_text(x,range_y,text=self._fit(self.detail,self.detail_font,available),font=self.detail_font,fill=self.muted,anchor="w",tags=("channel_scale",))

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
    """Flat Parameter List or Hybrid RPM + list. Native, retained Canvas items."""
    STYLES=("Parameter List","Hybrid","Custom")
    def __init__(self,parent,signals,palette,face=SPORT,size=9,scroll_style="Modern.TScrollbar",style="Hybrid",custom_widgets=None,colors=None):
        from ui_geometry import runtime_layout
        self.geometry_for=runtime_layout
        self.custom_widgets=list(custom_widgets or []);self.custom_items={}
        self.colors=colors or {}
        self.bg,self.panel,self.card,self.line,self.fg,self.muted,self.accent,self.teal,self.red=palette
        super().__init__(parent,bg=self.panel)
        self.canvas=tk.Canvas(self,bg=self.panel,bd=0,highlightthickness=0)
        # Reserve a narrow scroll gutter; the thumb is dark and can be used even
        # on a tall narrow dock with many channels.
        self.scrollbar=ttk.Scrollbar(self,orient="vertical",command=self.canvas.yview,style="Vertical.Modern.TScrollbar")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(fill="both",expand=True,padx=(0,9))
        self.signals=list(signals);self.views={k:_Metric(self,k,channel_color(self.colors,k)) for k,*_ in signals}
        self.items={};self.fonts={};self.rects={};self.bars={};self.face=SPORT;self.size=size
        self.style=style if style in self.STYLES else "Parameter List"
        self.scale=max(.85,min(2.,float(self.winfo_fpixels("1p"))/1.3333))
        self.canvas.bind("<Configure>",lambda e:self.paint())
        self.canvas.bind("<MouseWheel>",lambda e:self.canvas.yview_scroll(-int(e.delta/120),"units"))
        self.canvas.bind("<Button-4>",lambda e:self.canvas.yview_scroll(-1,"units"))
        self.canvas.bind("<Button-5>",lambda e:self.canvas.yview_scroll(1,"units"))
    def _face(self,size,bold=False):
        key=(size,bold)
        if key not in self.fonts:self.fonts[key]=new_font(size,self.canvas)
        return self.fonts[key]
    def fit_font(self,text,width,start,minimum=7,bold=False):
        for p in range(max(minimum,start),minimum-1,-1):
            ft=self._face(p,bold)
            if ft.measure(text)<=width:return ft
        return self._face(minimum,bold)
    def shorten(self,label,font,width):
        if font.measure(label)<=width:return label
        while label and font.measure(label+"…")>width:label=label[:-1]
        return label+"…" if label else ""
    def paint(self):
        c=self.canvas;w=c.winfo_width();h=c.winfo_height()
        if w<5 or h<5:return
        c.delete("all");self.items.clear();self.rects.clear();self.bars.clear();self.custom_items.clear()
        if self.style=="Custom":self.paint_custom(w,h);return
        self.rects=self.geometry_for(w,h,[key for key,*_ in self.signals],self.style,self.scale)
        signals={key:(name,unit,dp) for key,name,unit,dp in self.signals}
        for key,(x,y,ww,hh) in self.rects.items():
            name,unit,dp=signals[key];hero=self.style=="Hybrid" and key=="rpm"
            color=channel_color(self.colors,key)
            if hero:
                self.rpm_tone=color
                foundation=blend_color(self.bg,color,.055)
                rounded(c,x+1,y+1,x+ww-1,y+hh-1,9,fill=foundation,outline=self.line)
                label_font=self._face(max(8,self.size),True)
                c.create_text(x+10,y+4,text="ENGINE SPEED",font=label_font,anchor="nw",fill=color,tags=("metric_label",key))
                if ww>230*self.scale:c.create_text(x+ww-10,y+4,text="0 – 9k",font=self._face(max(7,self.size-1)),anchor="ne",fill=self.muted)
                unit_font=self._face(max(8,self.size))
                unit_id=c.create_text(x+ww-10,y+hh-24,text=unit,anchor="se",font=unit_font,fill=color,tags=("metric_unit",key))
                val=c.create_text(x+10,y+hh-23,text="",anchor="sw",fill=color,tags=("metric_value",key))
                c.create_line(x+10,y+hh-13,x+ww-10,y+hh-13,fill=self.line,width=7,capstyle="round")
                self.bars[key]=c.create_line(x+10,y+hh-13,x+10,y+hh-13,fill=color,width=7,capstyle="round")
                for band in range(1,18):
                    tick=x+10+(ww-20)*band/18
                    c.create_line(tick,y+hh-18,tick,y+hh-8,width=2,fill=foundation)
                self.items[key]=(val,unit_id,unit,True,max(18,ww-28-unit_font.measure(unit)))
            else:
                # Flat rows: label left, value and unit flush right; no tile/card.
                c.create_line(x+4,y+hh-1,x+ww-3,y+hh-1,fill=self.line)
                c.create_line(x+4,y+7,x+4,y+hh-7,fill=color,width=2,capstyle="round")
                unit_font=self._face(max(7,self.size))
                unit_w=unit_font.measure(unit)+5 if unit else 0
                value_w=max(round(54*self.scale),min(round(105*self.scale),int(ww*.43))-unit_w)
                label_w=max(10,ww-25-value_w-unit_w)
                lf=self.fit_font(name,label_w,min(self.size+2,int(hh*.47/self.scale)),7)
                shown=self.shorten(name,lf,label_w)
                c.create_text(x+11,y+hh/2,text=shown,anchor="w",font=lf,fill=color,tags=("metric_label",key))
                unit_id=c.create_text(x+ww-7,y+hh/2,text=unit,anchor="e",font=unit_font,fill=color,tags=("metric_unit",key))
                val=c.create_text(x+ww-7-unit_w,y+hh/2,text="",anchor="e",fill=color,tags=("metric_value",key))
                self.items[key]=(val,unit_id,unit,False,value_w-3)
            self.update_value(key)
        total=max((y+hh for x,y,ww,hh in self.rects.values()),default=h)
        c.configure(scrollregion=(0,0,w,max(h,total)),yscrollincrement=max(12,round(25*self.scale)))
        if total>h:
            self.scrollbar.place(relx=1,x=-9,rely=0,relheight=1,width=9)
            self.scrollbar.lift()
        else:
            self.scrollbar.place_forget();c.yview_moveto(0)
    def paint_custom(self,w,h):
        from ui_geometry import custom_runtime_layout
        c=self.canvas;self.rects=custom_runtime_layout(w,h,self.custom_widgets,self.scale)
        definitions={k:(name,unit,dp) for k,name,unit,dp in self.signals}
        for item in self.custom_widgets:
            key=item["key"];kind=item["kind"]
            if key not in definitions or key not in self.rects:continue
            name,unit,_=definitions[key];x,y,ww,hh=self.rects[key];color=channel_color(self.colors,key)
            c.create_rectangle(x+1,y+1,x+ww-1,y+hh-1,fill=self.bg,outline=self.line)
            lf=self.fit_font(name,ww-14,self.size,7,True)
            c.create_text(x+7,y+5,text=self.shorten(name,lf,ww-14),anchor="nw",fill=color,font=lf,tags=("metric_label",key))
            meta={"kind":kind,"color":color,"unit":unit,"shape":None}
            if kind=="Gauge":
                cx=x+ww/2;cy=y+hh*.56;r=max(8,min((ww-58)/2,hh*.31))
                bounds=(cx-r,cy-r,cx+r,cy+r)
                c.create_arc(*bounds,start=0,extent=180,style="arc",outline=self.line,width=5)
                meta["shape"]=c.create_arc(*bounds,start=180,extent=0,style="arc",outline=color,width=5,state="hidden")
                meta["needle"]=c.create_line(cx,cy,cx-r*.83,cy,fill=color,width=2,state="hidden")
                meta["gauge"]=(cx,cy,r)
                lo,hi=limits(key)
                f=self._face(7);c.create_text(cx-r-4,cy+5,text=f"{lo:g}",anchor="se",font=f,fill=self.muted)
                c.create_text(cx+r+4,cy+5,text=f"{hi:g}",anchor="sw",font=f,fill=self.muted)
                vx,vy,anchor,max_width,size=cx,y+hh-5,"s",ww-16,max(12,min(19,int(hh*.19)))
            elif kind=="Horizontal bar":
                a,b=x+9,x+ww-9;yy=y+hh-15
                c.create_line(a,yy,b,yy,fill=self.line,width=7,capstyle="round")
                meta["shape"]=c.create_line(a,yy,a,yy,fill=color,width=7,capstyle="round",state="hidden")
                meta["bar"]=(a,yy,b,yy)
                vx,vy,anchor,max_width,size=x+ww/2,y+hh*.49,"center",ww-14,23
            elif kind=="Vertical bar":
                a=x+15;bottom=y+hh-12;top=y+27
                c.create_line(a,top,a,bottom,fill=self.line,width=9,capstyle="round")
                meta["shape"]=c.create_line(a,bottom,a,bottom,fill=color,width=9,capstyle="round",state="hidden")
                meta["bar"]=(a,bottom,a,top)
                vx,vy,anchor,max_width,size=x+33,y+hh*.58,"w",ww-41,22
            else:
                vx,vy,anchor,max_width,size=x+ww/2,y+hh*.57,"center",ww-14,17 if kind=="Parameter" else 27
            meta["value"]=c.create_text(vx,vy,text="",anchor=anchor,fill=color,tags=("metric_value",key))
            meta["max_width"]=max(12,max_width);meta["font_size"]=max(8,round(size/self.scale));self.custom_items[key]=meta
            self.update_custom(key)
        total=max((y+hh for x,y,ww,hh in self.rects.values()),default=h)
        c.configure(scrollregion=(0,0,w,max(h,total)),yscrollincrement=max(12,round(25*self.scale)))
        if total>h:self.scrollbar.place(relx=1,x=-9,rely=0,relheight=1,width=9);self.scrollbar.lift()
        else:self.scrollbar.place_forget();c.yview_moveto(0)
    def update_custom(self,key):
        meta=self.custom_items.get(key)
        if meta is None:return
        c=self.canvas;view=self.views[key];v=view.text;unit=meta["unit"];text=v+(" "+unit if unit and v!="—" else "")
        ft=self.fit_font(text,meta["max_width"],meta["font_size"],7,True)
        c.itemconfigure(meta["value"],text=text,font=ft,fill=view.fg if meta["kind"] in ("Digital","Parameter","Status") else meta["color"])
        f=fraction(key,v);shape=meta["shape"]
        if shape is not None:
            c.itemconfigure(shape,state="hidden" if f is None else "normal")
            if meta["kind"]=="Gauge":
                cx,cy,r=meta["gauge"]
                c.itemconfigure(meta["needle"],state="hidden" if f is None else "normal")
                if f is not None:
                    a=math.pi*(1-f);c.itemconfigure(shape,extent=-180*f)
                    c.coords(meta["needle"],cx,cy,cx+math.cos(a)*r*.83,cy-math.sin(a)*r*.83)
            elif f is not None:
                x,y,x2,y2=meta["bar"];c.coords(shape,x,y,x+(x2-x)*f,y+(y2-y)*f)
    def update_value(self,key):
        if self.style=="Custom":self.update_custom(key);return
        if key not in self.items:return
        val,unit_id,unit,hero,width=self.items[key];x,y,w,h=self.rects[key];view=self.views[key]
        if hero:
            available=max(10,h-23-self._face(max(8,self.size),True).metrics("linespace")-6)
            ft=self.fit_font(view.text,width,min(32,max(17,int(h*.30/self.scale))),8,True)
            size=int(ft.cget("size"))
            while size>8 and ft.metrics("linespace")>available:size-=1;ft=self._face(size,True)
            fill=self.rpm_tone
        else:
            ft=self.fit_font(view.text,width,min(16,self.size+5,int(h*.49/self.scale)),7,True)
            fill=view.fg
        self.canvas.itemconfigure(val,text=view.text,fill=fill,font=ft)
        if hero:
            try:f=max(0.,min(1.,float(view.text)/9000))
            except ValueError:f=0.
            self.canvas.coords(self.bars[key],x+10,y+h-13,x+10+max(0,w-20)*f,y+h-13)
    def set_colors(self,colors):
        self.colors=colors
        for k,view in self.views.items():view.fg=channel_color(colors,k)
        self.paint()
    def configure_signals(self,signals,style,custom_widgets=None):
        if style not in self.STYLES:raise ValueError("Invalid Runtime style")
        self.style=style;self.signals=list(signals);self.custom_widgets=list(custom_widgets or [])
        self.views={k:self.views.get(k,_Metric(self,k,channel_color(self.colors,k))) for k,*_ in signals}
        self.canvas.yview_moveto(0);self.paint()
    def geometry_ok(self):
        """Bounds and pairwise text non-overlap, including narrow scroll docks."""
        for key,(x,y,w,h) in self.rects.items():
            c=self.canvas;boxes=[]
            for tag in ("metric_label","metric_value","metric_unit"):
                for item in c.find_withtag(tag):
                    if key not in c.gettags(item) or not c.itemcget(item,"text"):continue
                    b=c.bbox(item)
                    if b:
                        if not(x<=b[0] and b[2]<=x+w and y<=b[1] and b[3]<=y+h):return False
                        boxes.append(b)
            for i,a in enumerate(boxes):
                for b in boxes[i+1:]:
                    if a[0]<b[2] and b[0]<a[2] and a[1]<b[3] and b[1]<a[3]:return False
        return bool(self.rects)

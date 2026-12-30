"""Edit per-channel display colors without changing the recorded data or the ECU."""
import studio_colors as theme_ui
import math
import re
import tkinter as tk
from tkinter import ttk, messagebox
from display_config import METRIC_BY_KEY, SERIES_BY_KEY, channel_color
from display_editor import Designer
from tuning_channels import TUNING_KEYS
from font_style import font_spec, table_spec
from log_model import CHANNELS, pixel_runs
from modern_ui import FlatButton, rounded

SWATCHES=(theme_ui.WHITE,theme_ui.BLUE,"#ff9557","#ff6471","#ff80ce","#c29bff",
          "#93a6ff","#54bcff","#5be1fb","#42e6c2","#91e77c","#ebf275")


class ChannelColors(Designer):
    def __init__(self,app,key=None):
        root=app.root
        self.s=max(1.,min(2.,root.winfo_fpixels("1p")/(96/72)))
        w=min(root.winfo_screenwidth()-40,round(548*self.s))
        h=min(root.winfo_screenheight()-80,round(434*self.s))
        super().__init__(app,"Runtime & Datalog · Channel colors",f"{w}x{h}")
        self.win.minsize(min(w,round(440*self.s)),min(h,round(412*self.s)))
        self.win.bind("<Escape>",lambda e:self.win.destroy())
        self.win.configure(bg=self.panel)
        self.pending=dict(app.prefs["channel_colors"])
        viewer=app.log_viewer
        keys=list(viewer.choices) if viewer and viewer.visible else []
        keys.extend(k for k,*_ in app.runtime_signals())
        if app.prefs["graph_mode"]=="Groups":
            for group in app.prefs["graph_groups"]:keys.extend(group["channels"])
        else:keys.extend(k for k in SERIES_BY_KEY if k in app.plot_keys)
        self.keys=list(dict.fromkeys([*keys,*TUNING_KEYS,*self.pending,*([key] if key in CHANNELS or key in METRIC_BY_KEY else [])]))
        self.key=key if key in self.keys else self.keys[0]
        self.gold=app.runtime_options.gold
        def row():
            f=self.frame(self.win)
            f.pack(fill="x",padx=18)
            return f
        head=row()
        self.label(head,"Channel colors",20).pack(side="left",pady=(12,10))
        self.label(head,"Runtime   /   Datalog   /   Log analysis",11,self.muted).pack(side="right",pady=(12,10))
        tools=row()
        self.channel=ttk.Combobox(tools,values=[self.describe(k)[0] for k in self.keys],
                                  font=font_spec(13),state="readonly",width=20)
        self.channel.current(self.keys.index(self.key))
        self.channel.pack(side="left",fill="x",expand=True,ipady=3)
        self.channel.bind("<<ComboboxSelected>>",self.select)
        self.hex=tk.StringVar(master=self.win)
        self.code=tk.Entry(tools,bg=self.card,fg=self.fg,insertbackground=self.fg,bd=0,
                           highlightthickness=1,highlightbackground=self.line,highlightcolor=self.gold,
                           font=font_spec(13),width=10,justify="center",textvariable=self.hex)
        self.code.pack(side="right",ipady=6,padx=(10,0))
        self.label(tools,"HEX",10,self.muted).pack(side="right",padx=(13,0))
        self.code.bind("<Return>",lambda e:self.apply())
        self.preview=tk.Canvas(self.win,bg=theme_ui.BLACK,highlightthickness=0,height=round(119*self.s))
        self.preview.pack(fill="both",expand=True,padx=18,pady=(14,9))
        self.preview.bind("<Configure>",lambda e:self.draw())
        foot=row()
        self.status=self.label(foot,"",11,self.muted)
        self.status.pack(side="left")
        self.label(foot,"White by default",11,self.muted).pack(side="right")
        palette=row()
        self.buttons=[]
        for i,tone in enumerate(SWATCHES):
            palette.columnconfigure(i%6,weight=1,uniform="colors")
            btn=tk.Canvas(palette,highlightthickness=0,bd=0,bg=self.panel,width=10,
                          height=round(42*self.s),cursor="hand2",takefocus=True)
            btn.grid(row=i//6,column=i%6,sticky="ew",padx=1,pady=1)
            self.buttons.append(btn)
            for event in ("<Button-1>","<space>","<Return>"):
                btn.bind(event,lambda e,v=tone:self.hex.set(v.upper()))
            for event in ("<Configure>","<FocusIn>","<FocusOut>"):
                btn.bind(event,lambda e:self.paint_swatches())
        buttons=row()
        for name,fn,side in (("Reset all to white",self.reset,"left"),("Apply & save",self.apply,"right"),("Cancel",self.win.destroy,"right")):
            primary=name=="Apply & save"
            b=FlatButton(buttons,name,fn,theme_ui.PRIMARY if primary else self.card,
                         theme_ui.WHITE if primary else self.fg,theme_ui.HOVER if primary else self.line,
                         self.muted,size=12)
            b.pack(side=side,pady=(13,15),padx=(0,7) if name=="Cancel" else 0,ipadx=6,ipady=3)
        self.hex.trace_add("write",self.change)
        self.load_key()

    @staticmethod
    def describe(k):
        if k in METRIC_BY_KEY:return METRIC_BY_KEY[k][1:]
        ch=CHANNELS[k]
        return ch.label,ch.unit,ch.dp

    def load_key(self):
        self.hex.set(channel_color(self.pending,self.key).upper())

    def select(self,event):
        if not self.valid:
            self.channel.current(self.keys.index(self.key))
            self.code.focus_set()
            return
        self.key=self.keys[self.channel.current()]
        self.load_key()

    def reset(self):
        self.pending.clear()
        self.load_key()

    def change(self,*args):
        code=self.hex.get().strip()
        self.valid=bool(re.fullmatch(r"#[a-fA-F0-9]{6}",code))
        if self.valid:
            if code.lower()=="#ffffff":self.pending.pop(self.key,None)
            else:self.pending[self.key]=code.lower()
        self.status.configure(text="Palette" if self.valid else "Enter a color like #54BCFF",
                              fg=self.muted if self.valid else self.red)
        self.paint_swatches()
        self.draw()

    def paint_swatches(self):
        active=channel_color(self.pending,self.key)
        for b,color in zip(self.buttons,SWATCHES):
            b.delete("all")
            w,h=b.winfo_width(),b.winfo_height()
            if w<10 or h<10:continue
            if b.focus_get()==b or color==active:
                rounded(b,1,1,w-1,h-1,10,outline=self.gold if color==active else self.muted,fill="",width=2)
            inset=round(5*self.s)
            rounded(b,inset,inset,w-inset,h-inset,8,fill=color,outline=color)

    def draw(self):
        k=self.key
        tone=channel_color(self.pending,k)
        name,unit,dp=self.describe(k)
        c=self.preview;s=self.s
        w,h=c.winfo_width(),c.winfo_height()
        if w<150 or h<55:return
        c.delete("all")
        viewer=self.app.log_viewer
        if viewer and viewer.visible:
            data=viewer.data
            index=data.nearest(viewer.cursor)
            stop=0 if index is None else index+1
            times=data.times[max(0,stop-300):stop]
            values=data.columns.get(k,[])[max(0,stop-300):stop]
        else:
            rows=self.app.review if self.app.plot_frozen else self.app.history
            stop=int(self.app.review_pos.get())+1 if self.app.plot_frozen else len(rows)
            recent=[rows[i] for i in range(max(0,stop-300),min(stop,len(rows)))]
            times=[r["_t"] for r in recent]
            values=[r.get(k) for r in recent]
        v=values[-1] if values else None
        text="—" if v is None else v if isinstance(v,str) else f"{v:.{dp}f}"
        c.create_text(16*s,h*.22,anchor="w",text=name,font=font_spec(12),fill=tone,width=w-32*s)
        c.create_text(16*s,h*.61,anchor="w",text=(text+" "+unit).strip(),font=font_spec(24),fill=tone)
        left,right=w*.48,w-18*s
        top,bottom=h*.33,h*.81
        for i in range(3):
            y=top+(bottom-top)*i/2
            c.create_line(left,y,right,y,fill=theme_ui.EDGE)
        nums=[a if isinstance(a,(float,int)) and math.isfinite(a) else None for a in values]
        good=[a for a in nums if a is not None]
        if len(good)>1:
            lo,hi=min(good),max(good)
            if hi==lo:lo-=1;hi+=1
            for run in pixel_runs(times,nums,times[0],times[-1],(left,top,right,bottom),low=lo,high=hi):
                if len(run)>1:c.create_line(*run,fill=tone,width=max(2,round(s*2)))
        else:
            c.create_text((left+right)/2,(top+bottom)/2,text="No numeric trace",fill=self.muted,font=table_spec(11))

    def apply(self):
        if not self.valid:
            self.code.focus_set()
            return
        try:self.app.configure_channel_colors(self.pending)
        except OSError as exc:
            return messagebox.showerror("Channel colors",str(exc),parent=self.win)
        self.win.destroy()

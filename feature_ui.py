"""Compact read-only indicators, independent of the log and calibration palettes."""
import tkinter as tk
from tkinter import font as tkfont

from font_style import SPORT
from modern_ui import rounded
from ori_features import LABELS, Features
import studio_colors as ui


def glyph(c,key,x,y,r):
    """Draw four small line icons at the current display scale."""
    def line(*points):
        coords=[(x if i%2==0 else y)+v*r for i,v in enumerate(points)]
        c.create_line(*coords,fill=ui.BLUE,width=max(1.4,r*.21),joinstyle="round",capstyle="round")
    if key=="lambda":
        line(-.55,-.9,-.27,-.9,.55,.87,.76,.87)
        line(-.7,.87,0,-.23)
    elif key=="ignition":
        line(.32,-1,-.72,.21,-.07,.21,-.29,1,.77,-.24,.12,-.24,.32,-1)
    elif key=="speed_density_direct_pw":
        line(-1,.57,-.58,.57,-.58,-.67,.39,-.67,.39,.57,1,.57)
    elif key=="dtc_off":
        line(-.93,-.42,-.52,-.42,-.29,-.7,.36,-.7,.36,-.42,.71,-.42,.71,-.18,1,-.38,
             1,.56,.71,.38,.71,.65,-.33,.65,-.63,.35,-.93,.35,-.93,-.42)


def feature_list(parent,features,shared=(),on_dtc=None):
    """Source picker. Identical label order on both sides."""
    panel=tk.Frame(parent,bg=ui.TOP)
    panel.pack(fill="x",padx=16,pady=(0,14))
    scale=max(1.,min(1.55,panel.winfo_fpixels('1i')/96))
    def px(v):return round(scale*v)
    if not features.keys:
        msg="No features confirmed" if features.source else "Select a file to see its features"
        tk.Label(panel,text=msg,fg=ui.MUTED,bg=ui.TOP,font=(SPORT,-px(16),"italic"),
                 bd=0).pack(anchor="w",padx=px(11),pady=px(9))
        return
    # Put shared features on the same lines in both source cards.
    for i,key in enumerate(sorted(features.keys,key=lambda key:key not in shared)):
        if i:tk.Frame(panel,height=1,bg=ui.CARD).pack(fill="x",padx=px(10))
        row=tk.Frame(panel,bg=ui.TOP)
        row.pack(fill="x",padx=px(10),pady=px(5))
        icon=tk.Canvas(row,width=px(19),height=px(20),bg=ui.TOP,bd=0,highlightthickness=0)
        icon.pack(side="left",padx=(0,px(7)))
        glyph(icon,key,px(9),px(10),px(7))
        tk.Label(row,text=("DTC" if key=="dtc_off" else LABELS[key]),fg=ui.WHITE,bg=ui.TOP,font=(SPORT,-px(16),"bold italic"),
                 padx=0,pady=0,bd=0).pack(side="left")
        tk.Label(row,text="REVIEW" if key=="dtc_off" else "AVAILABLE",fg=ui.BLUE,bg=ui.TOP,font=(SPORT,-px(14),"bold italic"),
                 padx=0,pady=0,bd=0).pack(side="right",padx=(px(12),0))
        if key=="dtc_off" and on_dtc:
            row.dtc_action=on_dtc
            row.configure(takefocus=True)
            def paint(color,area=row):
                for item in (area,*area.winfo_children()):item.configure(bg=color)
            for item in (row,*row.winfo_children()):
                item.configure(cursor="hand2")
                item.bind("<Enter>",lambda e:paint(ui.HOT))
                item.bind("<Leave>",lambda e:paint(ui.TOP))
                item.bind("<ButtonRelease-1>",lambda e:on_dtc())
            row.bind("<FocusIn>",lambda e:paint(ui.HOT))
            row.bind("<FocusOut>",lambda e:paint(ui.TOP))
            row.bind("<Return>",lambda e:on_dtc())
            row.bind("<space>",lambda e:on_dtc())


# Identity of the on-disk BIN. These colors stay distinct from the blue map badges.
BIN_COLORS={
    "ORI BIN":("#103B30","#68EFBC"),
    "MOD BIN":("#422D12","#FFC36C"),
    "NO ORI":("#2B323F","#D0D8E6"),
}


def bin_icon(c,kind,x,y,r,color):
    def line(*points):
        c.create_line(*[(x if i%2==0 else y)+v*r for i,v in enumerate(points)],
                      fill=color,width=max(1.5,r*.23),joinstyle="round",capstyle="round",tags="bin_icon")
    if kind=="ORI BIN":
        line(-.95,-.05,-.28,.63,.94,-.72)
    elif kind=="MOD BIN":
        line(-.88,.9,-.72,.29,.44,-.88,.94,-.38,-.25,.79,-.88,.9)
        line(.12,-.55,.6,-.05)
    else:
        line(-.84,0,.84,0)


class FeatureStrip(tk.Canvas):
    """Lay out once per source or width change, never during map drawing."""
    def __init__(self,parent,on_dtc=None):
        super().__init__(parent,width=1,height=1,bg=parent['bg'],highlightthickness=0,bd=0)
        self.features=Features("")
        self.badge=self.sw=""
        self.dtc_area=None
        self.on_dtc=on_dtc
        self.bind("<Motion>",lambda e:self.config(cursor="hand2" if self.hit_dtc(e) else ""))
        self.bind("<ButtonRelease-1>",lambda e:self.on_dtc() if self.hit_dtc(e) else None)
        self.scale=max(1.,min(1.55,self.winfo_fpixels("1i")/96))
        self.title=tkfont.Font(self,family=SPORT,size=-self.px(14),weight="bold",slant="italic")
        self.small=tkfont.Font(self,family=SPORT,size=-self.px(13),weight="bold",slant="italic")
        self.last=None
        self.bind("<Configure>",lambda e:self.redraw(e.width))

    def hit_dtc(self,event):
        if not self.dtc_area or not self.on_dtc:return False
        x,y,w,h=self.dtc_area
        return x<=event.x<x+w and y<=event.y<y+h

    def px(self,v):
        return round(v*self.scale)

    def show(self,features,before,badge="",sw=""):
        self.features=features
        self.badge=badge
        self.sw=sw if badge else ""
        if not features.source:
            self.dtc_area=None
            self.pack_forget()
            self.last=None
            self.delete("all")
            return
        if not self.winfo_manager():
            self.pack(before=before,fill="x",padx=8,pady=(2,3))
        self.redraw(self.winfo_width())

    def redraw(self,width):
        data=self.features
        if not data.source or width<=1 or self.last==(data,width,self.badge,self.sw):return
        self.last=(data,width,self.badge,self.sw)
        self.dtc_area=None
        self.delete("all")
        px=self.px
        h=max(px(24),self.title.metrics('linespace')+px(5))
        gap=px(5)
        x,y=0,0
        if self.badge in BIN_COLORS:
            bg,fg=BIN_COLORS[self.badge]
            source_w=self.title.measure(self.badge)+px(35)
            rounded(self,0,0,source_w,h,px(4),fill=bg,outline="")
            bin_icon(self,self.badge,px(13),h/2,px(6),fg)
            self.create_text(px(25),h/2,anchor="w",text=self.badge,fill=fg,font=self.title,tags="bin_badge")
            x=source_w+gap
            sw_w=self.small.measure(self.sw)+px(18)
            if x+sw_w>width:x=0;y+=h+px(3)
            rounded(self,x,y,x+sw_w,y+h,px(4),fill=ui.CARD,outline="")
            self.create_text(x+sw_w/2,y+h/2,text=self.sw,fill=ui.WHITE,font=self.small,tags="bin_sw")
            x+=sw_w+gap
        else:
            source_w=self.small.measure(data.source)+px(18)
            rounded(self,0,0,source_w,h,px(4),fill=ui.CARD,outline="")
            self.create_text(source_w/2,h/2,text=data.source,fill=ui.MUTED,font=self.small)
            x=source_w+gap
        if not data.keys:
            msg="File info only" if self.badge else "No features confirmed"
            if x+gap+self.title.measure(msg)>width:x=0;y+=h+px(3)
            self.create_text(x+gap,y+h/2,anchor="w",text=msg,fill=ui.MUTED,font=self.title)
        for key in data.keys:
            name="DTC" if key=="dtc_off" else LABELS[key]
            state=("DEMO" if data.source=="DEMO" else "REVIEW") if key=="dtc_off" else "AVAILABLE"
            name_w=self.title.measure(name)
            item_w=px(42)+name_w+self.small.measure(state)
            if x+item_w>width:
                x=0
                y+=h+px(3)
            rounded(self,x,y,x+item_w,y+h,px(4),fill=ui.SELECTED,outline="")
            if key=="dtc_off":self.dtc_area=(x,y,item_w,h)
            glyph(self,key,x+px(13),y+h/2,px(6))
            self.create_text(x+px(26),y+h/2,anchor="w",text=name,font=self.title,fill=ui.WHITE)
            self.create_text(x+item_w-px(9),y+h/2,anchor="e",text=state,font=self.small,fill=ui.BLUE)
            x+=item_w+gap
        self.config(height=y+h)

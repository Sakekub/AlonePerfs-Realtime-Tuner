"""Small native drawing and navigation helpers shared by the desktop workbench."""
import tkinter as tk
from font_style import font_spec, table_spec
from modern_ui import blend_color, rounded

def brand_mark(parent, accent, ink):
    c = tk.Canvas(parent, width=38, height=31, bd=0, highlightthickness=0,
                  bg=parent.cget("bg"))
    c.create_polygon(9,4,27,4,36,11,32,22,24,27,2,27,4,21,22,21,26,18,28,12,24,10,7,10,
                     fill=ink, outline="")
    c.create_polygon(7,13,20,13,18,18,5,18,fill=accent,outline="")
    return c

def panel_icon(parent, kind, color):
    c=tk.Canvas(parent,width=18,height=20,bd=0,highlightthickness=0,bg=parent.cget("bg"))
    if kind=="map":
        for x in (2,9):
            for y in (3,10): c.create_rectangle(x,y,x+5,y+5,outline=color,width=1)
    elif kind=="plot":
        c.create_line(1,11,5,11,8,4,11,16,14,9,17,9,fill=color,width=2,joinstyle="round")
    else:
        c.create_arc(1,3,16,18,start=0,extent=180,style="arc",width=2,outline=color)
        c.create_line(8,12,12,7,fill=color,width=2)
        c.create_oval(7,11,9,13,fill=color,outline="")
    return c

def map_group(m):
    return ("Speed Density · PW" if m.id.startswith("pw") else "Ignition" if m.id.startswith("ign")
            else "Fuel" if m.id.startswith("fuel") else "Lambda Target")

def match_map(m, query):
    alias="fuel" if m.id.startswith("pw") else ""
    index=f"{map_group(m)} {m.name} {m.bits} {m.unit} {alias}".casefold()
    return all(token in index for token in query.casefold().split())

class MapFinder(tk.Frame):
    def __init__(self,parent,colors,on_query,on_enter,on_escape):
        panel,card,line,fg,muted,accent=colors
        super().__init__(parent,bg=card,highlightthickness=1,highlightbackground=line)
        icon=tk.Canvas(self,width=22,height=24,bg=card,highlightthickness=0,bd=0)
        icon.create_oval(5,6,13,14,outline=muted,width=2)
        icon.create_line(12,13,17,18,fill=muted,width=2)
        icon.pack(side="left",padx=(4,2))
        self.query=tk.StringVar(master=self)
        self.entry=tk.Entry(self,width=5,bg=card,fg=fg,insertbackground=fg,highlightthickness=0,
                            textvariable=self.query,bd=0,font=table_spec(11),relief="flat")
        self.action=tk.Label(self,text="Ctrl F",fg=muted,bg=card,font=font_spec(9),cursor="hand2")
        self.action.pack(side="right",padx=(2,7))
        self.entry.pack(side="left",fill="x",expand=True,ipady=5)
        self.hint=tk.Label(self.entry,text="Find map",fg=muted,bg=card,font=font_spec(10),cursor="xterm")
        def focus(e=None): self.entry.focus_set()
        self.hint.bind("<Button-1>",focus);icon.bind("<Button-1>",focus)
        self.action.bind("<Button-1>",lambda e:(self.query.set(""),focus()))
        def refresh(e=None):
            focused=self.focus_get()==self.entry
            self.configure(highlightbackground=accent if focused else line)
            if not focused and not self.query.get():self.hint.place(x=0,rely=.5,anchor="w")
            else:self.hint.place_forget()
            self.action.config(text="Clear" if self.query.get() else "Ctrl F")
        self.entry.bind("<FocusIn>",refresh);self.entry.bind("<FocusOut>",refresh)
        self.entry.bind("<Return>",lambda e:on_enter())
        self.entry.bind("<Escape>",lambda e:on_escape())
        self.query.trace_add("write",lambda *args:(refresh(),on_query()))
        refresh()

class CellInspector(tk.Canvas):
    """Read-only status for the selected cell, independent of the demo trace."""
    def __init__(self,parent,colors):
        self.panel,self.card,self.line,self.fg,self.muted,self.accent=colors
        super().__init__(parent,width=1,height=120,highlightthickness=0,bd=0,bg=self.panel)
        self.payload=None
        self.bind("<Configure>",lambda e:self.paint())
        self.bind("<Map>",lambda e:self.paint())
    def show(self,m,selection,reference):
        old=self.payload
        if not m:self.payload=None
        else:
            r0,c0,r,k=selection
            v=m.cells[r*m.cols+k]
            coords=(("Row",r+1),("Column",k+1)) if reference else (("RPM",m.x[k]),("MAP",str(m.y[r])+" kPa"))
            n=(1+abs(r0-r))*(1+abs(c0-k))
            self.payload=(coords,("—" if v is None else f"{v:.{m.dp}f}"),m.unit,n)
        if self.payload==old or not self.winfo_ismapped():return
        if (old and self.payload and old[0]==self.payload[0] and old[2:]==self.payload[2:]
                and getattr(self,"value_item",None)):
            self.itemconfigure(self.value_item,text=self.payload[1])
            self.place_unit()
            return
        self.paint()
    def place_unit(self):
        left=self.bbox(self.value_item)[2]+5
        self.coords(self.unit_item,left,47)
        self.itemconfigure(self.unit_item,state="normal" if left<self.winfo_width()-20 else "hidden")
    def paint(self):
        self.value_item=None
        self.delete("all");w=self.winfo_width()
        if not self.payload or w<90:return
        coords,v,unit,count=self.payload
        rounded(self,1,1,w-1,118,9,fill=self.card,outline=self.line)
        self.create_text(12,17,text="SELECTED CELL" if count==1 else f"{count} CELLS  /  END",font=font_spec(9),fill=self.muted,anchor="w")
        self.value_item=self.create_text(11,44,text=v,font=font_spec(20),fill=self.fg,anchor="w")
        self.unit_item=self.create_text(0,47,text=unit.split(" (")[0],font=font_spec(10),fill=self.muted,anchor="w")
        self.place_unit()
        self.create_line(12,64,w-12,64,fill=self.line)
        for i,(label,text) in enumerate(coords):
            y=80+i*22
            self.create_text(12,y,text=label,font=font_spec(10),fill=self.muted,anchor="w")
            self.create_text(w-12,y,text=text,font=table_spec(12),fill=self.fg,anchor="e")

def ramp(canvas,left,top,width,colors):
    for i in range(48):
        canvas.create_rectangle(left+i*width/48,top,left+(i+1)*width/48+1,top+5,
                                fill=colors(i/47),outline="")

def section_title(parent,kind,caption,fg,accent):
    host=tk.Frame(parent,bg=parent.cget("bg"))
    icon=panel_icon(host,kind,accent);icon.pack(side="left",padx=(0,6))
    tk.Label(host,text=caption,bg=host.cget("bg"),fg=fg,font=font_spec(12),bd=0).pack(side="left")
    return host

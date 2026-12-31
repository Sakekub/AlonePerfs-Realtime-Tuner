"""Native hex/ASCII viewer with a fixed-size viewport. No edit or device access."""
from bisect import bisect_right
import tkinter as tk
from tkinter import ttk, font as tkfont
import hexdump as hx
from font_style import table_spec


class HexdumpWindow:
    def __init__(self,app,ui):
        self.source=app.ws
        self.snapshot=hx.Snapshot.from_workspace(app.ws)
        self.ui=ui
        self.data=self.snapshot.original
        self.map_cell=hx.selected_map_offset(app.ws)
        self.top=0
        self.visible=20
        self.selection=0
        self.length=1
        self.last_search=None
        self.preview=False
        win=self.win=tk.Toplevel(app.root)
        win.withdraw()
        win.transient(app.root)
        win.title("DidisTuningSuite  /  Hexdump")
        win.configure(bg=ui.BG)
        height=min(780,win.winfo_screenheight()-110)
        width=min(1180,win.winfo_screenwidth()-60)
        win.geometry(f"{width}x{height}+{max(0,(win.winfo_screenwidth()-width)//2)}+{max(0,(win.winfo_screenheight()-height)//2)}")
        win.minsize(min(width,760),min(height,460))
        header=ui.frame(win,ui.PANEL);header.pack(fill="x")
        ui.label(header,"HEXDUMP",16,ui.TEAL,ui.PANEL).pack(side="left",padx=12,pady=9)
        filename=app.bin_path.name if app.bin_path else app.ws.name
        ui.label(header,f"{app.ws.name}  /  {filename}  /  {len(self.data):,} bytes",11,ui.FG,ui.PANEL,
                 anchor="w").pack(side="left",fill="x",expand=True)
        ui.button(header,"Close",win.destroy).pack(side="right",padx=8)
        bar=ui.frame(win,ui.PANEL);bar.pack(fill="x",padx=12,pady=(10,4))
        self.source_button=ui.button(bar,"Opened BIN",self.toggle_preview,True)
        self.source_button.pack(side="left",padx=(0,5))
        self.next_change=ui.button(bar,"Next change",self.change)
        self.next_change.pack(side="left",padx=(0,10))
        if self.snapshot.preview is None:
            self.source_button.config(state="disabled");self.next_change.config(state="disabled")
        ui.label(bar,"Offset (hex)",10,ui.MUTED,ui.PANEL).pack(side="left",padx=(4,4))
        self.offset=tk.StringVar(win,value="00000000")
        field=self.entry(bar,self.offset,12)
        field.pack(side="left",ipady=5)
        field.bind("<Return>",lambda e:self.goto())
        ui.button(bar,"Go",self.goto).pack(side="left",padx=5)
        map_button=ui.button(bar,"Current cell",self.goto_map)
        map_button.pack(side="left",padx=5)
        if self.map_cell is None:map_button.config(state="disabled")
        ui.button(bar,"Copy Hex",self.copy).pack(side="right",padx=4)
        search=ui.frame(win,ui.PANEL);search.pack(fill="x",padx=12,pady=4)
        ui.label(search,"Find",11,ui.MUTED,ui.PANEL).pack(side="left",padx=5)
        self.kind=tk.StringVar(win,value="ASCII")
        combo=ttk.Combobox(search,textvariable=self.kind,values=("ASCII","HEX"),state="readonly",width=7)
        combo.pack(side="left",padx=(0,5))
        self.query=tk.StringVar(win)
        query=self.query_entry=self.entry(search,self.query,30)
        query.pack(side="left",fill="x",expand=True,ipady=5)
        query.bind("<Return>",lambda e:self.search())
        query.bind("<Shift-Return>",lambda e:self.search(True))
        ui.button(search,"Previous",lambda:self.search(True)).pack(side="left",padx=4)
        ui.button(search,"Find next",self.search,True).pack(side="left",padx=4)
        self.notice=ui.label(win,self.snapshot.reason or f"{len(self.snapshot.changed):,} changed bytes · orange marks",10,ui.MUTED,ui.BG,anchor="w")
        self.notice.pack(fill="x",padx=15,pady=(4,5))
        pane=ui.frame(win,ui.PANEL);pane.pack(fill="both",expand=True,padx=12)
        faces=set(tkfont.families(win))
        family=next((f for f in ("Consolas","Cascadia Mono","DejaVu Sans Mono","Courier New","Courier") if f in faces),"Courier")
        self.fixed=tkfont.Font(root=win,family=family,size=11)
        self.lines=ui.label(pane,"",10,ui.MUTED,ui.PANEL,anchor="w")
        self.lines.configure(font=self.fixed,text="OFFSET    "+"  ".join(f"{i:X}" for i in range(8))+"   "+"  ".join(f"{i:X}" for i in range(8,16))+"   ASCII")
        self.lines.pack(fill="x",padx=9,pady=(7,3))
        body=ui.frame(pane,ui.CARD);body.pack(fill="both",expand=True)
        self.scrollbar=ttk.Scrollbar(body,orient="vertical",command=self.scroll)
        self.scrollbar.pack(side="right",fill="y")
        self.text=tk.Text(body,font=self.fixed,bg=ui.CARD,fg=ui.FG,
            insertbackground=ui.FG,bd=0,relief="flat",highlightthickness=0,
            padx=8,pady=5,spacing1=2,spacing3=2,wrap="none",takefocus=True,cursor="arrow",
            exportselection=False,state="disabled",height=1)
        sx=ttk.Scrollbar(body,orient="horizontal",command=self.text.xview)
        sx.pack(side="bottom",fill="x")
        self.text.config(xscrollcommand=sx.set)
        self.text.pack(side="left",fill="both",expand=True)
        self.text.tag_config("offset",foreground=ui.MUTED)
        self.text.tag_config("changed",foreground="#e69c42")
        self.text.tag_config("selected",background=ui.ACCENT,foreground="#ffffff")
        self.text.tag_raise("selected")
        self.text.bind("<Configure>",self.resize)
        self.text.bind("<Button-1>",self.click)
        self.text.bind("<MouseWheel>",self.wheel)
        self.text.bind("<Button-4>",lambda e:self.scroll("scroll",-3,"units") or "break")
        self.text.bind("<Button-5>",lambda e:self.scroll("scroll",3,"units") or "break")
        for key,amount in (("Up",-16),("Down",16),("Left",-1),("Right",1)):
            self.text.bind("<"+key+">",lambda e,n=amount:self.move(n))
        self.text.bind("<Prior>",lambda e:self.move(-16*self.visible))
        self.text.bind("<Next>",lambda e:self.move(16*self.visible))
        self.text.bind("<Home>",lambda e:self.select(self.selection//16*16,1) or "break")
        self.text.bind("<End>",lambda e:self.select(min(len(self.data)-1,self.selection//16*16+15),1) or "break")
        self.text.bind("<Control-Home>",lambda e:self.select(0,1) or "break")
        self.text.bind("<Control-End>",lambda e:self.select(len(self.data)-1,1) or "break")
        self.text.bind("<Control-c>",lambda e:self.copy() or "break")
        footer=ui.frame(win,ui.PANEL);footer.pack(fill="x",padx=12,pady=(5,10))
        self.details=ui.label(footer,"",11,ui.FG,ui.PANEL,anchor="w")
        self.details.pack(side="left",fill="x",expand=True,padx=7,pady=6)
        ui.label(footer,"READ ONLY",10,ui.TEAL,ui.PANEL).pack(side="right",padx=8)
        win.bind("<Escape>",lambda e:win.destroy())
        win.bind("<Control-f>",lambda e:self.query_entry.focus_set() or "break")
        if self.map_cell:
            self.selection,self.length=self.map_cell
            self.top=self.selection//16
        win.deiconify()
        ui.titlebar_theme(win,app.prefs)
        win.update_idletasks()
        win.grab_set();self.text.focus_set()
        self.render()

    def entry(self,parent,var,width):
        return tk.Entry(parent,textvariable=var,font=table_spec(11),width=width,bg=self.ui.CARD,fg=self.ui.FG,
                        insertbackground=self.ui.FG,bd=0,relief="flat")

    def resize(self,event):
        visible=max(1,(event.height-14)//(self.fixed.metrics("linespace")+4))
        if visible!=self.visible:
            self.visible=visible
            if hasattr(self,"details"):self.render()

    def render(self):
        total=hx.row_count(self.data)
        self.top=hx.clamp_top(self.top,total,self.visible)
        widget=self.text
        widget.config(state="normal")
        widget.delete("1.0","end")
        lines=[hx.row(i*16,self.data[i*16:i*16+16]) for i in range(self.top,min(total,self.top+self.visible))]
        widget.insert("1.0","\n".join(lines))
        end=self.selection+self.length
        for line in range(len(lines)):
            offset=(self.top+line)*16
            widget.tag_add("offset",f"{line+1}.0",f"{line+1}.8")
            for col,pos in enumerate(hx.HEX_POS):
                address=offset+col
                if address>=len(self.data):break
                tags=[]
                if self.data[address]!=self.snapshot.original[address]:tags.append("changed")
                if self.selection<=address<end:tags.append("selected")
                for tag in tags:
                    widget.tag_add(tag,f"{line+1}.{pos}",f"{line+1}.{pos+2}")
                    widget.tag_add(tag,f"{line+1}.{hx.ASCII_POS+col}",f"{line+1}.{hx.ASCII_POS+col+1}")
        widget.config(state="disabled")
        widget.yview_moveto(0)
        self.scrollbar.set(self.top/total,min(1,(self.top+self.visible)/total))
        self.offset.set(f"{self.selection:08X}")
        selected=self.data[self.selection:end]
        preview=" ".join(f"{v:02X}" for v in selected[:8])+(" …" if len(selected)>8 else "")
        status=f"0x{self.selection:08X}  ·  {len(selected):,} byte(s)  ·  {preview}"
        if len(selected) in (1,2,4):
            status+=f"  ·  U{len(selected)*8} BE {int.from_bytes(selected,'big')}"
            if len(selected)>1:status+=f"  /  LE {int.from_bytes(selected,'little')}"
        self.details.config(text=status)

    def scroll(self,action,*args):
        total=hx.row_count(self.data)
        if action=="moveto":self.top=int(float(args[0])*total)
        else:self.top+=int(args[0])*(self.visible if args[1]=="pages" else 1)
        self.render()

    def wheel(self,event):
        steps=int(-event.delta/120)
        self.scroll("scroll",3*(steps or (-1 if event.delta>0 else 1)),"units")
        return "break"

    def click(self,event):
        line,column=map(int,self.text.index(f"@{event.x},{event.y}").split("."))
        j=hx.byte_at_column(column)
        address=(self.top+line-1)*16+(j if j is not None else 0)
        if address<len(self.data):
            self.select(address,1)
            self.text.focus_set()
        return "break"

    def select(self,address,length):
        self.selection=max(0,min(len(self.data)-1,address))
        self.length=min(length,len(self.data)-self.selection)
        row=self.selection//16
        if not self.top<=row<self.top+self.visible:
            self.top=row
        self.render()

    def move(self,amount):
        self.select(self.selection+amount,1)
        return "break"

    def goto(self):
        try:self.select(hx.parse_offset(self.offset.get(),len(self.data)),1)
        except ValueError as exc:self.notice.config(text=str(exc));return "break"
        self.notice.config(text=f"File offset 0x{self.selection:08X}")
        return "break"

    def goto_map(self):
        if self.map_cell:
            self.select(*self.map_cell)
            self.notice.config(text=f"Calibration cell · {self.source.active.name}")

    def search(self,backwards=False):
        try:needle=hx.pattern(self.query.get(),self.kind.get())
        except ValueError as exc:self.notice.config(text=str(exc));return "break"
        key=(self.preview,self.kind.get(),needle)
        start=self.selection if key==self.last_search else None
        address=hx.find(self.data,needle,start,backwards)
        self.last_search=key
        if address is None:self.notice.config(text="Pattern not found.")
        else:
            self.select(address,len(needle))
            self.notice.config(text=f"Found at 0x{address:08X}  ·  {len(needle)} bytes")
        return "break"

    def toggle_preview(self):
        if self.snapshot.preview is None:return
        self.preview=not self.preview
        self.data=self.snapshot.preview if self.preview else self.snapshot.original
        self.source_button.config(text="Draft preview" if self.preview else "Opened BIN")
        self.last_search=None
        self.notice.config(text=f"Draft preview · {len(self.snapshot.changed):,} changed bytes · checksum unchecked" if self.preview else f"Opened BIN · {len(self.snapshot.changed):,} pending changed bytes")
        self.render()

    def change(self):
        if not self.snapshot.changed:return
        if not self.preview:self.toggle_preview()
        i=bisect_right(self.snapshot.changed,self.selection)
        self.select(self.snapshot.changed[i%len(self.snapshot.changed)],1)
        self.notice.config(text=f"Changed byte · original {self.snapshot.original[self.selection]:02X} → draft {self.data[self.selection]:02X}")

    def copy(self):
        self.win.clipboard_clear()
        self.win.clipboard_append(self.data[self.selection:self.selection+self.length].hex(" ").upper())
        self.notice.config(text=f"Copied {self.length:,} byte(s) as hexadecimal.")

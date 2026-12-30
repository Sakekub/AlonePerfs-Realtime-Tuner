"""Native, point-based axis workbench. Edits remain local until explicitly applied."""
import studio_colors as theme_ui
import math
import json
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox

from appearance import PALETTES
from axis_model import Binding
from axis_editor import Breakpoints
from font_style import font_spec, table_spec
from modern_ui import FlatButton, rounded, blend_color


def open_axes(app,offline=False):
    if app.bench or app.programming or app.studio or app.phase!="idle":return
    binding=None
    if offline:
        p=filedialog.askopenfilename(parent=app.root,title="Select complete source BIN (will not be modified)",filetypes=[("BIN","*.bin")])
        if not p:return
        q=filedialog.askopenfilename(parent=app.root,title="Select independently reviewed exact-source axis definition",filetypes=[("Axis definition JSON","*.json")])
        if not q:return
        try:
            if Path(p).stat().st_size!=0x100000 or Path(q).stat().st_size>64*1024:raise ValueError("Invalid file size")
            binding=Binding(Path(p).read_bytes(),json.loads(Path(q).read_text(encoding="utf-8-sig")))
        except (ValueError,OSError) as e:messagebox.showerror("Bind axis",str(e),parent=app.root);return
    elif not app.can_edit() or app.ws.tune_source:return
    return AxisWindow(app,binding)


class AxisWindow(tk.Toplevel):
    def __init__(self, app, binding=None):
        super().__init__(app.root)
        self.withdraw()
        self.app=app
        self.binding=binding
        self.source=app.ws.active
        self.title("Offline axis binding" if binding else "Edit demo axes")
        self.transient(app.root)
        self.overrideredirect(True)
        self.light=app.prefs["theme"] in ("Light","Soft Gray")
        self.bg,self.panel,self.card,self.line,self.fg,self.muted,_,self.mint,self.red=PALETTES[app.prefs["theme"]]
        if not self.light:
            self.bg,self.panel,self.card,self.line=theme_ui.BLACK,theme_ui.PANEL,theme_ui.CARD,theme_ui.EDGE
            self.muted=theme_ui.MUTED
        self.blue="#0a6ac9" if self.light else theme_ui.BLUE
        self.brand=theme_ui.PRIMARY
        self.configure(bg=self.bg,highlightthickness=1,highlightbackground=self.line)
        self.dpi=self.winfo_fpixels("1p")/(96/72)
        sw,sh=self.winfo_screenwidth(),self.winfo_screenheight()
        self.scale=min(max(.9,self.dpi), (sw-36)/886, (sh-72)/650)
        self.scale=max(.65,self.scale)
        self.previous=app.root.focus_get()
        self.active=None
        self.sections={}
        self._build()
        self.bind("<Escape>",self.close)
        self.bind("<Alt-F4>",self.close)
        self.bind("<Control-Return>",self.apply)
        self.protocol("WM_DELETE_WINDOW",self.close)
        self.update_idletasks()
        w,h=self.winfo_reqwidth(),self.winfo_reqheight()
        x=app.root.winfo_rootx()+(app.root.winfo_width()-w)//2
        y=app.root.winfo_rooty()+(app.root.winfo_height()-h)//2
        self.geometry(f"+{max(0,min(sw-w,x))}+{max(0,min(sh-h-34,y))}")
        self.deiconify()
        self.lift()
        if not self.winfo_viewable():self.wait_visibility()
        self.grab_set()
        self.focus_force()

    def px(self,n):
        return max(1,round(n*self.scale))

    def pt(self,n):
        return max(6,round(n*self.scale/self.dpi))

    def label(self,parent,text,size=11,color=None,normal=False,**kwargs):
        return tk.Label(parent,text=text,fg=color or self.fg,bg=parent.cget("bg"),
                        font=(table_spec if normal else font_spec)(self.pt(size)),
                        bd=0,padx=0,pady=0,**kwargs)

    def button(self,parent,label,command,primary=False):
        b=FlatButton(parent,label,command,self.brand if primary else self.card,
                     "#ffffff" if primary else self.fg,theme_ui.HOVER if primary else self.line,
                     self.muted,size=self.pt(12),primary=primary)
        b.configure(height=self.px(37))
        return b

    def _build(self):
        p=self.px
        top=tk.Frame(self,bg=self.bg,height=p(66),width=p(884))
        top.pack(fill="x")
        top.pack_propagate(False)
        icon=tk.Canvas(top,width=p(36),height=p(36),bg=self.bg,bd=0,highlightthickness=0)
        icon.pack(side="left",padx=(p(20),p(12)))
        rounded(icon,0,0,p(36),p(36),p(9),fill=blend_color(self.bg,self.blue,.16),outline="")
        for y,x in ((10,21),(18,13),(26,23)):
            icon.create_line(p(8),p(y),p(28),p(y),width=p(2),fill=self.blue)
            icon.create_oval(p(x-2.5),p(y-2.5),p(x+2.5),p(y+2.5),outline=self.blue,width=p(2),fill=self.bg)
        title=self.label(top,"Axis editor",21)
        title.pack(side="left")
        rule=tk.Frame(top,bg=self.line,height=p(22),width=1)
        rule.pack(side="left",padx=p(16))
        subject=(f"{self.binding.profile}   /   {self.binding.sha[:12]}…" if self.binding else self.source.name)
        name=self.label(top,subject,13,self.muted)
        name.pack(side="left")
        close=FlatButton(top,"×",self.close,self.bg,self.muted,self.card,self.muted,size=self.pt(18))
        close.pack(side="right",padx=(p(9),p(13)))
        chip=tk.Frame(top,bg=blend_color(self.bg,self.mint,.11))
        chip.pack(side="right")
        dot=tk.Canvas(chip,width=p(9),height=p(9),bg=chip.cget("bg"),bd=0,highlightthickness=0)
        dot.pack(side="left",padx=(p(10),p(6)))
        dot.create_oval(1,1,p(8),p(8),fill=self.mint,outline="")
        self.label(chip,"OFFLINE BIN" if self.binding else "SIMULATION",10,self.mint).pack(side="left",padx=(0,p(11)),pady=p(5))
        for item in (top,icon,title,rule,name):
            item.bind("<ButtonPress-1>",self.start_move)
            item.bind("<B1-Motion>",self.move)
        values=self.binding.current() if self.binding else {"rpm":self.source.x,"map":self.source.y}
        for key in ("rpm","map"):
            self.sections[key]=AxisPanel(self,key,values[key])
        bottom=tk.Frame(self,bg=self.bg,height=p(65))
        bottom.pack(fill="x",padx=p(20))
        bottom.pack_propagate(False)
        self.apply_button=self.button(bottom,"    Export BIN + audit    " if self.binding else "     Apply axes     ",self.apply,True)
        self.apply_button.pack(side="right")
        self.button(bottom,"    Cancel    ",self.close).pack(side="right",padx=p(9))
        self.status=self.label(bottom,"",11,self.muted,wraplength=p(475),justify="left",anchor="w")
        self.status.pack(side="left",fill="x",expand=True)
        self.refresh()

    def start_move(self,e):
        self.origin=(e.x_root-self.winfo_x(),e.y_root-self.winfo_y())

    def move(self,e):
        x=max(0,min(e.x_root-self.origin[0],self.winfo_screenwidth()-self.winfo_width()))
        y=max(0,min(e.y_root-self.origin[1],self.winfo_screenheight()-self.winfo_height()))
        self.geometry(f"+{x}+{y}")

    def close(self,e=None):
        previous=self.previous
        self.destroy()
        if previous is not None and previous.winfo_exists():previous.focus_set()
        return "break"

    def refresh(self):
        total=sum(len(panel.data.changed) for panel in self.sections.values())
        bad=next((panel for panel in self.sections.values() if panel.data.errors),None)
        if bad:
            i,msg=next(iter(bad.data.errors.items()))
            self.status.configure(text=f"{bad.key.upper()}   /   Point {i+1:02}    ·    {msg}",fg=self.red)
        elif self.binding:
            self.status.configure(text="Unverified definition. Checksum unchanged. Do not flash.",fg=self.red)
        elif total:
            self.status.configure(text=f"{total} point{'s' if total!=1 else ''} changed   ·   Map cells unchanged",fg=self.mint)
        else:
            self.status.configure(text="Select a point or edit a value below the curve.",fg=self.muted)
        state="disabled" if bad or (self.binding and not total) else "normal"
        if self.apply_button.cget("state")!=state:
            self.apply_button.configure(state=state,bg=self.card if state=="disabled" else self.brand)

    def apply(self,e=None):
        try:
            self.refresh()
            for panel in self.sections.values():
                if panel.data.errors:
                    panel.select(next(iter(panel.data.errors)))
                    return "break"
            values={key:panel.data.checked() for key,panel in self.sections.items()}
            if self.binding:
                if self.apply_button.cget("state")=="disabled":return "break"
                _,report=self.binding.patch(values)
                if not messagebox.askyesno("Offline file only",f"{report['changed_bytes']} bytes change. Checksum is NOT corrected, addresses not endorsed by software. Export unverified BIN and audit?",parent=self):
                    return "break"
                path=filedialog.asksaveasfilename(parent=self,initialfile=self.binding.profile+"_AXIS_UNVERIFIED_FLASH.bin",defaultextension=".bin")
                if path:
                    self.binding.save(path,values)
                    self.status.configure(text="Unverified BIN + JSON audit created. Do not flash.",fg=self.red)
            else:
                app=self.app
                if app.ws.active is not self.source or not app.can_edit():raise ValueError("This map is no longer editable")
                app.ws.edit_axes(values["rpm"],values["map"],app.mode,app.phase)
                app.trace_cells.clear()
                app.trace_key=None
                app.refresh_workspace()
                self.close()
        except (ValueError,OSError) as exc:
            self.status.configure(text=str(exc),fg=self.red)
        return "break"


class AxisTool(FlatButton):
    """Compact toolbar icon with a shared, non-overlapping keyboard/hover hint."""
    def __init__(self, panel, head, name, command):
        ed=panel.editor
        self.hint=panel.hint
        self.name=name
        self.tone=panel.color
        self.scale=ed.scale
        super().__init__(head,"",command,ed.panel,ed.muted,ed.card,ed.line)
        self.configure(width=ed.px(34),height=ed.px(31))

    def paint(self):
        if not self.winfo_exists():return
        super().paint()
        x,y=self.winfo_width()/2,self.winfo_height()/2
        if min(x,y)<4:return
        focused=self._inside or self._focus
        color=self.tone if focused else self._fg
        label=self.name+" axis"
        if focused:self.hint.configure(text=label)
        elif self.hint.cget("text")==label:self.hint.configure(text="")
        s=self.scale
        stroke=max(1,round(1.5*s))
        def points(*coords):
            return [round((y if i%2 else x)+value*s) for i,value in enumerate(coords)]
        def line(*coords):
            self.create_line(*points(*coords),fill=color,width=stroke,capstyle="round",joinstyle="round")
        if self.name=="Copy":
            line(-5,3,-7,3,-7,-7,3,-7,3,-5)
            self.create_rectangle(*points(-3,-3,7,7),width=stroke,outline=color)
        elif self.name=="Paste":
            line(-4,-5,-6,-5,-6,7,6,7,6,-5,4,-5)
            self.create_rectangle(*points(-3,-7,3,-4),width=stroke,outline=color)
            line(-2,0,2,0)
            line(-2,3,1,3)
        else:
            self.create_arc(*points(-6,-6,7,7),start=-130,extent=280,width=stroke,outline=color,style="arc")
            line(-6,-7,-6,-2,-1,-2)


class AxisPanel:
    PAGE=20
    COLS=10

    def __init__(self, editor, key, values):
        self.editor=ed=editor
        self.key=key
        self.data=Breakpoints(values)
        self.color=ed.blue if key=="rpm" else ed.mint
        self.offset=0
        self.hover=None
        self.points=[]
        self.cells=[]
        self.loading=False
        p=ed.px
        self.box=box=tk.Canvas(ed,bg=ed.bg,bd=0,highlightthickness=0,height=p(255))
        box.pack(fill="x",padx=p(17),pady=(0,p(12) if key=="rpm" else 0))
        rounded(box,1,1,p(850)-2,p(255)-2,p(13),fill=ed.panel,outline=ed.line)
        head=tk.Frame(box,bg=ed.panel)
        head.place(x=p(16),y=p(8),width=p(816),height=p(33))
        self._header(head)
        self.graph=tk.Canvas(box,bd=0,highlightthickness=0,bg=ed.panel,cursor="hand2")
        extra=43 if len(values)<=self.COLS else 0
        self.graph.place(x=p(15),y=p(44),width=p(820),height=p(89+extra))
        self.graph.bind("<Configure>",lambda e:self.plot())
        self.graph.bind("<Motion>",self.on_motion)
        self.graph.bind("<Leave>",lambda e:self.highlight(None))
        self.graph.bind("<Button-1>",lambda e:self.select(self.nearest(e.x)))
        self.grid=tk.Frame(box,bg=ed.panel)
        self.grid.place(x=p(12),y=p(136+extra),width=p(826),height=p(106-extra))
        self.show_page(0)

    def _header(self,head):
        ed=self.editor
        p=ed.px
        icon=tk.Canvas(head,bg=ed.panel,width=p(29),height=p(29),bd=0,highlightthickness=0)
        icon.pack(side="left",padx=(0,p(8)))
        if self.key=="rpm":
            icon.create_arc(p(3),p(4),p(26),p(27),start=-30,extent=240,width=p(2),style="arc",outline=self.color)
            for deg in (15,55,95,135,175):
                a=math.radians(deg)
                xy=[v for r in (7,10) for v in ((14.5+r*math.cos(a))*ed.scale,(15.5-r*math.sin(a))*ed.scale)]
                icon.create_line(*xy,fill=self.color,width=p(1.6))
            icon.create_line(p(14.5),p(16),p(21),p(9.5),width=p(2),fill=self.color)
            icon.create_oval(p(12.5),p(14),p(16.5),p(18),fill=self.color,outline="")
        else:
            for y,n in ((9,23),(15,27),(21,20)):
                icon.create_line(p(2),p(y),p(n-4),p(y),fill=self.color,width=p(2))
                icon.create_arc(p(n-8),p(y-8),p(n),p(y),start=-90,extent=190,outline=self.color,width=p(2),style="arc")
        ed.label(head,"Engine speed" if self.key=="rpm" else "MAP",15).pack(side="left")
        ed.label(head,"RPM" if self.key=="rpm" else "kPa abs",11,self.color).pack(side="left",padx=p(9))
        tk.Frame(head,width=1,height=p(13),bg=ed.line).pack(side="left",padx=(p(3),p(11)))
        self.count=ed.label(head,"",11,ed.muted,True)
        self.count.pack(side="left")
        self.hint=ed.label(head,"",10,self.color)
        for label,fn in (("Reset",self.reset),("Paste",self.paste),("Copy",self.copy)):
            b=AxisTool(self,head,label,fn)
            b.pack(side="right",padx=p(2))
            if label=="Reset":
                tk.Frame(head,width=1,height=p(14),bg=ed.line).pack(side="right",padx=p(5))
        if len(self.data.text)>self.PAGE:
            for label,step in (("›",1),("‹",-1)):
                b=FlatButton(head,label,lambda s=step:self.page(s),ed.card,ed.fg,ed.line,ed.muted,size=ed.pt(12))
                b.pack(side="right",padx=p(2))

        self.hint.pack(side="right",padx=p(6))

    def page(self,step):
        start=self.offset+step*self.PAGE
        if 0<=start<len(self.data.text):self.select(start)

    def show_page(self,start):
        ed=self.editor
        p=ed.px
        self.offset=start
        for w in self.grid.winfo_children():w.destroy()
        self.cells=[]
        n=len(self.data.text)
        end=min(start+self.PAGE,n)
        self.count.configure(text=f"{start+1}–{end} / {n}" if n>self.PAGE else f"{n} points")
        cols=min(self.COLS,n)
        rows=2 if n>self.COLS else 1
        for i in range(start,end):
            row,col=divmod(i-start,cols)
            cell=tk.Frame(self.grid,bg=ed.card,bd=0,highlightthickness=1,highlightbackground=ed.card,highlightcolor=ed.card)
            cell.place(relx=col/cols,rely=row/rows,relwidth=1/cols,relheight=1/rows,
                       x=p(3),y=p(3),width=-2*p(3),height=-2*p(3))
            idx=ed.label(cell,f"{i+1:02}",8,ed.muted,True,cursor="hand2")
            idx.place(x=p(6),y=p(1))
            var=tk.StringVar(cell,value=self.data.text[i])
            entry=tk.Entry(cell,textvariable=var,bg=ed.card,fg=ed.fg,insertbackground=ed.fg,
                           font=table_spec(ed.pt(14)),bd=0,highlightthickness=0,relief="flat",
                           selectbackground=ed.brand,selectforeground="#ffffff",exportselection=False,justify="center")
            entry.place(relx=.5,rely=.61,anchor="center",relwidth=.94)
            self.cells.append((cell,idx,entry,var))
            var.trace_add("write",lambda *a,k=i,v=var:self.write(k,v.get()))
            for w in (cell,idx):
                w.bind("<Button-1>",lambda e,k=i:self.select(k))
            entry.bind("<FocusIn>",lambda e,k=i:self.focus(k))
            entry.bind("<FocusOut>",lambda e:e.widget.selection_clear())
            entry.bind("<Control-a>",lambda e,k=i:self.jump(k))
            entry.bind("<Button-1>",lambda e,k=i:self.click(k))
            entry.bind("<Control-Return>",ed.apply)
            entry.bind("<Return>",lambda e,k=i:self.advance(k))
            entry.bind("<KP_Enter>",lambda e,k=i:self.advance(k))
            for seq,delta in (("<Up>",-self.COLS),("<Down>",self.COLS),("<Control-Left>",-1),("<Control-Right>",1)):
                entry.bind(seq,lambda e,k=i,d=delta:self.jump(k+d))
            entry.bind("<<Paste>>",lambda e,k=i:self.paste(k))
        self.style()
        self.plot()

    def write(self,i,text):
        if self.loading:return
        self.data.text[i]=text
        self.data.validate()
        self.style()
        self.plot()
        self.editor.refresh()

    def click(self,i):
        if self.editor.focus_get()!=self.cells[i-self.offset][2] or self.editor.active!=(self,i):
            self.select(i)
            return "break"

    def focus(self,i):
        ed=self.editor
        old=ed.active
        if old==(self,i):return
        ed.active=(self,i)
        entry=self.cells[i-self.offset][2]
        entry.selection_range(0,"end")
        entry.icursor("end")
        if old and old[0] is not self:
            old[0].style()
            old[0].plot()
        self.style()
        self.plot()

    def select(self,i):
        if not 0<=i<len(self.data.text):return
        if not self.offset<=i<self.offset+len(self.cells):self.show_page(i//self.PAGE*self.PAGE)
        entry=self.cells[i-self.offset][2]
        entry.focus_set()
        entry.selection_range(0,"end")
        entry.icursor("end")
        self.focus(i)

    def advance(self,i):
        if i==len(self.data.text)-1:
            other="map" if self.key=="rpm" else "rpm"
            self.editor.sections[other].select(0)
        else:self.select(i+1)
        return "break"

    def jump(self,i):
        self.select(i)
        return "break"

    def style(self):
        ed=self.editor
        for i,(cell,idx,entry,var) in enumerate(self.cells,self.offset):
            active=ed.active==(self,i) or self.hover==i
            invalid=i in self.data.errors
            changed=i in self.data.changed
            tone=ed.red if invalid else self.color
            bg=blend_color(ed.card,tone,.16 if active or invalid else .08) if changed or invalid or active else ed.card
            border=tone if active or invalid else bg
            state=(active,changed,invalid)
            if getattr(cell,"axis_state",None)==state:continue
            cell.axis_state=state
            cell.configure(bg=bg,highlightbackground=border,highlightcolor=border)
            idx.configure(bg=bg,fg=tone if active or changed or invalid else ed.muted)
            entry.configure(bg=bg,fg=tone if changed or invalid else ed.fg)

    def reset(self):
        self.data.reset()
        self.replace()

    def replace(self):
        self.loading=True
        try:
            for i,(_,_,_,v) in enumerate(self.cells,self.offset):
                v.set(self.data.text[i])
        finally:self.loading=False
        self.style()
        self.plot()
        self.editor.refresh()

    def copy(self):
        ed=self.editor
        ed.clipboard_clear()
        ed.clipboard_append("\t".join(self.data.text))
        if not ed.binding and not any(s.data.errors for s in ed.sections.values()):
            ed.status.configure(text=f"{self.key.upper()} axis copied",fg=ed.mint)
        else:ed.refresh()

    def paste(self,i=None):
        try:
            start=self.data.paste(self.editor.clipboard_get(),i)
        except (ValueError,tk.TclError) as exc:
            self.editor.status.configure(text="Clipboard has no text" if isinstance(exc,tk.TclError) else str(exc),fg=self.editor.red)
            return "break"
        self.replace()
        self.select(next(iter(self.data.errors),start))
        return "break"

    def nearest(self,x):
        return min(range(len(self.points)),key=lambda i:abs(x-self.points[i][0]))

    def highlight(self,i):
        if i==self.hover:return
        self.hover=i
        self.style()
        self.plot()

    def on_motion(self,e):
        if self.points:self.highlight(self.nearest(e.x))

    def plot(self):
        ed=self.editor
        p=ed.px
        c=self.graph
        w,h=c.winfo_width(),c.winfo_height()
        if min(w,h)<5:return
        c.delete("all")
        series=self.data.values if not self.data.errors else self.data.original
        n=len(series)
        lo,hi=series[0],series[-1]
        top,bottom=p(10),h-p(10)
        left,right=p(55),w-p(14)
        def xy(i,v):
            return left+(right-left)*i/(n-1),bottom-(v-lo)/(hi-lo)*(bottom-top)
        self.points=[xy(i,v) for i,v in enumerate(series)]
        # Horizontal slices fill the area under the real breakpoint curve.
        # Both axes are strictly ascending, so each slice intersects it once.
        j=1
        for y in range(bottom,top,-1):
            while j<n-1 and self.points[j][1]>y:j+=1
            x0,y0=self.points[j-1]
            x1,y1=self.points[j]
            x=x0+(x1-x0)*(y0-y)/max(1e-10,y0-y1)
            tint=blend_color(ed.panel,self.color,.03+.22*(bottom-y)/(bottom-top))
            c.create_line(x,y,right,y,fill=tint)
        for f in (0,.5,1):
            y=bottom-(bottom-top)*f
            c.create_line(left,y,right,y,fill=ed.line,dash=(3,4))
            v=lo+(hi-lo)*f
            label=f"{v:,.2f}".rstrip("0").rstrip(".")
            if len(label)>8:label=f"{v:.3g}"
            c.create_text(left-p(10),y,text=label,fill=ed.muted,anchor="e",font=table_spec(ed.pt(10)))
        if self.data.changed and not self.data.errors:
            original=[xy(i,v) for i,v in enumerate(self.data.original)]
            c.create_line(*[(x,max(1,min(h-1,y))) for x,y in original],fill=ed.muted,dash=(3,4))
        active=self.hover
        if active is None and ed.active and ed.active[0] is self:active=ed.active[1]
        if active is not None:
            x,y=self.points[active]
            c.create_line(x,top,x,bottom,fill=ed.red if active in self.data.errors else self.color,dash=(3,3))
        c.create_line(*self.points,fill=self.color,width=p(2),joinstyle="round")
        radius=p(3) if n<70 else 1
        for i,(x,y) in enumerate(self.points):
            tone=ed.red if i in self.data.errors else self.color
            if i==active:
                r=p(9)
                c.create_oval(x-r,y-r,x+r,y+r,fill=blend_color(ed.panel,tone,.32),outline="")
            r=p(4.5) if i==active else radius
            c.create_oval(x-r,y-r,x+r,y+r,outline=tone,width=p(1.6),
                          fill=tone if i in self.data.changed or i==active else ed.panel)
        if active is not None:
            x,y=self.points[active]
            text=self.data.text[active]
            invalid=active in self.data.errors
            tone=ed.red if invalid else self.color
            if invalid:text="Invalid"
            if len(text)>13:text=f"{series[active]:.6g}"
            tx=min(right-p(48),max(left+p(48),x))
            ty=y+p(24) if y<h/2 else y-p(24)
            badge=c.create_text(tx,ty,text=text,fill=tone,font=font_spec(ed.pt(11)))
            a,b,d,f=c.bbox(badge)
            bg=rounded(c,a-p(8),b-p(3),d+p(8),f+p(3),p(6),fill=ed.bg,outline=tone)
            c.tag_lower(bg,badge)

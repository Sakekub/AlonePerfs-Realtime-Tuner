"""DidisTuningSuite native Settings: tab navigation, staged controls, workspace preview."""
import math
import studio_colors as theme_ui
import tkinter as tk
from tkinter import colorchooser,messagebox
import appearance,settings_model
from font_style import font_spec,table_spec,new_font
from modern_ui import FlatButton,rounded,blend_color
from build_info import PRODUCT_NAME
from studio_ui import brand_mark

HEATMAPS={
    "Spectrum":("#89cdc3","#badea3","#f6dd8f","#f5a76c","#ea7971"),
    "Cool":("#bee3eb","#7bc8df","#6b98d4","#a180d8","#bb84b4"),
    "Warm":("#f6efa7","#f1dc85","#f4c474","#ec966a","#e78a69"),
}
PAGES=("Appearance","Layout","Map trace","Window style")

class WatchedCanvas(tk.Canvas):
    def __init__(self,parent,variable,**kw):
        self.variable=variable
        super().__init__(parent,**kw)
        self.trace=variable.trace_add("write",self.changed)
        self.bind("<Configure>",self.changed)
        self.bind("<Destroy>",self.cleanup,add="+")
    def changed(self,*args):
        if self.winfo_exists():self.paint()
    def cleanup(self,event):
        if event.widget is self:
            try:self.variable.trace_remove("write",self.trace)
            except tk.TclError:pass

class Slider(WatchedCanvas):
    def __init__(self,parent,var,lo,hi,step,colors):
        self.lo,self.hi,self.step,self.colors=lo,hi,step,colors
        super().__init__(parent,var,height=25,bg=parent.cget("bg"),bd=0,highlightthickness=0,takefocus=True,cursor="hand2")
        self.bind("<Button-1>",self.drag);self.bind("<B1-Motion>",self.drag)
        for key,direction in (("<Left>",-1),("<Right>",1),("<Down>",-1),("<Up>",1)):
            self.bind(key,lambda e,dr=direction:self.nudge(dr))
        self.bind("<Home>",lambda e:self.set(self.lo));self.bind("<End>",lambda e:self.set(self.hi))
        self.bind("<FocusIn>",self.changed);self.bind("<FocusOut>",self.changed)
    def set(self,value):
        self.variable.set(max(self.lo,min(self.hi,round(value))))
        return "break"
    def nudge(self,by):return self.set(self.variable.get()+by*self.step)
    def drag(self,e):
        self.focus_set();f=max(0,min(1,(e.x-9)/max(1,self.winfo_width()-18)))
        return self.set(self.lo+round((self.hi-self.lo)*f/self.step)*self.step)
    def paint(self):
        self.delete("all");w,h=self.winfo_width(),self.winfo_height()
        if w<22:return
        _,panel,card,line,fg,muted,accent,*_=self.colors
        cy=h/2;left,right=9,w-9
        x=left+(right-left)*(self.variable.get()-self.lo)/max(1,self.hi-self.lo)
        rounded(self,left,cy-3,right,cy+3,3,fill=line,outline="")
        if x>left+1:rounded(self,left,cy-3,x,cy+3,3,fill=accent,outline="")
        self.create_oval(x-7,cy-7,x+7,cy+7,fill=fg,outline=accent if self.focus_get()==self else fg,width=2 if self.focus_get()==self else 1)

class Switch(WatchedCanvas):
    """Compact, keyboard-accessible switch; no legacy checkbox."""
    def __init__(self,parent,var,colors):
        self.colors=colors
        super().__init__(parent,var,width=47,height=27,bg=parent.cget("bg"),bd=0,highlightthickness=0,takefocus=True,cursor="hand2")
        for k in ("<Button-1>","<space>","<Return>"):self.bind(k,self.toggle)
        self.bind("<FocusIn>",self.changed);self.bind("<FocusOut>",self.changed)
    def toggle(self,e=None):
        self.focus_set();self.variable.set(not self.variable.get());return "break"
    def paint(self):
        self.delete("all");w,h=self.winfo_width(),self.winfo_height()
        if w<20:return
        _,panel,card,line,fg,muted,accent,*_=self.colors
        active=self.variable.get();r=10;y=h/2;left=3;right=w-3
        rounded(self,left,y-11,right,y+11,11,fill=accent if active else line,outline=fg if self.focus_get()==self else "")
        x=right-11 if active else left+11;self.create_oval(x-8,y-8,x+8,y+8,fill=fg,outline="")

class ChoiceTile(WatchedCanvas):
    """Selected-state cards for themes, heatmaps and segmented choices."""
    def __init__(self,parent,var,value,colors,kind="choice"):
        self.value=value;self.colors=colors;self.kind=kind
        super().__init__(parent,var,width=100,height=85 if kind=="theme" else 53 if kind=="heatmap" else 33,
                         bg=parent.cget("bg"),bd=0,highlightthickness=0,takefocus=True,cursor="hand2")
        for k in ("<Button-1>","<space>","<Return>"):self.bind(k,self.choose)
        self.bind("<FocusIn>",self.changed);self.bind("<FocusOut>",self.changed)
    def choose(self,e=None):
        self.focus_set();self.variable.set(self.value);return "break"
    def paint(self):
        self.delete("all");w,h=self.winfo_width(),self.winfo_height()
        if w<15:return
        bg,panel,card,line,fg,muted,accent,*_=self.colors
        selected=self.value==self.variable.get()
        rounded(self,1,1,w-1,h-1,7,fill=blend_color(card,accent,.15) if selected else card,
                outline=accent if selected else fg if self.focus_get()==self else line,width=2 if selected else 1)
        if self.kind=="theme":
            p=appearance.PALETTES[self.value];x,y=8,7;ww=w-16;hh=max(10,h-32)
            self.create_rectangle(x,y,x+ww,y+hh,fill=p[0],outline="")
            self.create_rectangle(x+2,y+2,x+ww-2,y+10,fill=p[2],outline="")
            self.create_rectangle(x+2,y+14,x+ww*.27,y+hh-3,fill=p[1],outline="")
            self.create_rectangle(x+ww*.30,y+14,x+ww-3,y+hh-3,fill=p[1],outline="")
            for i in range(6):
                for j in range(3):
                    sx=x+ww*.33+i*ww*.105;sy=y+17+j*max(4,(hh-21)/3)
                    self.create_rectangle(sx,sy,sx+ww*.10,sy+max(3,(hh-21)/3-1),fill=HEATMAPS["Spectrum"][(i+j)%5],outline="")
            self.create_text(w/2,h-12,text=self.value,font=font_spec(11),fill=fg if selected else muted,anchor="center")
        elif self.kind=="heatmap":
            for i,col in enumerate(HEATMAPS[self.value]):
                self.create_rectangle(9+i*(w-18)/5,8,9+(i+1)*(w-18)/5,18,fill=col,outline="")
            self.create_text(w/2,h-17,text=self.value,font=font_spec(11),fill=fg)
        else:self.create_text(w/2,h/2,text=self.value,font=font_spec(11),fill=fg if selected else muted)

class SettingsWindow:
    def __init__(self,app):
        self.app=app;self.base=app.prefs.copy();self.colors=appearance.PALETTES[self.base["theme"]]
        self.bg,self.panel,self.card,self.line,self.fg,self.muted,_,self.teal,self.red=self.colors
        self.accent=self.base["accent"];self.colors=(*self.colors[:6],self.accent,*self.colors[7:])
        self.win=tk.Toplevel(app.root);self.win.title(f"{PRODUCT_NAME} · Settings");self.win.configure(bg=self.bg)
        self.win.transient(app.root);self.win.grab_set();self.win.protocol("WM_DELETE_WINDOW",self.cancel)
        width=min(1040,max(850,app.root.winfo_screenwidth()-70));height=min(790,max(650,app.root.winfo_screenheight()-100))
        x=max(0,app.root.winfo_rootx()+(app.root.winfo_width()-width)//2);y=max(0,app.root.winfo_rooty()+(app.root.winfo_height()-height)//2)
        self.win.geometry(f"{width}x{height}+{x}+{y}");self.win.minsize(850,650)
        self.vars={k:(tk.BooleanVar if k in settings_model.TOGGLE_FIELDS else tk.IntVar if isinstance(self.base[k],int) else tk.StringVar)(master=self.win,value=self.base[k]) for k in settings_model.FIELDS}
        self.preview_mode=tk.StringVar(master=self.win,value="Tuning")
        self.preview=None;self.layout_note=None;self.edit_commits=[];self.page="Appearance";self.nav={};self.preview_job=None;self.last_rects={}
        top=self.frame(self.win,self.panel);top.pack(fill="x")
        brand_mark(top,self.teal,self.fg).pack(side="left",padx=(15,8),pady=11)
        self.label(top,PRODUCT_NAME,22).pack(side="left")
        self.label(top,"/  SETTINGS",12,self.muted).pack(side="left",padx=13)
        self.dirty=self.label(top,"",11,self.teal)
        self.dirty.pack(side="right",padx=20)
        footer=self.frame(self.win,self.panel);footer.pack(side="bottom",fill="x",pady=(8,0))
        self.btn(footer,"Restore defaults",self.restore).pack(side="left",padx=14,pady=12)
        self.btn(footer,"Apply & save",self.apply,True).pack(side="right",padx=12,pady=12)
        self.btn(footer,"Cancel",self.cancel).pack(side="right",padx=4,pady=12)
        body=self.frame(self.win,self.bg);body.pack(fill="both",expand=True,padx=14,pady=10)
        side=self.frame(body,self.panel);side.pack(side="left",fill="y",padx=(0,12));side.config(width=184);side.pack_propagate(False)
        self.label(side,"SETTINGS",10,self.muted).pack(anchor="w",padx=13,pady=(17,6))
        for page in PAGES:
            b=self.btn(side,page,lambda p=page:self.show(p));b.pack(fill="x",padx=8,pady=4);self.nav[page]=b
        self.label(side,"STYLE PREVIEW",10,self.muted).pack(anchor="w",padx=13,pady=(24,8))
        self.sample=tk.Canvas(side,bd=0,highlightthickness=0,bg=self.bg,height=196,width=160)
        self.sample.pack(fill="x",padx=9)
        self.sample.bind("<Configure>",self.schedule_preview)
        self.content=self.frame(body,self.bg);self.content.pack(side="left",fill="both",expand=True)
        for var in self.vars.values():var.trace_add("write",self.schedule_preview)
        self.preview_mode.trace_add("write",self.schedule_preview)
        self.win.bind("<Escape>",lambda e:self.cancel())
        self.show("Appearance")
    def frame(self,parent,bg=None,**kw):return tk.Frame(parent,bg=bg or self.panel,**kw)
    def label(self,parent,text,size=12,color=None,bg=None,**kw):return tk.Label(parent,text=text,font=font_spec(size),fg=color or self.fg,bg=bg or parent.cget("bg"),**kw)
    def btn(self,parent,text,fn,primary=False):return FlatButton(parent,text,fn,self.accent if primary else self.card,"#ffffff" if primary else self.fg,self.line,self.muted,size=11,primary=primary)
    def values(self):return {k:v.get() for k,v in self.vars.items()}
    def pending(self):return settings_model.staged_preferences(self.base,self.values())
    def cardbox(self,parent,title=None):
        box=self.frame(parent,self.panel,highlightthickness=1,highlightbackground=self.line)
        if title:self.label(box,title,14).pack(anchor="w",padx=12,pady=(6,4))
        return box
    def title(self,txt):self.label(self.content,txt,22).pack(anchor="w",pady=(1,8))
    def choice(self,parent,key,choices,kind="choice"):
        row=self.frame(parent,parent.cget("bg"));row.pack(fill="x",padx=10,pady=(0,8))
        for i,val in enumerate(choices):
            row.columnconfigure(i,weight=1,uniform=key)
            ChoiceTile(row,self.vars[key],val,self.colors,kind).grid(row=0,column=i,sticky="ew",padx=3)
        return row
    def field(self,parent,key,label,lo,hi,step=1,unit=""):
        box=self.frame(parent,parent.cget("bg"));box.pack(fill="x",padx=12,pady=(4,4))
        head=self.frame(box,box.cget("bg"));head.pack(fill="x")
        self.label(head,label,12).pack(side="left")
        val=self.vars[key];edit=tk.StringVar(master=self.win,value=str(val.get()))
        entry=tk.Entry(head,textvariable=edit,width=7,justify="center",bg=self.card,fg=self.fg,insertbackground=self.fg,relief="flat",highlightthickness=1,highlightbackground=self.line,font=table_spec(11))
        entry.pack(side="right",ipady=3)
        if unit:self.label(head,unit,10,self.muted).pack(side="right",padx=5)
        def commit(e=None):
            try:v=int(edit.get())
            except ValueError:v=val.get()
            val.set(max(lo,min(hi,v)));edit.set(str(val.get()))
            if e and e.keysym=="Return":return "break"
        entry.bind("<Return>",commit);entry.bind("<FocusOut>",commit);self.edit_commits.append(commit)
        token=val.trace_add("write",lambda *a:edit.set(str(val.get())))
        entry.bind("<Destroy>",lambda e:val.trace_remove("write",token) if e.widget==entry else None,add="+")
        Slider(box,val,lo,hi,step,self.colors).pack(fill="x")
    def switch(self,parent,key,label):
        row=self.frame(parent,parent.cget("bg"));row.pack(fill="x",padx=12,pady=5)
        name=self.label(row,label,12);name.pack(side="left")
        sw=Switch(row,self.vars[key],self.colors);sw.pack(side="right");name.bind("<Button-1>",sw.toggle);name.config(cursor="hand2")
    def color(self,parent,key,label):
        box=self.frame(parent,parent.cget("bg"));box.pack(fill="x",padx=12,pady=5)
        self.label(box,label,12).pack(side="left")
        val=self.vars[key]
        def pick():
            c=colorchooser.askcolor(val.get(),parent=self.win,title=label)[1]
            if c:val.set(c)
        b=self.btn(box,val.get().upper(),pick);b.pack(side="right")
        chip=tk.Label(box,bg=val.get(),width=3,relief="flat");chip.pack(side="right",ipady=8,padx=7);chip.bind("<Button-1>",lambda e:pick())
        palette=(theme_ui.PRIMARY,"#187db5","#0b8878","#bd5e23","#a14165","#7056b9") if key=="accent" else ("#F7FF36","#7bffee","#ffa24d","#ff598c","#85b6ff","#ffffff")
        swatches=[]
        for tone in palette:
            sw=tk.Canvas(box,width=27,height=28,bg=self.panel,cursor="hand2",bd=0,highlightthickness=0,takefocus=True)
            sw.pack(side="left",padx=3)
            sw.create_oval(4,5,23,24,fill=tone,outline=self.line)
            ring=sw.create_oval(1,2,26,27,outline=self.fg,width=2,state="hidden")
            swatches.append((sw,ring,tone))
            def choose(e,color=tone):
                val.set(color)
                return "break"
            for action in ("<Button-1>","<Return>","<space>"):sw.bind(action,choose)
            for action in ("<FocusIn>","<FocusOut>"):sw.bind(action,lambda e:sync())
        def sync(*a):
            chip.config(bg=val.get());b.config(text=val.get().upper())
            for sw,ring,tone in swatches:
                if sw.winfo_exists():
                    sw.itemconfigure(ring,state="normal" if tone.lower()==val.get().lower() or sw==sw.focus_get() else "hidden")
        sync()
        token=val.trace_add("write",sync)
        chip.bind("<Destroy>",lambda e:val.trace_remove("write",token) if e.widget==chip else None,add="+")
    def show(self,page):
        for commit in self.edit_commits:commit()
        self.edit_commits=[]
        self.preview=None;self.layout_note=None;self.page=page
        for child in self.content.winfo_children():child.destroy()
        for name,b in self.nav.items():b.config(bg=self.accent if name==page else self.card,fg="#ffffff" if name==page else self.fg)
        self.title(page)
        if page=="Appearance":self.appearance_page()
        elif page=="Layout":self.layout_page()
        elif page=="Map trace":self.trace_page()
        else:self.window_page()
        self.schedule_preview()
    def appearance_page(self):
        box=self.cardbox(self.content,"Theme");box.pack(fill="x",pady=(0,8))
        self.choice(box,"theme",list(appearance.PALETTES),"theme")
        row=self.frame(self.content,self.bg)
        row.pack(fill="x",pady=(0,8))
        row.columnconfigure(0,weight=2,uniform="appearance")
        row.columnconfigure(1,weight=3,uniform="appearance")
        box=self.cardbox(row,"Interface density");box.grid(row=0,column=0,sticky="nsew",padx=(0,4))
        choices=self.choice(box,"density",("Compact FHD","Comfort"))
        for tile in choices.winfo_children():tile.configure(height=53)
        box=self.cardbox(row,"Map heatmap");box.grid(row=0,column=1,sticky="nsew",padx=(4,0))
        self.choice(box,"heatmap",list(HEATMAPS),"heatmap")
        box=self.cardbox(self.content,"Color & typography");box.pack(fill="both",expand=True)
        self.color(box,"accent","Accent color")
        lower=self.frame(box);lower.pack(fill="x");left=self.frame(lower);left.pack(side="left",fill="both",expand=True)
        right=self.frame(lower);right.pack(side="right",fill="both",expand=True)
        self.field(left,"font","Interface text",9,13);self.field(right,"cell_font","Map text",7,13)
        self.label(box,"Barlow Condensed     /     Bold headings     ·     Regular table values",11,self.muted).pack(anchor="w",padx=12,pady=4)
        self.preview=tk.Canvas(box,bd=0,highlightthickness=0,height=90,bg=self.panel)
        self.preview.pack(fill="both",expand=True,padx=12,pady=(4,12))
        self.preview.bind("<Configure>",self.schedule_preview)
    def layout_page(self):
        box=self.cardbox(self.content);box.pack(fill="both",expand=True,pady=(0,8))
        title=self.frame(box);title.pack(fill="x",padx=12,pady=(6,2))
        self.label(title,"Workspace preview",15).pack(side="left")
        for val in ("Logging","Tuning"):
            ChoiceTile(title,self.preview_mode,val,self.colors).pack(side="right",padx=3,ipadx=35)
        self.preview=tk.Canvas(box,bg=self.bg,highlightthickness=0,height=220,bd=0);self.preview.pack(fill="both",expand=True,padx=10,pady=(3,9))
        self.preview.bind("<Configure>",lambda e:self.schedule_preview())
        boxes=self.frame(self.content,self.bg);boxes.pack(fill="x")
        left=self.cardbox(boxes,"Panel visibility");left.pack(side="left",fill="both",expand=True,padx=(0,5))
        right=self.cardbox(boxes,"Layout sizing");right.pack(side="left",fill="both",expand=True,padx=(5,0))
        for k,n in (("sidebar","Map explorer"),("telemetry","Runtime values"),("plot","Live graph")):self.switch(left,k,n)
        self.label(left,"Graph position",12).pack(anchor="w",padx=12,pady=(6,1));self.choice(left,"plot_position",("Top","Bottom"))
        self.field(right,"sidebar_width","Explorer width",170,360,1,"px")
        self.field(right,"telemetry_width","Telemetry width",220,380,1,"px")
        self.layout_note=self.label(self.content,"",10,self.muted,anchor="w",justify="left",wraplength=680)
        self.layout_note.pack(fill="x",pady=(6,0))
    def trace_page(self):
        box=self.cardbox(self.content,"Map trace");box.pack(fill="x",pady=(0,8))
        self.switch(box,"trace_enabled","Show map trace");self.color(box,"trace_color","Highlight color")
        self.field(box,"trace_delay_ms","Trace delay",0,2000,10,"ms");self.field(box,"trace_hold_ms","Trace hold",100,5000,50,"ms")
        box=self.cardbox(self.content,"Trace preview");box.pack(fill="both",expand=True)
        self.preview=tk.Canvas(box,bg=self.bg,highlightthickness=0,height=185);self.preview.pack(fill="both",expand=True,padx=10,pady=10)
        self.preview.bind("<Configure>",lambda e:self.schedule_preview())
    def window_page(self):
        box=self.cardbox(self.content,"Window style");box.pack(fill="x")
        self.switch(box,"modern_chrome","Modern borderless titlebar")
        self.label(box,"Windows caption controls remain available in standard mode.",11,self.muted,wraplength=540,justify="left").pack(anchor="w",padx=12,pady=(9,12))
    def schedule_preview(self,*a):
        if self.preview_job is None and self.win.winfo_exists():self.preview_job=self.win.after_idle(self.draw_preview)
    def draw_sample(self,p):
        c=self.sample;w=c.winfo_width()
        if w<80:return
        c.delete("all")
        bg,panel,card,line,fg,muted,_,teal,_=appearance.PALETTES[p["theme"]]
        c.config(bg=bg)
        c.create_rectangle(0,0,w-1,195,fill=bg,outline=line)
        c.create_rectangle(1,1,w-2,34,fill=card,outline="")
        c.create_line(1,1,w-2,1,fill=p["accent"],width=3)
        c.create_text(9,18,anchor="w",text="Ignition",font=font_spec(p["font"]+2),fill=fg)
        c.create_text(w-9,18,anchor="e",text="16-bit",font=table_spec(10),fill=muted)
        colors=HEATMAPS[p["heatmap"]]
        cw=(w-12)/3;ch=25 if p["density"]=="Compact FHD" else 31
        for i in range(9):
            col=i%3;row=i//3
            x=6+cw*col;y=41+ch*row
            tone=colors[2+col-row]
            c.create_rectangle(x,y,x+cw,y+ch,fill=tone,outline=bg)
            if i==4:c.create_rectangle(x+1,y+1,x+cw-1,y+ch-1,outline=p["map_accent"],width=3)
            c.create_text(x+cw/2,y+ch/2,text=f"{27.5+col*1.6-row*1.2:.1f}",font=table_spec(p["cell_font"]),fill="#12212c",tags="sample_cell")
        self.waves(c,8,49+3*ch,w-16,186-(49+3*ch),line)
    def draw_preview(self):
        self.preview_job=None
        p=self.pending()
        count=sum(p[k]!=self.base[k] for k in settings_model.FIELDS)
        self.dirty.config(text=(f"{count} unsaved change"+("s" if count!=1 else "")) if count else "")
        self.draw_sample(p)
        if not self.preview or not self.preview.winfo_exists():return
        c=self.preview;c.delete("all");w,h=c.winfo_width(),c.winfo_height()
        if w<40 or h<40:return
        bg,panel,card,line,fg,muted,_,teal,red=appearance.PALETTES[p["theme"]];ac=p["accent"]
        c.configure(bg=bg)
        if self.page=="Appearance":
            if h<74:
                c.configure(bg=self.panel)
                return
            c.create_text(11,17,text="Ignition  ·  Low cam",font=font_spec(p["font"]+2),fill=fg,anchor="w")
            c.create_text(w-11,17,text="TABLE PREVIEW",font=font_spec(9),fill=muted,anchor="e")
            count=min(12,max(5,w//60));rows=max(1,min(4,(h-40)//30))
            cw=(w-18)/count;ch=(h-42)/rows
            for i in range(rows):
                for j in range(count):
                    a,b=9+j*cw,33+i*ch
                    tone=HEATMAPS[p["heatmap"]][round(4*(j+rows-1-i)/(count+rows-2))]
                    c.create_rectangle(a,b,a+cw,b+ch,fill=tone,outline=bg)
                    if (i,j)==(rows//2,count//2):c.create_rectangle(a+1,b+1,a+cw-1,b+ch-1,outline=p["map_accent"],width=3)
                    c.create_text(a+cw/2,b+ch/2,text=f"{26.8+j*.8-i*1.5:.1f}",font=table_spec(p["cell_font"]),fill="#152028",tags="sample_cell")
            return
        if self.page=="Map trace":
            self.map_grid(c,10,12,w-20,h-22,p,show_trace=True);return
        if self.page!="Layout":return
        changed=any(self.values()[k]!=self.base[k] for k in settings_model.LAYOUT_FIELDS)
        if self.layout_note:self.layout_note.config(text="Layout sizing changes use the flexible tuning layout. Saved custom layouts are retained." if changed and self.base.get("workspace") else "Preview only. Apply & save to change the live workspace.")
        if self.preview_mode.get()=="Logging":
            self.logging_preview(c,w,h,p);self.last_rects={};return
        rects=settings_model.preview_rectangles(p)
        self.last_rects=rects
        top=23
        c.create_rectangle(0,0,w,top,fill=panel,outline=line)
        c.create_text(8,top/2,text=PRODUCT_NAME,font=font_spec(9),fill=fg,anchor="w")
        c.create_text(w-7,top/2,text="FHD PREVIEW",font=font_spec(9),fill=teal,anchor="e")
        for key,rect in rects.items():
            if not rect:continue
            x,y,ww,hh=rect;a=x*w/1800+3;b=top+y*(h-top)/900+3;cw=ww*w/1800-6;ch=hh*(h-top)/900-6
            if cw<14 or ch<17:continue
            c.create_rectangle(a,b,a+cw,b+ch,fill=panel,outline=line)
            t={"explorer":"CALIBRATION","map":"Ignition · Low cam","telemetry":"RUNTIME","graph":"DATALOG"}[key]
            c.create_text(a+5,b+4,text=t,font=font_spec(8),fill=fg,anchor="nw")
            if key=="map":self.map_grid(c,a+5,b+21,cw-10,ch-25,p)
            elif key=="explorer":
                for i,k in enumerate(("Fuel","Low cam","High cam","Ignition","Low cam","High cam","Lambda")):
                    yy=b+23+i*18
                    if yy+12>b+ch:break
                    if i==4:c.create_rectangle(a+3,yy-1,a+cw-3,yy+15,fill=ac,outline="")
                    c.create_text(a+6,yy,text=k,font=table_spec(8),fill=fg,anchor="nw",width=max(1,cw-12))
            elif key=="telemetry":
                names=(("RPM","2508"),("MAP","42.7"),("TPS","19.5"),("ECT","86"))
                if ch>100:
                    for i,(k,v) in enumerate(names):
                        yy=b+26+i*max(20,min(42,(ch-28)/4))
                        if yy+17>b+ch:break
                        c.create_text(a+6,yy,text=k,font=font_spec(8),fill=muted,anchor="nw")
                        c.create_text(a+cw-6,yy,text=v,font=font_spec(10),fill=teal if i==0 else fg,anchor="ne")
                else:
                    for i,(k,v) in enumerate(names):
                        xx=a+cw*(i+.5)/4
                        c.create_text(xx,b+23,text=k+" "+v,font=font_spec(8),fill=fg)
            else:self.waves(c,a+6,b+22,cw-12,ch-28,line)
    def map_grid(self,c,x,y,w,h,p,show_trace=False):
        if w<25 or h<20:return
        cols,rows=(12,6) if w>300 else (7,4)
        cols=min(cols,max(3,int(w/24)));rows=min(rows,max(2,int(h/19)))
        cw,ch=w/cols,h/rows;colors=HEATMAPS[p["heatmap"]]
        for r in range(rows):
            for j in range(cols):
                a,b=x+j*cw,y+r*ch;color=colors[min(4,int((j+r*.55)*5/(cols+rows*.55)))]
                if show_trace and p["trace_enabled"] and (r,j)==(rows//2,cols//2):color=p["trace_color"]
                c.create_rectangle(a,b,a+cw,b+ch,fill=color,outline="#26333c",width=1)
                if cw>=23 and ch>=12:
                    c.create_text(a+cw/2,b+ch/2,text=f"{18+j*.8+r*.5:.1f}",fill="#152028",font=table_spec(8 if not show_trace else 11))
    def waves(self,c,x,y,w,h,line):
        if w<12 or h<12:return
        for i in range(3):c.create_line(x,y+h*i/3,x+w,y+h*i/3,fill=line)
        for i,color in enumerate(theme_ui.PLOT[:3]):
            pts=[]
            for k in range(65):pts.extend((x+k*w/64,y+h*(.20+i*.27+.085*math.sin(k*.22+i))))
            c.create_line(*pts,fill=color,width=1)
    def logging_preview(self,c,w,h,p):
        bg,panel,card,line,fg,muted,_,teal,_=appearance.PALETTES[p["theme"]]
        c.create_rectangle(0,0,w,23,fill=panel,outline=line);c.create_text(8,12,text=PRODUCT_NAME+" / LOG ANALYSIS",font=font_spec(9),fill=fg,anchor="w")
        right=w*.79
        for i,name in enumerate(("Engine speed","Throttle","Manifold pressure","Ignition")):
            y=27+i*(h-37)/4;c.create_rectangle(4,y,right-4,y+(h-37)/4-3,fill=bg,outline=line)
            c.create_text(9,y+3,text=name,font=font_spec(8),fill=teal,anchor="nw")
            self.waves(c,9,y+13,right-18,max(8,(h-37)/4-19),line)
        c.create_rectangle(right+2,27,w-3,h-3,fill=panel,outline=line)
        c.create_text(right+8,31,text="PARAMETERS",font=font_spec(8),fill=fg,anchor="nw")
        for i,(n,v) in enumerate((("RPM","2508"),("MAP","42.7"),("TPS","19.5"))):c.create_text(right+8,50+i*20,text=n+"  "+v,font=table_spec(8),fill=fg,anchor="nw")
    def restore(self):
        for k,v in settings_model.defaults().items():self.vars[k].set(v)
    def cancel(self):
        if self.preview_job is not None:
            try:self.win.after_cancel(self.preview_job)
            except tk.TclError:pass
        self.preview_job=None
        self.win.destroy();self.app.settings=None;self.app.settings_controller=None
    def apply(self):
        # Commit typed values before destroying the active text entry.
        for commit in self.edit_commits:commit()
        data=self.pending()
        try:
            if self.app.persist_preferences:appearance.save(data)
        except OSError as exc:messagebox.showerror("Settings",str(exc),parent=self.win);return
        self.cancel();self.app.apply_preferences(data)

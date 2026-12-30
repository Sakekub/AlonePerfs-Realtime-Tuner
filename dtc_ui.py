"""DTC OFF preview. All actions are local to the draft model."""
import tkinter as tk
from tkinter import ttk
from tkinter import font as tkfont

import studio_colors as ui
from app_brand import set_icon
from dtc_preview import Draft, CODE, DEFAULTS
from feature_ui import glyph
from font_style import SPORT
from modern_ui import rounded, FlatButton
from scan_ui import ask_dark

BG="#07080b"
PANEL="#101217"
BORDER="#272c36"
DIM="#9da9bd"
TEXT="#f1f5ff"
INK="#151922"
BLUE=ui.BLUE
STRIPE="#101d35"


class DtcPage:
    running=False
    def __init__(self,parent,sources,done=None):
        self.model=Draft(sources)
        self.done=done
        self.parent=parent
        self.before=parent.grab_current()
        self.previous=parent.focus_get()
        self.rows=[]
        self.filtered=False
        self.current=None
        self.col=0
        self.status=""
        self.fonts={}
        self.refresh_job=None
        win=self.win=tk.Toplevel(parent)
        win.withdraw()
        win.title("DidisTuningSuite   /   DTC OFF   /   Preview")
        win.transient(parent)
        win.configure(bg=BG)
        set_icon(win)
        sw,sh=win.winfo_screenwidth(),win.winfo_screenheight()
        self.scale=min(1.6,max(1.,win.winfo_fpixels("1i")/96), (sw-50)/1010,(sh-90)/610)
        p=self.px
        w=min(p(1150),sw-46)
        h=min(p(744),sh-92)
        x=max(0,min(sw-w-8,parent.winfo_rootx()+(parent.winfo_width()-w)//2))
        y=max(0,min(sh-h-62,parent.winfo_rooty()+(parent.winfo_height()-h)//2))
        win.geometry(f"{w}x{h}+{x}+{y}")
        win.minsize(p(926),p(540))
        win.protocol("WM_DELETE_WINDOW",self.close)
        win.bind("<F1>",lambda e:self.open_tips())
        self.header()
        self.footer()
        body=tk.Frame(win,bg=BG)
        body.pack(fill="both",expand=True,padx=p(18),pady=(p(15),p(12)))
        right=tk.Frame(body,bg=PANEL,width=p(282),highlightbackground=BORDER,highlightthickness=1)
        right.pack(side="right",fill="y",padx=(p(14),0))
        right.pack_propagate(False)
        self.summary(right)
        left=tk.Frame(body,bg=PANEL,highlightbackground=BORDER,highlightthickness=1)
        left.pack(fill="both",expand=True)
        self.toolbar(left)
        self.head=tk.Canvas(left,bg=INK,height=p(36),highlightthickness=0,bd=0)
        self.head.pack(fill="x")
        self.table=self.scroller(left)
        self.table.bind("<Button-1>",self.press)
        self.table.bind("<Button-3>",self.context)
        self.table.bind("<Motion>",self.hover)
        self.table.bind("<Leave>",lambda e:self.table.config(cursor=""))
        self.table.bind("<KeyPress>",self.key)
        self.table.bind("<Configure>",lambda e:self.queue())
        self.table.bind("<FocusIn>",lambda e:self.queue())
        self.table.bind("<FocusOut>",lambda e:self.queue())
        self.side.bind("<Configure>",lambda e:self.queue())
        for key,fn in (("<Escape>",self.escape),("<Control-f>",self.find),
                       ("<Control-s>",self.save),("<Control-z>",self.undo)):
            win.bind(key,lambda e,f=fn:self.call(f))
        self.query.trace_add("write",self.search)
        self.update()
        win.deiconify()
        win.lift()
        win.grab_set()
        self.table.focus_set()

    def px(self,x):return round(self.scale*x)

    def font(self,size,bold=True):
        key=(size,bold)
        if key not in self.fonts:
            self.fonts[key]=tkfont.Font(root=self.win,family=SPORT,size=-self.px(size),
                                      slant="italic",weight="bold" if bold else "normal")
        return self.fonts[key]

    def label(self,box,title,size,color=TEXT,bold=True,**kw):
        return tk.Label(box,text=title,bg=box["bg"],fg=color,bd=0,padx=0,pady=0,
                        font=self.font(size,bold),**kw)

    def btn(self,box,text,fn,primary=False,size=16):
        button=FlatButton(box,text,fn,ui.PRIMARY if primary else ui.CARD,TEXT,
                          ui.HOVER if primary else ui.HOT,"#667387",size=-self.px(size))
        # After a native popup or resize the pointer may already be over the
        # button without a new Enter event. Check the actual release location.
        def release(event):
            if 0<=event.x<button.winfo_width() and 0<=event.y<button.winfo_height():
                button.invoke()
            return "break"
        button.bind("<ButtonRelease-1>",release)
        return button

    def line(self,parent):
        tk.Frame(parent,bg=BORDER,height=1).pack(fill="x")

    def header(self):
        p=self.px
        source=self.model.sources
        row=tk.Frame(self.win,bg=PANEL)
        row.pack(fill="x")
        mark=tk.Canvas(row,width=p(48),height=p(48),bg=PANEL,bd=0,highlightthickness=0)
        mark.pack(side="left",padx=(p(20),p(13)),pady=p(15))
        rounded(mark,0,0,p(48),p(48),p(10),fill=ui.SELECTED,outline="")
        glyph(mark,"dtc_off",p(24),p(24),p(14))
        self.label(row,"DTC OFF",33).pack(side="left")
        tk.Frame(row,bg=BORDER,width=1,height=p(38)).pack(side="left",padx=p(20))
        box=tk.Frame(row,bg=PANEL)
        box.pack(side="left")
        self.label(box,source.name,20).pack(anchor="w")
        sub="Simulation   /   Shared code list" if source.demo else "   /   ".join(k+"  "+v[:10] for k,v in source.columns)
        self.label(box,sub,15,DIM,False).pack(anchor="w",pady=(p(1),0))
        self.btn(row,"  Close  ×  ",self.close).pack(side="right",padx=(p(17),p(20)),ipady=p(2))
        self.tips_btn=self.btn(row,"  Tips   F1  ",self.open_tips)
        self.tips_btn.config(fg=BLUE)
        self.tips_btn.pack(side="right",padx=(p(12),0),ipady=p(2))
        badge=tk.Frame(row,bg=ui.SELECTED)
        badge.pack(side="right")
        self.label(badge,"PREVIEW   /   SAMPLE CODES",14,BLUE).pack(padx=p(12),pady=p(6))
        self.line(self.win)

    def footer(self):
        p=self.px
        row=tk.Frame(self.win,bg=BG)
        row.pack(side="bottom",fill="x",padx=p(20),pady=(0,p(12)))
        self.label(row,"Draft only    /    No BIN or ECU changes",15,BLUE).pack(side="left")
        hint="Right-click for both files     /     " if len(self.model.off)>1 else ""
        self.label(row,hint+"Space to toggle     /     Ctrl+S to save",15,DIM,False).pack(side="right")

    def toolbar(self,box):
        p=self.px
        row=tk.Frame(box,bg=PANEL)
        row.pack(fill="x",padx=p(13),pady=p(13))
        self.selected=self.btn(row,"OFF only",lambda:self.set_filter(True))
        self.selected.pack(side="right",ipadx=p(7),ipady=p(4))
        self.all=self.btn(row,"All codes",lambda:self.set_filter(False))
        self.all.pack(side="right",padx=(p(10),p(4)),ipadx=p(7),ipady=p(4))
        search=self.searchbox=tk.Frame(row,bg=BG,highlightthickness=1,highlightbackground=BORDER)
        search.pack(fill="both",expand=True)
        icon=tk.Canvas(search,bg=BG,bd=0,highlightthickness=0,height=p(30),width=p(37))
        icon.pack(side="left")
        icon.create_oval(p(11),p(7),p(23),p(19),outline=DIM,width=p(2))
        icon.create_line(p(21),p(18),p(27),p(24),fill=DIM,width=p(2))
        self.query=tk.StringVar(master=self.win)
        self.entry=tk.Entry(search,font=self.font(17,False),bg=BG,fg=TEXT,insertbackground=BLUE,bd=0,
                            highlightthickness=0,relief="flat",textvariable=self.query,selectbackground=ui.PRIMARY)
        self.clear=self.label(search,"Ctrl+F",14,DIM)
        self.clear.pack(side="right",padx=p(11))
        self.clear.config(cursor="hand2")
        self.clear.bind("<Button-1>",lambda e:self.clear_search())
        self.entry.pack(fill="both",expand=True)
        self.prompt=self.label(self.entry,"Search code, description or group",17,DIM,False)
        self.prompt.config(cursor="xterm")
        for child in (self.prompt,icon):child.bind("<Button-1>",lambda e:self.find())
        self.entry.bind("<FocusIn>",lambda e:self.prompt_state())
        self.entry.bind("<FocusOut>",lambda e:self.prompt_state())
        self.entry.bind("<Return>",self.return_search)
        self.entry.bind("<Down>",self.return_search)

    def scroller(self,box):
        frame=tk.Frame(box,bg=PANEL)
        frame.pack(fill="both",expand=True)
        c=tk.Canvas(frame,bg=PANEL,bd=0,highlightthickness=0,width=1,height=1,takefocus=True,yscrollincrement=1)
        scroll=ttk.Scrollbar(frame,orient="vertical",style="Vertical.Modern.TScrollbar",command=c.yview)
        c.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y")
        c.pack(fill="both",expand=True)
        for seq in ("<MouseWheel>","<Button-4>","<Button-5>"):
            c.bind(seq,self.wheel)
        return c

    def summary(self,box):
        p=self.px
        title=tk.Frame(box,bg=PANEL)
        title.pack(fill="x",padx=p(16),pady=(p(14),p(10)))
        self.label(title,"Selected codes",22).pack(side="left")
        self.total=self.label(title,"0",21,BLUE)
        self.total.pack(side="right")
        stats=tk.Frame(box,bg=INK)
        stats.pack(fill="x",padx=p(14),pady=(0,p(14)))
        self.counts=[]
        for i,(key,_) in enumerate(self.model.sources.columns):
            if i:tk.Frame(stats,width=1,bg=BORDER).pack(side="left",fill="y",pady=p(12))
            unit=tk.Frame(stats,bg=INK)
            unit.pack(side="left",fill="both",expand=True,padx=p(12),pady=p(9))
            self.label(unit,key+"    /    OFF",14,DIM).pack(anchor="w")
            val=self.label(unit,"0",32,BLUE)
            val.pack(anchor="w")
            self.counts.append(val)
        self.line(box)
        bottom=tk.Frame(box,bg=PANEL)
        bottom.pack(side="bottom",fill="x")
        self.line(bottom)
        self.note=self.label(bottom,"",15,DIM,False,wraplength=p(247),justify="left")
        self.note.pack(anchor="w",padx=p(15),pady=(p(10),p(9)))
        row=tk.Frame(bottom,bg=PANEL)
        row.pack(fill="x",padx=p(14))
        self.undo_btn=self.btn(row,"Undo",self.undo)
        self.undo_btn.pack(side="left",fill="x",expand=True,ipady=p(3))
        self.reset_btn=self.btn(row,"Reset",self.reset)
        self.reset_btn.pack(side="left",fill="x",expand=True,padx=(p(7),0),ipady=p(3))
        self.save_btn=self.btn(bottom,"Save draft",self.save,True,18)
        self.save_btn.pack(fill="x",padx=p(14),pady=(p(7),p(14)),ipady=p(6))
        self.side=self.scroller(box)
        self.side.bind("<Button-1>",self.select_summary)
        self.side.config(cursor="hand2")

    def wheel(self,e):
        unit=-1 if e.num==4 else 1 if e.num==5 else -e.delta/120
        e.widget.yview_scroll(round(self.px(55)*unit),"units")
        return "break"

    def prompt_state(self):
        focus=self.win.focus_get()==self.entry
        if not self.query.get() and not focus:self.prompt.place(x=1,rely=.5,anchor="w")
        else:self.prompt.place_forget()
        self.searchbox.config(highlightbackground=ui.ACCENT if focus else BORDER)
        self.clear.config(text="Clear  ×" if self.query.get() else "Ctrl+F")

    def queue(self):
        if not self.refresh_job:self.refresh_job=self.win.after_idle(self.update)

    def call(self,fn):
        fn()
        return "break"

    def update(self):
        if self.refresh_job:
            self.win.after_cancel(self.refresh_job)
            self.refresh_job=None
        self.prompt_state()
        self.rows=self.model.rows(self.query.get(),self.filtered)
        self.off_rows=sorted(self.model.selected)
        self.total.config(text=str(len(self.off_rows)))
        for label,off in zip(self.counts,self.model.off):
            label.config(text=str(len(off)),fg=BLUE if off else DIM)
        self.all.config(bg=ui.CARD if self.filtered else ui.SELECTED,
                        fg=TEXT if self.filtered else BLUE,text=f"All codes   {len(DEFAULTS)+len(self.model.custom)}")
        self.selected.config(bg=ui.SELECTED if self.filtered else ui.CARD,
                             fg=BLUE if self.filtered else TEXT,text=f"OFF only   {len(self.off_rows)}")
        self.undo_btn.config(state="normal" if self.model.history else "disabled")
        self.reset_btn.config(state="normal" if self.off_rows else "disabled")
        self.save_btn.config(state="normal" if self.model.dirty else "disabled")
        self.note.config(text=self.status or ("Unsaved changes" if self.model.dirty else
                         "Saved on this PC" if self.model.doc else "No changes yet"),
                         fg=ui.ALERT if self.status else BLUE if self.model.dirty else DIM)
        self.draw_table()
        self.draw_summary()

    def text(self,c,x,y,t,size,color=TEXT,bold=False,anchor="w",limit=None):
        font=self.font(size,bold)
        if limit and font.measure(t)>limit:
            while t and font.measure(t+"…")>limit:t=t[:-1]
            t+="…"
        return c.create_text(round(x),round(y),text=t,font=font,anchor=anchor,fill=color)

    def draw_table(self):
        c=self.table
        p=self.px
        w=c.winfo_width()
        if w<50:return
        c.delete("all")
        self.head.delete("all")
        rh=self.rh=p(45)
        n=len(self.model.off)
        cw=min(p(128),max(p(91),round(w*.151)))
        edge=w-n*cw
        self.centres=[edge+(i+.5)*cw for i in range(n)]
        gy=edge-p(113) if edge>=p(465) else None
        labels=[(p(17),"CODE"),(p(106),"DESCRIPTION")]
        if gy:labels.append((gy,"GROUP"))
        for x,title in labels:self.text(self.head,x,p(18),title,14,DIM,True)
        for i,(key,_) in enumerate(self.model.sources.columns):
            self.text(self.head,self.centres[i],p(18),"SD · DIRECT PW" if key=="SD" else key,14,ui.PALE,True,"center")
        c.configure(scrollregion=(0,0,w,max(len(self.rows)*rh,c.winfo_height())))
        self.addable=None
        if not self.rows:
            key=self.query.get().strip().upper()
            if CODE.fullmatch(key) and key not in DEFAULTS and key not in self.model.custom:
                msg="Add "+key+" to preview   +"
                self.addable=key
            else:msg="No matching codes" if key else "No codes selected"
            self.text(c,w/2,p(50),msg,20,BLUE if self.addable else DIM,True,"center")
            if self.addable:self.text(c,w/2,p(81),"Enter to add a custom code",16,DIM,False,"center")
            return
        selected=self.model.selected
        for i,(key,desc,group) in enumerate(self.rows):
            y=i*rh
            mid=y+rh/2
            marked=key in selected
            focus=self.current==key
            fill=STRIPE if marked else PANEL if i%2==0 else "#0d0f13"
            if focus:fill=ui.SELECTED
            c.create_rectangle(0,y,w,y+rh,fill=fill,outline="")
            if marked or focus:c.create_rectangle(0,y,p(3),y+rh,fill=BLUE if focus else ui.ACCENT,outline="")
            self.text(c,p(17),mid,key,18,BLUE if marked else TEXT,True)
            self.text(c,p(106),mid,desc,17,TEXT,limit=(gy or edge)-p(115))
            if gy:self.text(c,gy,mid,group,16,DIM,limit=p(104))
            for col,cx in enumerate(self.centres):
                off=key in self.model.off[col]
                x=cx-p(30)
                y0=mid-p(12)
                rounded(c,x,y0,cx+p(30),mid+p(12),p(12),fill=ui.PRIMARY if off else "#222731",
                        outline=BLUE if focus and self.col==col else "")
                dx=cx+p(17) if off else cx-p(17)
                r=p(7)
                c.create_oval(dx-r,mid-r,dx+r,mid+r,fill=TEXT if off else "#8391a8",outline="")
                self.text(c,cx+(-p(9) if off else p(9)),mid,"OFF" if off else "ON",14,
                          TEXT if off else "#c2cada",True,"center")
            c.create_line(0,y+rh-1,w,y+rh-1,fill="#20242c")

    def draw_summary(self):
        c=self.side
        w=c.winfo_width()
        p=self.px
        self.sh=p(61)
        if w<50:return
        c.delete("all")
        c.configure(scrollregion=(0,0,w,max(c.winfo_height(),self.sh*len(self.off_rows))))
        if not self.off_rows:
            glyph(c,"dtc_off",w/2,p(40),p(17))
            self.text(c,w/2,p(78),"No codes selected",19,TEXT,True,"center")
            self.text(c,w/2,p(104),"Set a switch to OFF to list it here.",15,DIM,False,"center")
        for i,key in enumerate(self.off_rows):
            y=i*self.sh
            self.text(c,p(16),y+p(20),key,18,TEXT,True)
            self.text(c,p(16),y+p(42),DEFAULTS.get(key,("Custom preview code",))[0],15,DIM,limit=w-p(26))
            x=p(81)
            for col,(label,_) in enumerate(self.model.sources.columns):
                if key not in self.model.off[col]:continue
                rounded(c,x,y+p(10),x+p(38),y+p(30),p(4),fill=ui.SELECTED,outline="")
                self.text(c,x+p(19),y+p(20),label,13,BLUE,True,"center")
                x+=p(43)
            self.text(c,w-p(14),y+p(20),"×",22,DIM,True,"center")
            c.create_line(p(15),y+self.sh-1,w-p(7),y+self.sh-1,fill=BORDER)

    def at(self,e):
        row=int(self.table.canvasy(e.y)//self.rh)
        col=next((i for i,x in enumerate(self.centres) if abs(e.x-x)<=self.px(37)),None)
        return (self.rows[row][0] if 0<=row<len(self.rows) else None),col

    def hover(self,e):
        code,col=self.at(e)
        self.table.config(cursor="hand2" if (code and col is not None) or self.addable else "")

    def press(self,e):
        self.table.focus_set()
        if self.addable:return self.return_search(e)
        code,col=self.at(e)
        if not code:return
        self.current=code
        if col is None:self.queue()
        else:
            self.col=col
            self.change(code,col,code not in self.model.off[col])

    def context(self,e):
        code,_=self.at(e)
        if not code:return
        self.current=code
        self.queue()
        if hasattr(self,"popup"):self.popup.destroy()
        m=self.popup=tk.Menu(self.win,tearoff=False,font=self.font(17),bg=PANEL,fg=TEXT,
                             activebackground=ui.PRIMARY,activeforeground=TEXT,bd=0,relief="flat")
        for i,(label,_) in enumerate(self.model.sources.columns):
            value=code not in self.model.off[i]
            m.add_command(label=code+"    /    "+label+"    "+("OFF" if value else "ON"),
                          command=lambda col=i,v=value:self.change(code,col,v))
        if len(self.model.off)>1:
            m.add_separator()
            for val in (True,False):
                m.add_command(label="Both files    /    "+("OFF" if val else "ON"),
                              command=lambda v=val:self.change(code,None,v))
        m.tk_popup(e.x_root,e.y_root)

    def change(self,code,col,off):
        self.status=""
        self.model.set_code(code,col,off)
        self.current=code
        self.update()
        if self.current not in [row[0] for row in self.rows]:self.current=None

    def select_summary(self,e):
        pos=int(self.side.canvasy(e.y)//self.sh)
        if not 0<=pos<len(self.off_rows):return
        code=self.off_rows[pos]
        if e.x>self.side.winfo_width()-self.px(31):
            self.change(code,None,False)
        else:
            self.query.set("")
            self.update()
            self.table.focus_set()
            self.go([row[0] for row in self.rows].index(code))

    def go(self,pos):
        if not self.rows:return
        pos=max(0,min(len(self.rows)-1,pos))
        self.current=self.rows[pos][0]
        c=self.table
        y,hi=pos*self.rh,c.winfo_height()
        total=max(hi,len(self.rows)*self.rh)
        if y<c.canvasy(0):c.yview_moveto(y/total)
        elif y+self.rh>c.canvasy(hi):c.yview_moveto((y+self.rh-hi)/total)
        self.queue()

    def key(self,e):
        codes=[row[0] for row in self.rows]
        if not codes:return
        pos=codes.index(self.current) if self.current in codes else -1
        if e.keysym in ("Up","Down","Prior","Next","Home","End"):
            page=max(1,self.table.winfo_height()//self.rh)
            self.go(dict(Up=pos-1,Down=pos+1,Prior=pos-page,Next=pos+page,Home=0,End=len(codes)-1)[e.keysym])
        elif e.keysym in ("Left","Right"):
            self.col=0 if e.keysym=="Left" else len(self.model.off)-1
            self.go(pos)
        elif e.keysym in ("space","Return") and pos>=0:
            self.change(self.current,self.col,self.current not in self.model.off[self.col])
        else:return
        return "break"

    def escape(self):
        if self.query.get():self.clear_search()
        else:self.close()

    def find(self):
        self.entry.focus_set()
        self.entry.selection_range(0,"end")

    def clear_search(self):
        if self.query.get():self.query.set("")
        self.find()

    def search(self,*args):
        self.current=None
        self.table.yview_moveto(0)
        self.queue()

    def return_search(self,e):
        self.update()
        if e.keysym!="Down" and self.addable:
            try:self.model.add(self.addable)
            except ValueError as exc:self.status=str(exc);self.queue();return "break"
            self.filtered=False
            self.update()
        if self.rows:
            self.table.focus_set()
            self.go(0)
        return "break"

    def set_filter(self,value):
        self.filtered=value
        self.search()

    def undo(self):
        self.model.undo()
        self.status=""
        self.queue()

    def reset(self):
        self.model.reset()
        self.status=""
        self.queue()

    def save(self):
        if not self.model.dirty:return
        try:self.model.save();self.status=""
        except (ValueError,OSError,RecursionError) as exc:self.status=str(exc)
        self.update()

    def open_tips(self):
        from tips_ui import show_child
        show_child(self,"dtc")
        return "break"

    def close(self):
        if getattr(self,"tips",None):self.tips.close()
        if self.model.dirty and not ask_dark(self.win,"Discard DTC draft changes?",
                "Return to the list to save your selections, or discard the changes.","Discard",caption="DTC OFF"):
            return
        if self.refresh_job:self.win.after_cancel(self.refresh_job)
        self.win.destroy()
        if self.before and self.before.winfo_exists():self.before.grab_set()
        if self.done:self.done()
        if self.previous and self.previous.winfo_exists():self.previous.focus_set()

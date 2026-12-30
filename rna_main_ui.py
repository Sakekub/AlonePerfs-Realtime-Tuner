"""A compact offline reader for the four workshop groups."""
import tkinter as tk
from tkinter import filedialog
from pathlib import Path
from flash_preflight import read_bin
from dtc_ui import BG, PANEL, BORDER, DIM, TEXT, BLUE, INK, DtcPage, ui, set_icon
def open_file(parent):
    path=filedialog.askopenfilename(parent=parent,title="Open RNA BIN",filetypes=[("RNA BIN","*.bin")])
    return read_bin(path) if path else None

def save_new(path,data):
    with Path(path).open("xb") as stream:
        try:
            if stream.write(data)!=len(data):
                raise OSError("Incomplete report")
            stream.flush()
        except OSError:
            stream.close()
            Path(path).unlink(missing_ok=True)
            raise

from rna_main import GROUPS, IMMO, CODES, Summary, report

class MainReview:
    running = False
    px, font, btn, label = DtcPage.px, DtcPage.font, DtcPage.btn, DtcPage.label
    text, scroller, wheel = DtcPage.text, DtcPage.scroller, DtcPage.wheel
    open_tips = DtcPage.open_tips

    def close(self):
        if getattr(self,"tips",None):
            self.tips.close()
        self.win.destroy()
        if self.before and self.before.winfo_exists():
            self.before.grab_set()
        if self.done:
            self.done()
        if self.previous and self.previous.winfo_exists():
            self.previous.focus_set()

    def __init__(self, parent, raw=None, done=None, other=None):
        self.base = Summary.read(raw) if raw is not None else None
        self.other = None
        self.done = done
        self.before, self.previous = parent.grab_current(), parent.focus_get()
        self.fonts = {}
        self.group = GROUPS[0]
        self.win = win = tk.Toplevel(parent)
        win.withdraw()
        win.title("DidisTuningSuite   /   RNA   /   DTC")
        win.transient(parent)
        win.configure(bg=BG)
        set_icon(win)
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        self.scale = min(1.6, max(1.,win.winfo_fpixels("1i")/96), (sw-42)/925, (sh-88)/570)
        p = self.px
        w, h = min(p(1020),sw-32), min(p(718),sh-78)
        win.geometry(f"{w}x{h}+{(sw-w)//2}+{max(0,(sh-h)//2-16)}")
        win.minsize(p(870),p(530))
        win.protocol("WM_DELETE_WINDOW",self.close)
        top = tk.Frame(win,bg=PANEL)
        top.pack(fill="x")
        self.label(top,"RNA   /   DTC",28).pack(side="left",padx=p(18),pady=p(16))
        self.label(top,"READ ONLY",14,BLUE).pack(side="left")
        self.btn(top," Close ",self.close).pack(side="right",padx=p(14))
        self.tips_btn=self.btn(top," Tips F1 ",self.open_tips)
        self.tips_btn.pack(side="right",padx=(0,p(8)))
        win.bind("<F1>",lambda e:self.open_tips())
        self.export = self.btn(top," Export CSV ",self.save)
        self.export.pack(side="right")
        self.compare = self.btn(top," Compare BIN ",lambda:self.load(True))
        self.compare.pack(side="right",padx=p(8))
        self.btn(top," Open RNA BIN ",lambda:self.load(False),True).pack(side="right")
        self.status = self.label(win,"",15,DIM,False,anchor="w",wraplength=p(820),justify="left")
        self.status.pack(side="bottom",fill="x",padx=p(18),pady=p(12))
        bar = tk.Frame(win,bg=BG)
        bar.pack(fill="x",padx=p(18),pady=(p(12),0))
        self.files = self.label(bar,"",17,TEXT,False)
        self.files.pack(side="left")
        self.clear = self.btn(bar," Clear comparison ",self.reset)
        self.clear.pack(side="right")
        tabs = tk.Frame(win,bg=BG)
        tabs.pack(fill="x",padx=p(14),pady=p(12))
        self.buttons = {}
        for j,g in enumerate(GROUPS):
            tabs.columnconfigure(j,weight=1,uniform="g")
            button=self.btn(tabs,g,lambda k=g:self.show(k),size=18)
            button.grid(row=0,column=j,sticky="ew",padx=p(4),ipady=p(7))
            self.buttons[g]=button
            win.bind(str(j+1),lambda e,k=g:self.show(k))
        body=tk.Frame(win,bg=PANEL,highlightbackground=BORDER,highlightthickness=1)
        body.pack(fill="both",expand=True,padx=p(18))
        self.title=self.label(body,"",21)
        self.title.pack(anchor="w",padx=p(16),pady=(p(12),p(5)))
        self.hint=self.label(body,"",16,BLUE,False)
        self.hint.pack(anchor="w",padx=p(16),pady=(0,p(11)))
        self.head=tk.Canvas(body,height=p(34),bg=INK,highlightthickness=0,bd=0)
        self.head.pack(fill="x")
        self.table=self.scroller(body)
        self.table.bind("<Configure>",self.draw)
        win.bind("<Escape>",lambda e:self.close())
        win.bind("<Control-o>",lambda e:self.load(False))
        self.show(self.group)
        if other is not None and other != raw and self.base:
            self.accept(other,True)
        win.deiconify()
        win.lift()
        win.grab_set()
        self.table.focus_set()

    def reset(self):
        self.other=None
        self.show(self.group)

    def accept(self, data, second):
        try:
            candidate=Summary.read(data)
        except ValueError as e:
            self.status.config(text=str(e)+"  Current selection retained.",fg=ui.ALERT)
            return
        if second and self.base:
            self.other=candidate
        else:
            self.base,self.other=candidate,None
        self.show(self.group)

    def load(self,second):
        try:
            data=open_file(self.win)
            if data is not None:
                self.accept(data,second)
        except OSError as exc:
            self.status.config(text=str(exc),fg=ui.ALERT)

    def save(self):
        if not self.base:
            return
        path=filedialog.asksaveasfilename(parent=self.win,title="Save all four groups",
                initialfile="RNA_DTC_4_Groups.csv",defaultextension=".csv",filetypes=[("CSV","*.csv")])
        if not path:
            return
        try:
            if Path(path).suffix.lower()!=".csv":
                raise ValueError("Choose a new CSV file.")
            save_new(path,report([s for s in (self.base,self.other) if s]))
            self.status.config(text="Saved all four groups to a new CSV.",fg=BLUE)
        except (ValueError,OSError) as exc:
            self.status.config(text=str(exc),fg=ui.ALERT)

    def show(self,group):
        self.group=group
        for b in (self.compare,self.export):
            b.config(state="normal" if self.base else "disabled")
        self.clear.config(state="normal" if self.other else "disabled")
        selected=[(role,s) for role,s in (("A",self.base),("B",self.other)) if s]
        caption="       ".join(f"{role}   {s.image.name}   /   {s.image.kind}" for role,s in selected)
        self.files.config(text=caption or "Reference list   /   Open an RNA BIN to inspect file data")
        for g,b in self.buttons.items():
            count=""
            if self.base and g!=IMMO:
                count=f"    A  {self.base.stats(g)[0]}/{len(CODES[g])}"
            b.config(text=g+count,bg=ui.PRIMARY if g==group else ui.CARD,fg=TEXT if g==group else ui.MUTED)
        def info(role,s):
            if group==IMMO:
                return f"{role}   {s.status(group)}"
            codes,hits=s.stats(group)
            return f"{role}   {codes} codes   /   {hits} matches   /   Flag   {s.status(group)}"
        self.title.config(text="Immobilizer   /   Reference only" if group==IMMO else group+"   /   File comparison")
        self.hint.config(text="        ".join(info(role,s) for role,s in selected) or "No file loaded")
        msg=("The flag is a file comparison only. Use HDS to check vehicle status." if group==IMMO else
             "Counts show matching 16-bit words in the reviewed range. They do not indicate current faults or ON/OFF status.")
        self.status.config(text=msg,fg=DIM)
        self.table.yview_moveto(0)
        self.draw()

    def draw(self,event=None):
        c,p=self.table,self.px
        w=c.winfo_width()
        if w<50:return
        c.delete("all")
        self.head.delete("all")
        grouping=self.group
        immo=grouping==IMMO
        rows=list(CODES[grouping].items()) if not immo else [
            ("Flag 15","Immobilizer reference"),("Source","Comparison method"),("DTC","Verified code mapping")]
        x=(p(18),p(148),w-p(268),w-p(90))
        for i,title in enumerate(("ITEM" if immo else "DTC","DESCRIPTION","A" if immo else "A   /   MATCHES","B" if immo else "B   /   MATCHES")):
            self.text(self.head,x[i],p(17),title,14,DIM,True,"center" if i>1 else "w")
        height=p(38) if immo else max(p(29),min(p(43),c.winfo_height()//len(rows)))
        c.config(scrollregion=(0,0,w,max(c.winfo_height(),len(rows)*height)))
        for j,(k,label) in enumerate(rows):
            y=j*height
            mid=y+height/2
            c.create_rectangle(0,y,w,y+height,fill=PANEL if j%2==0 else "#0c0e12",outline="")
            self.text(c,x[0],mid,k,17,BLUE,True)
            self.text(c,x[1],mid,label,16,TEXT,False,limit=x[2]-x[1]-p(95))
            for col,s in enumerate((self.base,self.other)):
                value="—"
                if s:
                    if immo:
                        source={"DIRECT_READ":"File","ARCHIVED_STRUCTURAL_MATCH":"Saved result","PENDING":"Pending"}
                        value=(s.status(IMMO),source[s.sources[IMMO]],"Unverified")[j]
                    else:
                        value=str(s.counts[k])
                different=self.base and self.other and not immo and self.base.counts[k]!=self.other.counts[k]
                self.text(c,x[col+2],mid,value,16,BLUE if different else DIM if value in ("—","0") else TEXT,True,"center")

"""Honda connection controls. Same transport selection in the ribbon and scanner."""
import studio_colors as theme_ui
import tkinter as tk
from font_style import font_spec,table_spec
from modern_ui import FlatButton
from honda_scan import HONDA_PATHS,PATH_LABELS

BG=theme_ui.BLACK
PANEL=theme_ui.PANEL
LINE=theme_ui.EDGE
TEXT=theme_ui.WHITE
MUTED=theme_ui.MUTED
MINT=theme_ui.BLUE

def label(parent,text,size=11,color=TEXT,bold=True,**kw):
    return tk.Label(parent,text=text,bg=parent.cget("bg"),fg=color,
                    font=(font_spec if bold else table_spec)(size),anchor="w",**kw)

def modal(win,parent):
    win.update_idletasks()
    w=win.winfo_reqwidth();h=win.winfo_reqheight()
    x=max(0,parent.winfo_rootx()+(parent.winfo_width()-w)//2)
    y=max(0,parent.winfo_rooty()+(parent.winfo_height()-h)//2)
    win.geometry(f"+{x}+{y}")

def ask_dark(parent,title,body,action,detail="",caption="HONDA   /   READ ONLY"):
    owner=parent.grab_current() or parent
    previous=owner.focus_get()
    win=tk.Toplevel(owner)
    win.withdraw();win.transient(owner);win.overrideredirect(True)
    win.configure(bg=BG,highlightthickness=1,highlightbackground=LINE)
    win.title(title)
    result=False
    def finish(choice=False):
        nonlocal result
        result=choice
        win.destroy()
        return "break"
    win.protocol("WM_DELETE_WINDOW",finish)
    win.bind("<Escape>",lambda e:finish())
    win.bind("<Alt-F4>",lambda e:finish())
    top=tk.Frame(win,bg=BG);top.pack(fill="x",padx=21,pady=(15,0))
    badge=label(top,caption,10,MINT);badge.pack(side="left")
    x=FlatButton(top,"×",finish,BG,MUTED,LINE,MUTED,size=14)
    x.pack(side="right")
    def start(e):win.origin=e.x_root-win.winfo_x(),e.y_root-win.winfo_y()
    def move(e):win.geometry(f"+{max(0,e.x_root-win.origin[0])}+{max(0,e.y_root-win.origin[1])}")
    for part in (top,badge):
        part.bind("<Button-1>",start);part.bind("<B1-Motion>",move)
    label(win,title,23).pack(anchor="w",padx=20,pady=(0,8))
    scale=float(win.tk.call("tk","scaling"))/(96/72)
    wrap=min(round(412*scale),win.winfo_screenwidth()-105)
    label(win,body,12,theme_ui.PALE,False,wraplength=wrap,justify="left").pack(anchor="w",padx=21,pady=(0,15))
    if detail:
        box=tk.Frame(win,bg=PANEL)
        box.pack(fill="x",padx=22,pady=(0,19))
        tk.Frame(box,bg=MINT,width=3).pack(side="left",fill="y")
        label(box,detail,11,TEXT,wraplength=wrap-22,justify="left").pack(side="left",padx=10,pady=9)
    tk.Frame(win,height=1,bg=LINE).pack(fill="x")
    bottom=tk.Frame(win,bg=BG);bottom.pack(fill="x",padx=21,pady=15)
    label(bottom,"ESC    Cancel",10,MUTED,False).pack(side="left",padx=(0,45))
    ok=FlatButton(bottom,"    "+action+"    ",lambda:finish(True),theme_ui.PRIMARY,theme_ui.WHITE,theme_ui.HOVER,MUTED,size=11)
    cancel=FlatButton(bottom,"    Cancel    ",finish,PANEL,TEXT,LINE,MUTED,size=11)
    ok.pack(side="right");cancel.pack(side="right",padx=9)
    modal(win,owner)
    win.deiconify();win.lift()
    if not win.winfo_viewable():win.wait_visibility()
    win.grab_set();cancel.focus_force()
    try:
        win.wait_window()
    finally:
        if owner.winfo_exists():
            if owner is not parent:owner.grab_set()
            target=previous if previous and previous.winfo_exists() else owner
            target.focus_set()
    return result

PHASE_TITLE={"connecting":"Connecting…","live":"ECU Connect","stopping":"Disconnecting…",
             "idle":"Disconnect","error":"Error"}

class ConnectionNotice(tk.Frame):
    """A non-modal notification. No focus or keyboard capture during acquisition."""
    def __init__(self,parent):
        super().__init__(parent,bg=BG,highlightthickness=1,highlightbackground=LINE)
        self.timer=None
        self.strip=tk.Frame(self,bg=MINT,width=4)
        self.strip.pack(side="left",fill="y")
        body=tk.Frame(self,bg=BG)
        body.pack(side="left",fill="both",expand=True,padx=(15,7),pady=10)
        title=tk.Frame(body,bg=BG);title.pack(fill="x")
        self.title=label(title,"",17);self.title.pack(side="left")
        label(title,"HONDA   /   READ ONLY",9,MUTED).pack(side="left",padx=12)
        FlatButton(title,"×",self.hide,BG,MUTED,LINE,MUTED,size=12).pack(side="right")
        self.detail=label(body,"",11,theme_ui.PALE,False,justify="left",wraplength=440)
        self.detail.pack(fill="x",pady=(1,2))
        self.bind("<Destroy>",lambda e:self.stop_timer())

    def stop_timer(self):
        if self.timer is not None:
            self.after_cancel(self.timer)
            self.timer=None

    def hide(self):
        self.stop_timer()
        self.place_forget()

    def show(self,phase,message):
        self.stop_timer()
        color={"live":MINT,"error":theme_ui.ALERT,"idle":theme_ui.MUTED}.get(phase,theme_ui.BLUE)
        self.title.config(text=PHASE_TITLE[phase],fg=color)
        self.strip.config(bg=color)
        self.detail.config(text=message)
        self.place(relx=.5,y=12,anchor="n")
        self.lift()
        if phase in ("live","idle","error"):
            self.timer=self.after(7500 if phase=="error" else 2700,self.hide)


def bind_f3(win,command):
    """One invocation per physical key press, including when F3 is held on Windows."""
    held=False
    def press(event):
        nonlocal held
        if not held:
            held=True
            command()
        return "break"
    def release(event):
        nonlocal held
        held=False
    win.bind("<KeyPress-F3>",press)
    win.bind("<KeyRelease-F3>",release)
    win.bind("<FocusOut>",release,add="+")


class PathPicker(FlatButton):
    """A dark, keyboard-accessible address list, including on Windows."""
    def __init__(self,parent,variable,advanced=False):
        self.variable=variable
        self.keys=(*HONDA_PATHS,"auto")+(("can11","can11f") if advanced else ())
        super().__init__(parent,"",self.open,theme_ui.CARD,TEXT,theme_ui.HOT,MUTED,size=10)
        self.refresh()
        hook=variable.trace_add("write",self.refresh)
        self.bind("<Destroy>",lambda e:variable.trace_remove("write",hook))
        self.bind("<Down>",self.invoke_event)
    def refresh(self,*_):
        self.config(text=PATH_LABELS[self.variable.get()]+"    ▾")
    def open(self):
        parent=self.winfo_toplevel()
        was=self.grab_current()
        pop=tk.Toplevel(parent)
        pop.withdraw();pop.transient(parent);pop.overrideredirect(True)
        pop.configure(bg=PANEL,highlightthickness=1,highlightbackground=LINE)
        choices=[]
        pos=self.keys.index(self.variable.get()) if self.variable.get() in self.keys else 3
        def close(index=None):
            pop.destroy()
            if was and was.winfo_exists():was.grab_set()
            self.focus_set()
            if index is not None:self.variable.set(self.keys[index])
            return "break"
        def hover(index):
            nonlocal pos
            pos=index%len(choices)
            for i,row in enumerate(choices):row.config(bg=LINE if i==pos else PANEL)
        for i,key in enumerate(self.keys):
            if key in ("auto","can11"):tk.Frame(pop,bg=LINE,height=1).pack(fill="x",pady=3)
            row=label(pop,PATH_LABELS[key],11,MINT if self.variable.get()==key else TEXT,
                      width=21,padx=13,pady=7,cursor="hand2")
            row.pack(fill="x");choices.append(row)
            row.bind("<Enter>",lambda e,n=i:hover(n))
            row.bind("<Button-1>",lambda e,n=i:close(n))
        hover(pos)
        pop.bind("<Up>",lambda e:hover(pos-1));pop.bind("<Down>",lambda e:hover(pos+1))
        pop.bind("<Escape>",lambda e:close());pop.bind("<Return>",lambda e:close(pos))
        pop.bind("<Button-1>",lambda e:close() if e.widget==pop else None)
        pop.update_idletasks()
        x=min(self.winfo_rootx(),pop.winfo_screenwidth()-pop.winfo_reqwidth())
        y=self.winfo_rooty()+self.winfo_height()+3
        pop.geometry(f"+{max(0,x)}+{y}")
        pop.deiconify();pop.lift()
        if not pop.winfo_viewable():pop.wait_visibility()
        pop.grab_set();pop.focus_force()

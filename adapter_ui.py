"""Native adapter choice. Discovery never opens a channel or transmits a frame."""
import tkinter as tk
import passthru
import studio_colors as ui
from modern_ui import FlatButton
from scan_ui import label, modal
from app_brand import set_icon

class AdapterWindow:
    running=False
    def __init__(self,app):
        self.app=app
        self.previous=app.root.focus_get()
        self.choice=passthru.selection()
        win=self.win=tk.Toplevel(app.root)
        win.withdraw()
        win.title("DidisTuningSuite   /   J2534 adapter")
        win.transient(app.root)
        set_icon(win)
        win.configure(bg=ui.TOP)
        win.resizable(False,False)
        win.protocol("WM_DELETE_WINDOW",self.close)
        win.bind("<Escape>",lambda e:self.close())
        box=tk.Frame(win,bg=ui.TOP)
        box.pack(padx=20,pady=16)
        label(box,"J2534 adapter",18).pack(anchor="w")
        label(box,"Windows x86   /   J2534 04.04     ·     Driver detection only",11,ui.BLUE).pack(anchor="w",pady=(1,14))
        self.buttons={}
        self.labels={}
        for key,title in passthru.LABELS.items():
            row=tk.Frame(box,bg=ui.TOP)
            row.pack(fill="x",pady=3)
            btn=FlatButton(row,title,lambda k=key:self.select(k),ui.CARD,ui.WHITE,ui.HOT,ui.DIM,size=11)
            btn.pack(side="left",fill="x",expand=True,ipady=4)
            self.buttons[key]=btn
            state=label(row,"",10,ui.MUTED,False,width=23)
            state.pack(side="right",padx=(12,0))
            self.labels[key]=state
        label(box,"Auto prefers Openport when both drivers are installed.",11,ui.MUTED,False).pack(anchor="w",pady=(13,1))
        label(box,"To use SM2, select it here, save, then press F3.",11,ui.MUTED,False).pack(anchor="w")
        self.status=label(box,"",10,ui.BLUE,False,wraplength=470,justify="left")
        self.status.pack(fill="x",pady=(8,12))
        foot=tk.Frame(box,bg=ui.TOP)
        foot.pack(fill="x")
        def button(title,fn,side,primary=False):
            b=FlatButton(foot,title,fn,ui.PRIMARY if primary else ui.CARD,ui.WHITE,ui.HOVER if primary else ui.HOT,ui.DIM,size=11)
            b.pack(side=side,padx=3,ipadx=6,ipady=2)
            return b
        button("Refresh",self.refresh,"left")
        self.save_btn=button("Save",self.save,"right",True)
        button("Cancel",self.close,"right")
        self.refresh()
        modal(win,app.root)
        win.deiconify()
        win.lift()
        win.grab_set()
        self.buttons[self.choice].focus_set()

    def refresh(self):
        try: self.entries=passthru.installed()
        except OSError: self.entries=[]
        for key,l in self.labels.items():
            try:
                item=passthru.resolve(key,self.entries)
                text=("SM2 USB" if item.family=="sm2" else "Openport 2.0") if key=="auto" else "Driver found"
                l.config(text=text,fg=ui.BLUE)
            except OSError:
                l.config(text="No x86 driver",fg=ui.MUTED)
        self.select(self.choice)

    def select(self,key):
        self.choice=key
        for k,b in self.buttons.items():
            b.config(bg=ui.PRIMARY if k==key else ui.CARD)
        try:
            item=passthru.resolve(key,self.entries)
            self.status.config(text=item.name+"   /   Hardware not tested",fg=ui.BLUE)
        except OSError:
            self.status.config(text="Install the vendor x86 driver and click Refresh. You can save this choice now.",fg=ui.MUTED)

    def save(self):
        try: passthru.remember(self.choice)
        except OSError as exc:
            self.status.config(text=str(exc),fg=ui.ALERT)
            return
        self.close()

    def close(self):
        self.win.destroy()
        self.app.programming=None
        self.app.refresh_controls()
        if self.previous and self.previous.winfo_exists():self.previous.focus_set()

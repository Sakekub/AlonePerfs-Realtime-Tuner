"""Short, non-modal MapPack load notice. No extra confirmation is required."""
import tkinter as tk
from tkinter import ttk
from font_style import font_spec

class MapPackNotice:
    def __init__(self,root,name,palette):
        self.root=root
        bg,panel,card,line,fg,muted,accent,teal,_=palette
        self.panel=tk.Frame(root,bg=bg,highlightbackground=line,highlightthickness=1,bd=0)
        tk.Frame(self.panel,bg=accent,height=3).pack(fill="x")
        body=tk.Frame(self.panel,bg=bg,padx=22,pady=15)
        body.pack(fill="both",expand=True)
        self.title=tk.Label(body,text="MAPPACK FOUND",font=font_spec(21),fg=teal,bg=bg,anchor="w")
        self.title.pack(fill="x")
        self.detail=tk.Label(body,text=name+"  /  Loading calibration groups…",font=font_spec(12),fg=fg,bg=bg,anchor="w")
        self.detail.pack(fill="x",pady=(4,10))
        self.bar=ttk.Progressbar(body,mode="indeterminate",length=305)
        self.bar.pack(fill="x")
        self.panel.place(relx=.5,rely=.45,anchor="center")
        self.panel.lift()
        self.bar.start(12)
        self.job=None
        root.update_idletasks()
    def complete(self,name,count):
        if not self.panel.winfo_exists():return
        self.bar.stop()
        self.title.configure(text="MAPPACK READY")
        self.detail.configure(text=f"{name}  /  {count} calibration views")
        self.bar.configure(mode="determinate",maximum=100,value=100)
        self.panel.lift()
        self.job=self.root.after(950,self.close)
    def close(self):
        if self.job is not None:
            self.root.after_cancel(self.job);self.job=None
        if self.panel.winfo_exists():
            self.bar.stop()
            self.panel.destroy()

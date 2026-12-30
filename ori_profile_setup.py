"""Owner-side annotation of files whose features the workshop has already verified."""
from pathlib import Path
import tkinter as tk
from tkinter import filedialog
import studio_colors as ui
from font_style import font_spec,table_spec,register_private_fonts
from modern_ui import FlatButton
import ori_features
import flash_preflight as f
from app_brand import set_icon


class Setup:
    def __init__(self,root):
        root.configure(bg=ui.TOP)
        root.title("DidisTuningSuite   /   Workshop")
        root.resizable(False,False)
        set_icon(root)
        self.root=root
        self.path=None
        self.flags={}
        self.buttons={}
        def label(parent,name,size,fg=ui.WHITE,thin=False):
            return tk.Label(parent,text=name,bg=parent["bg"],fg=fg,anchor="w",
                            font=(table_spec if thin else font_spec)(size))
        def button(row,title,fn,primary=False):
            return FlatButton(row,title,fn,ui.PRIMARY if primary else ui.CARD,ui.WHITE,
                              ui.HOVER if primary else ui.HOT,ui.DIM,size=12)
        body=tk.Frame(root,bg=ui.TOP)
        body.pack(fill="x",padx=22,pady=20)
        label(body,"DIDISTUNINGSUITE    /    WORKSHOP",11,ui.BLUE).pack(anchor="w")
        label(body,"File features",24).pack(anchor="w")
        label(body,"Select the features confirmed by your workshop.",13,ui.MUTED,True).pack(anchor="w",pady=(2,13))
        row=tk.Frame(body,bg=ui.PANEL)
        row.pack(fill="x",pady=(0,9))
        button(row,"Choose BIN…",self.choose).pack(side="right",padx=9,pady=10)
        self.file=label(row,"No file selected",13)
        self.file.config(width=37)
        self.file.pack(side="left",padx=12)
        for key,title in zip(ori_features.EXTRAS,("Speed Density  /  Direct PW","DTC review")):
            row=tk.Frame(body,bg=ui.PANEL)
            row.pack(fill="x",pady=1)
            caption=tk.Frame(row,bg=ui.PANEL)
            caption.pack(side="left",padx=12,pady=7)
            label(caption,title,14).pack(anchor="w")
            scope="SHARED   /   ORI + SD" if key=="dtc_off" else "THIS BIN ONLY"
            label(caption,scope,10,ui.BLUE).pack(anchor="w")
            self.buttons[key]=[]
            for state,text in ((True,"Available"),(False,"Not listed")):
                btn=button(row,"Show review" if key=="dtc_off" and state else text,lambda k=key,v=state:self.select(k,v))
                btn.pack(side="right",padx=(0,9),pady=10)
                self.buttons[key].append((state,btn))
            self.select(key,False)
        self.status=label(body,"Saves a profile in Settings. The BIN stays unchanged.",12,ui.MUTED,True)
        self.status.config(width=55,wraplength=430,justify="left")
        self.status.pack(anchor="w",pady=(12,10))
        self.save_button=button(body,"Save file profile",self.save,True)
        self.save_button.pack(side="right",ipady=3)
        button(body,"Close",root.destroy).pack(side="right",padx=8,ipady=3)

    def select(self,key,value):
        self.flags[key]=value
        for state,btn in self.buttons[key]:
            btn.config(bg=ui.SELECTED if state==value else ui.CARD,fg=ui.BLUE if state==value else ui.MUTED)

    def choose(self):
        path=filedialog.askopenfilename(parent=self.root,filetypes=[("Honda BIN","*.bin")])
        if not path:return
        self.path=None
        self.file.config(text="No file selected")
        for key in self.flags:self.select(key,False)
        try:
            self.path=Path(path)
            raw=f.read_bin(self.path)
            name,reference,boot=ori_features.identify(raw)
            self.digest=f.sha(raw)
            self.shared=ori_features.shared_dtc(name,reference,boot)
            data=self.previous=ori_features.profile(self.digest)
            self.save_button.config(text="Update profile" if data else "Save file profile")
            self.select("speed_density_direct_pw",bool(data and data["speed_density_direct_pw"]))
            self.select("dtc_off",self.shared)
            self.file.config(text=self.path.name)
            self.status.config(text=name+"    /    "+self.digest[:16]+"…",fg=ui.BLUE)
        except (ValueError,OSError) as e:
            self.path=None
            self.status.config(text=str(e),fg=ui.ALERT)

    def save(self):
        if not self.path:
            self.status.config(text="Choose a BIN first.",fg=ui.ALERT)
            return
        try:
            dest=ori_features.register(self.path,expected=self.digest,previous=self.previous,expected_shared=self.shared,**self.flags)
            self.previous=ori_features.profile(self.digest)
            self.shared=self.flags["dtc_off"]
            self.save_button.config(text="Update profile")
            self.status.config(text="Saved    /    "+dest.stem[:12]+"…    /    DTC shared by ORI + SD",fg=ui.BLUE)
        except FileExistsError:
            self.status.config(text="This file already has a profile. The saved profile was kept.",fg=ui.MUTED)
        except (ValueError,OSError) as e:
            self.status.config(text=str(e),fg=ui.ALERT)


if __name__=="__main__":
    register_private_fonts()
    root=tk.Tk()
    Setup(root)
    root.mainloop()

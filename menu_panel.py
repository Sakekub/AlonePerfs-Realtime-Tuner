"""Large keyboard-accessible popover for the five desktop command menus."""
import studio_colors as theme_ui
import tkinter as tk
from font_style import new_font, font_spec
from modern_ui import rounded, blend_color

# Line icons share a 20-unit box. The body text and shortcuts use the app typeface.
ICONS={
 "close":((4,4,16,16),(4,16,16,4)),
 "studio":((2,17,2,3),(2,17,18,17),(5,13,9,8,12,11,18,4),(14,4,18,4,18,8)),
 "audit":((4,3,16,3,16,17,4,17,4,3),(7,7,13,7),(7,10,13,10),(7,13,10,13)),
 "chip":((4,4,16,4,16,16,4,16,4,4),(8,8,12,8,12,12,8,12,8,8),
         (7,1,7,4),(13,1,13,4),(7,16,7,19),(13,16,13,19),(1,7,4,7),(1,13,4,13),(16,7,19,7),(16,13,19,13)),
 "axes":((3,2,3,17,18,17),(3,7,6,7),(3,12,6,12),(9,14,9,17),(14,14,14,17),(9,10,16,3),(11,3,16,3,16,8)),
 "export":((2,12,2,17,18,17,18,12),(10,2,10,13),(6,9,10,13,14,9)),
 "open":((2,16,2,4,8,4,10,6,17,6,17,8),(2,16,5,9,19,9,16,16,2,16)),
 "save":((3,3,14,3,17,6,17,17,3,17,3,3),(7,3,7,8,13,8,13,3),(7,17,7,12,13,12,13,17)),
 "search":((3,6,6,3,11,3,14,6,14,11,11,14,6,14,3,11,3,6),(13,13,18,18)),
 "stack":((2,6,10,2,18,6,10,10,2,6),(2,10,10,14,18,10),(2,14,10,18,18,14)),
 "panels":((2,3,18,3,18,17,2,17,2,3),(8,3,8,17),(8,10,18,10)),
 "tune":((2,6,6,6),(10,6,18,6),(6,4,10,4,10,8,6,8,6,4),(2,14,11,14),(15,14,18,14),(11,12,15,12,15,16,11,16,11,12)),
 "signal":((1,11,5,11,8,3,12,17,15,9,19,9),),
 "undo":((7,3,2,8,7,13),(3,8,12,8,16,10,17,14,17,17)),
 "copy":((7,7,17,7,17,17,7,17,7,7),(4,13,3,13,3,3,13,3,13,4)),
 "edit":((3,17,4,12,14,2,18,6,8,16,3,17),(11,5,15,9)),
 "pause":((6,4,6,16),(14,4,14,16)),
 "compare":((2,6,18,6),(14,2,18,6,14,10),(18,14,2,14),(6,10,2,14,6,18)),
 "back":((10,3,3,10,10,17),(3,10,18,10)),
}
KIND=dict(demo_btn="stack",open_btn="open",close_bin="close",draft_load="audit",save_btn="save",save_as_btn="save",export_bin="export",
          find_map="search",edit_set="edit",edit_interp="studio",edit_undo="undo",edit_all="panels",
          edit_copy="copy",edit_paste="audit",map_tools="tune",edit_axes="axes",can_parameters="signal",adapter_select="chip",
          ori_compare="compare",dtc_preview="tune",file_profiles="stack",program_btn="chip",bench_btn="tune",mixture_analysis="studio",log_analysis="audit",
          ribbon_pause="pause",ribbon_signals="signal",ribbon_log="export",engineering_studio="studio",
          ribbon_audit="audit",program_alt="chip",bind_axis="axes",ribbon_map="export",appearance_btn="tune",
          workspace_visibility="stack",layout_menu="panels",update_btn="export",settings_folder="open")
GROUPS={"open_btn":"CALIBRATION","ribbon_map":"EXPORT","find_map":"TABLE","edit_set":"VALUES & AXES",
        "can_parameters":"CONNECTION","program_btn":"FIRMWARE","ribbon_signals":"LIVE DATA",
        "log_analysis":"LOG FILES","engineering_studio":"ANALYSIS","appearance_btn":"WORKSPACE",
        "settings_folder":"SYSTEM"}
DETAILS={"adapter_select":"Scanmatik SM2 USB or Tactrix Openport","can_parameters":"CAN address & channels","ori_compare":"Match software ID and compare files",
         "dtc_preview":"Secondary O2, EVAP, EGR and Immo",
         "program_btn":"Firmware, SUM8 & readback","bench_btn":"Read-only RAM probe",
         "engineering_studio":"Mixture, knock, dyno & map comparison",
         "file_profiles":"ORI and SD feature availability"}

class MenuPanel:
    def __init__(self,app,bar,accent,size):
        self.app=app
        self.root=app.root
        self.bar=bar
        self.accent=accent
        self.size=size
        self.window=None
        self.name=None
        self.rows=[]
        self.active=None
        self.saved_focus=None
        self.font=new_font(size,self.root)
        self.scale=max(1,min(1.65,self.root.winfo_fpixels("1i")/96))
        self.detail_font=new_font(size-5,self.root)
        self.bg=theme_ui.PANEL
        self.light=theme_ui.WHITE
        self.hot_bg=blend_color(self.bg,accent,.34)
        self.stroke=theme_ui.BLUE

    def attach(self,button,name):
        for seq in ("<ButtonPress-1>","<Return>","<space>","<Down>"):
            button.bind(seq,lambda e,n=name:self.open(n,e.type==tk.EventType.KeyPress))
        button.bind("<ButtonRelease-1>",lambda e:"break")

    def open(self,name,keyboard=False,layout=False):
        if self.window is None:
            self.saved_focus=self.root.focus_get()
            win=self.window=tk.Toplevel(self.root)
            win.withdraw()
            win.overrideredirect(True)
            win.transient(self.root)
            win.configure(bg=theme_ui.EDGE)
            self.canvas=c=tk.Canvas(win,bd=0,highlightthickness=0,bg=self.bg)
            c.pack(padx=1,pady=1)
            for seq in ("<MouseWheel>","<Button-4>","<Button-5>"):win.bind(seq,self.wheel)
            win.bind("<Motion>",self.motion)
            win.bind("<ButtonPress-1>",self.click)
            win.bind("<ButtonRelease-1>",self.release)
            win.bind("<ButtonPress-3>",lambda e:self.close())
            win.bind("<KeyPress>",self.key)
            # On X11 pointer focus can leave a submenu just because it shrank.
            if self.root.tk.call("tk","windowingsystem")!="x11":
                win.bind("<FocusOut>",self.lost_focus)
            win.bind("<Escape>",lambda e:self.close())
        if self.name:self.tab_color(self.name,False)
        self.name,self.layout=name,layout
        self.tab_color(name,True)
        self.app.refresh_menu_states()
        menu=self.app.menus[name]
        if layout:
            self.app.refresh_layout_menu()
            menu=self.app.layout_menu
        self.menu=menu
        actions={pos:a for a,(m,pos) in self.app.menu_entries.items() if m is menu}
        self.rows=[]
        self.active=None
        y=6
        self.groups={}
        self.details={}
        width=round(280*self.scale)
        for i in range(-1 if layout else 0,menu.index("end")+1):
            kind="back" if i<0 else menu.type(i)
            action=actions.get(i,"")
            if kind=="separator":
                y+=9
                continue
            if action in GROUPS:
                y+=round(28*self.scale)
                self.groups[len(self.rows)]=GROUPS[action]
            if action in DETAILS:self.details[len(self.rows)]=DETAILS[action]
            text="Layout" if i<0 else str(menu.entrycget(i,"label"))
            hint="" if i<0 else menu.entrycget(i,"accelerator")
            enabled=i<0 or str(menu.entrycget(i,"state"))!="disabled"
            selected=kind=="radiobutton" and text==self.app.layout_var.get()
            icon="back" if i<0 else KIND.get(action,"panels" if layout else "audit")
            width=max(width,round(94*self.scale)+self.font.measure(text)+self.font.measure(hint))
            height=max(self.font.metrics("linespace")+11,round(38*self.scale))
            if action in DETAILS:
                width=max(width,round(87*self.scale)+self.detail_font.measure(DETAILS[action])+self.detail_font.measure(hint))
                height+=self.detail_font.metrics("linespace")+1
            self.rows.append((i,y,height,text,hint,icon,kind,enabled,selected))
            y+=height
            if i<0:y+=9
        self.w=width
        self.h=y+6
        b=self.app.tabs[name]
        x=min(b.winfo_rootx(),self.root.winfo_rootx()+self.root.winfo_width()-self.w-8)
        top=b.winfo_rooty()+b.winfo_height()+4
        # Signed coordinates also cover a Windows monitor to the left of the primary.
        self.viewport=min(self.h,max(135,self.root.winfo_screenheight()-top-55))
        self.canvas.configure(width=width,height=self.viewport,scrollregion=(0,0,width,self.h))
        self.canvas.yview_moveto(0)
        win=self.window
        win.geometry(f"{width+2}x{self.viewport+2}+{x}+{top}")
        self.paint()
        if not win.winfo_ismapped():
            win.deiconify()
            win.lift()
            win.update_idletasks()
            win.grab_set()
            win.focus_set()
        if keyboard:self.step(1)
        return "break"

    def tab_color(self,name,active):
        self.app.tabs[name].configure(bg=self.hot_bg if active else self.bar,
                                     fg=self.stroke if active else theme_ui.WHITE)

    def paint(self):
        c=self.canvas
        c.delete("all")
        bottom=6
        for n,row in enumerate(self.rows):
            y,h=row[1:3]
            if n in self.groups:
                entry=c.create_text(17*self.scale,y-13*self.scale,text=self.groups[n],anchor="w",fill=theme_ui.BLUE,font=self.detail_font)
                c.create_line(c.bbox(entry)[2]+9,y-13*self.scale,self.w-15,y-13*self.scale,fill=theme_ui.EDGE)
            elif y-bottom>4:c.create_line(15,y-5,self.w-15,y-5,fill=theme_ui.EDGE)
            self.paint_row(n)
            bottom=y+h

    def paint_row(self,n):
        c=self.canvas
        i,y,h,label,hint,icon,kind,enabled,selected=self.rows[n]
        hot=self.active==n
        tag=f"row{n}"
        c.delete(tag)
        if hot or selected:
            rounded(c,6,y+1,self.w-6,y+h-1,7,fill=self.hot_bg if hot else theme_ui.CARD,outline="",tags=tag)
        center=y+h/2
        s=self.scale
        color=(theme_ui.WHITE if hot else self.stroke) if enabled else "#546679"
        for line in ICONS[icon]:
            c.create_line(*(v*s+(17*s if k%2==0 else center-10*s) for k,v in enumerate(line)),
                          width=max(1.5,1.65*s),fill=color,capstyle="round",joinstyle="round",tags=tag)
        if n in self.details:
            c.create_text(50*s,center+self.font.metrics("linespace")/2,text=self.details[n],font=self.detail_font,
                          fill=theme_ui.MUTED if enabled else theme_ui.DIM,anchor="w",tags=tag)
        c.create_text(50*s,center-(self.detail_font.metrics("linespace")/2 if n in self.details else 0),text=label,anchor="w",font=self.font,tags=tag,
                      fill=self.light if enabled else theme_ui.DIM)
        if kind=="cascade":
            x=self.w-22*s
            c.create_line(x-4,center-5,x+1,center,x-4,center+5,fill=color,width=2,tags=tag)
        elif hint or selected:
            tip=hint or "Active"
            x=self.w-15*s
            span=max(26*s,self.detail_font.measure(tip)+12*s)
            rounded(c,x-span,center-11*s,x,center+11*s,5*s,fill=theme_ui.SELECTED if hot else theme_ui.CARD,outline="",tags=tag)
            c.create_text(x-span/2,center,text=tip,font=self.detail_font,fill=theme_ui.BLUE if hot else theme_ui.MUTED,tags=tag)

    def wheel(self,e):
        if self.viewport<self.h:
            self.canvas.yview_scroll(-2 if e.num==4 or (e.num!=5 and e.delta>0) else 2,"units")
            self.highlight(None)
        return "break"

    def target(self,e):
        # Keep in-panel clicks local, including on monitors with different DPI.
        # A local grab also redirects outside events to the top-level.
        if e.widget is self.canvas:
            x,y=e.x,e.y
        else:
            x=e.x_root-self.canvas.winfo_rootx()
            y=e.y_root-self.canvas.winfo_rooty()
        if 0<=x<self.w and 0<=y<self.viewport:
            y=self.canvas.canvasy(y)
            for n,row in enumerate(self.rows):
                if row[1]<=y<row[1]+row[2]:return n
        for key,b in self.app.tabs.items():
            if 0<=e.x_root-b.winfo_rootx()<b.winfo_width() and 0<=e.y_root-b.winfo_rooty()<b.winfo_height():
                return key

    def highlight(self,n):
        if n is not None and not self.rows[n][7]:n=None
        old=self.active
        if n==old:return
        self.active=n
        if old is not None:self.paint_row(old)
        if n is not None:self.paint_row(n)

    def motion(self,e):
        target=self.target(e)
        if isinstance(target,str):
            if target!=self.name:self.open(target)
        else:self.highlight(target)

    def click(self,e):
        target=self.target(e)
        if isinstance(target,str) and target!=self.name:return self.open(target)
        if not isinstance(target,int):return self.close()
        self.highlight(target)
        return "break"

    def release(self,e):
        target=self.target(e)
        if isinstance(target,int):self.invoke(target)
        return "break"

    def invoke(self,n):
        if n is None:return
        i,_,_,_,_,_,kind,enabled,_=self.rows[n]
        if not enabled:return
        if i<0:return self.open(self.name,True)
        if kind=="cascade":return self.open(self.name,True,True)
        menu=self.menu
        self.close()
        menu.invoke(i)

    def step(self,d):
        n=self.active if self.active is not None else (-1 if d==1 else 0)
        for _ in self.rows:
            n=(n+d)%len(self.rows)
            if self.rows[n][7]:
                top=self.canvas.canvasy(0)
                y,h=self.rows[n][1:3]
                if y<top:self.canvas.yview_moveto(y/self.h)
                if y+h>top+self.viewport:self.canvas.yview_moveto((y+h-self.viewport)/self.h)
                self.highlight(n)
                return

    def key(self,e):
        key=e.keysym
        if key in ("Up","Down","Tab"):
            self.step(-1 if key=="Up" or key=="Tab" and e.state&1 else 1)
        elif key in ("Return","space","KP_Enter"):
            self.invoke(self.active)
        elif key=="Left" and self.layout:self.open(self.name,True)
        elif key=="Right" and self.active is not None and self.rows[self.active][6]=="cascade":
            self.invoke(self.active)
        elif key in ("Left","Right"):
            names=list(self.app.tabs)
            self.open(names[(names.index(self.name)+(1 if key=="Right" else -1))%len(names)],True)
        return "break"

    def lost_focus(self,event):
        if self.window and event.widget is self.window:
            self.window.after(130,self.close_if_inactive)

    def close_if_inactive(self):
        if self.window and self.window.focus_displayof() is None:self.close(restore=False)

    def close(self,restore=True):
        win=self.window
        if win:
            self.window=None
            self.tab_color(self.name,False)
            self.name=None
            win.grab_release()
            win.destroy()
            if restore and self.saved_focus and self.saved_focus.winfo_exists():self.saved_focus.focus_set()
        return "break"

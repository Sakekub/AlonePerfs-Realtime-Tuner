"""DidisTuningSuite Windows desktop tuner. Native Tk window; no browser/HTTP service."""
import sys
_boot=None
if __name__=="__main__" and sys.argv[1:] in ([],["--bench-probe"]):
    from startup import Splash
    import tkinter as tk
    _boot=Splash(tk.Tk())
    _boot.stage(20,"Loading desktop tools")

import argparse, csv, json, math, queue, threading, time, os, traceback
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from font_style import font_spec, table_spec, new_table_font
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, colorchooser
import appearance, updater, workspace_layout, settings_model
from font_style import heading as title_font, register_private_fonts, configure_ui_fonts, new_font, SPORT
register_private_fonts()
from workspace_editor import WorkspaceEditor
from workspace_visibility import WorkspaceVisibility
from log_viewer import LogViewer
from build_info import VERSION, BUILD, ATTEMPT, DRAFT, PRODUCT_NAME
from settings_ui import SettingsWindow, Switch
import record_store
from dock_handle import DockHandle

from logger_session import Session
from scan_ui import PathPicker,ConnectionNotice,PHASE_TITLE,bind_f3
from desktop_model import Workspace, RPM, LOAD, SD_DEMOS
from modern_ui import FlatButton, FlatTimeline, Chrome, rounded, RuntimeBoard
from studio_ui import brand_mark, MapFinder, CellInspector, map_group, match_map, section_title, ramp
from modern_ui import blend_color
from ui_geometry import tuning_rectangles,compact_table_geometry,stacked_table_height
from realtime_plot import RetainedPlot,window_samples,series_paths,next_deadline,group_layout
from display_editor import GraphGroupEditor,RuntimeDesigner,Designer,ChannelPicker
from parameter_ui import CanParameterWindow
from map_surface import project_surface,highlight_color
from tkinter import font as tkfont
from programming_ui import ProgrammingWindow
from engineering_ui import EngineeringStudio
from axis_ui import open_axes
from bench_probe import validate_bin, PROFILE_NAMES, BenchPort, capture, classify

BG="#10151a"; PANEL="#192129"; CARD="#202a33"; LINE="#35434d"
FG="#e3e9ed"; MUTED="#9bacb7"; ACCENT="#f5ab57"; TEAL="#5bd1bf"; RED="#ff967f"
FONT=SPORT; MONO=SPORT; FONT_DELTA=0; HEATMAP="Spectrum"
from display_config import METRICS,SERIES,METRIC_BY_KEY,SERIES_BY_KEY,BASE_SERIES,MAX_GRAPH_CHANNELS,groups as normalize_groups,tabs as normalize_tabs
METRIC_DEFAULT={"rpm","map","tps"}
def set_palette(cfg):
    global BG,PANEL,CARD,LINE,FG,MUTED,ACCENT,TEAL,RED,FONT,FONT_DELTA,HEATMAP
    BG,PANEL,CARD,LINE,FG,MUTED,ACCENT,TEAL,RED=appearance.PALETTES[cfg["theme"]]
    ACCENT=cfg["accent"];FONT=SPORT;FONT_DELTA=cfg["font"]-10;HEATMAP=cfg["heatmap"]
    FlatButton.compact=cfg["density"]=="Compact FHD"

def titlebar_theme(root,cfg):
    # Preserve native resize, snap, minimize and accessibility.
    if os.name!="nt":return
    try:
        import ctypes as C
        from ctypes import wintypes as W
        root.update_idletasks()
        user=C.windll.user32;user.GetParent.argtypes=[W.HWND];user.GetParent.restype=W.HWND
        hwnd=user.GetParent(root.winfo_id()) or root.winfo_id()
        dwm=C.windll.dwmapi.DwmSetWindowAttribute
        dwm.argtypes=[W.HWND,W.DWORD,C.c_void_p,W.DWORD]
        dark=C.c_int(1 if cfg["theme"] in ("Dark","Track Hybrid","Track Black") else 0)
        if dwm(hwnd,20,C.byref(dark),4):dwm(hwnd,19,C.byref(dark),4)
        def colorref(h):
            r,g,b=bytes.fromhex(h[1:]);return C.c_uint32(r|g<<8|b<<16)
        # Windows 11 supports explicit caption and text colors.
        for attr,h in ((35,CARD),(36,FG),(34,LINE)):
            col=colorref(h);dwm(hwnd,attr,C.byref(col),4)
    except Exception:pass

def label(parent,text="",size=10,color=None,bg=None,**kwargs):
    return tk.Label(parent,text=text,font=font_spec(max(7,size+FONT_DELTA)),fg=color or FG,bg=bg or PANEL,**kwargs)
def button(parent,text,command,primary=False):
    return FlatButton(parent,text,command,ACCENT if primary else CARD,"#ffffff" if primary else FG,
                      "#377bc2" if primary else LINE,MUTED,FONT,max(9,11+FONT_DELTA),primary)
def frame(parent,bg=None,**kw):return tk.Frame(parent,bg=bg or PANEL,**kw)
def hex_color(t):
    stops=((137,205,195),(186,222,163),(246,221,143),(245,167,108),(234,121,113))
    if HEATMAP=="Cool":stops=((190,227,245),(123,200,221),(80,172,191),(106,149,204),(161,128,216))
    elif HEATMAP=="Warm":stops=((246,239,180),(244,219,133),(247,187,105),(240,143,90),(221,106,99))
    p=max(0,min(1,t))*4;i=min(3,int(p));f=p-i
    return "#"+"".join(f"{round(a+(b-a)*f):02x}" for a,b in zip(stops[i],stops[i+1]))
def fmt(v,dp=0):return "—" if v is None else v if isinstance(v,str) else f"{v:.{dp}f}"

class Desktop:
    def __init__(self,root,simulation=True,preferences=None,auto_updates=True,boot=None):
        if boot:boot.stage(38,"Reading local preferences")
        self.root=root;self.persist_preferences=preferences is None;self.prefs=appearance.load() if preferences is None else appearance.normalize(preferences)
        if preferences is None and simulation and not appearance.settings_path().exists():self.prefs=appearance.normalize(workspace_layout.page_preferences(self.prefs,"Ignition"))
        set_palette(self.prefs)
        self.root.title(f"{PRODUCT_NAME}  ·  {VERSION}")
        self.root.configure(bg=BG);self.root.geometry(f"{min(1700,max(1150,root.winfo_screenwidth()-40))}x{min(950,max(690,root.winfo_screenheight()-80))}");self.root.minsize(1150,690)
        self.ws=Workspace();self.session=Session();self.mode="demo" if simulation else "offline"
        if simulation:self.ws.demo("RNA-Y330 SD PW")
        # A directly opened tool may be hidden from the workspace cycle.
        if self.prefs["active_page"] not in workspace_layout.page_names(self.prefs):
            target=workspace_layout.cycle_page(self.prefs,1,self.workspace_available) or "Tuning"
            self.prefs=appearance.normalize(workspace_layout.page_preferences(self.prefs,target))
        self.phase="idle";self.data={};self.history=deque(maxlen=6000);self.log=[];self.recording=False
        self.logsource="";self.lastseq=-1;self.starttime=time.monotonic();self.lastsample=0
        self.family_choices={};self.view=self.prefs["family_view"] if self.prefs["active_page"] in ("Fuel","Ignition","Lambda") else "2D";self.map_geom=None;self.drag=None;self.bench=None;self.closing=False
        self.surface_yaw=36.;self.surface_elevation=32.;self.surface_zoom=1.;self.surface_drag=None
        self.map_tools_visible=False;self.panel_drag=None;self.drop_target=None
        self.inline=None;self.bin_path=None;self.plot_frozen=False;self.review=[];self.plot_keys=set(METRIC_DEFAULT)
        self.plot_dirty=True;self.next_plot=0.;self.next_demo=0.;self.last_metric=0;self.last_rate=0;self.last_log_label=0;self.last_cursor=None;self.trace_cells={};self.trace_key=None;self.last_trace_time=0
        self.ui_frames=deque(maxlen=360);self.demo_samples=deque(maxlen=180);self.plot_frames=deque(maxlen=180)
        self.update_busy=False;self.updates=queue.Queue();self.settings=None;self.settings_controller=None;self.programming=None;self.log_viewer=None;self.studio=None
        self.update_text='LOCAL DRAFT' if DRAFT else '';self.pending_update=None;self.update_manual=False;self.update_pct=0;self.auto_updates=auto_updates and not DRAFT
        self.map_focus=False
        self.return_layout={}
        self.last_tuning_page=self.prefs["active_page"] if self.prefs["active_page"]!="Logging" else "Tuning"
        if boot:boot.stage(56,"Building calibration workspace")
        self.chrome=Chrome(root,self.close)
        self._widgets()
        if boot:boot.stage(80,"Preparing charts and runtime values")
        self.refresh_workspace();self.refresh_controls();self.root.protocol("WM_DELETE_WINDOW",self.close)
        if self.prefs["active_page"] in ("Fuel","Ignition","Lambda","Logging"):self.activate_workspace()
        self.shortcuts();self.chrome.set_enabled(self.prefs["modern_chrome"]);titlebar_theme(self.root,self.prefs)
        if boot:boot.stage(94,"Restoring panel layout")
        self.root.after(8,self.tick)
        if self.auto_updates:self.root.after(1800,self.auto_check_updates)

    def _widgets(self):
        # Integrated status masthead and single-row command menu.
        dense=self.prefs["density"]=="Compact FHD"
        black=self.prefs["theme"]=="Track Black";mast_bg="#0c1117" if black else "#101c29"
        mast=tk.Frame(self.root,bg=mast_bg,height=32 if dense else 42);mast.pack(fill="x")
        brand=tk.Frame(mast,bg=mast_bg);brand.pack(side="left",padx=10 if dense else 16,pady=3 if dense else 6)
        logo=brand_mark(brand,"#4fdbcc","#eaf3fb");logo.pack(side="left",padx=(0,7))
        brandtext=label(brand,PRODUCT_NAME,15,"#f3f7fc",mast_bg);brandtext.config(font=title_font(FONT,17 if dense else 19));brandtext.pack(side="left")
        subtitle=label(mast,f"v{VERSION}",10,"#a7bdd6",mast_bg);subtitle.pack(side="left",padx=7 if dense else 10)
        for w in (mast,brand,brandtext,subtitle,logo):self.chrome.bind_drag(w)
        if self.prefs["modern_chrome"] and os.name=="nt":
            for glyph,fn in (("×",self.close),("□",self.chrome.toggle_max),("—",self.chrome.minimize)):
                FlatButton(mast,glyph,fn,mast_bg,"#eaf3ff","#c34343" if glyph=="×" else "#37516d","#8c9db0",FONT,11).pack(side="right",padx=2,pady=3)
        # Keep all live status visible, without a permanent command ribbon.
        self.lock_label=label(mast,"RAM / FLASH LOCKED",10,"#f6bc91","#29211f");self.lock_label.pack(side="right",padx=(5,12),ipadx=8,ipady=3)
        self.rate=label(mast,"Native desktop",10,"#a7bdd6",mast_bg);self.rate.pack(side="right",padx=8)
        self.update_label=label(mast,self.update_text,10,"#85c1ff",mast_bg);self.update_label.pack(side="right",padx=6)
        self.message=label(mast,"Demo signals — no ECU attached",10,"#a7bdd6",mast_bg,anchor="w");self.message.pack(side="left",fill="x",expand=True,padx=8)
        strip=self.ribbon=frame(self.root,PANEL);strip.pack(fill="x",ipady=4 if dense else 6,pady=(1,0))
        tk.Frame(strip,width=5,bg=PANEL).pack(side="left")
        self.transport=tk.StringVar(value=getattr(self,"saved_transport","auto"))
        style=ttk.Style(self.root);style.theme_use("clam");configure_ui_fonts(self.root,self.prefs["font"])
        style.configure("TCombobox",font=font_spec(max(9,self.prefs["font"])),fieldbackground=CARD,background=CARD,foreground=FG,selectbackground=CARD,selectforeground=FG,arrowcolor=MUTED,bordercolor=CARD,lightcolor=CARD,darkcolor=CARD,relief="flat",padding=3 if dense else 6)
        style.map("TCombobox",fieldbackground=[("readonly",CARD)],foreground=[("readonly",FG)],selectbackground=[("readonly",CARD)],selectforeground=[("readonly",FG)])
        for direction in ("Horizontal","Vertical"):
            name=direction+".Modern.TScrollbar";orient=direction.lower()
            style.layout(name,[(direction+".Scrollbar.trough",{"sticky":"nswe","children":[(direction+".Scrollbar.thumb",{"expand":1,"sticky":"nswe"})]})])
            style.map(name,background=[("disabled",PANEL),("active",MUTED),("!disabled",LINE)],
                      bordercolor=[("disabled",PANEL)],lightcolor=[("disabled",PANEL)],darkcolor=[("disabled",PANEL)])
            style.configure(name,background=LINE,troughcolor=PANEL,bordercolor=PANEL,lightcolor=LINE,darkcolor=LINE,arrowsize=10,width=9,gripcount=0)
        style.configure("Horizontal.Modern.TScale",background=ACCENT,troughcolor=CARD,bordercolor=PANEL,lightcolor=ACCENT,darkcolor=ACCENT)
        self.combo=PathPicker(self.ribbon,self.transport,advanced=True)
        self.rec_btn=button(self.ribbon,"LOG Stop  R" if self.recording else "LOG Start  R",self.record);self.rec_btn.pack(side="right",padx=(6,12))
        self.connect_btn=button(self.ribbon,"OBD2 Connect  F3",self.toggle_connection,True);self.connect_btn.pack(side="right",padx=3)
        self.combo.pack(side="right",padx=5)
        self.status=label(strip,"SIMULATION",11,TEAL);self.status.pack(side="right",padx=10)
        self.record_meter=label(strip,"",10,RED);self.record_meter.pack(side="right",padx=3)
        self._make_menus(strip)
        tk.Frame(strip,width=1,height=21,bg=LINE).pack(side="left",padx=8)
        self.studio_button=button(strip,"Studio",self.open_studio);self.studio_button.pack(side="left",padx=4)
        self.workspace_button=button(strip,self.prefs["active_page"]+" ▾",self.workspace_dropdown,True)
        self.focus_button=button(strip,"Focus  F11",self.toggle_map_focus)
        self.focus_button.pack(side="left",padx=3)
        self.sync_workspace_button()
        self.page_label=label(strip,"",9,MUTED);self.page_label.pack(side="left",fill="x",expand=True,padx=3)
        body=self.body=frame(self.root,BG);body.pack(fill="both",expand=True,padx=5 if dense else 10,pady=(3,5))
        side=frame(body,highlightthickness=1,highlightbackground=LINE)
        explorer_head=frame(side);explorer_head.pack(fill="x",padx=8,pady=(6,3))
        button(explorer_head,"‹",self.toggle_explorer).pack(side="right",padx=2)
        explorer_header=section_title(explorer_head,"map","Calibration",FG,TEAL)
        explorer_header.pack(side="left",fill="x",expand=True,padx=3)
        self.bind_panel_header(explorer_header,"explorer");self.bind_panel_header(explorer_head,"explorer")
        self.project=label(side,"",11,MUTED,wraplength=max(145,self.prefs["sidebar_width"]-24),justify="left");self.project.pack(anchor="w",padx=12,pady=(0,10))
        self.finder=MapFinder(side,(PANEL,CARD,LINE,FG,MUTED,ACCENT),self.filter_maps,self.choose_match,self.clear_map_search)
        self.finder.pack(fill="x",padx=10,pady=(0,9))
        style.configure("Treeview",background=PANEL,fieldbackground=PANEL,foreground=FG,rowheight=31,font=table_spec(self.prefs["font"]+2),borderwidth=0,relief="flat",lightcolor=PANEL,darkcolor=PANEL,bordercolor=PANEL)
        style.configure("Treeview.Heading",background=CARD,foreground=FG,font=title_font(FONT,10))
        style.map("Treeview",background=[("selected",blend_color(PANEL,ACCENT,.68))],foreground=[("selected",FG)])
        navbox=frame(side);navbox.pack(fill="both",expand=True,padx=6)
        self.nav=ttk.Treeview(navbox,columns=("format",),show="tree",selectmode="browse",height=12)
        self.nav.heading("#0",text="Map");self.nav.heading("format",text="Format");self.nav.tag_configure("group",foreground=TEAL,font=font_spec(11))
        self.nav.column("#0",width=max(95,self.prefs["sidebar_width"]-77),minwidth=65)
        self.nav.column("format",width=48,minwidth=44,stretch=False,anchor="center")
        ns=ttk.Scrollbar(navbox,orient="vertical",command=self.nav.yview,style="Vertical.Modern.TScrollbar");self.nav.configure(yscrollcommand=ns.set)
        self.nav_scroll=ns;ns.pack(side="right",fill="y");self.nav.pack(fill="both",expand=True)
        self.nav.bind("<<TreeviewSelect>>",self.select_map)
        self.info=label(side,"",10,MUTED,justify="left",anchor="w")
        self.info.pack(side="bottom",anchor="w",padx=12,pady=(4,10))
        self.inspector=CellInspector(side,(PANEL,CARD,LINE,FG,MUTED,ACCENT))
        self.inspector.pack(side="bottom",fill="x",padx=10,pady=6)
        self.navbox=navbox
        navbox.pack_forget();navbox.pack(fill="both",expand=True,padx=6)
        side.bind("<Configure>",self.resize_explorer)
        central=frame(body,highlightthickness=1,highlightbackground=LINE)
        heading=frame(central);heading.pack(fill="x",padx=7 if dense else 10,pady=(7,3) if dense else (9,4))
        self.view_buttons={}
        viewbar=frame(heading,CARD)
        viewbar.pack(side="right",padx=(4,2))
        for view in ("3D","Split","Stack","2D"):
            b=button(viewbar,view,lambda v=view:self.set_view(v),self.view==view);b.pack(side="right",padx=1,pady=1);self.view_buttons[view]=b
        button(heading,"Maps ▾",self.open_map_menu).pack(side="right",padx=3)
        self.cam_button=button(heading,"Table ▾",self.family_menu);self.cam_button.pack(side="right",padx=3)
        button(heading,"Axes",lambda:open_axes(self,self.ws.raw is not None)).pack(side="right",padx=3)
        self.map_size=label(heading,"",10,TEAL if self.prefs["theme"] in ("Track Hybrid","Track Black") else ACCENT,PANEL);self.map_size.config(font=title_font(FONT,10));self.map_size.pack(side="right",padx=4,ipadx=5,ipady=4)
        self.map_title=label(heading,"",14,FG);self.map_title.config(font=title_font(FONT,max(12,17+FONT_DELTA)),anchor="w");self.map_title.pack(side="left",fill="x",expand=True)
        self.bind_panel_header(heading,"map");self.bind_panel_header(self.map_title,"map")
        subhead=frame(central);subhead.pack(fill="x",padx=10)
        self.trace_delay_var=tk.StringVar(value=str(self.prefs["trace_delay_ms"]))
        self.trace_toggle_btn=button(subhead,"Trace ON" if self.prefs["trace_enabled"] else "Trace OFF",self.toggle_trace)
        self.trace_toggle_btn.pack(side="right",padx=2)
        delay=tk.Entry(subhead,textvariable=self.trace_delay_var,highlightcolor=ACCENT,highlightbackground=LINE,highlightthickness=1,width=5,bg=CARD,fg=FG,insertbackground=FG,relief="flat",font=font_spec(10))
        delay.pack(side="right",ipady=5,padx=(0,4));delay.bind("<Return>",self.set_trace_delay);delay.bind("<FocusOut>",self.set_trace_delay)
        label(subhead,"Delay ms",9,MUTED).pack(side="right",padx=3)
        self.cell_zoom_btn=button(subhead,f'Cells {self.prefs["cell_zoom"]}% ▾',self.cell_zoom_menu);self.cell_zoom_btn.pack(side="right",padx=4)
        self.map_sub=label(subhead,"",10,MUTED);self.map_sub.config(anchor="w");self.map_sub.pack(side="left",fill="x",expand=True)
        canvasbox=frame(central);self.canvasbox=canvasbox;canvasbox.pack(fill="both",expand=True,padx=6,pady=(3,0))
        canvasbox.columnconfigure(0,weight=1);canvasbox.rowconfigure(0,weight=1)
        self.map_font=new_table_font(self.prefs["cell_font"],self.root)
        self.axis_font=new_table_font(10,self.root)
        self.canvas=tk.Canvas(canvasbox,bg=BG if black else PANEL,highlightthickness=0,bd=0,takefocus=True)
        self.canvas.grid(row=0,column=0,sticky="nsew")
        self.xscroll=ttk.Scrollbar(canvasbox,orient="horizontal",command=self.canvas.xview,style="Horizontal.Modern.TScrollbar")
        self.yscroll=ttk.Scrollbar(canvasbox,orient="vertical",command=self.canvas.yview,style="Vertical.Modern.TScrollbar")
        self.xscroll.grid(row=1,column=0,sticky="ew");self.yscroll.grid(row=0,column=1,sticky="ns")
        self.canvas.configure(xscrollcommand=self.xscroll.set,yscrollcommand=self.yscroll.set)
        self.preview=tk.Canvas(canvasbox,bg=BG if black else PANEL,highlightthickness=1,highlightbackground=LINE,bd=0,cursor="fleur",height=140)
        self.preview.grid(row=0,column=2,sticky="nsew",padx=(6,0));self.preview.grid_remove()
        canvasbox.columnconfigure(0,weight=3);canvasbox.columnconfigure(2,weight=0)
        self.preview.bind("<Configure>",lambda e:None if self.divider.drag else self.draw_preview())
        self.preview.bind("<Button-1>",lambda e:setattr(self,"preview_drag",(e.x,e.y,self.surface_yaw,self.surface_elevation)))
        self.preview.bind("<B1-Motion>",self.drag_preview)
        self.preview.bind("<MouseWheel>",lambda e:self.zoom_preview(e.delta/120))
        self.preview.bind("<Button-4>",lambda e:self.zoom_preview(1));self.preview.bind("<Button-5>",lambda e:self.zoom_preview(-1))
        self.preview.bind("<Double-Button-1>",lambda e:self.reset_surface())
        self.preview_drag=None
        self.layout_map_view()
        canvasbox.bind("<Configure>",lambda e:self.resize_stack())
        self.canvas.bind("<MouseWheel>",self.map_wheel)
        self.canvas.bind("<Button-4>",lambda e:self.map_wheel(e,1));self.canvas.bind("<Button-5>",lambda e:self.map_wheel(e,-1))
        self.canvas.bind("<Button-3>",self.map_context)
        self._canvas_size=None
        self.canvas.bind("<Configure>",self.canvas_resized)
        self.canvas.bind("<Button-1>",self.select_cell);self.canvas.bind("<B1-Motion>",self.drag_cell)
        self.canvas.bind("<ButtonRelease-1>",self.end_map_drag)
        self.canvas.bind("<FocusOut>",lambda e:self.end_map_drag() if self.drag else None)
        self.canvas.bind("<Double-Button-1>",self.double_cell)
        self.canvas.bind("<KeyPress>",self.map_key)
        for letter,fn in (("a",self.select_all_cells),("c",self.copy_cells),("v",self.paste_cells)):
            for key in (letter,letter.upper()):self.canvas.bind(f"<Control-{key}>",fn)
        self.canvas.bind("<Control-z>",lambda e:self.keyboard_undo())
        self.canvas.bind("<i>",lambda e:self.interpolate());self.canvas.bind("<I>",lambda e:self.interpolate())
        self.canvas.bind("<Prior>",lambda e:self.step_key("plus"));self.canvas.bind("<Next>",lambda e:self.step_key("minus"))
        self.canvas.bind("<KP_Add>",lambda e:self.step_key("plus"));self.canvas.bind("<KP_Subtract>",lambda e:self.step_key("minus"))
        for key,dr,dc in (("Up",-1,0),("Down",1,0),("Left",0,-1),("Right",0,1)):
            self.canvas.bind("<"+key+">",lambda e,dr=dr,dc=dc:self.key_cell(dr,dc,bool(e.state&1)))
        editbar=self.editbar=frame(central)
        self.step=tk.StringVar(value="0.001" if self.ws.active and self.ws.active.id.startswith("pw") else "1")
        self.step_entry=tk.Entry(editbar,textvariable=self.step,width=7,bg=CARD,fg=FG,insertbackground=FG,relief="flat",font=font_spec(11))
        self.step_entry.pack(side="left",ipady=5,padx=(0,4))
        self.edit_buttons=[]
        for name,op in (("Set","set"),("+","plus"),("−","minus"),("%","percent"),("Undo","undo"),("I  Interpolate","interpolate"),("Reset","reset")):
            b=button(editbar,name,lambda op=op:self.edit(op));b.pack(side="left",padx=2);self.edit_buttons.append(b)
        button(editbar,"CSV",self.export_map).pack(side="right",padx=2)
        self.selection=label(central,"",9,MUTED)
        self.show_map_tools(self.map_tools_visible)
        right=frame(body,highlightthickness=1,highlightbackground=LINE)
        runtime_header=frame(right);runtime_header.pack(fill="x",padx=8 if dense else 10,pady=(2,1) if dense else (9,5))
        runtime_title=section_title(runtime_header,"runtime","Runtime",FG,TEAL);runtime_title.pack(side="left")
        self.runtime_tab_btn=button(runtime_header,"Tab ▾",self.runtime_tab_menu)
        if self.prefs["runtime_style"]=="Custom":self.runtime_tab_btn.pack(side="left",padx=5);self.runtime_tab_btn.config(text=self.active_runtime_tab()["name"]+" ▾")
        button(runtime_header,"Collapse",lambda:self.toggle_panel("telemetry")).pack(side="right")
        button(runtime_header,"Options ▾",self.runtime_menu).pack(side="right",padx=4)
        self.bind_panel_header(runtime_header,"telemetry");self.bind_panel_header(runtime_title,"telemetry")
        self.runtime_board=RuntimeBoard(right,self.runtime_signals(),
                                        (BG,PANEL,CARD,LINE,FG,MUTED,ACCENT,TEAL,RED),FONT,self.prefs["font"],style=self.prefs["runtime_style"],custom_widgets=self.active_runtime_tab()["widgets"])
        self.runtime_board.pack(fill="both",expand=True,padx=(6,3),pady=(0,4))
        self.metric=self.runtime_board.views
        self.runtime_board.canvas.bind("<Button-3>",self.runtime_menu)
        runtime_header.bind("<Button-3>",self.runtime_menu)
        bottom=frame(body,highlightthickness=1,highlightbackground=LINE)
        phead=frame(bottom);phead.pack(fill="x",padx=10,pady=(7,6))
        plot_title=section_title(phead,"plot","Datalog",FG,TEAL);plot_title.pack(side="left")
        self.bind_panel_header(phead,"graph");self.bind_panel_header(plot_title,"graph")
        button(phead,"Collapse",lambda:self.toggle_panel("graph")).pack(side="right",padx=2)
        button(phead,"Signals",self.choose_signals).pack(side="right",padx=2)
        button(phead,"Groups",self.open_graph_groups).pack(side="right",padx=2)
        button(phead,"Logging",self.open_log_viewer).pack(side="right",padx=2)
        self.cursor_badge=label(phead,"",10,TEAL);self.cursor_badge.pack(side="left",padx=(6,0))
        self.plot_legend=frame(phead);self.plot_legend.pack(side="right",padx=5);self.graph_legend_keys=None
        plotbox=frame(bottom);plotbox.pack(fill="both",expand=True,padx=8)
        self.plot=tk.Canvas(plotbox,bg=BG if black else CARD,highlightthickness=0,bd=0,height=80)
        self.plot_scroll=ttk.Scrollbar(plotbox,orient="vertical",style="Vertical.Modern.TScrollbar",command=self.plot_scroll_event)
        self.plot.configure(yscrollcommand=self.plot_scroll.set,yscrollincrement=24)
        self.group_scroll_shown=False;self.plot_extent=None
        self.plot_renderer=RetainedPlot(self.plot,LINE,MUTED,table_spec(10));self.banner_state=None
        self.plot_hover=None
        self.plot.bind("<Motion>",self.inspect_plot)
        self.plot.bind("<Leave>",self.leave_plot)
        self.plot.configure(cursor="crosshair")
        self.plot.pack(side="left",fill="both",expand=True);self.plot.bind("<Configure>",lambda e:self.mark_plot())
        self.plot.bind("<MouseWheel>",lambda e:self.plot_wheel(-int(e.delta/120)))
        self.plot.bind("<Button-4>",lambda e:self.plot_wheel(-1));self.plot.bind("<Button-5>",lambda e:self.plot_wheel(1))
        self.plot.bind("<Button-3>",self.graph_context)
        self.review_pos=tk.DoubleVar(value=0)
        self.timeline=FlatTimeline(bottom,self.review_pos,lambda _:self.mark_plot(),LINE,ACCENT,FG)
        self.timeline.pack(fill="x",padx=10) if self.plot_frozen else self.timeline.pack_forget()
        logbar=frame(bottom);logbar.pack(fill="x",padx=8,pady=(2,7))
        self.pause_btn=button(logbar,"Resume [P]" if self.plot_frozen else "Pause [P]",self.pause_plot);self.pause_btn.pack(side="left",padx=3)
        if self.plot_frozen:self.timeline.config(state="normal",to=max(1,len(self.review)-1));self.review_pos.set(max(0,len(self.review)-1))
        self.log_count=label(logbar,f"{len(self.log):,} samples",9,MUTED);self.log_count.pack(side="left",padx=10)
        button(logbar,"Log CSV",self.export_log).pack(side="right",padx=2)
        button(logbar,"Analysis",self.open_log_viewer).pack(side="right",padx=2)
        button(logbar,"Edit audit",self.export_audit).pack(side="right",padx=2)
        logbar.pack_forget()
        self.workspace_widgets={"explorer":side,"map":central,"telemetry":right,"graph":bottom}
        self.divider=DockHandle(self,BG,MUTED,ACCENT)
        self.ecu_notice=ConnectionNotice(self.body)
        body.bind("<Configure>",lambda e:self.place_workspace())
        self.place_workspace()
        # Native borderless resize handle remains at the corner; no dedicated status footer.
        grip=tk.Canvas(self.root,bg=BG,bd=0,highlightthickness=0,width=13,height=13,cursor="sizing")
        for i in (4,7,10):grip.create_line(i,12,12,i,fill=MUTED)
        grip.place(relx=1,rely=1,anchor="se");tk.Misc.tkraise(grip);grip.bind("<Button-1>",self.chrome.resize_begin);grip.bind("<B1-Motion>",self.chrome.resize);grip.bind("<ButtonRelease-1>",self.chrome.end)

    def bind_panel_header(self,widget,key):
        if isinstance(widget,tk.Frame) and key in ("telemetry","explorer","graph"):
            for child in widget.winfo_children():
                if isinstance(child,(tk.Label,tk.Canvas)) and not isinstance(child,FlatButton):
                    self.bind_panel_header(child,key)
        widget.config(cursor="fleur")
        widget.bind("<Button-1>",lambda e:self.begin_panel_drag(key,e))
        widget.bind("<B1-Motion>",self.drag_panel)
        widget.bind("<ButtonRelease-1>",self.end_panel_drag)
    def begin_panel_drag(self,key,e):
        if self.map_focus or self.inline or self.bench or self.programming or self.update_busy:return
        layout=workspace_layout.initial(self.prefs)
        if not layout.get(key):return
        self.panel_drag=(key,layout,e.x_root,e.y_root)
        self.drop_target=None;self.drop_layout=None
    def drag_panel(self,e):
        if not self.panel_drag:return
        key,layout,x0,y0=self.panel_drag;dx=e.x_root-x0;dy=e.y_root-y0
        if abs(dx)+abs(dy)<8:self.drop_layout=None;return
        w,h=max(1,self.body.winfo_width()),max(1,self.body.winfo_height())
        x,y=e.x_root-self.body.winfo_rootx(),e.y_root-self.body.winfo_rooty()
        target=None
        if 0<=x<w and 0<=y<h:
            for name,p in self.workspace_widgets.items():
                if name!=key and p.winfo_ismapped() and p.winfo_x()<=x<p.winfo_x()+p.winfo_width() and p.winfo_y()<=y<p.winfo_y()+p.winfo_height():
                    target=name;break
        a,b,rw,rh=layout[key]
        rect=[max(0,min(workspace_layout.COLS-rw,a+round(dx*workspace_layout.COLS/w))),max(0,min(workspace_layout.ROWS-rh,b+round(dy*workspace_layout.ROWS/h))),rw,rh]
        self.drop_layout=workspace_layout.drop(layout,key,rect,target) if 0<=x<w and 0<=y<h else None
        self.drop_target=target
        for name,p in self.workspace_widgets.items():
            p.config(highlightbackground=(ACCENT if self.drop_layout else RED) if name==(target or key) else LINE)
        self.page_label.config(text=("Release to swap" if target else "Release to move") if self.drop_layout else "No space")
    def end_panel_drag(self,e):
        if not self.panel_drag:return
        self.drag_panel(e)
        candidate=self.drop_layout;key,original,_,_=self.panel_drag
        self.panel_drag=None;self.drop_target=None;self.drop_layout=None
        for p in self.workspace_widgets.values():p.config(highlightbackground=LINE)
        if candidate and candidate!=original:
            self.prefs=appearance.normalize({**self.prefs,"workspace":candidate,"active_page":"Custom"})
            self.sync_workspace_button()
            try:
                if self.persist_preferences:appearance.save(self.prefs)
            except OSError:pass
        self.place_workspace()
    def place_workspace(self):
        if not hasattr(self,"workspace_widgets"):return
        w,h=self.body.winfo_width(),self.body.winfo_height()
        if w<10 or h<10:return
        rects=settings_model.workspace_rectangles(self.prefs,w,h)
        if self.map_focus:
            rects={"explorer":None,"telemetry":None,"graph":None,"map":(0,0,w,h)}
        for key,pane in self.workspace_widgets.items():
            rect=rects[key]
            if rect:pane.place(x=rect[0],y=rect[1],width=rect[2],height=rect[3])
            else:pane.place_forget()
        self.divider.arrange(rects)
        if not self.panel_drag:self.page_label.config(text="")
        if self.log_viewer and self.log_viewer.visible:self.log_viewer.win.lift()
    def toggle_map_focus(self):
        if not self.can_switch_workspace() or self.prefs["active_page"]=="Logging":return
        self.map_focus=not self.map_focus
        self.focus_button.config(text="Restore  F11" if self.map_focus else "Focus  F11",bg=ACCENT if self.map_focus else CARD)
        self.place_workspace();self.draw_map();self.canvas.focus_set()
    def resize_explorer(self,event):
        self.info.config(wraplength=max(90,event.width-24))
        scale=float(self.root.tk.call("tk","scaling"))/(96/72)
        self.nav.configure(displaycolumns=("format",) if event.width>=round(202*scale) else ())
        self.project.config(wraplength=max(85,event.width-20))
        if event.height<604 or event.width<134:
            self.inspector.pack_forget()
        elif not self.inspector.winfo_manager():
            self.inspector.pack(side="bottom",fill="x",padx=10,pady=6,before=self.navbox)
    def can_switch_workspace(self):
        return self.inline is None and not (getattr(getattr(self,"divider",None),"drag",None) or self.panel_drag or self.bench or self.programming or self.update_busy or self.studio)
    def toggle_explorer(self):
        if not self.can_switch_workspace() or not self.prefs["sidebar"]:return
        self.prefs["explorer_collapsed"]=not self.prefs.get("explorer_collapsed",False)
        try:
            if self.persist_preferences:appearance.save(self.prefs)
        except OSError:pass
        self.place_workspace();self.draw_map();self.draw_plot()
    def workspace_available(self,name):
        return name not in ("Fuel","Ignition","Lambda") or bool(self.family_indices(name))
    def tuning_fallback(self):
        return next((n for n in workspace_layout.page_names(self.prefs)
                     if n!="Logging" and self.workspace_available(n)),"Tuning")
    def cycle_workspace(self,direction):
        if self.can_switch_workspace():
            name=workspace_layout.cycle_page(self.prefs,direction,self.workspace_available)
            if name and name!=self.prefs["active_page"]:self.switch_workspace(name)
    def sync_workspace_button(self):
        self.workspace_button.config(text=self.prefs["active_page"]+" ▾")
        if not self.prefs["show_workspace_button"]:self.workspace_button.pack_forget()
        elif not self.workspace_button.winfo_manager():
            self.workspace_button.pack(side="left",padx=3,before=self.focus_button)
    def open_workspace_visibility(self):
        if not self.can_switch_workspace():return
        dialog=WorkspaceVisibility(self)
        titlebar_theme(dialog.win,self.prefs)
        return dialog
    def save_workspace_visibility(self,hidden,show_button):
        prefs=appearance.normalize({**self.prefs,"hidden_workspaces":hidden,"show_workspace_button":show_button})
        current=prefs["active_page"]
        target=current
        if current not in workspace_layout.page_names(prefs):
            target=workspace_layout.cycle_page(prefs,1,self.workspace_available)
            if not target:raise ValueError("Keep a workspace available for this profile.")
        # Commit once before updating controls. Keep the live session, data and selected cells.
        saved=prefs if target==current else workspace_layout.page_preferences(prefs,target)
        if self.persist_preferences:appearance.save(saved)
        self.prefs=prefs
        if target!=current:self.switch_workspace(target,persist=False)
        self.sync_workspace_button()
        self.refresh_layout_menu()
    def switch_workspace(self,name,persist=True):
        if not self.can_switch_workspace():return
        if name in ("Fuel","Ignition","Lambda") and not self.family_indices(name):
            messagebox.showinfo(name,"No mapped tables for this family in the selected profile.",parent=self.root);return
        p=workspace_layout.page_preferences(self.prefs,name)
        if p is None:return
        if self.drag:self.end_map_drag()
        if self.map_focus:self.toggle_map_focus()
        if name=="Logging" and self.prefs["active_page"]!="Logging":
            self.last_tuning_page=self.prefs["active_page"]
            self.return_layout={k:self.prefs[k] for k in ("runtime_collapsed","datalog_collapsed","explorer_collapsed","plot_position","sidebar","telemetry","plot")}
        if name!="Logging":self.last_tuning_page=name
        self.prefs=appearance.normalize(p)
        if name in ("Fuel","Ignition","Lambda"):self.set_view(self.prefs["family_view"])
        elif name!="Logging":self.set_view("2D")
        try:
            if persist and self.persist_preferences:appearance.save(self.prefs)
        except OSError:pass
        self.activate_workspace()
    def back_to_tune(self):
        page=previous=self.last_tuning_page
        if page not in workspace_layout.page_names(self.prefs) or not self.workspace_available(page):page=self.tuning_fallback()
        active,selection,view=self.ws.active,self.ws.sel,self.view
        self.switch_workspace(page)
        if self.prefs["active_page"]!=page:return
        if page==previous and self.return_layout:
            self.prefs=appearance.normalize({**self.prefs,**self.return_layout})
            self.place_workspace()
            if self.persist_preferences:
                try:appearance.save(self.prefs)
                except OSError:pass
        if self.ws.active is active and active is not None:
            self.ws.select(*selection)
            if self.view!=view:self.set_view(view)
            else:self.draw_map()
    def activate_workspace(self):
        name=self.prefs["active_page"]
        self.workspace_button.config(text=name+" ▾")
        self.focus_button.config(state="disabled" if name=="Logging" else "normal")
        if name=="Logging":
            if self.log_viewer:self.log_viewer.show()
            else:self.log_viewer=LogViewer(self)
            return
        if self.log_viewer:self.log_viewer.hide()
        if name in ("Fuel","Ignition","Lambda"):
            options=self.family_indices(name)
            if not options:
                self.switch_workspace(self.tuning_fallback());return
            if options:
                preferred=self.family_choices.get(name)
                idx=next((i for i in options if self.ws.maps[i].id==preferred),None)
                if idx is None:idx=next((i for i in options if "low" in self.ws.maps[i].name.lower()),options[0])
                self.choose_map_index(idx)
        self.place_workspace();self.draw_map();self.draw_plot()
        self.canvas.focus_set()
    def family_indices(self,name):
        return [i for i,m in enumerate(self.ws.maps) if m.id.startswith(("fuel","pw") if name=="Fuel" else ("ign",) if name=="Ignition" else ("lambda",))]
    def family_menu(self):
        name=self.prefs["active_page"]
        if name not in ("Fuel","Ignition","Lambda"):
            m=self.ws.active
            if not m:return
            name="Fuel" if m.id.startswith(("fuel","pw")) else "Ignition" if m.id.startswith("ign") else "Lambda"
        menu=self._menu(self.cam_button)
        for i in self.family_indices(name):menu.add_command(label=self.ws.maps[i].name,command=lambda i=i:self.choose_map_index(i))
        menu.tk_popup(self.cam_button.winfo_rootx(),self.cam_button.winfo_rooty()+self.cam_button.winfo_height())
    def workspace_dropdown(self):
        menu=self._menu(self.workspace_button)
        names=workspace_layout.page_names(self.prefs)
        for name in dict.fromkeys(("Fuel","Ignition","Lambda","Logging",*names)):
            if name in names:menu.add_command(label=name,command=lambda n=name:self.switch_workspace(n))
        menu.tk_popup(self.workspace_button.winfo_rootx(),self.workspace_button.winfo_rooty()+self.workspace_button.winfo_height())
    def toggle_panel(self,key):
        if not self.can_switch_workspace():return
        flag={"telemetry":"runtime_collapsed","graph":"datalog_collapsed"}[key]
        self.prefs[flag]=not self.prefs[flag]
        if self.persist_preferences:appearance.save(self.prefs)
        self.place_workspace();self.draw_map();self.draw_plot()
    def active_runtime_tab(self):
        return self.prefs["runtime_tabs"][self.prefs["runtime_tab"]]
    def runtime_signals(self):
        if self.prefs["runtime_style"]=="Custom":return [METRIC_BY_KEY[w["key"]] for w in self.active_runtime_tab()["widgets"]]
        return [m for m in METRICS if m[0] in self.prefs["telemetry_signals"]]
    def runtime_tab_menu(self):
        menu=self._menu(self.root)
        for i,tab in enumerate(self.prefs["runtime_tabs"]):
            menu.add_command(label=("●  " if i==self.prefs["runtime_tab"] else "")+tab["name"],command=lambda i=i:self.select_runtime_tab(i))
        menu.add_separator();menu.add_command(label="Runtime designer…",command=self.open_runtime_designer)
        menu.tk_popup(self.runtime_tab_btn.winfo_rootx(),self.runtime_tab_btn.winfo_rooty()+self.runtime_tab_btn.winfo_height())
    def open_runtime_designer(self,key=None):RuntimeDesigner(self,key)
    def runtime_menu(self,e=None):
        menu=self._menu(self.root)
        if self.prefs["runtime_style"]=="Custom" and e and e.widget==self.runtime_board.canvas:
            c=self.runtime_board.canvas;x,y=c.canvasx(e.x),c.canvasy(e.y)
            key=next((k for k,(a,b,w,h) in self.runtime_board.rects.items() if a<=x<a+w and b<=y<b+h),None)
            if key:menu.add_command(label="Customize this widget…",command=lambda k=key:self.open_runtime_designer(k))
        menu.add_command(label="Runtime designer…",command=self.open_runtime_designer)
        if self.prefs["runtime_style"]!="Custom":menu.add_command(label="Select runtime values…",command=self.runtime_select)
        for style in RuntimeBoard.STYLES:
            menu.add_command(label=("●  " if self.prefs["runtime_style"]==style else "")+style,command=lambda style=style:self.configure_runtime(self.prefs["telemetry_signals"],style))
        menu.add_separator();menu.add_command(label="Collapse panel",command=lambda:self.toggle_panel("telemetry"))
        if e:menu.tk_popup(e.x_root,e.y_root)
        else:menu.tk_popup(self.root.winfo_pointerx(),self.root.winfo_pointery())
    def refresh_runtime_board(self):
        custom=self.prefs["runtime_style"]=="Custom"
        if custom:
            if not self.runtime_tab_btn.winfo_manager():self.runtime_tab_btn.pack(side="left",padx=5)
            self.runtime_tab_btn.config(text=self.active_runtime_tab()["name"]+" ▾")
        else:self.runtime_tab_btn.pack_forget()
        self.runtime_board.configure_signals(self.runtime_signals(),self.prefs["runtime_style"],self.active_runtime_tab()["widgets"])
        self.metric=self.runtime_board.views;self.update_metrics(self.data)
    def save_display_preferences(self):
        if self.persist_preferences:
            try:appearance.save(self.prefs)
            except OSError as e:messagebox.showerror("Display settings",f"Applied for this session only: {e}",parent=self.root)
    def configure_runtime(self,keys,style):
        self.prefs=appearance.normalize({**self.prefs,"telemetry_signals":keys,"runtime_style":style})
        self.save_display_preferences();self.refresh_runtime_board()
    def configure_runtime_tabs(self,tabs,active=0):
        self.prefs=appearance.normalize({**self.prefs,"runtime_tabs":tabs,"runtime_tab":active,"runtime_style":"Custom"})
        self.save_display_preferences();self.refresh_runtime_board()
    def select_runtime_tab(self,index):
        self.prefs=appearance.normalize({**self.prefs,"runtime_tab":index,"runtime_style":"Custom"})
        self.save_display_preferences();self.refresh_runtime_board()
    def runtime_select(self):
        d=Designer(self,"Runtime · Channels","780x680")
        title=d.frame(d.win);title.pack(fill="x",padx=12,pady=10)
        d.label(title,"Runtime channels",17).pack(anchor="w")
        d.label(title,"Search the catalog. Honda REF fields are unverified until compared on the exact ECU.",9,d.muted).pack(anchor="w")
        def apply():
            keys=picker.selected()
            if not keys:return d.warning("Choose at least one channel.")
            self.configure_runtime(keys,self.prefs["runtime_style"]);d.win.destroy()
        d.footer(apply)
        body=d.frame(d.win);body.pack(fill="both",expand=True,padx=12)
        picker=ChannelPicker(d,body,[m[0] for m in METRICS],self.prefs["telemetry_signals"])
    def open_map_menu(self):
        menu=tk.Menu(self.root,tearoff=False,bg=PANEL,fg=FG,activebackground=ACCENT,activeforeground="#ffffff")
        menu.add_command(label="Show calibration explorer" if self.prefs.get("explorer_collapsed") else "Hide calibration explorer",command=self.toggle_explorer,state="normal" if self.prefs["sidebar"] else "disabled")
        menu.add_separator()
        options=self.family_indices(self.prefs["active_page"]) if self.prefs["active_page"] in ("Fuel","Ignition","Lambda") else range(len(self.ws.maps))
        for i in options:menu.add_command(label=self.ws.maps[i].name,command=lambda i=i:self.choose_map_index(i))
        menu.tk_popup(self.root.winfo_pointerx(),self.root.winfo_pointery())
    def choose_map_index(self,i):
        if not 0<=i<len(self.ws.maps):return
        m=self.ws.maps[i]
        family="Fuel" if m.id.startswith(("fuel","pw")) else "Ignition" if m.id.startswith("ign") else "Lambda"
        self.family_choices[family]=m.id
        if self.prefs["active_page"] in ("Fuel","Ignition","Lambda") and self.prefs["active_page"]!=family:
            # These three pages have the same layout. Retain collapsed panels and the active view.
            self.prefs["active_page"]=self.last_tuning_page=family
            self.workspace_button.config(text=family+" ▾")
            if self.persist_preferences:
                try:appearance.save(self.prefs)
                except OSError:pass
        self.cancel_inline();self.ws.choose(i)
        self.step.set(str(10**(-m.dp)) if m.dp else "1")
        if not self.nav.exists(f"m{i}"):self.finder.query.set("")
        self.canvas.xview_moveto(0);self.canvas.yview_moveto(0);self.nav.selection_set(f"m{i}");self.nav.see(f"m{i}");self.draw_map()
    def _menu(self,parent,**kwargs):
        return tk.Menu(parent,tearoff=False,bg=PANEL,fg=FG,activebackground=ACCENT,activeforeground="#ffffff",
                       disabledforeground=MUTED,font=font_spec(max(9,10+FONT_DELTA)),borderwidth=1,**kwargs)
    def _make_menus(self,strip):
        # Menubutton owns the native dropdown; it never occupies a workspace row.
        # Native menu bindings handle mouse/keyboard navigation, outside-click and Escape.
        all_actions={
            "File":[("demo_btn","Demo profile",self.choose_demo,""),("open_btn","Open BIN",self.open_bin,"Ctrl+O"),("save_btn","Save BIN",self.save_bin,"Ctrl+S"),("save_as_btn","Save As",lambda:self.save_bin(True),"Ctrl+Shift+S")],
            "Edit":[("find_map","Find map",self.focus_search,"Ctrl+F"),("edit_set","Set value",lambda:self.edit("set"),""),("edit_interp","Interpolate",self.interpolate,"I"),("edit_undo","Undo",self.keyboard_undo,"Ctrl+Z"),("edit_all","Select all cells",self.select_all_cells,"Ctrl+A"),("edit_copy","Copy",self.copy_cells,"Ctrl+C"),("edit_paste","Paste",self.paste_cells,"Ctrl+V"),("map_tools","Map tools",self.toggle_map_tools,""),("edit_axes","Edit demo axes",lambda:open_axes(self),"")],
            "ECU":[("can_parameters","Honda Auto Scan / Channels",self.open_can_parameters,""),("program_btn","ECU Programming",self.open_programming,""),("bench_btn","RAM Bench",self.open_bench,"")],
            "Datalog":[("mixture_analysis","Mixture / Knock / Dyno",self.open_studio,""),("log_analysis","Log Analysis",self.open_log_viewer,""),("ribbon_pause","Pause / Resume",self.pause_plot,"P"),("ribbon_signals","Signals",self.choose_signals,""),("ribbon_log","Export CSV",self.export_log,"")],
            "Tools":[("engineering_studio","Engineering Studio",self.open_studio,""),("ribbon_audit","Edit audit",self.export_audit,""),("program_alt","Firmware / SUM8",self.open_programming,""),("bind_axis","Bind / export BIN axes…",lambda:open_axes(self,True),""),("ribbon_map","Export map CSV",self.export_map,"")],
            "Settings":[("appearance_btn","Appearance",self.open_settings,""),("workspace_visibility","Workspaces…",self.open_workspace_visibility,""),("layout_menu","Layout",None,""),("update_btn","Updates",self.open_update_settings,"")],
        }
        self.tabs={};self.menus={};self.menu_entries={}
        self.layout_var=tk.StringVar(master=self.root,value=self.prefs["active_page"])
        for name,actions in all_actions.items():
            mb=tk.Menubutton(strip,text=name,bg=PANEL,fg=FG,activebackground=CARD,activeforeground=ACCENT,
                             font=font_spec(max(10,12+FONT_DELTA)),relief="flat",bd=0,highlightthickness=1,
                             highlightbackground=PANEL,highlightcolor=ACCENT,padx=6 if FlatButton.compact else 8,pady=4 if FlatButton.compact else 7,takefocus=True,indicatoron=False)
            menu=self._menu(mb,postcommand=self.refresh_menu_states);mb.configure(menu=menu)
            mb.pack(side="left",padx=(1,0))
            self.tabs[name]=mb;self.menus[name]=menu
            for action,title,fn,shortcut in actions:
                if action=="layout_menu":
                    self.layout_menu=self._menu(menu,postcommand=self.refresh_layout_menu)
                    menu.add_cascade(label=title,menu=self.layout_menu)
                    self.refresh_layout_menu()
                else:
                    menu.add_command(label=title,command=fn,accelerator=shortcut)
                self.menu_entries[action]=(menu,menu.index("end"))
    def refresh_layout_menu(self):
        menu=self.layout_menu;menu.delete(0,"end")
        self.layout_var.set(self.prefs["active_page"])
        enabled=self.can_switch_workspace()
        for name in workspace_layout.page_names(self.prefs):
            menu.add_radiobutton(label=name,variable=self.layout_var,value=name,command=lambda n=name:self.switch_workspace(n),
                                 state="normal" if enabled else "disabled")
        menu.add_separator()
        menu.add_command(label="Show calibration explorer" if self.prefs.get("explorer_collapsed") else "Hide calibration explorer",
                         command=self.toggle_explorer,state="normal" if enabled and self.prefs["sidebar"] else "disabled")
        for key,title,flag in (("telemetry","Runtime","runtime_collapsed"),("graph","Datalog","datalog_collapsed")):
            menu.add_command(label=("Show " if self.prefs[flag] else "Collapse ")+title,command=lambda key=key:self.toggle_panel(key),state="normal" if enabled else "disabled")
        menu.add_command(label="Workspace editor…",command=self.open_workspace_editor,
                         state="normal" if self.update_idle() and not self.update_busy else "disabled")
    def refresh_menu_states(self):
        busy=self.phase in ("connecting","live","stopping") or bool(self.bench) or bool(self.programming) or bool(self.studio)
        for name,(menu,index) in self.menu_entries.items():
            enable=not busy and not self.update_busy
            if name in ("layout_menu","workspace_visibility"):enable=self.can_switch_workspace()
            if name=="find_map":enable=self.can_switch_workspace() and self.prefs["active_page"]!="Logging"
            if name in ("log_analysis","can_parameters"):enable=not self.bench and not self.programming and not self.update_busy
            if name in ("save_btn","save_as_btn"):enable=enable and self.ws.raw is not None
            if name.startswith("edit_"):enable=self.can_edit()
            if name in ("edit_all","edit_copy"):enable=self.table_visible()
            if name.startswith("ribbon_") and name not in ("ribbon_audit","ribbon_map"):enable=not self.bench and not self.programming and not self.update_busy
            menu.entryconfigure(index,state="normal" if enable else "disabled")
    def choose_demo(self):
        if self.phase in ("connecting","live","stopping") or self.bench or self.programming:return
        win=tk.Toplevel(self.root);win.title("Demo workspace");win.configure(bg=BG);win.transient(self.root);win.grab_set()
        label(win,"Choose simulation profile",16,ACCENT,BG).pack(anchor="w",padx=18,pady=12)
        for title,profile in (("Stock Honda · Fuel 8-bit","Stock Honda"),("RNA Y330 · Direct PW 16-bit / 20×20","RNA-Y330 SD PW"),("RB7 Z530 · Direct PW 16-bit / 20×20","RB7-Z530 SD PW")):
            button(win,title,lambda p=profile:(win.destroy(),self.reset_demo(p))).pack(fill="x",padx=18,pady=5)
        label(win,"SD maps use locked archive axes and blank tables. No firmware write.",9,MUTED,BG,wraplength=380).pack(padx=18,pady=12)
    def refresh_workspace(self):
        self.project.config(text=self.ws.name)
        self.finder.query.set("")
        self.draw_map()
    def filter_maps(self):
        self.nav.delete(*self.nav.get_children())
        groups={}
        for i,m in enumerate(self.ws.maps):
            if not match_map(m,self.finder.query.get()):continue
            group=map_group(m)
            if group not in groups:
                groups[group]="group"+str(len(groups));self.nav.insert("","end",iid=groups[group],text=group,open=True,tags=("group",))
            changed=any(a!=b for a,b in zip(m.cells,m.original))
            name=m.name.replace("Fuel · ","").replace("Ignition · ","").replace("Direct PW · ","").replace("Lambda target ","Target ")
            self.nav.insert(groups[group],"end",iid=f"m{i}",text=("• " if changed else "")+name,values=(m.bits.replace(" BE",""),))
        if self.nav.exists(f"m{self.ws.index}"):
            self.nav.selection_set(f"m{self.ws.index}");self.nav.see(f"m{self.ws.index}")
        if not groups:self.nav.insert("","end",iid="empty",text="No maps found")
    def choose_match(self):
        ids=[i for i in range(len(self.ws.maps)) if self.nav.exists(f"m{i}")]
        if ids:
            self.choose_map_index(ids[0])
            self.canvas.focus_set()
        else:self.root.bell()
        return "break"
    def clear_map_search(self):
        self.finder.query.set("");self.canvas.focus_set();return "break"
    def focus_search(self):
        if not self.can_switch_workspace() or self.prefs["active_page"]=="Logging":return
        if self.map_focus:self.toggle_map_focus()
        if self.prefs.get("explorer_collapsed"):self.toggle_explorer()
        if not self.prefs["sidebar"] or (self.prefs["workspace"] and not self.prefs["workspace"]["explorer"]):self.open_map_menu();return
        self.finder.entry.focus_set();self.finder.entry.select_range(0,"end")
    def select_map(self,event=None):
        selected=self.nav.selection()
        if selected and selected[0].startswith("m"):
            i=int(selected[0][1:])
            if i!=self.ws.index:
                self.choose_map_index(i)
    def show_map_tools(self,visible):
        self.map_tools_visible=bool(visible)
        if visible:
            self.editbar.pack(fill="x",padx=8,pady=(2,3))
            self.selection.pack(anchor="w",padx=10,pady=(0,5))
        else:
            self.editbar.pack_forget();self.selection.pack_forget()
    def toggle_map_tools(self):
        self.show_map_tools(not self.map_tools_visible)
    def map_context(self,e):
        self.cancel_inline()
        menu=tk.Menu(self.root,tearoff=False,bg=PANEL,fg=FG,activebackground=ACCENT,activeforeground="#ffffff")
        menu.add_command(label="Hide map tools" if self.map_tools_visible else "Show map tools",command=self.toggle_map_tools)
        menu.add_command(label="View 3D" if self.view=="2D" else "View 2D",command=lambda:self.set_view("3D" if self.view=="2D" else "2D"))
        menu.add_command(label="Stack 2D + 3D",command=lambda:self.set_view("Stack"))
        menu.add_command(label="Split 2D + 3D",command=lambda:self.set_view("Split"))
        if self.view in ("3D","Split","Stack"):menu.add_command(label="Reset 3D angle",command=self.reset_surface)
        menu.add_separator()
        for name,fn in (("Select all   Ctrl+A",self.select_all_cells),("Copy   Ctrl+C",self.copy_cells)):
            menu.add_command(label=name,command=fn,state="normal" if self.table_visible() else "disabled")
        for name,fn in (("Paste   Ctrl+V",self.paste_cells),("Interpolate  I",self.interpolate),("Undo  Ctrl+Z",self.keyboard_undo)):
            menu.add_command(label=name,command=fn,state="normal" if self.can_edit() else "disabled")
        menu.add_command(label="Edit demo axes",command=lambda:open_axes(self),state="normal" if self.can_edit() else "disabled")
        menu.add_command(label="Export map CSV",command=self.export_map,state="normal" if self.ws.active else "disabled")
        try:menu.tk_popup(e.x_root,e.y_root)
        finally:menu.grab_release()
        return "break"
    def set_view(self,v):
        if v not in ("2D","3D","Split","Stack"):return
        self.stop_edge_scroll();self.cancel_inline();self.view=v;self.surface_drag=None;self.drag=None
        for name,b in self.view_buttons.items():b.config(bg=ACCENT if name==v else CARD,fg="#ffffff" if name==v else FG)
        if self.prefs["active_page"] in ("Fuel","Ignition","Lambda"):
            self.prefs["family_view"]=v
            if self.persist_preferences:
                try:appearance.save(self.prefs)
                except OSError:pass
        self.layout_map_view()
        self.canvas.xview_moveto(0);self.canvas.yview_moveto(0);self.draw_map()
    def layout_map_view(self):
        v=self.view;b=self.canvasbox
        self.canvas.config(cursor="fleur" if v=="3D" else "crosshair")
        if v=="3D":self.xscroll.grid_remove();self.yscroll.grid_remove()
        else:self.xscroll.grid();self.yscroll.grid()
        self.preview.grid_remove()
        b.columnconfigure(2,weight=0,minsize=0)
        b.rowconfigure(0,weight=0 if v=="Stack" else 1)
        b.rowconfigure(2,weight=1 if v=="Stack" else 0)
        if v=="Stack":
            self.preview.grid(row=2,column=0,columnspan=2,sticky="nsew",padx=0,pady=(5,0))
            self.resize_stack()
        elif v=="Split":
            self.preview.grid(row=0,column=2,columnspan=1,sticky="nsew",padx=(6,0),pady=0)
            b.columnconfigure(2,weight=1,minsize=220)
    def resize_stack(self):
        if self.view!="Stack":return
        m=self.ws.active
        natural=round(self.map_geom[1]+m.rows*self.map_geom[3]+5) if m and self.map_geom else 245
        h=stacked_table_height(natural,self.canvasbox.winfo_height())
        if self.canvas.winfo_pixels(self.canvas.cget("height"))!=h:self.canvas.configure(height=h)
    def cell_zoom_menu(self):
        menu=tk.Menu(self.root,tearoff=False,bg=PANEL,fg=FG)
        for zoom in (75,100,125,150):
            menu.add_command(label=f"{zoom}%"+(" (default)" if zoom==100 else ""),command=lambda z=zoom:self.set_cell_zoom(z))
        menu.tk_popup(self.cell_zoom_btn.winfo_rootx(),self.cell_zoom_btn.winfo_rooty()+self.cell_zoom_btn.winfo_height())
    def set_cell_zoom(self,zoom):
        self.prefs["cell_zoom"]=zoom;self.cell_zoom_btn.config(text=f"Cells {zoom}% ▾")
        self.draw_map()
        if self.persist_preferences:
            try:appearance.save(self.prefs)
            except OSError:pass
    def draw_preview(self):
        if self.view not in ("Split","Stack") or not self.ws.active or self.preview.winfo_width()<80:return
        c=self.preview;m=self.ws.active;w,h=c.winfo_width(),c.winfo_height()
        if h<70:return
        c.delete("all");vs=[v for v in m.cells if v is not None];lo=min(vs,default=0);hi=max(vs,default=1)
        self.draw_surface(c,m,w,h,lo,hi,compact=True)
    def drag_preview(self,e):
        if self.preview_drag:
            x,y,yaw,elevation=self.preview_drag;self.surface_yaw=yaw+(e.x-x)*.6;self.surface_elevation=max(12,min(75,elevation+(e.y-y)*.4));self.draw_preview()
    def zoom_preview(self,steps):
        self.surface_zoom=max(.65,min(1.8,self.surface_zoom*1.12**steps));self.draw_preview();return "break"
    def reset_surface(self):
        self.surface_yaw=36.;self.surface_elevation=32.;self.surface_zoom=1.;self.draw_map()
    def map_wheel(self,e,direction=None):
        steps=direction if direction is not None else e.delta/120
        if self.view=="3D":
            self.surface_zoom=max(.65,min(1.8,self.surface_zoom*1.12**steps));self.draw_map()
        else:self.canvas.yview_scroll(-int(steps),"units")
        return "break"
    def end_map_drag(self,e=None):
        self.stop_edge_scroll()
        self.flush_selection()
        self.drag=None;self.surface_drag=None

    def move_point(self,c,selection):
        point=c.surface_points.get(selection[2:])
        for marker,radius in zip(c.surface_marker,(6,5)):
            if point:
                x,y,_=point
                c.coords(marker,x-radius,y-radius,x+radius,y+radius)
            c.itemconfigure(marker,state="normal" if point else "hidden")

    def selection_changed(self,selection,dragging=False):
        if self.inline:self.cancel_inline()
        if self.ws.sel==selection and getattr(self,"painted_selection",None)==selection:return
        self.ws.select(*selection)
        if dragging:
            # Coalesce motion events but keep the model current for editing.
            if getattr(self,"selection_job",None) is None:
                self.selection_job=self.canvas.after_idle(self.flush_selection)
        else:self.flush_selection()

    def flush_selection(self):
        job=getattr(self,"selection_job",None)
        if job is not None:
            self.canvas.after_cancel(job)
            self.selection_job=None
        if not self.map_geom or self.view=="3D" or self.ws.active is not getattr(self,"grid_map",None):return
        if self.painted_selection==self.ws.sel:return
        self.paint_selection()
        if self.view in ("Stack","Split") and getattr(self.preview,"surface_map",None) is self.ws.active:
            self.move_point(self.preview,self.ws.sel)

    def paint_selection(self):
        a,b,r,k=self.ws.sel
        m=self.ws.active
        left,top,w,h=self.map_geom
        x=left+min(b,k)*w;y=top+min(a,r)*h
        u=left+(max(b,k)+1)*w;v=top+(max(a,r)+1)*h
        c=self.canvas
        c.coords(self.col_fill,x,0,u,top)
        c.coords(self.row_fill,0,y,left,v)
        c.coords(self.range_edge,x+1,y+1,u-1,v-1)
        ex=left+(k+1)*w;ey=top+(r+1)*h
        c.coords(self.range_handle,ex-5,ey-5,ex,ey)
        self.painted_selection=self.ws.sel
        self.inspector.show(m,self.ws.sel,self.ws.sha is not None)
        count=(abs(a-r)+1)*(abs(b-k)+1)
        i=r*m.cols+k
        self.selection.config(text=f"{count} selected  ·  {self.change_count} changed  ·  Original {fmt(m.original[i],m.dp)} → {fmt(m.cells[i],m.dp)}  ·  {'Demo only' if self.ws.sha is None else 'Read-only source'}")

    def draw_surface(self,c,m,w,h,lo,hi,compact=False):
        c.configure(scrollregion=(0,0,w,h));c.xview_moveto(0);c.yview_moveto(0)
        surface=project_surface(m.cells,m.rows,m.cols,w,h,self.surface_yaw,self.surface_elevation,self.surface_zoom,m.x if self.ws.sha is None else None,m.y if self.ws.sha is None else None)
        for points in surface["grid"]:c.create_line(*points,fill=LINE)
        for points,value in surface["faces"]:
            tone=hex_color((value-lo)/(hi-lo)) if hi>lo else hex_color(.5)
            c.create_polygon(*points,fill=tone,outline=PANEL,width=1,tags="surface")
        for points in surface["axes"]:c.create_line(*points,fill=MUTED,width=1)
        names=("RPM","MAP (kPa)") if self.ws.sha is None else ("Column","Row")
        for axis,point in enumerate(surface["labels"]):
            c.create_text(*point,text=names[axis],fill=FG,font=font_spec(9),anchor="center")
        c.surface_map=m
        c.surface_points=surface["points"] if surface["faces"] else {}
        c.surface_marker=(c.create_oval(0,0,0,0,fill=ACCENT,outline="#172032",width=3,tags="selected_point"),
                          c.create_oval(0,0,0,0,outline="#ffffff",width=2,tags="selected_point"))
        self.move_point(c,self.ws.sel)
        if w>=540 and h>=140 and lo!=hi:
            c.create_text(14,16,text="3D surface",anchor="w",fill=FG,font=font_spec(11))
            c.create_text(14,42,text=fmt(lo,m.dp),anchor="w",fill=MUTED,font=table_spec(10))
            ramp(c,63,40,93,hex_color)
            c.create_text(167,42,text=fmt(hi,m.dp)+" "+m.unit,anchor="w",fill=MUTED,font=table_spec(10))
        else:c.create_text(10,8,text=f"Min {fmt(lo,m.dp)}  /  Max {fmt(hi,m.dp)}  ·  {m.unit}",anchor="nw",fill=MUTED,font=font_spec(9))
        c.create_text(w-10,26 if compact else 8,text="Drag · Zoom" if compact else "Drag · Zoom · Double-click reset",anchor="ne",fill=MUTED,font=font_spec(9))
        if not surface["faces"]:c.create_text(w/2,h/2,text="No valid surface values",fill=MUTED,font=font_spec(11))

    def redraw_after_resize(self):
        if self.view=="3D" or not self.ws.active:self.draw_map()
        elif self.view in ("Stack","Split"):self.draw_preview()
        self.mark_plot()

    def canvas_resized(self,e):
        size=(e.width,e.height)
        if size!=self._canvas_size:
            self._canvas_size=size
            if not self.divider.drag:self.draw_map()
    def draw_map(self):
        if not hasattr(self,"canvas"):return
        self.cancel_inline();c=self.canvas;c.delete("all");m=self.ws.active
        w=max(1,c.winfo_width());h=max(1,c.winfo_height());self.last_cursor=None
        self.map_geom=None
        self.grid_map=m
        self.painted_selection=None
        if not m or self.view=="3D":self.inspector.show(m,self.ws.sel,self.ws.sha is not None)
        if m is None:
            self.preview.delete("all")
            c.configure(scrollregion=(0,0,w,h));self.map_title.config(text="RB7 Z530")
            self.map_size.config(text="No map")
            self.map_sub.config(text="Exact stock file recognized · maps not independently validated")
            c.create_text(w/2,h/2,text="RAM Bench profile available\nNo guessed calibration map displayed",fill=MUTED,font=font_spec(13),justify="center",width=max(100,w-20))
            self.info.config(text="Stock BIN · read-only\nRAM mapping unverified")
            self.selection.config(text="No map selected");self.refresh_controls();return
        self.map_title.config(text=m.name)
        name=m.name.split(" · ")[-1];self.cam_button.config(text=name+" ▾" if len(name)<16 else "Table ▾")
        self.map_size.config(text=f"{m.cols} × {m.rows} · {m.bits}")
        self.map_sub.config(text=f"{m.cols*m.rows} cells  ·  {m.unit}   /   {'DEMO — axes / scaling not validated' if self.ws.sha is None else 'READ ONLY — axes unverified'}")
        self.info.config(text=(f"Offset  0x{m.offset:X}\n" if m.offset is not None else "")+"No calibration transferred")
        values=[v for v in m.cells if v is not None];lo=min(values,default=0);hi=max(values,default=1)
        def tint(v):return CARD if v is None or lo==hi else hex_color((v-lo)/(hi-lo))
        if self.view=="3D":
            c.configure(scrollregion=(0,0,w,h));c.xview_moveto(0);c.yview_moveto(0)
            self.draw_surface(c,m,w,h,lo,hi)
        else:
            zoom=self.prefs["cell_zoom"];cell_font=self.map_font
            size=max(7,round(self.prefs["cell_font"]*zoom/100))
            if int(cell_font.cget("size"))!=size:cell_font.configure(size=size)
            scale=float(self.root.tk.call("tk","scaling"))/(96/72)
            xlabels=[str(m.x[k] if self.ws.sha is None else k+1) for k in range(m.cols)]
            ylabels=[str(m.y[r] if self.ws.sha is None else r+1) for r in range(m.rows)]
            left,top,cw,ch=compact_table_geometry(scale,zoom,max(cell_font.measure(fmt(min(values,default=0),m.dp)),cell_font.measure(fmt(max(values,default=0),m.dp))),max(map(self.axis_font.measure,xlabels)),max([self.axis_font.measure("RPM →"),*map(self.axis_font.measure,ylabels)]),cell_font.metrics("linespace"),self.axis_font.metrics("linespace"))
            if self.map_focus:
                cw=max(cw,(w-left-8)//m.cols)
                capacity=self.canvasbox.winfo_height()*.56 if self.view=="Stack" else h
                ch=max(ch,min(round(52*scale),int((capacity-top-7)//m.rows)))
            c.configure(scrollregion=(0,0,left+m.cols*cw+7,top+m.rows*ch+5))
            self.map_geom=(left,top,cw,ch)
            self.resize_stack()
            c.create_rectangle(0,0,left+m.cols*cw,top,fill=CARD,outline=LINE)
            c.create_text(left/2,top/2,text="RPM →" if self.ws.sha is None else "INDEX",fill=MUTED,font=font_spec(8))
            c.create_rectangle(0,top,left,top+m.rows*ch,fill=CARD,outline=LINE)
            fill=blend_color(CARD,ACCENT,.58)
            self.col_fill=c.create_rectangle(0,0,0,0,fill=fill,outline=LINE,tags="axis_selection")
            self.row_fill=c.create_rectangle(0,0,0,0,fill=fill,outline=LINE,tags="axis_selection")
            for k in range(m.cols):
                c.create_text(left+(k+.5)*cw,top/2,text=xlabels[k],fill=FG,font=self.axis_font)
            for r in range(m.rows):
                c.create_text(left*.5,top+(r+.5)*ch,text=str(m.y[r] if self.ws.sha is None else r+1),fill=FG,font=self.axis_font)
                for k in range(m.cols):
                    i=r*m.cols+k;v=m.cells[i];x=left+k*cw;y=top+r*ch
                    c.create_rectangle(x,y,x+cw,y+ch,fill=tint(v),outline=LINE if lo==hi or v is None else PANEL,width=1,tags=("map",))
                    if m.cells[i]!=m.original[i]:c.create_oval(x+3,y+3,x+8,y+8,fill="#151d24",outline="")
                    c.create_text(x+cw/2,y+ch/2,text=fmt(v,m.dp),fill=FG if lo==hi or v is None else "#152028",font=cell_font)
            self.range_edge=c.create_rectangle(0,0,0,0,outline=ACCENT,width=3,tags="range")
            self.range_handle=c.create_rectangle(0,0,0,0,outline="",fill=ACCENT,tags="range")
            self.change_count=len(self.ws.changes())
            self.paint_selection()
        try:self.nav.item(f"m{self.ws.index}",text=("• " if any(a!=b for a,b in zip(m.cells,m.original)) else "")+m.name.replace("Fuel · ","").replace("Ignition · ","").replace("Direct PW · ","").replace("Lambda target ","Target "))
        except tk.TclError:pass
        self.update_map_cursor()
        if self.view in ("Split","Stack"):self.draw_preview()
        self.refresh_controls()
    def cell_at(self,x,y):
        if not self.map_geom:return None
        a,b,cw,ch=self.map_geom;r=int((self.canvas.canvasy(y)-b)//ch);k=int((self.canvas.canvasx(x)-a)//cw)
        return (r,k) if self.ws.active and 0<=r<self.ws.active.rows and 0<=k<self.ws.active.cols else None
    def table_visible(self):
        return bool(self.ws.active and self.map_geom and self.view in ("2D","Stack","Split")
                    and not self.studio and not (self.log_viewer and self.log_viewer.visible))

    def select_all_cells(self,e=None):
        if self.table_visible() and not self.inline:
            self.end_map_drag()
            m=self.ws.active
            self.selection_changed((0,0,m.rows-1,m.cols-1))
            self.canvas.focus_set()
        return "break"

    def stop_edge_scroll(self):
        job=getattr(self,"edge_job",None)
        if job is not None:self.canvas.after_cancel(job)
        self.edge_job=None

    def drag_to_edge(self,scroll=False):
        """Follow a held pointer even when the OS sends no more motion events."""
        if not self.drag or not self.table_visible() or self.ws.active is not self.drag_map:
            self.stop_edge_scroll()
            return
        c=self.canvas;m=self.ws.active
        left,top,cw,ch=self.map_geom
        x,y=self.edge_pointer
        w,h=c.winfo_width(),c.winfo_height()
        if w<=1 or h<=1:return
        def step(pos,span,cell,offset,total):
            # The header scrolls with the data. Stop exactly at the scrollregion.
            band=min(18,max(6,cell//2),span//4)
            delta=pos-band if pos<band else pos-span+band+1 if pos>=span-band else 0
            if not delta:return offset
            speed=min(1.5,.3+abs(delta)/50)
            pixels=max(1,round(speed*cell))
            return max(0,min(max(0,total-span),offset+(pixels if delta>0 else -pixels)))
        width=left+m.cols*cw+7;height=top+m.rows*ch+5
        ox,oy=round(c.canvasx(0)),round(c.canvasy(0))
        nx,ny=step(x,w,cw,ox,width),step(y,h,ch,oy,height)
        if scroll:
            if nx!=ox:c.xview_moveto(nx/width)
            if ny!=oy:c.yview_moveto(ny/height)
        col=int((c.canvasx(max(0,min(w-1,x)))-left)//cw)
        row=int((c.canvasy(max(0,min(h-1,y)))-top)//ch)
        self.selection_changed((*self.drag,max(0,min(m.rows-1,row)),max(0,min(m.cols-1,col))),True)
        if (nx,ny)!=(ox,oy):
            if getattr(self,"edge_job",None) is None:
                self.edge_job=c.after(30 if scroll else 70,self.advance_edge_scroll)
        else:self.stop_edge_scroll()

    def advance_edge_scroll(self):
        self.edge_job=None
        self.drag_to_edge(True)

    def select_cell(self,e):
        self.stop_edge_scroll()
        if self.view=="3D":self.canvas.focus_set();self.surface_drag=(e.x,e.y,self.surface_yaw,self.surface_elevation);return "break"
        cell=self.cell_at(e.x,e.y)
        if cell is None:return
        self.canvas.focus_set();self.drag=cell;self.drag_map=self.ws.active
        if e.state&1:self.drag=self.ws.sel[:2]
        self.selection_changed((*self.drag,*cell))
    def drag_cell(self,e):
        if self.view=="3D":
            if self.surface_drag:
                x,y,yaw,elev=self.surface_drag;self.surface_yaw=(yaw+(e.x-x)*.6)%360;self.surface_elevation=max(12,min(82,elev+(e.y-y)*.45));self.draw_map()
            return "break"
        if self.drag:
            self.edge_pointer=(e.x,e.y)
            self.drag_to_edge()
    def key_cell(self,dr,dc,shift):
        if not self.ws.active or self.view not in ("2D","Stack","Split"):return
        a,b,r,k=self.ws.sel;r=max(0,min(self.ws.active.rows-1,r+dr));k=max(0,min(self.ws.active.cols-1,k+dc))
        self.selection_changed((a if shift else r,b if shift else k,r,k))
        if self.map_geom:
            left,top,cw,ch=self.map_geom;cx=left+k*cw;start=self.canvas.canvasx(0);vw=self.canvas.winfo_width();total=left+self.ws.active.cols*cw+7
            if cx<start:self.canvas.xview_moveto(max(0,cx/total))
            elif cx+cw>start+vw:self.canvas.xview_moveto(max(0,(cx+cw-vw)/total))
            cy=top+r*ch;starty=self.canvas.canvasy(0);vh=self.canvas.winfo_height();totaly=top+self.ws.active.rows*ch+5
            if cy<starty:self.canvas.yview_moveto(max(0,cy/totaly))
            elif cy+ch>starty+vh:self.canvas.yview_moveto(max(0,(cy+ch-vh)/totaly))
        return "break"
    def double_cell(self,e):
        if self.view=="3D":self.reset_surface();self.surface_drag=None;return "break"
        if self.cell_at(e.x,e.y) is not None:self.begin_inline(None)
        return "break"
    def can_edit(self):return not self.studio and not (self.log_viewer and self.log_viewer.visible) and self.view in ("2D","Split","Stack") and not self.bench and not self.programming and self.ws.editable(self.mode,self.phase)
    def begin_inline(self,initial):
        if not self.can_edit() or not self.map_geom:return "break"
        self.cancel_inline();a,b,_,_=self.ws.sel;r,k=a,b
        left,top,cw,ch=self.map_geom
        entry=tk.Entry(self.canvas,bg=PANEL,fg=FG,insertbackground=FG,font=table_spec(self.prefs["cell_font"]+1),justify="center",relief="solid",bd=1)
        self.inline=entry
        self.canvas.create_window(left+(k+.5)*cw,top+(r+.5)*ch,window=entry,width=max(30,cw-4),height=max(19,ch-4),tags="inline")
        if initial is None:
            entry.insert(0,fmt(self.ws.active.cells[r*self.ws.active.cols+k],self.ws.active.dp));entry.select_range(0,"end")
        else:entry.insert(0,initial);entry.icursor("end")
        entry.focus_set()
        entry.bind("<Return>",lambda e:self.commit_inline(0,0));entry.bind("<Tab>",lambda e:self.commit_inline(0,1))
        entry.bind("<Escape>",lambda e:self.cancel_inline(True))
        return "break"
    def cancel_inline(self,focus=False):
        if self.inline:
            entry=self.inline;self.inline=None
            try:entry.destroy();self.canvas.delete("inline")
            except tk.TclError:pass
            if focus:self.canvas.focus_set()
        return "break"
    def commit_inline(self,dr,dc):
        if not self.inline:return "break"
        try:self.ws.edit("set",float(self.inline.get()),self.mode,self.phase)
        except ValueError:
            self.inline.config(bg="#ffe2dc",fg="#912b26");self.root.bell();return "break"
        self.cancel_inline(True)
        self.draw_map()
        if dr or dc:self.key_cell(dr,dc,False)
        return "break"
    def map_key(self,e):
        if e.state&4:
            # Windows Thai keyboard layouts may use non-Latin keysyms.
            if os.name=="nt" and not e.state&8:
                fn={65:self.select_all_cells,67:self.copy_cells,86:self.paste_cells}.get(e.keycode)
                if fn:return fn()
            return
        if e.char and e.char in "0123456789.-+":return self.begin_inline(e.char)
        if e.keysym in ("Return","F2"):return self.begin_inline(None)
    def step_key(self,op):
        if self.can_edit():self.edit(op)
        return "break"
    def keyboard_undo(self):
        if self.can_edit():self.edit("undo")
        return "break"
    def copy_cells(self,e=None):
        if self.table_visible() and not self.inline:
            self.end_map_drag()
            try:
                block=self.ws.copy_text()
                self.root.clipboard_clear();self.root.clipboard_append(block)
            except tk.TclError as exc:messagebox.showwarning("Copy",str(exc),parent=self.root)
        return "break"
    def paste_cells(self,e=None):
        if self.can_edit() and not self.inline:
            self.end_map_drag()
            try:self.ws.paste_text(self.root.clipboard_get(),self.mode,self.phase);self.draw_map()
            except (ValueError,tk.TclError) as e:messagebox.showwarning("Paste",str(e),parent=self.root)
        return "break"
    def interpolate(self):
        if self.can_edit():self.ws.interpolate(self.mode,self.phase);self.draw_map()
        return "break"
    def set_trace_delay(self,event=None):
        try:ms=max(0,min(2000,int(self.trace_delay_var.get())))
        except ValueError:ms=self.prefs["trace_delay_ms"]
        self.trace_delay_var.set(str(ms));self.prefs["trace_delay_ms"]=ms;self.trace_cells.clear();self.last_cursor=None;self.last_trace_time=0
        try:appearance.save(self.prefs)
        except OSError:pass
        self.update_map_cursor()
        return "break"
    def toggle_trace(self):
        self.prefs["trace_enabled"]=not self.prefs["trace_enabled"];self.trace_toggle_btn.config(text="Trace ON" if self.prefs["trace_enabled"] else "Trace OFF")
        try:appearance.save(self.prefs)
        except OSError:pass
        self.trace_cells.clear();self.last_cursor=None;self.last_trace_time=0;self.canvas.delete("cursor");self.update_map_cursor()
    def update_map_cursor(self):
        if not self.map_geom or self.ws.sha is not None or self.mode!="demo" or not self.prefs["trace_enabled"]:
            if self.last_cursor is not None:self.canvas.delete("cursor");self.last_cursor=None
            return
        now=time.monotonic();target=now-self.prefs["trace_delay_ms"]/1000
        m=self.ws.active;key=(self.ws.demo_profile,m.id)
        if self.trace_key!=key:self.trace_cells.clear();self.last_cursor=None;self.trace_key=key;self.last_trace_time=0
        sample=next((x for x in reversed(self.history) if x["_t"]<=target),None)
        if not sample:return
        rpm=sample.get("rpm");load=sample.get("map")
        if rpm is None or load is None or not m.x[0]<=rpm<=m.x[-1] or not m.y[0]<=load<=m.y[-1]:self.canvas.delete("cursor");self.last_cursor=None;self.trace_cells.clear();return
        r=min(range(m.rows),key=lambda i:abs(m.y[i]-load));k=min(range(m.cols),key=lambda i:abs(m.x[i]-rpm))
        old=set(self.trace_cells)
        self.trace_cells[(r,k)]=now
        for cell,stamp in list(self.trace_cells.items()):
            if now-stamp>self.prefs["trace_hold_ms"]/1000:self.trace_cells.pop(cell,None)
        if self.last_cursor==(r,k) and old==set(self.trace_cells):return
        self.last_cursor=(r,k);self.last_trace_time=now;self.canvas.delete("cursor")
        a,b,cw,ch=self.map_geom;color=self.prefs["trace_color"]
        values=[v for v in m.cells if v is not None];lo=min(values,default=0);hi=max(values,default=0)
        for rr,kk in [p for p in self.trace_cells if p!=(r,k)]+[(r,k)]:
            i=rr*m.cols+kk;v=m.cells[i];x=a+kk*cw;y=b+rr*ch;current=(rr,kk)==(r,k)
            base=CARD if v is None or lo==hi else hex_color((v-lo)/(hi-lo))
            fill,ink=highlight_color(base,color,1.0 if current else .48)
            self.canvas.create_rectangle(x+1,y+1,x+cw-1,y+ch-1,fill=fill,outline="#14213d" if current else fill,width=3 if current else 1,tags=("cursor","trace_fill"))
            if m.cells[i]!=m.original[i]:self.canvas.create_oval(x+4,y+4,x+8,y+8,fill=ink,outline="",tags="cursor")
            self.canvas.create_text(x+cw/2,y+ch/2,text=fmt(v,m.dp),fill=ink,font=self.map_font,tags="cursor")
        self.canvas.tag_raise("range")
        if self.inline:self.canvas.tag_raise("inline")
    def edit(self,op):
        if not self.can_edit():return "break"
        try:
            if op=="interpolate":self.interpolate()
            elif op=="undo":self.ws.revert(self.mode,self.phase);self.refresh_workspace()
            else:self.ws.edit(op,0 if op=="reset" else float(self.step.get()),self.mode,self.phase);self.draw_map()
        except ValueError as e:messagebox.showwarning("Edit",str(e),parent=self.root)
    def refresh_controls(self):
        if not hasattr(self,"edit_buttons"):return
        busy=self.phase in ("connecting","live","stopping") or bool(self.bench) or bool(self.programming) or bool(self.studio)
        self.refresh_menu_states()
        connected=self.phase in ("connecting","live")
        self.connect_btn.config(text="Cancel scan  F3" if self.phase=="connecting" else "OBD2 Disconnect  F3" if connected else "OBD2 Stopping…" if self.phase=="stopping" else "OBD2 Connect  F3",
                                state="disabled" if self.phase=="stopping" or self.bench or self.programming or self.studio or self.update_busy else "normal")
        self.combo.config(state="disabled" if busy else "normal")
        edit=self.can_edit()
        self.step_entry.config(state="normal" if edit else "disabled")
        for b in self.edit_buttons:b.config(state="normal" if edit else "disabled")
        if not self.ws.undo:self.edit_buttons[4].config(state="disabled")
        self.rec_btn.config(state="normal" if (self.mode=="demo" or self.phase=="live") and not (self.bench or self.programming or self.studio or self.update_busy) else "disabled")
        self.refresh_record_button()
        self.studio_button.config(state="normal" if self.update_idle() and not self.update_busy else "disabled")
    def _clear_data(self):
        self.stop_record();self.history.clear();self.data={};self.last_cursor=None;self.plot_frozen=False;self.review=[];self.pause_btn.config(text="Pause [P]");self.timeline.config(state="disabled");self.timeline.pack_forget();self.demo_samples.clear();self.trace_cells.clear();self.trace_key=None
        self.update_metrics({});self.draw_plot();self.lastseq=-1;self.lastsample=0;self.next_demo=0.;self.next_plot=0.;self.plot_frames.clear()
    def reset_demo(self,profile="Stock Honda"):
        if self.ws.changes() and not messagebox.askyesno("Reset demo","Discard current demo edits?",parent=self.root):return
        self.ecu_notice.hide();self.mode="demo";self.phase="idle";self.ws.demo(profile);self.bin_path=None;self._clear_data();self.starttime=time.monotonic()
        self.step.set("0.001" if profile in SD_DEMOS else "1");self.trace_cells.clear();self.trace_key=None;self.canvas.xview_moveto(0);self.canvas.yview_moveto(0);self.refresh_workspace();self.refresh_controls()
        if self.prefs["active_page"] in ("Fuel","Ignition","Lambda"):self.activate_workspace()
    def open_bin(self):
        if self.ws.changes() and not messagebox.askyesno("Open BIN","Discard current demo edits?",parent=self.root):return
        path=filedialog.askopenfilename(parent=self.root,filetypes=[("Firmware BIN","*.bin"),("All files","*.*")])
        if not path:return
        try:
            p=Path(path)
            if p.stat().st_size!=1048576:raise ValueError("Expected an exact 1 MiB reference file.")
            self.ws.load(p.read_bytes());self.bin_path=p;self.ecu_notice.hide();self.mode="offline";self.phase="idle";self._clear_data();self.refresh_workspace();self.refresh_controls()
            if self.prefs["active_page"] in ("Fuel","Ignition","Lambda"):self.switch_workspace(self.tuning_fallback())
        except (ValueError,OSError) as e:messagebox.showerror("BIN",str(e),parent=self.root)
    def save_bin(self,as_new=False):
        if self.ws.raw is None:return
        # Saving a reference copy is not writing an edited calibration.
        path=filedialog.asksaveasfilename(parent=self.root,defaultextension=".bin",initialfile=self.ws.name+"_REFERENCE_COPY.bin",filetypes=[("Firmware BIN","*.bin")])
        if not path:return
        try:
            if self.bin_path and Path(path).resolve()==self.bin_path.resolve():raise ValueError("Choose a different path; original BIN protected.")
            self.ws.save_bin_copy(path)
            messagebox.showinfo("Save BIN","Exact original reference copy saved. No candidate maps patched; ECU checksum algorithm not validated.",parent=self.root)
        except (ValueError,OSError) as e:messagebox.showerror("Save BIN",str(e),parent=self.root)
    def open_studio(self):
        if self.studio:return
        if not self.update_idle() or self.update_busy:return
        if self.prefs["active_page"]=="Logging":self.switch_workspace(self.tuning_fallback())
        self.studio=EngineeringStudio(self);self.refresh_controls()
    def open_programming(self):
        if self.studio:return
        if self.phase in ("connecting","live","stopping") or self.bench or self.update_busy or self.programming:return
        self.programming=ProgrammingWindow(self);self.refresh_controls()
    def shortcuts(self):
        def key(e,fn,allow_entry=False):
            if e.widget.winfo_toplevel()!=self.root:return
            if not allow_entry and isinstance(e.widget,(tk.Entry,ttk.Entry,ttk.Combobox,tk.Text)):return
            fn();return "break"
        self.root.bind("<Control-f>",lambda e:key(e,self.focus_search))
        self.root.bind("<F11>",lambda e:key(e,self.toggle_map_focus))
        self.root.bind("<Escape>",lambda e:key(e,self.toggle_map_focus) if self.map_focus else None)
        bind_f3(self.root,self.toggle_connection)
        for k,fn in (("r",self.record),("R",self.record),("p",self.pause_plot),("P",self.pause_plot)):
            self.root.bind("<"+k+">",lambda e,fn=fn:key(e,fn))
        self.root.bind("<bracketleft>",lambda e:key(e,lambda:self.cycle_workspace(-1)))
        self.root.bind("<bracketright>",lambda e:key(e,lambda:self.cycle_workspace(1)))
        self.root.bind("<Control-o>",lambda e:key(e,self.open_bin_short,True))
        self.root.bind("<Control-s>",lambda e:key(e,self.save_bin_short,True))
        self.root.bind("<Control-Shift-S>",lambda e:key(e,self.save_bin_short,True))
    def open_bin_short(self):
        if self.studio:return
        if not self.bench and not self.programming and not self.update_busy and self.phase not in ("live","connecting","stopping"):self.open_bin()
    def save_bin_short(self):
        if self.studio:return
        if not self.bench and not self.programming and self.phase not in ("live","connecting","stopping"):self.save_bin(True)
    def toggle_connection(self):
        if self.bench or self.programming or self.studio or self.update_busy:return
        if self.phase=="stopping":return
        if self.phase in ("live","connecting"):self.disconnect()
        else:self.connect()
    def open_settings(self):
        if self.settings and self.settings.winfo_exists():self.settings.lift();return
        if self.bench or self.programming or self.studio or self.update_busy:return
        self.settings_controller=SettingsWindow(self)
        self.settings=self.settings_controller.win
        titlebar_theme(self.settings,self.prefs)
    def apply_preferences(self,data):
        self.divider.cancel();self.end_map_drag();self.map_focus=False;self.cancel_inline();self.panel_drag=None;self.trace_cells.clear();self.trace_key=None;self.saved_transport=self.transport.get();self.prefs=appearance.normalize(data);set_palette(self.prefs)
        saved_log=None
        if self.log_viewer:
            lv=self.log_viewer;saved_log=(lv.data,lv.current,lv.follow.get(),lv.start,lv.end,lv.cursor,lv.selected[:],lv.record_ref,lv.selection_explicit)
            lv.close(navigate=False)
        for child in self.root.winfo_children():child.destroy()
        self.root.configure(bg=BG);self._widgets();self.refresh_workspace();self.refresh_controls();self.chrome.set_enabled(self.prefs["modern_chrome"])
        if saved_log:
            lv=self.log_viewer=LogViewer(self)
            lv.data,lv.current,follow,lv.start,lv.end,lv.cursor,selection,lv.record_ref,lv.selection_explicit=saved_log
            lv.follow.set(follow);lv.follow_btn.config(state="normal" if lv.current else "disabled");lv.choice_signature=();lv.selected=selection;lv.rebuild_channels();lv.draw()
            if self.prefs["active_page"]!="Logging":lv.hide()
        if self.prefs["active_page"] in ("Fuel","Ignition","Lambda","Logging"):self.activate_workspace()
        self.update_metrics(self.data);self.draw_plot();titlebar_theme(self.root,self.prefs)
    def open_workspace_editor(self):
        if not self.update_idle() or self.update_busy:return
        def apply(data):
            data={**data,"active_page":"Custom"}
            try:appearance.save(data)
            except OSError as e:messagebox.showerror("Workspace",str(e),parent=self.root);return
            self.apply_preferences(data)
        WorkspaceEditor(self.root,self.prefs,appearance.PALETTES[self.prefs["theme"]],apply)
    def update_idle(self):
        return not (self.closing or self.bench or self.programming or self.studio or self.recording or self.phase in ("live","connecting","stopping"))
    def update_safe_restart(self):
        return self.update_idle() and not self.log and not self.ws.changes() and self.ws.raw is None and self.inline is None and not self.log_viewer and not self.root.grab_current()
    def set_update_text(self,text):
        self.update_text=text
        if hasattr(self,"update_label"):self.update_label.config(text=text)
    def open_update_settings(self):
        if DRAFT:
            messagebox.showinfo("Local draft","This is a private draft. Automatic downloads and installs are disabled. Your existing stable installation is unchanged.",parent=self.root);return
        if self.update_busy:return
        win=tk.Toplevel(self.root);win.title("Software updates");win.transient(self.root);win.configure(bg=BG);win.grab_set()
        label(win,"AUTOMATIC UPDATES",16,ACCENT,BG).pack(anchor="w",padx=18,pady=(14,6))
        label(win,f"Installed version: {VERSION} · Build {BUILD}.{ATTEMPT}",10,FG,BG).pack(anchor="w",padx=18)
        label(win,"Public GitHub releases · no login needed",10,MUTED,BG).pack(anchor="w",padx=18,pady=5)
        auto=tk.BooleanVar(value=self.prefs["auto_update"]);install=tk.BooleanVar(value=self.prefs["auto_install"])
        for txt,var in (("Check and download automatically",auto),("Install and restart automatically when safe",install)):
            row=frame(win,BG);row.pack(fill="x",padx=18,pady=3)
            label(row,txt,11,FG,BG).pack(side="left")
            Switch(row,var,appearance.PALETTES[self.prefs["theme"]]).pack(side="right")
        label(win,"Updates are unsigned; SHA-256 is checked. No restart with connected ECU, logs, open BIN or edited tables.",9,MUTED,BG,wraplength=430,justify="left").pack(anchor="w",padx=18,pady=8)
        def save(check=False):
            data={**self.prefs,"auto_update":auto.get(),"auto_install":install.get()}
            try:appearance.save(data)
            except OSError as e:messagebox.showerror("Updates",str(e),parent=win);return
            self.prefs=data;win.destroy()
            if check:self.check_updates()
        actions=frame(win,BG);actions.pack(fill="x",padx=18,pady=(4,14))
        button(actions,"Save settings",save).pack(side="left")
        button(actions,"Install downloaded update" if self.pending_update else "Check now",lambda:save(True),True).pack(side="right")
    def auto_check_updates(self):
        if self.closing:return
        if self.prefs["auto_update"] and self.update_idle() and not self.root.grab_current():
            if self.pending_update:
                if self.prefs["auto_install"] and self.update_safe_restart():self.install_update(False)
            elif not self.update_busy:self.check_updates(False)
        self.root.after(30*60*1000,self.auto_check_updates)
    def check_updates(self,manual=True):
        if DRAFT:
            if manual:self.open_update_settings()
            return
        if self.update_busy or not self.update_idle():return
        if self.pending_update:
            if manual:self.install_update(True)
            return
        self.update_manual=manual;self.update_busy=True;self.update_pct=0;self.refresh_controls()
        self.set_update_text("Checking for updates…")
        def work():
            try:
                found=updater.find_update()
                if not found:self.updates.put(("current",None));return
                tag,filename=found;self.updates.put(("downloading",tag))
                def progress(n,total):self.update_pct=int(n*100/total)
                self.updates.put(("ready",updater.download(tag,filename,progress)))
            except Exception as e:self.updates.put(("error",str(e)))
        threading.Thread(target=work,daemon=True).start();self.root.after(100,self.poll_update)
    def poll_update(self):
        if self.closing:return
        try:kind,value=self.updates.get_nowait()
        except queue.Empty:
            if self.update_text.startswith("Downloading"):self.set_update_text(f"Downloading update · {self.update_pct}%")
            self.root.after(100,self.poll_update);return
        if kind=="downloading":
            self.set_update_text(f"Downloading {value} · 0%");self.root.after(100,self.poll_update);return
        self.update_busy=False;self.refresh_controls()
        if kind=="error":
            self.set_update_text("Update check failed · retry in Settings")
            if self.update_manual:messagebox.showerror("Updates",value,parent=self.root)
        elif kind=="current":
            self.set_update_text("Up to date")
            if self.update_manual:messagebox.showinfo("Updates","No newer release found.",parent=self.root)
        elif kind=="ready":
            self.pending_update=value;self.set_update_text("Update ready · Settings → Updates")
            if self.prefs["auto_install"] and self.update_safe_restart():self.install_update(False)
            elif self.update_manual or self.update_safe_restart():self.install_update(True)
    def install_update(self,confirm=True):
        if not self.pending_update or not self.update_idle():return
        if not self.update_safe_restart():
            messagebox.showinfo("Update ready","Save/export your work and restart the tuner without open BIN, changed tables or recorded logs before installing. Update will not discard your work.",parent=self.root);return
        if confirm and not messagebox.askyesno("Update ready","SHA-256 verified. The unsigned installer will close and restart the tuner automatically. Install now?",parent=self.root):return
        try:
            updater.launch_install(self.pending_update)
            self.close()
        except Exception as e:messagebox.showerror("Update installer",str(e),parent=self.root)
    def connect(self):
        if self.update_busy or self.bench or self.programming or self.phase in ("live","connecting","stopping"):return
        key=self.transport.get()
        match_engine=self.prefs.get("engine_ref_auto",False) and key not in ("can11","can11f")
        profiles=[p for p in self.prefs["honda_profiles"] if
                  (p=="at_da1d" and key=="can29_11") or
                  (p=="fuel_da60" and key not in ("can11","can11f"))]
        try:
            self.mode="hardware"
            self._clear_data()
            self.session.start(key,profiles,"AT" if key=="can29_11" else "Auto",match_engine)
        except Exception as exc:
            self.session.update(phase="error",message=str(exc),data={},raw={},scan={},probes={},inventory={})
            self.connection_phase("error",str(exc))
            return
        self.connection_phase("connecting","Openport 2.0   ·   Checking CAN responses   ·   F3 to cancel")

    def disconnect(self):
        self.session.disconnect()
        self.connection_phase("stopping","Closing the J2534 connection…")
        self.stop_record();self.data={}

    def connection_phase(self,phase,message):
        self.phase=phase
        self.refresh_controls()
        detail="ECU disconnected   ·   F3 to reconnect" if phase=="idle" else message
        self.ecu_notice.show(phase,detail)
        self.update_connection_banner(phase,detail)

    def update_connection_banner(self,phase,message):
        color={"live":TEAL,"error":RED,"idle":MUTED}.get(phase,ACCENT)
        self.set_banner(phase,PHASE_TITLE[phase],message,color)

    def update_metrics(self,data):
        for k,_,_,dp in METRICS:
            if k not in self.metric:continue
            v=data.get(k);self.metric[k].config(text=fmt(v,dp),fg=TEAL if k=="loop" and v=="CLOSED" else FG)
    def add_sample(self,data,stamp,source,raw=None,event=None):
        now=event["_t"] if event is not None else time.monotonic();self.lastsample=time.monotonic();self.data=dict(data)
        self.history.append({"_t":now,**data})
        if not self.plot_frozen:self.plot_dirty=True
        if source=="simulation":self.demo_samples.append(now)
        if self.recording and self.logsource==source:
            if len(self.log)>=20000:self.stop_record()
            else:
                item={"_t":now,"stamp":stamp,"source":source,**data,"map_raw":(raw or {}).get("map","")}
                if event is not None:item.update(sample_request=event["sample_request"],sample_fields=";".join(event["sample_fields"]),response_raw=event["response_raw"])
                self.log.append(item)
                if len(self.log)==20000:self.stop_record()
            # The samples themselves are retained immediately. Counter paint is throttled separately.
            if now-self.last_log_label>=.2 or not self.recording:
                self.log_count.config(text=f"{len(self.log):,} samples");self.last_log_label=now
    def inspect_plot(self,event):
        self.plot_hover=event.x
        if getattr(self.plot_renderer,"stacked",False):self.mark_plot()
    def leave_plot(self,event):
        self.plot_hover=None;self.cursor_badge.config(text="");self.mark_plot()
    def mark_plot(self):self.plot_dirty=True
    def open_can_parameters(self):CanParameterWindow(self)
    def open_graph_groups(self):GraphGroupEditor(self)
    def configure_graph_groups(self,groups):
        self.prefs=appearance.normalize({**self.prefs,"graph_groups":groups,"graph_mode":"Groups"})
        self.save_display_preferences();self.plot.yview_moveto(0);self.plot_dirty=True;self.draw_plot()
    def graph_context(self,e):
        menu=self._menu(self.root);menu.add_command(label="Edit graph groups…",command=self.open_graph_groups)
        menu.add_command(label="Signals / refresh…",command=self.choose_signals)
        for mode in ("Groups","Stacked","Overlay","Auto"):
            menu.add_command(label=("●  " if self.prefs["graph_mode"]==mode else "")+mode,command=lambda m=mode:self.set_graph_mode(m))
        menu.tk_popup(e.x_root,e.y_root)
    def set_graph_mode(self,mode):
        self.prefs=appearance.normalize({**self.prefs,"graph_mode":mode});self.save_display_preferences()
        self.plot.yview_moveto(0);self.plot_dirty=True;self.draw_plot()
    def plot_scroll_event(self,*args):
        self.plot.yview(*args);self.mark_plot();self.draw_plot()
    def plot_wheel(self,d):
        if self.prefs["graph_mode"]=="Groups":self.plot_scroll_event("scroll",d,"units")
        return "break"
    def choose_signals(self):
        d=Designer(self,"Datalog · Graph signals","790x680")
        title=d.frame(d.win);title.pack(fill="x",padx=12,pady=10)
        d.label(title,"Graph signals",17).pack(anchor="w");d.label(title,"Select channels from the CAN catalog.",9,d.muted).pack(anchor="w")
        settings=d.frame(d.win);settings.pack(side="bottom",fill="x",padx=12,pady=10)
        refresh=tk.IntVar(value=self.prefs["plot_fps"]);window=tk.IntVar(value=self.prefs["plot_window_s"]);graph_mode=tk.StringVar(value=self.prefs["graph_mode"])
        for text,var,choices in (("Display refresh (FPS)",refresh,(30,45,60)),("Time window (seconds)",window,(5,10,20)),("Graph layout",graph_mode,("Auto","Stacked","Overlay","Groups"))):
            row=d.frame(settings);row.pack(fill="x",pady=3);d.label(row,text,9,d.muted).pack(side="left",padx=(0,6))
            ttk.Combobox(row,textvariable=var,values=choices,width=16,state="readonly").pack(side="right")
        def done():
            keys=picker.selected()
            if len(keys)>MAX_GRAPH_CHANNELS:return d.warning(f"Choose up to {MAX_GRAPH_CHANNELS} overlay signals. Use Graph Groups for more.")
            self.plot_keys=set(keys);self.prefs.update(plot_fps=refresh.get(),plot_window_s=window.get(),graph_mode=graph_mode.get())
            self.save_display_preferences();self.next_plot=0.;self.plot.yview_moveto(0);self.plot_dirty=True;self.draw_plot();d.win.destroy()
        d.btn(settings,"Apply & save",done,True).pack(side="right",pady=(6,0))
        d.btn(settings,"Cancel",d.win.destroy).pack(side="right",padx=6,pady=(6,0))
        body=d.frame(d.win);body.pack(fill="both",expand=True,padx=12)
        picker=ChannelPicker(d,body,[s[0] for s in SERIES],self.plot_keys)
    def pause_plot(self):
        if self.log_viewer and self.log_viewer.visible:
            viewer=self.log_viewer
            if viewer.playing:viewer.stop_play()
            elif viewer.current:
                viewer.follow.set(not viewer.follow.get());viewer.change_follow()
            else:viewer.toggle_play()
            return
        if not self.plot_frozen:
            self.plot_frozen=True;self.review=list(self.log) if self.log else list(self.history)
            self.timeline.config(state="normal",from_=0,to=max(1,len(self.review)-1));self.review_pos.set(max(0,len(self.review)-1))
            self.pause_btn.config(text="Resume [P]")
        else:
            self.plot_frozen=False;self.review=[];self.timeline.config(state="disabled");self.pause_btn.config(text="Pause [P]")
        if self.plot_frozen:self.timeline.pack(fill="x",padx=10)
        else:self.timeline.pack_forget()
        self.plot_dirty=True
    def draw_plot(self,now=None):
        if not hasattr(self,"plot"):return
        self.plot_dirty=False
        selected=[series for series in SERIES if series[0] in self.plot_keys]
        w,h=self.plot.winfo_width(),self.plot.winfo_height()
        grouped=self.prefs["graph_mode"]=="Groups"
        if grouped:
            groups=self.prefs["graph_groups"];logical,_=group_layout(w,h,groups)
            scroll=logical>h+2
            if scroll!=self.group_scroll_shown:
                self.group_scroll_shown=scroll
                if scroll:self.plot_scroll.pack(side="right",fill="y",before=self.plot)
                else:self.plot_scroll.pack_forget()
            extent=(w,logical)
            if self.plot_extent!=extent:self.plot_extent=extent;self.plot.configure(scrollregion=(0,0,*extent))
            if not self.plot_renderer.prepare_groups(w,h,groups):return
        else:
            if self.group_scroll_shown:self.plot_scroll.pack_forget();self.group_scroll_shown=False
            extent=(w,h)
            if self.plot_extent!=extent:self.plot_extent=extent;self.plot.configure(scrollregion=(0,0,*extent))
            if self.plot.canvasy(0)!=0:self.plot.yview_moveto(0)
            stacked=self.prefs["graph_mode"]=="Stacked" or (self.prefs["graph_mode"]=="Auto" and h>w*.8 and h>210)
            if not self.plot_renderer.prepare(w,h,selected,stacked):return
        now=time.monotonic() if now is None else now
        seconds=self.prefs["plot_window_s"]
        data=self.review if self.plot_frozen else self.history
        index=min(len(data),max(0,int(self.review_pos.get())+1)) if self.plot_frozen else None
        active=self.mode=="demo" or self.phase=="live"
        if self.plot_frozen:
            end=data[index-1]["_t"] if index else now
        elif active:end=max(now,data[-1]["_t"]) if data else now
        else:end=data[-1]["_t"] if data else now
        rows=window_samples(data,end,seconds,index)
        if grouped:
            paths,colors=self.plot_renderer.project_groups(rows,end,seconds,(self.plot.canvasy(0),self.plot.canvasy(h)))
            keys=();suffix=f"{len(groups)} groups"
        else:
            paths=self.plot_renderer.project(rows,selected,end,seconds);colors={key:color for key,_,_,color in selected}
            keys=tuple(key for key,_,_,_ in selected) if not self.plot_renderer.stacked else ()
            suffix="native units" if self.plot_renderer.stacked else "normalized %"
        if keys!=self.graph_legend_keys:
            self.graph_legend_keys=keys
            for item in self.plot_legend.winfo_children():item.destroy()
            shown=[(name,color) for key,name,_,color in selected] if keys else []
            for name,color in shown[:4]:
                label(self.plot_legend,"● "+name,9,color).pack(side="left",padx=3)
            if len(shown)>4:label(self.plot_legend,f"+{len(shown)-4}",9,MUTED).pack(side="left")
        readout=self.plot_renderer.read_sample(rows,end,seconds,self.plot_hover)
        badge="CURSOR" if readout and w>420 else ""
        if badge!=self.cursor_badge.cget("text"):self.cursor_badge.config(text=badge)
        self.plot_renderer.render(paths,colors,readout or ("Review" if self.plot_frozen else "Live")+f"  ·  {seconds}s  ·  "+suffix)
        self.plot_frames.append(time.monotonic())
    def set_banner(self,mast,status,msg,color):
        state=(mast,status,msg,color)
        if state==self.banner_state:return
        self.banner_state=state
        self.status.config(text=status,fg=TEAL if status=="SIMULATION" and self.prefs["theme"] in ("Track Hybrid","Track Black") else color);self.message.config(text=msg)
    def tick(self):
        if self.closing:return
        now=time.monotonic();self.ui_frames.append(now)
        source=""
        if self.mode=="demo":
            source="SIM";t=now-self.starttime
            if now>=self.next_demo:
                self.next_demo=next_deadline(self.next_demo,now,1/60)
                a=(1+math.sin(t*.34-1.2))/2;b=(1+math.sin(t*.34-1.5))/2
                self.add_sample({"rpm":round(800+a*5800),"map":30+b*75,"tps":4+a*75,"ign":10+20*a,
                  "stft":1.4+2.8*math.sin(t),"ltft":1.2,"ect":86,"iat":31,"maf":3.5+a*84,
                  "load":18+b*80,"speed":0,"loop":"OPEN" if a>.75 else "CLOSED"},
                  datetime.now(timezone.utc).isoformat(),"simulation")
            self.set_banner("SIMULATION","SIMULATION","Demo signals — no ECU attached",ACCENT)
        elif self.mode=="hardware":
            source="OBD";s=self.session.snapshot()
            if s["phase"]!=self.phase:self.connection_phase(s["phase"],s["message"])
            self.update_connection_banner(s["phase"],s["message"])
            events=self.session.drain_samples()
            for event in events:self.add_sample(event["data"],event["stamp"],"ecu_obd",event["raw"],event)
            if s["phase"]=="live":
                self.lastseq=s["seq"]
                if now-self.lastsample>3.5:self.data={}
            else:self.data={}
            if s["phase"]!="live" and self.recording:self.stop_record()
        else:self.set_banner("OFFLINE","OFFLINE","Reference BIN / no connection",MUTED)
        if now-self.last_metric>=.033:
            self.last_metric=now;self.update_metrics(self.data);
            if not (self.log_viewer and self.log_viewer.visible) and not self.studio:self.update_map_cursor()
        # Acquisition continues regardless of graph state. Advance a fixed deadline,
        # not "interval after work", and stop painting if frozen or hidden.
        if self.prefs["plot"] and self.plot.winfo_ismapped() and not (self.log_viewer and self.log_viewer.visible) and not self.studio:
            moving=not self.plot_frozen and bool(self.history) and (self.mode=="demo" or self.phase=="live")
            if (self.plot_dirty or moving) and now>=self.next_plot:
                self.next_plot=next_deadline(self.next_plot,now,1/self.prefs["plot_fps"])
                self.draw_plot(now)
        if now-self.last_rate>=.5:
            self.last_rate=now
            def rate(q):
                while q and q[0]<now-2:q.popleft()
                return (len(q)-1)/(q[-1]-q[0]) if len(q)>1 and q[-1]>q[0] else 0
            ui=rate(self.ui_frames)
            if source=="SIM":detail=f"SIM {rate(self.demo_samples):.1f} Hz"
            elif source=="OBD":
                rates=s.get("rates",{});detail=f"CAN R/M/T {rates.get('rpm',0):.0f}/{rates.get('map',0):.0f}/{rates.get('tps',0):.0f} Hz · {len(s.get('data',{}))} ch" + (f" · dropped {s['dropped']}" if s.get("dropped") else "")
            else:detail="Offline"
            graph=f"  |  Graph {rate(self.plot_frames):.0f} FPS" if self.prefs["plot"] and self.plot.winfo_ismapped() and not self.plot_frozen else ""
            self.record_meter.config(text=f"{len(self.log):,} samples" if self.recording else "")
            self.rate.config(text=f"{detail}{graph}  |  UI {ui:.0f} Hz")
        self.root.after(8,self.tick)
    def open_log_viewer(self):
        self.switch_workspace("Logging")
    def refresh_record_button(self):
        if not self.recording:self.record_meter.config(text="")
        self.rec_btn.config(text="LOG Stop  R" if self.recording else "LOG Start  R",bg="#b83f48" if self.recording else CARD,fg="#ffffff" if self.recording else FG)
    def stop_record(self):
        if not self.recording:return
        self.recording=False
        self.refresh_record_button()
        self.log_count.config(text=f"{len(self.log):,} samples")
        if self.log and self.persist_preferences:
            try:self.last_saved_log=record_store.save(self.log)
            except (OSError,csv.Error) as exc:
                self.log_save_failed=True
                messagebox.showerror("Log save failed",f"{exc}\nUse Datalog > Export CSV before closing.",parent=self.root)
    def record(self):
        if self.studio:return
        if self.recording:self.stop_record();return
        if self.bench or self.programming or self.update_busy or (self.mode!="demo" and self.phase!="live"):return
        if self.log and not messagebox.askyesno("Recording","Replace current log?",parent=self.root):return
        self.log_save_failed=False;self.log=[];self.last_log_label=0;self.recording=True;self.logsource="simulation" if self.mode=="demo" else "ecu_obd"
        self.refresh_record_button();self.log_count.config(text="0 samples")
    def export_csv(self,initial,rows):
        path=filedialog.asksaveasfilename(parent=self.root,defaultextension=".csv",initialfile=initial,filetypes=[("CSV","*.csv")])
        if path:
            try:
                with open(path,"w",encoding="utf-8-sig",newline="") as f:csv.writer(f).writerows(rows)
                return True
            except OSError as e:messagebox.showerror("Export",str(e),parent=self.root)
    def export_map(self):
        m=self.ws.active
        if not m:return
        hdr=["demo_kPa_abs",*m.x] if self.ws.sha is None else ["row",*range(1,m.cols+1)]
        rows=[hdr]+[[m.y[r] if self.ws.sha is None else r+1,*m.cells[r*m.cols:(r+1)*m.cols]] for r in range(m.rows)]
        self.export_csv("DidisTuningSuite_"+m.id+".csv",rows)
    def export_log(self):
        if not self.log:messagebox.showinfo("Log","No recorded samples.",parent=self.root);return
        if self.export_csv("DidisTuningSuite_"+self.logsource+"_log.csv",record_store.rows(self.log)):
            self.log_save_failed=False
    def export_audit(self):
        path=filedialog.asksaveasfilename(parent=self.root,defaultextension=".json",initialfile="DidisTuningSuite_edit_audit.json",filetypes=[("JSON","*.json")])
        if path:
            try:Path(path).write_text(json.dumps({"sourceHash":self.ws.sha,"note":"Offline simulation edits only; not ECU write data","changes":self.ws.changes()},indent=2),encoding="utf-8")
            except OSError as e:messagebox.showerror("Audit",str(e),parent=self.root)
    def open_bench(self):
        if self.update_busy or self.studio or self.bench or self.phase in ("live","connecting","stopping"):return
        self.bench=BenchWindow(self);self.refresh_controls()
    def close(self):
        self.divider.cancel();self.stop_edge_scroll()
        if self.studio:self.studio.close()
        if self.programming:
            if self.programming.running:messagebox.showinfo("Read active","Wait for or cancel the read first.",parent=self.root);return
            self.programming.close()
            if self.programming:return
        if self.bench:
            if self.bench.running:messagebox.showinfo("Busy","Wait for the read-only probe to close.",parent=self.root);return
            self.bench.close()
        self.stop_record()
        if getattr(self,"log_save_failed",False) and not messagebox.askyesno("Unsaved log","Discard the unsaved log and exit?",parent=self.root):return
        if self.log_viewer:self.log_viewer.close(navigate=False)
        self.closing=True;self.session.disconnect();deadline=time.monotonic()+5
        def wait():
            if self.session.worker and self.session.worker.is_alive() and time.monotonic()<deadline:self.root.after(50,wait)
            else:self.root.destroy()
        wait()

class BenchWindow:
    def __init__(self,app):
        self.app=app;self.running=False;self.profile=None;self.sha=None;self.samples=[];self.q=queue.Queue()
        self.win=tk.Toplevel(app.root);self.win.title("RNA / RB7 — RAM Bench Probe (READ ONLY)");self.win.geometry("680x490")
        self.win.configure(bg=BG);self.win.transient(app.root);self.win.update_idletasks();self.win.grab_set();self.win.protocol("WM_DELETE_WINDOW",self.close)
        label(self.win,"RAM BENCH PROBE",17,ACCENT,BG).pack(anchor="w",padx=18,pady=(16,4))
        label(self.win,"Isolated bench only. No engine or actuators connected. No RAM writes.",10,MUTED,BG,wraplength=620,justify="left").pack(anchor="w",padx=18)
        row=frame(self.win,BG);row.pack(fill="x",padx=18,pady=12)
        self.choose_btn=button(row,"Select original BIN",self.choose);self.choose_btn.pack(side="left")
        self.probe_btn=button(row,"Read sample",self.sample,True);self.probe_btn.pack(side="left",padx=5)
        self.save_btn=button(row,"Save JSON",self.save);self.save_btn.pack(side="left",padx=5)
        self.desc=label(self.win,"No profile selected",10,FG,BG);self.desc.pack(anchor="w",padx=18)
        self.out=tk.Text(self.win,bg=PANEL,fg=FG,font=font_spec(10),relief="flat",wrap="word",height=14)
        self.out.pack(fill="both",expand=True,padx=18,pady=8);self.out.config(state="disabled")
        self.state()
    def state(self):
        self.choose_btn.config(state="disabled" if self.running else "normal")
        self.probe_btn.config(state="normal" if self.profile and not self.running and (not self.samples or len(self.samples)==1 and self.samples[0]["status"]=="SCALAR_BASELINE_MATCH_ONLY") else "disabled")
        self.save_btn.config(state="normal" if self.samples and not self.running else "disabled")
    def choose(self):
        p=filedialog.askopenfilename(parent=self.win,filetypes=[("Original BIN","*.bin")])
        if not p:return
        try:self.sha=validate_bin(p);self.profile=PROFILE_NAMES[self.sha];self.samples=[]
        except (ValueError,OSError) as e:
            self.profile=None;self.sha=None;self.samples=[];self.desc.config(text="No valid profile selected");self.state();messagebox.showerror("BIN rejected",str(e),parent=self.win);return
        self.desc.config(text=f"Exact reference: {self.profile} — verify installed calibration independently")
        self.show("Ready for isolated bench. Verify the ECU identity via authorized identification tool.");self.state()
    def show(self,text):
        self.out.config(state="normal");self.out.delete("1.0","end");self.out.insert("1.0",text);self.out.config(state="disabled")
    def sample(self):
        if not self.profile or self.running:return
        msg=("Confirm isolated current-limited bench, no engine/actuators, RPM=0, HDS/WinOLS/other J2534 tools closed.\n"
             f"Verify installed calibration is {self.profile} independently.\nPerform a read-only probe?")
        if self.samples:msg+="\nSecond sample: change only MAP sensor input pressure and wait until stable."
        if not messagebox.askyesno("Bench confirmation",msg,parent=self.win):return
        self.running=True;self.state();self.show("Reading fixed scalar RAM candidates...")
        profile=self.profile
        def work():
            port=None
            try:port=BenchPort(profile);result=capture(port,profile);result["driver"]=port.path
            except Exception as e:result={"profile":profile,"status":"STOP_ERROR","error":str(e),"signals":[]}
            finally:
                if port:
                    try:port.close()
                    except Exception as e:result["close_error"]=str(e);result["status"]="STOP_ERROR"
            self.q.put(result)
        threading.Thread(target=work,daemon=True).start();self.win.after(100,self.poll)
    def poll(self):
        try:r=self.q.get_nowait()
        except queue.Empty:self.win.after(100,self.poll);return
        self.samples.append(r);self.running=False;self.desc.config(text=f"{self.profile} · {classify(self.samples)}")
        self.show(json.dumps(self.samples,indent=2));self.state()
    def save(self):
        p=filedialog.asksaveasfilename(parent=self.win,defaultextension=".json",
            initialfile=f"DidisTuningSuite_{self.profile}_RAM_{datetime.now():%Y%m%d_%H%M%S}.json",filetypes=[("JSON","*.json")])
        if not p:return
        report={"profile":self.profile,"reference_sha256":self.sha,"reference_file_only":True,
            "ecu_identity_verified":False,"ram_map_verified":False,"scope":"Read-only; no session change, unlock, write or flash",
            "time_utc":datetime.now(timezone.utc).isoformat(),"samples":self.samples,"result":classify(self.samples)}
        try:Path(p).write_text(json.dumps(report,indent=2),encoding="utf-8")
        except OSError as e:messagebox.showerror("Report",str(e),parent=self.win)
    def close(self):
        if self.running:return
        self.win.grab_release();self.win.destroy();self.app.bench=None;self.app.refresh_controls()

def main():
    p=argparse.ArgumentParser();p.add_argument("--bench-probe",action="store_true")
    p.add_argument("--self-test",type=Path,help="GUI simulation smoke test report path; never contacts ECU")
    args=p.parse_args()
    if args.self_test:
        result={"native_window":False,"hardware_contacted":False};root=None;callback_errors=[]
        def stage(name):
            result["stage"]=name;args.self_test.write_text(json.dumps(result),encoding="utf-8")
        try:
            stage("Tk init");root=tk.Tk()
            root.report_callback_exception=lambda typ,val,tb:callback_errors.append("".join(traceback.format_exception(typ,val,tb)))
            from startup import Splash
            stage("Startup screen");boot=Splash(root);root.update()
            assert boot.window.winfo_viewable() and not root.winfo_viewable()
            stage("Desktop init");app=Desktop(root,simulation=not args.bench_probe,preferences=appearance.DEFAULT,auto_updates=False,boot=boot)
            boot.skip();boot.finish(app)
            assert boot.steps[-1]==100 and not boot.window.winfo_exists()
            result["splash"]=True
            stage("Initial layout");root.update_idletasks();root.update();result["native_window"]=bool(root.winfo_exists() and root.winfo_viewable())
            assert result["native_window"] and app.canvas.winfo_width()>100
            assert not app.editbar.winfo_ismapped() and not app.selection.winfo_ismapped()
            assert app.status.master==app.tabs["File"].master==app.ribbon and app.rate.master==app.update_label.master==app.lock_label.master
            assert app.rec_btn.master==app.ribbon and app.connect_btn.cget("text").startswith("OBD2 Connect")
            assert app.map_size.cget("text").startswith("20 × 20")
            old_width=app.workspace_widgets["map"].winfo_width();app.toggle_explorer();root.update_idletasks()
            assert not app.workspace_widgets["explorer"].winfo_ismapped() and app.workspace_widgets["map"].winfo_width()>old_width
            app.toggle_explorer();root.update_idletasks();assert app.workspace_widgets["explorer"].winfo_ismapped()
            assert not hasattr(app,"page_buttons")
            app.toggle_map_tools();root.update_idletasks();assert app.editbar.winfo_ismapped()
            app.toggle_map_tools();root.update_idletasks();assert not app.editbar.winfo_ismapped()
            assert app.ws.active.rows==20 and app.ws.active.bits=="16-bit BE"
            assert set(app.ws.active.cells)=={0.0}
            stage("SD demo");app.ws.select(19,19,19,19);app.ws.edit("set",2.123);assert app.ws.active.cells[-1]==2.123;app.ws.revert()
            app.ws.demo("RB7-Z530 SD PW");app.refresh_workspace();assert app.ws.active.offset==0x7EF00
            stage("Dropdown menus")
            assert app.tabs.keys()=={"File","Edit","ECU","Datalog","Tools","Settings"}
            assert not hasattr(app,"ribbon_controls")
            assert all(str(b.cget("menu"))==str(app.menus[k]) for k,b in app.tabs.items())
            assert all(not m.winfo_ismapped() for m in app.menus.values())
            assert app.menus["File"].entrycget(2,"state")=="disabled"
            body_y=app.body.winfo_y();app.refresh_menu_states();root.update_idletasks()
            assert app.body.winfo_y()==body_y
            menu,index=app.menu_entries["map_tools"];menu.invoke(index);root.update_idletasks();assert app.editbar.winfo_ismapped()
            menu.invoke(index);root.update_idletasks();assert not app.editbar.winfo_ismapped()
            assert app.body.winfo_y()==body_y
            stage("Programming panel");menu,index=app.menu_entries["program_btn"];menu.invoke(index);root.update_idletasks()
            assert app.programming.buttons["write"].cget("state")=="disabled";app.programming.close()
            stage("Stock demo");app.reset_demo("Stock Honda");root.update_idletasks()
            app.ws.select(1,2,2,3);app.edit("plus");assert len(app.ws.changes())==4
            app.edit("undo");assert not app.ws.changes()
            app.view_buttons["3D"].invoke();root.update_idletasks();assert app.view=="3D" and len(app.canvas.find_withtag("surface"))>100
            assert not app.xscroll.winfo_ismapped() and not app.can_edit()
            from types import SimpleNamespace
            before=tuple(app.canvas.coords(app.canvas.find_withtag("surface")[0]));app.select_cell(SimpleNamespace(x=100,y=100));app.drag_cell(SimpleNamespace(x=150,y=125))
            assert app.surface_yaw!=36 and app.canvas.coords(app.canvas.find_withtag("surface")[0])!=list(before)
            app.map_wheel(SimpleNamespace(delta=120));assert app.surface_zoom>1
            app.double_cell(SimpleNamespace(x=100,y=100));assert app.surface_zoom==1
            app.view_buttons["2D"].invoke();root.update_idletasks();assert app.view=="2D" and app.xscroll.winfo_ismapped()
            app.ws.choose(5);app.ws.select(0,0,0,1);app.refresh_workspace()
            app.begin_inline("0.95");assert app.inline is not None
            app.commit_inline(0,0);assert app.ws.active.cells[:2]==[.95,.95]
            app.keyboard_undo();assert not app.ws.changes()
            app.step.set("0.01");app.step_key("plus");assert len(app.ws.changes())==1
            app.step_key("minus");assert not app.ws.changes();app.ws.undo.clear()
            app.ws.select(0,0,0,2);app.ws.paste_text("0.9\t1.2\t1.1");app.interpolate()
            assert app.ws.active.cells[1]==1.0
            app.ws.revert();app.ws.revert();assert not app.ws.changes()
            stage("Themes");app.apply_preferences({**appearance.DEFAULT,"theme":"Dark"});root.update_idletasks();assert app.root.cget("bg")==appearance.PALETTES["Dark"][0]
            app.apply_preferences(appearance.DEFAULT);root.update_idletasks()
            stage("Retained graph renderer")
            app.plot_keys={key for key,_,_,_ in BASE_SERIES};root.update_idletasks()
            end=time.monotonic();app.history.clear()
            for i in range(1300):
                t=end-12.99+i/100
                app.history.append({"_t":t,**{key:scale*(.5+.4*math.sin(i/30+j)) for j,(key,_,scale,_) in enumerate(BASE_SERIES)}})
            app.draw_plot(end);root.update_idletasks()
            renderer=app.plot_renderer;ids={k:tuple(v) for k,v in renderer.pool.items()}
            rebuilds=renderer.axis_rebuilds;creates=renderer.created_lines
            paint=[]
            for i in range(60):
                start=time.perf_counter();app.draw_plot(end+i/60);root.update_idletasks();paint.append((time.perf_counter()-start)*1000)
            assert renderer.axis_rebuilds==rebuilds and renderer.created_lines==creates
            assert ids=={k:tuple(v) for k,v in renderer.pool.items()}
            assert len(app.history)==1300
            result["graph_draw_p95_ms"]=round(sorted(paint)[56],2)
            result["graph_draw_median_ms"]=round(sorted(paint)[30],2)
            # Exercise the native event loop (all 11 signals, real demo timer) and report actual display cadence.
            app.history.clear();app.plot_frames.clear();app.demo_samples.clear();app.next_plot=0.;app.next_demo=0.
            deadline=time.monotonic()+1.8
            while time.monotonic()<deadline:root.update();time.sleep(.001)
            frames=list(app.plot_frames);samples=list(app.demo_samples)
            assert len(frames)>20 and len(samples)>20
            result["graph_measured_fps"]=round((len(frames)-1)/(frames[-1]-frames[0]),1)
            result["demo_measured_hz"]=round((len(samples)-1)/(samples[-1]-samples[0]),1)
            result["graph_item_reuse"]=True
            app.plot_keys=set(METRIC_DEFAULT);app._clear_data()
            stage("Record / trace");app.record();app.add_sample({"rpm":1000,"map":40,"tps":10},"test","simulation")
            app.update_metrics(app.data);app.pause_plot();assert app.plot_frozen and app.recording and app.review
            app.pause_plot();app.record();assert not app.recording
            app.plot_keys={"rpm","ign"};app.draw_plot()
            assert app.metric["rpm"].cget("text")=="1000"
            app.prefs["trace_delay_ms"]=0;app.last_cursor=None;app.update_map_cursor();assert app.canvas.find_withtag("cursor")
            marked=app.canvas.find_withtag("trace_fill");assert marked and app.canvas.itemcget(marked[-1],"fill").lower()==app.prefs["trace_color"].lower()
            stage("Log review")
            # Two actual captured simulation rows with independent sample times.
            app.log.append({**app.log[-1],"_t":app.log[-1]["_t"]+.2,"rpm":1500,"map":50})
            app.open_log_viewer();viewer=app.log_viewer
            # The operating system may deliver the first Toplevel Configure asynchronously.
            deadline=time.monotonic()+2
            while time.monotonic()<deadline:
                root.update();viewer.draw()
                if viewer.canvas.winfo_width()>100 and viewer.canvas.winfo_height()>50 and viewer.canvas.find_withtag("recorded_trace"):break
                time.sleep(.025)
            assert viewer.win.winfo_ismapped() and viewer.data.count==len(app.log) and viewer.data.source=="Simulation"
            assert "rpm" in viewer.selected and viewer.canvas.find_withtag("recorded_trace"),f"Log plot size {viewer.canvas.winfo_width()}x{viewer.canvas.winfo_height()} selected={viewer.selected} channels={list(viewer.data.channels)} range={viewer.start},{viewer.end} duration={viewer.data.duration}"
            viewer.seek(0);assert not viewer.follow.get() and viewer.data.columns["rpm"][0]==1000
            viewer.fit();viewer.toggle_play();assert viewer.playing;viewer.stop_play();viewer.close();assert app.log_viewer is None
            result.update(log_analysis=True,toolbar_status=True,collapse_explorer=True,map_dimensions=True)
            stage("Direct workspace drag")
            root.update_idletasks()
            head=app.map_title;target=app.workspace_widgets["graph"];x0=head.winfo_rootx()+20;y0=head.winfo_rooty()+5
            e=SimpleNamespace(x_root=x0,y_root=y0);app.begin_panel_drag("map",e)
            drop=SimpleNamespace(x_root=target.winfo_rootx()+target.winfo_width()//2,y_root=target.winfo_rooty()+target.winfo_height()//2)
            app.drag_panel(drop);assert app.drop_layout and app.drop_target=="graph"
            app.end_panel_drag(drop);root.update_idletasks();assert app.prefs["active_page"]=="Custom" and app.workspace_widgets["map"].winfo_y()>app.workspace_widgets["graph"].winfo_y()
            result.update(hidden_map_tools=True,interactive_3d=True,direct_panel_drag=True,trace_highlight=True,compact_status=True)
            stage("Responsive runtime")
            sample={"rpm":7540,"map":105.1,"tps":99.9,"ign":-12.5,"stft":-25.0,"ect":105,"ltft":-12.5,"maf":198.4,"iat":50,"load":100.0,"speed":240,"loop":"CLOSED"}
            stacked={"explorer":None,"telemetry":[0,0,24,4],"map":[0,4,24,5],"graph":[0,9,24,3]}
            for size,layout in (("1440x900",None),("1150x690",None),("1920x1000",stacked),("1150x690",stacked),("1440x900",workspace_layout.PRESETS["Dyno"])):
                root.geometry(size)
                app.apply_preferences({**appearance.DEFAULT,"workspace":layout})
                root.update_idletasks();app.update_metrics(sample);root.update_idletasks()
                assert len(app.runtime_board.rects)==12 and app.runtime_board.geometry_ok(),f"Runtime text clipping: {size}, {layout}"
            root.geometry("1440x900");app.apply_preferences(appearance.DEFAULT);root.update_idletasks()
            stage("Quick workspace pages")
            for name in ("Datalog","Dyno","Wide map","Full table","Tuning"):
                app.switch_workspace(name);root.update_idletasks()
                assert app.prefs["active_page"]==name and app.workspace_widgets["map"].winfo_ismapped()
            assert app.workspace_widgets["telemetry"].winfo_ismapped()
            menu,index=app.menu_entries["layout_menu"]
            assert menu is app.menus["Settings"] and menu.type(index)=="cascade"
            app.refresh_layout_menu()
            target=next(i for i in range(app.layout_menu.index("end")+1) if app.layout_menu.type(i)=="radiobutton" and app.layout_menu.entrycget(i,"label")=="Datalog")
            app.layout_menu.invoke(target);root.update_idletasks();assert app.prefs["active_page"]=="Datalog"
            app.switch_workspace("Tuning")
            assert all(not m.winfo_ismapped() for m in app.menus.values())
            assert root.bind("<bracketleft>") and root.bind("<bracketright>")
            app.cycle_workspace(1);assert app.prefs["active_page"]=="Datalog"
            app.cycle_workspace(-1);assert app.prefs["active_page"]=="Tuning"
            app.cycle_workspace(-1);assert app.prefs["active_page"]=="Full table"
            app.cycle_workspace(1);assert app.prefs["active_page"]=="Tuning"
            result.update(layout_shortcuts=True,layout_menu=True)
            stage("Workspace");custom={**appearance.DEFAULT,"workspace":workspace_layout.PRESETS["Datalog"],"telemetry_signals":["rpm","map","tps"]}
            app.apply_preferences(custom);root.update_idletasks()
            assert set(app.metric)=={"rpm","map","tps"} and app.canvas.winfo_width()>100
            assert app.plot.winfo_rooty()<app.canvas.winfo_rooty()
            app.open_workspace_editor();root.update_idletasks()
            editor=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel) and "Workspace Editor" in w.title());editor.destroy()
            app.apply_preferences(appearance.DEFAULT);root.update_idletasks()
            stage("Bench");app.open_bench();root.update();assert app.bench and not app.bench.running;app.bench.close()
            if callback_errors:raise RuntimeError(callback_errors[0])
            result.update(pass_=True, map_count=len(app.ws.maps), canvas_items=len(app.canvas.find_all()),keyboard_edit=True,interpolate=True,theme_switch=True,record_pause=True,sd_demo=True,ribbon_tabs=True,dropdown_menus=True,programming_locked=True,modern_chrome=app.chrome.enabled,trace=True,workspace_editor=True,responsive_runtime=True,workspace_pages=True,retained_graph=True)
        except Exception as e:result.update(pass_=False,error=str(e),traceback=traceback.format_exc(),callback_errors=callback_errors[:3])
        finally:
            args.self_test.write_text(json.dumps(result),encoding="utf-8")
            if root:root.destroy()
        return 0 if result.get("pass_") else 1
    from startup import Splash
    boot=_boot or Splash(tk.Tk())
    root=boot.root
    try:
        app=Desktop(root,simulation=not args.bench_probe,auto_updates=not args.bench_probe,boot=boot)
        boot.finish(app,(lambda:root.after(100,app.open_bench)) if args.bench_probe else None)
    except Exception as exc:
        if boot.window.winfo_exists():boot.window.destroy()
        messagebox.showerror(PRODUCT_NAME,f"Could not start the desktop.\n{exc}",parent=root)
        root.destroy();raise
    root.mainloop();return 0

if __name__=="__main__":raise SystemExit(main())

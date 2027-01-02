"""DidisTuningSuite Windows desktop tuner. Native Tk window; no browser/HTTP service."""
import studio_colors as theme_ui
import protected_bin
import kp_ui
import bin_export
import hexdump
import hexdump_ui
import phase5_ui
import rna_phase5
from map_loading import MapPackNotice
import map_navigation
from display_precision import axis_text
from rna_signals import RNA_NAMES
import passthru
import sys
_boot=None
if __name__=="__main__" and sys.argv[1:] in ([],["--bench-probe"]):
    from startup import Splash
    import tkinter as tk
    _boot=Splash(tk.Tk())
    _boot.stage(20,"Loading desktop tools")

import argparse, csv, json, math, queue, threading, time, os, traceback
from collections import deque
from functools import lru_cache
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
import record_store, recovery
from dock_handle import DockHandle
from smooth_scroll import PixelScroll
from runtime_options import RuntimeButton,RuntimeOptions
from design_ui import PageStrip, Instruments, map_ramp, sections

from logger_session import Session
import j040_trace as jtrace
from scan_ui import ask_dark,PathPicker,ConnectionNotice,PHASE_TITLE,bind_f3
from desktop_model import Workspace, RPM, LOAD, SD_DEMOS
import rna_tout
from modern_ui import FlatButton, FlatTimeline, Chrome, rounded
from app_brand import set_icon
from map_log import MapLog,trace_axes
from tuning_channels import display_sample
from menu_panel import MenuPanel
from studio_ui import brand_mark, EmptyWorkspace, MapFinder, CellInspector, map_group, map_label, is_live_table, match_map, section_title, ramp
from modern_ui import blend_color
from ui_geometry import tuning_rectangles,compact_table_geometry,stacked_table_height
from realtime_plot import RetainedPlot,window_samples,series_paths,next_deadline
from display_editor import GraphGroupEditor,RuntimeDesigner,Designer,ChannelPicker,RuntimeChannels
from parameter_ui import CanParameterWindow
from surface_edit import SurfaceEditor
from map_surface import SurfaceMesh,SurfaceLayer,highlight_color,screen_step
from tkinter import font as tkfont
from programming_ui import ProgrammingWindow
from ori_library import Review, open_candidate, verified_name, ERRORS as ORI_ERRORS
import ori_features
from feature_ui import FeatureStrip
from ori_ui import OriWindow
from engineering_ui import EngineeringStudio
from axis_ui import open_axes
from bench_probe import validate_bin, PROFILE_NAMES, BenchPort, capture, classify

BG,PANEL,CARD,LINE,FG,MUTED,ACCENT,TEAL,RED=theme_ui.TRACK_BLACK
FONT=SPORT; MONO=SPORT; FONT_DELTA=0; HEATMAP="Spectrum"
from display_config import channel_color, METRICS,SERIES,METRIC_BY_KEY,SERIES_BY_KEY,BASE_SERIES,MAX_GRAPH_CHANNELS,groups as normalize_groups,tabs as normalize_tabs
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
                      theme_ui.HOVER if primary else LINE,MUTED,FONT,max(9,11+FONT_DELTA),primary)
def frame(parent,bg=None,**kw):return tk.Frame(parent,bg=bg or PANEL,**kw)
def heat_fill(value,lo,hi,empty):
    """Use the same midpoint as a flat 3D surface. Missing samples stay blank."""
    if value is None:return empty
    return hex_color((value-lo)/(hi-lo) if hi>lo else .5)


def heat_ink():
    return "#f5fbff" if HEATMAP=="Cool" else "#101825"


def hex_color(t):
    return _heat_color(HEATMAP,round(t,12))

@lru_cache(maxsize=8192)
def _heat_color(palette,t):
    stops=map_ramp(palette)
    p=max(0,min(1,t))*4;i=min(3,int(p));f=p-i
    return "#"+"".join(f"{round(a+(b-a)*f):02x}" for a,b in zip(stops[i],stops[i+1]))
def fmt(v,dp=0):return "—" if v is None else v if isinstance(v,str) else f"{v:.{dp}f}"

class Desktop:
    def __init__(self,root,simulation=True,preferences=None,auto_updates=True,boot=None):
        if boot:boot.stage(38,"Reading local preferences")
        self.root=root
        self.persist_preferences=preferences is None
        self.settings_error=False
        if self.persist_preferences:
            self.prefs=appearance.load(first_run=appearance.track_studio if simulation else None,
                                       warn=lambda msg:root.after_idle(self.settings_warning,msg))
        else:
            self.prefs=appearance.normalize(preferences)
        set_palette(self.prefs)
        set_icon(self.root)
        self.root.title(f"{PRODUCT_NAME}  ·  {VERSION}")
        self.root.configure(bg=BG);self.root.geometry(f"{min(1700,max(1150,root.winfo_screenwidth()-40))}x{min(950,max(690,root.winfo_screenheight()-80))}");self.root.minsize(1150,690)
        self.jtrace=jtrace.Tracker()
        self.collection=protected_bin.Collection(appearance.program_directory())
        self.ws=Workspace();self.session=Session();self.mode="demo" if simulation else "offline"
        self.ori_root=appearance.user_data_dir()/"workshop"
        self.ori=Review()
        self.tune_review=None
        self.ori_queue=None
        if simulation:self.ws.demo("RNA-Y330 SD PW")
        # A directly opened tool may be hidden from the workspace cycle.
        if self.prefs["active_page"] not in workspace_layout.page_names(self.prefs):
            target=workspace_layout.cycle_page(self.prefs,1,self.workspace_available) or "Tuning"
            self.prefs=appearance.normalize(workspace_layout.page_preferences(self.prefs,target))
        self.phase="idle";self.data={};self.history=deque(maxlen=6000);self.log=[];self.recording=False
        self.logsource="";self.lastseq=-1;self.starttime=time.monotonic();self.lastsample=0
        self.family_choices={};self.view="Split" if self.prefs["active_page"] in workspace_layout.LOG_FAMILIES else self.prefs["family_view"] if self.prefs["active_page"] in ("Fuel","Ignition","Lambda") else "2D";self.map_geom=None;self.drag=None;self.bench=None;self.closing=False
        self.surface_yaw=36.;self.surface_elevation=32.;self.surface_zoom=1.;self.surface_drag=None
        self.map_tools_visible=False;self.panel_drag=None;self.drop_target=None
        self.surface_job=None;self.surface_next=0.
        self.points=SurfaceEditor(self)
        self.value_job=None
        self.value_tip=None
        self.grid_items=[]
        self.inline=None;self.bin_path=None;self.plot_frozen=False;self.review=[];self.plot_keys=set(self.prefs["plot_signals"])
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
        if self.prefs["active_page"] in workspace_layout.TABS:self.activate_workspace()
        self.shortcuts();self.chrome.set_enabled(self.prefs["modern_chrome"]);titlebar_theme(self.root,self.prefs)
        if boot:boot.stage(94,"Restoring panel layout")
        self.root.after(8,self.tick)
        if self.auto_updates:self.root.after(1800,self.auto_check_updates)

    def _widgets(self):
        # Integrated status masthead and single-row command menu.
        dense=self.prefs["density"]=="Compact FHD"
        black=self.prefs["theme"]=="Track Black"
        self.map_colors=appearance.map_palette(self.prefs)
        mast_bg=theme_ui.TOP
        mast=tk.Frame(self.root,bg=mast_bg,height=32 if dense else 42);mast.pack(fill="x")
        brand=tk.Frame(mast,bg=mast_bg);brand.pack(side="left",padx=10 if dense else 16,pady=6 if dense else 7)
        logo=brand_mark(brand,theme_ui.ACCENT,theme_ui.WHITE);logo.pack(side="left",padx=(0,7))
        brandtext=label(brand,PRODUCT_NAME,15,theme_ui.WHITE,mast_bg);brandtext.config(font=title_font(FONT,17 if dense else 19));brandtext.pack(side="left")
        subtitle=label(mast,f"v{VERSION}",10,theme_ui.MUTED,mast_bg);subtitle.pack(side="left",padx=7 if dense else 10)
        if self.prefs["modern_chrome"] and os.name=="nt":
            for glyph,fn in (("×",self.close),("□",self.chrome.toggle_max),("—",self.chrome.minimize)):
                FlatButton(mast,glyph,fn,mast_bg,theme_ui.WHITE,"#c34343" if glyph=="×" else theme_ui.HOT,theme_ui.MUTED,FONT,11).pack(side="right",padx=2,pady=3)
        # Keep all live status visible, without a permanent command ribbon.
        self.lock_label=label(mast,"RAM / FLASH LOCKED",10,theme_ui.PALE,theme_ui.SELECTED);self.lock_label.pack(side="right",padx=(5,12),ipadx=8,ipady=3)
        self.rate=label(mast,"Native desktop",10,theme_ui.MUTED,mast_bg);self.rate.pack(side="right",padx=8)
        self.update_label=label(mast,self.update_text,10,theme_ui.BLUE,mast_bg);self.update_label.pack(side="right",padx=6)
        tk.Frame(mast,width=1,height=22,bg=theme_ui.EDGE).pack(side="left",padx=7,before=self.rate)
        self._make_menus(mast)
        self.tips_btn=button(mast," Tips   F1 ",self.open_tips)
        self.tips_btn.config(bg=theme_ui.SELECTED,fg=theme_ui.BLUE)
        self.tips_btn.pack(side="left",before=self.rate,padx=(7,3))
        self.message=label(mast,"Demo signals — no ECU attached",10,theme_ui.MUTED,mast_bg,anchor="w");self.message.pack(side="left",fill="x",expand=True,padx=8)
        strip=self.ribbon=frame(self.root,PANEL);strip.pack(fill="x",ipady=4 if dense else 6,pady=(1,0))
        tk.Frame(strip,width=5,bg=PANEL).pack(side="left")
        self.transport=tk.StringVar(value=getattr(self,"saved_transport","auto"))
        style=ttk.Style(self.root);style.theme_use("clam");configure_ui_fonts(self.root,self.prefs["font"])
        self.root.option_add("*Entry.selectBackground",ACCENT)
        self.root.option_add("*Entry.selectForeground",theme_ui.WHITE)
        self.root.option_add("*TCombobox*Listbox.background",CARD)
        self.root.option_add("*TCombobox*Listbox.foreground",FG)
        self.root.option_add("*TCombobox*Listbox.selectBackground",ACCENT)
        self.root.option_add("*TCombobox*Listbox.selectForeground",theme_ui.WHITE)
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
        self.pages=PageStrip(strip,self,(PANEL,FG,MUTED,LINE,TEAL))
        if self.prefs["show_workspace_button"]:self.pages.pack(side="left",fill="y",padx=3)

        self.page_rule=tk.Frame(strip,width=1,height=21,bg=LINE)
        self.page_rule.pack(side="left",padx=8)
        self.workspace_button=button(strip,self.prefs["active_page"]+" ▾",self.workspace_dropdown,False)
        self.focus_button=button(strip,"Focus  F11",self.toggle_map_focus)
        self.focus_button.pack(side="left",padx=3)
        self.sync_workspace_button()
        self.page_label=label(strip,"",9,MUTED);self.page_label.pack(side="left",fill="x",expand=True,padx=3)
        body=self.body=frame(self.root,BG);body.pack(fill="both",expand=True,padx=5 if dense else 10,pady=(3,5))
        side=frame(body,highlightthickness=1,highlightbackground=LINE)
        explorer_head=frame(side);explorer_head.pack(fill="x",padx=8,pady=(6,3))
        button(explorer_head,"‹",self.toggle_explorer).pack(side="right",padx=2)
        explorer_header=section_title(explorer_head,"map","CALIBRATION",FG,TEAL)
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
        self.map_size=label(heading,"",11,TEAL if self.prefs["theme"] in ("Track Hybrid","Track Black") else ACCENT,PANEL);self.map_size.config(font=title_font(FONT,11));self.map_size.pack(side="right",padx=4,ipadx=5,ipady=4)
        self.map_title=label(heading,"",14,FG);self.map_title.config(font=title_font(FONT,max(13,18+FONT_DELTA)),anchor="w");self.map_title.pack(side="left",fill="x",expand=True)
        self.bind_panel_header(heading,"map");self.bind_panel_header(self.map_title,"map")
        subhead=frame(central);subhead.pack(fill="x",padx=10)
        self.trace_delay_var=tk.StringVar(value=str(self.prefs["trace_delay_ms"]))
        self.trace_toggle_btn=button(subhead,"Trace ON" if self.prefs["trace_enabled"] else "Trace OFF",self.toggle_trace)
        self.trace_toggle_btn.pack(side="right",padx=2)
        delay=tk.Entry(subhead,textvariable=self.trace_delay_var,highlightcolor=ACCENT,highlightbackground=LINE,highlightthickness=1,width=5,bg=CARD,fg=FG,insertbackground=FG,relief="flat",font=font_spec(10))
        delay.pack(side="right",ipady=5,padx=(0,4));delay.bind("<Return>",self.set_trace_delay);delay.bind("<FocusOut>",self.set_trace_delay)
        label(subhead,"Delay ms",9,MUTED).pack(side="right",padx=3)
        self.cell_zoom_btn=button(subhead,f'Cells {self.prefs["cell_zoom"]}% ▾',self.cell_zoom_menu);self.cell_zoom_btn.pack(side="right",padx=4)
        self.sim_button=button(subhead,"Sim RAM ▾",self.sim_menu)
        self.map_sub=label(subhead,"",11,MUTED);self.map_sub.config(anchor="w");self.map_sub.pack(side="left",fill="x",expand=True)
        self.features=FeatureStrip(central,self.open_dtc)
        canvasbox=frame(central);self.canvasbox=canvasbox;canvasbox.pack(fill="both",expand=True,padx=6,pady=(3,0))
        canvasbox.columnconfigure(0,weight=1);canvasbox.rowconfigure(0,weight=1)
        self.map_font=new_table_font(self.prefs["cell_font"],self.root)
        self.table_fonts={self.prefs["cell_font"]:self.map_font}
        self.axis_font=new_table_font(11,self.root)
        self.canvas=tk.Canvas(canvasbox,bg=self.map_colors.bg if black else self.map_colors.panel,highlightthickness=0,bd=0,takefocus=True)
        self.canvas.grid(row=0,column=0,sticky="nsew")
        style.configure("Map.Horizontal.Modern.TScrollbar",arrowsize=14,width=14)
        style.map("Map.Horizontal.Modern.TScrollbar",background=[("disabled",self.map_colors.panel),("active",self.map_colors.accent),("!disabled",self.map_colors.muted)])
        self.xscroll=ttk.Scrollbar(canvasbox,orient="horizontal",command=self.canvas.xview,
                                   style="Map.Horizontal.Modern.TScrollbar",cursor="sb_h_double_arrow")
        self.yscroll=ttk.Scrollbar(canvasbox,orient="vertical",command=self.canvas.yview,style="Vertical.Modern.TScrollbar")
        self.xscroll.grid(row=1,column=0,sticky="ew");self.yscroll.grid(row=0,column=1,sticky="ns")
        self.canvas.configure(xscrollcommand=self.xscroll.set,yscrollcommand=self.yscroll.set)
        self.preview=tk.Canvas(canvasbox,bg=self.map_colors.bg if black else self.map_colors.panel,highlightthickness=1,highlightbackground=self.map_colors.line,bd=0,cursor="fleur",height=140)
        self.preview.grid(row=0,column=2,sticky="nsew",padx=(6,0));self.preview.grid_remove()
        canvasbox.columnconfigure(0,weight=3);canvasbox.columnconfigure(2,weight=0)
        self.preview.bind("<Configure>",lambda e:self.draw_preview())
        self.preview.bind("<Button-1>",self.begin_preview_drag)
        self.preview.bind("<ButtonRelease-1>",self.end_preview_drag)
        self.preview.bind("<B1-Motion>",self.drag_preview)
        self.preview.bind("<MouseWheel>",lambda e:self.zoom_preview(e.delta/120))
        self.preview.bind("<Button-4>",lambda e:self.zoom_preview(1));self.preview.bind("<Button-5>",lambda e:self.zoom_preview(-1))
        self.preview.bind("<Double-Button-1>",lambda e:self.reset_surface())
        self.preview_drag=None
        self.layout_map_view()
        canvasbox.bind("<Configure>",lambda e:self.resize_stack())
        self.table_pan=None
        self.wheel_pixels=[0.,0.]
        for widget in (self.canvas,self.xscroll):
            widget.bind("<MouseWheel>",self.map_wheel)
            widget.bind("<Button-4>",lambda e:self.map_wheel(e,1))
            widget.bind("<Button-5>",lambda e:self.map_wheel(e,-1))
        self.canvas.bind("<ButtonPress-2>",self.start_table_pan)
        self.canvas.bind("<B2-Motion>",self.move_table_pan)
        self.canvas.bind("<ButtonRelease-2>",self.stop_table_pan)
        self.canvas.bind("<FocusOut>",self.stop_table_pan,add="+")
        self.canvas.bind("<Button-3>",self.map_context)
        self._canvas_size=None
        self.canvas.bind("<Configure>",self.canvas_resized)
        self.canvas.bind("<Button-1>",self.select_cell);self.canvas.bind("<B1-Motion>",self.drag_cell)
        self.canvas.bind("<ButtonRelease-1>",self.end_map_drag)
        self.canvas.bind("<FocusOut>",lambda e:self.end_map_drag() if self.drag else None,add="+")
        self.canvas.bind("<Double-Button-1>",self.double_cell)
        self.canvas.bind("<KeyPress>",self.map_key)
        for letter,fn in (("a",self.select_all_cells),("c",self.copy_cells),("v",self.paste_cells)):
            for key in (letter,letter.upper()):self.canvas.bind(f"<Control-{key}>",fn)
        for c in (self.canvas,self.preview):
            c.bind("<Motion>",self.points.hover)
            c.bind("<Leave>",lambda e:e.widget.delete("vertex_hover"))
            c.bind("<Escape>",self.points.cancel)
            c.bind("<FocusOut>",self.points.cancel,add="+")
            c.bind("<Control-z>",lambda e:self.keyboard_undo())
            c.bind("<Prior>",lambda e:self.page_key("plus"))
            c.bind("<Next>",lambda e:self.page_key("minus"))
            for key,dr,dc in (("Up",-1,0),("Down",1,0),("Left",0,-1),("Right",0,1)):
                c.bind("<"+key+">",lambda e,dr=dr,dc=dc:self.key_cell(dr,dc,bool(e.state&1),e.widget))
        self.canvas.bind("<i>",lambda e:self.interpolate());self.canvas.bind("<I>",lambda e:self.interpolate())
        self.canvas.bind("<KP_Add>",lambda e:self.step_key("plus"));self.canvas.bind("<KP_Subtract>",lambda e:self.step_key("minus"))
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
        runtime_title=section_title(runtime_header,"runtime","RUNTIME",FG,TEAL)
        self.runtime_tab_btn=button(runtime_header,"Tab ▾",self.runtime_tab_menu)
        self.runtime_popup=None
        self.runtime_board_palette=(BG,PANEL,CARD,LINE,FG,MUTED,ACCENT,TEAL,RED)
        self.runtime_options=RuntimeButton(runtime_header,self.runtime_menu,self.runtime_board_palette)
        self.runtime_options.pack(side="right",padx=(4,0))
        self.runtime_fold=RuntimeButton(runtime_header,lambda:self.toggle_panel("telemetry"),self.runtime_board_palette,collapse=True)
        self.runtime_fold.pack(side="right")
        runtime_title.pack(side="left")
        if self.prefs["runtime_style"]=="Custom":
            self.runtime_tab_btn.pack(side="left",padx=5)
            self.runtime_tab_btn.config(text=self.active_runtime_tab()["name"]+" ▾")
        runtime_header.bind("<Configure>",lambda e:self.resize_runtime_header(e.width))
        self.bind_panel_header(runtime_header,"telemetry");self.bind_panel_header(runtime_title,"telemetry")
        # Keep white and user-selected colors readable on both light and dark chrome.
        signal_palette=appearance.PALETTES["Track Black"] if self.prefs["theme"] in ("Light","Soft Gray") else self.runtime_board_palette
        self.runtime_board=Instruments(right,self.runtime_signals(),
                                        signal_palette,FONT,self.prefs["font"],colors=self.prefs["channel_colors"],style=self.prefs["runtime_style"],custom_widgets=self.active_runtime_tab()["widgets"])
        self.runtime_board.pack(fill="both",expand=True,padx=(6,3),pady=(0,4))
        self.metric=self.runtime_board.views
        self.runtime_board.canvas.bind("<Button-3>",self.runtime_menu)
        runtime_header.bind("<Button-3>",self.runtime_menu)
        bottom=frame(body,highlightthickness=1,highlightbackground=LINE)
        phead=frame(bottom);phead.pack(fill="x",padx=10,pady=(7,6))
        plot_title=section_title(phead,"plot","DATALOG",FG,TEAL);plot_title.pack(side="left")
        self.bind_panel_header(phead,"graph");self.bind_panel_header(plot_title,"graph")
        button(phead,"Collapse",lambda:self.toggle_panel("graph")).pack(side="right",padx=2)
        button(phead,"Signals",self.choose_signals).pack(side="right",padx=2)
        button(phead,"Groups",self.open_graph_groups).pack(side="right",padx=2)
        button(phead,"Logging",self.open_log_viewer).pack(side="right",padx=2)
        self.cursor_badge=label(phead,"",10,TEAL);self.cursor_badge.pack(side="left",padx=(6,0))
        self.plot_legend=frame(phead,signal_palette[1]);self.plot_legend.pack(side="right",padx=5);self.graph_legend_keys=None
        plotbox=frame(bottom);plotbox.pack(fill="both",expand=True,padx=8)
        self.plot=tk.Canvas(plotbox,bg=signal_palette[0] if black else signal_palette[2],highlightthickness=0,bd=0,height=80)
        self.plot_scroll=ttk.Scrollbar(plotbox,orient="vertical",style="Vertical.Modern.TScrollbar",command=self.plot_scroll_event)
        self.plot.configure(yscrollcommand=self.plot_scroll.set)
        self.group_scroll_shown=False;self.plot_extent=None
        self.plot_renderer=RetainedPlot(self.plot,signal_palette[3],signal_palette[5],table_spec(11),self.prefs["channel_colors"]);self.banner_state=None
        self.plot_hover=None
        self.plot.bind("<Motion>",self.inspect_plot)
        self.plot.bind("<Leave>",self.leave_plot)
        self.plot.configure(cursor="crosshair")
        self.plot.pack(side="left",fill="both",expand=True);self.plot.bind("<Configure>",lambda e:self.mark_plot())
        self.plot_scroller=PixelScroll(self.plot,24,changed=self.mark_plot)
        self.plot_scroller.bind_wheel(self.plot,self.plot_scroll)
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
        self.map_log=MapLog(bottom,self,self.runtime_board_palette)
        self.workspace_widgets={"explorer":side,"map":central,"telemetry":right,"graph":bottom}
        self.divider=DockHandle(self,BG,MUTED,ACCENT)
        self.empty_workspace=EmptyWorkspace(body,self.connect,FG,MUTED,TEAL)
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
            self.save_display_preferences()
        self.place_workspace()
    def place_workspace(self):
        if not hasattr(self,"workspace_widgets"):return
        w,h=self.body.winfo_width(),self.body.winfo_height()
        if w<10 or h<10:return
        rects=settings_model.workspace_rectangles(self.prefs,w,h)
        if self.ws.empty and self.prefs["active_page"] not in ("Logging","Datalog"):
            rects={key:None for key in self.workspace_widgets}
            self.empty_workspace.place(relx=.5,rely=.47,anchor="center")
        else:self.empty_workspace.place_forget()
        if self.map_focus and not self.ws.empty:
            rects={"explorer":None,"telemetry":None,"graph":None,"map":(0,0,w,h)}
        for key,pane in self.workspace_widgets.items():
            rect=rects[key]
            if rect:pane.place(x=rect[0],y=rect[1],width=rect[2],height=rect[3])
            else:pane.place_forget()
        self.map_log.display(self.prefs["active_page"] if rects.get("graph") else None)
        self.divider.arrange(rects)
        if not self.panel_drag:self.page_label.config(text="")
        if self.log_viewer and self.log_viewer.visible:self.log_viewer.win.lift()
    def toggle_map_focus(self):
        if self.ws.empty or not self.can_switch_workspace() or self.prefs["active_page"]=="Logging":return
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
        if self.prefs["active_page"] in ("Fuel","Ignition","Lambda"):
            self.prefs["family_explorer_collapsed"]=self.prefs["explorer_collapsed"]
        self.save_display_preferences()
        self.place_workspace();self.draw_map();self.draw_plot()
    def workspace_available(self,name):
        return self.ws.empty or not workspace_layout.family(name) or bool(self.family_indices(name))
    def tuning_fallback(self):
        return next((n for n in workspace_layout.page_names(self.prefs)
                     if n!="Logging" and self.workspace_available(n)),"Tuning")
    def cycle_workspace(self,direction):
        if self.can_switch_workspace():
            name=workspace_layout.cycle_page(self.prefs,direction,self.workspace_available)
            if name and name!=self.prefs["active_page"]:self.switch_workspace(name)
    def extra_workspaces(self):
        names=workspace_layout.page_names(self.prefs)
        if not self.prefs["show_workspace_button"]:return names
        return [n for n in names if n not in workspace_layout.TABS]
    def sync_workspace_button(self):
        self.pages.sync()
        current=self.prefs["active_page"]
        self.workspace_button.config(text=("Workspaces" if current in workspace_layout.TABS else current)+" ▾")
        if not self.prefs["show_workspace_button"]:self.pages.pack_forget()
        elif not self.pages.winfo_manager():self.pages.pack(side="left",fill="y",before=self.page_rule)
        if not self.prefs["show_workspace_button"] or not self.extra_workspaces():self.workspace_button.pack_forget()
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
        if not self.workspace_available(name):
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
        if name in workspace_layout.LOG_FAMILIES:self.set_view("Split")
        elif name in ("Fuel","Ignition","Lambda"):self.set_view(self.prefs["family_view"])
        elif name!="Logging":self.set_view("2D")
        if persist:self.save_display_preferences()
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
            self.save_display_preferences()
        if self.ws.active is active and active is not None:
            self.ws.select(*selection)
            if self.view!=view:self.set_view(view)
            else:self.draw_map()
    def activate_workspace(self):
        name=self.prefs["active_page"]
        self.sync_workspace_button()
        self.focus_button.config(state="disabled" if self.ws.empty or name=="Logging" else "normal")
        if name=="Logging":
            self.empty_workspace.place_forget()
            self.map_log.display(None)
            self.map_log.from_logging=True
            if self.log_viewer:self.log_viewer.show()
            else:self.log_viewer=LogViewer(self)
            self.log_viewer.canvas.focus_set()
            return
        if self.log_viewer:self.log_viewer.hide()
        if not self.ws.empty and workspace_layout.family(name):
            options=self.family_indices(name)
            if not options:
                self.switch_workspace(self.tuning_fallback());return
            if options:
                preferred=self.family_choices.get(workspace_layout.family(name))
                idx=next((i for i in options if self.ws.maps[i].id==preferred),None)
                calibration=[i for i in options if self.ws.maps[i].offset is not None]
                if name not in workspace_layout.LOG_FAMILIES and calibration:
                    if idx not in calibration:idx=None
                if idx is None:
                    candidates=options if name in workspace_layout.LOG_FAMILIES else calibration or options
                    editable=[i for i in candidates if self.ws._can_edit_map(self.ws.maps[i],self.mode,self.phase)]
                    candidates=editable or candidates
                    idx=next((i for i in candidates if "low" in self.ws.maps[i].name.lower()),candidates[0])
                self.choose_map_index(idx)
        self.place_workspace();self.draw_map();self.draw_plot()
        self.canvas.focus_set()
    def family_indices(self,name):
        name=workspace_layout.family(name) or name
        def matches(m):
            if hasattr(m,"kp_number"):
                title=m.name.casefold()
                folder=m.kp_folder.casefold()
                if title.startswith("lambda"):return name=="Lambda"
                if folder.startswith(("ignition","knock")) or title.startswith("ignition"):return name=="Ignition"
                if folder=="fuel":return name=="Fuel"
                return False
            return m.id.startswith(("fuel","pw") if name=="Fuel" else ("ign",) if name=="Ignition" else ("lambda",))
        aliases=map_navigation.Navigation(self.ws).alias_targets
        return [i for i,m in enumerate(self.ws.maps) if i not in aliases and matches(m)]
    def family_menu(self):
        if self.ws.empty:return
        if getattr(self.ws.active,"phase5_review",False):
            menu=self._menu(self.cam_button)
            folder=self.ws.active.phase5_folder
            for i,m in enumerate(self.ws.maps):
                if map_navigation.phase5(m) and m.phase5_folder==folder:
                    menu.add_command(label=m.name,command=lambda i=i:self.choose_map_index(i))
            menu.add_separator()
            menu.add_command(label="Phase 6 MapPack…",command=self.open_phase5)
            menu.tk_popup(self.cam_button.winfo_rootx(),self.cam_button.winfo_rooty()+self.cam_button.winfo_height())
            return
        if hasattr(self.ws.active,"kp_number") and not workspace_layout.family(self.prefs["active_page"]):
            menu=self._menu(self.cam_button)
            pack=self.ws.kp_session[2]
            number=self.ws.active.kp_number
            navigation=map_navigation.Navigation(self.ws)
            node=navigation.node(self.ws.index)
            if node.startswith("m"):
                native=self.ws.maps[int(node[1:])]
                for i,m in enumerate(self.ws.maps):
                    if map_navigation.phase5(m) and m.phase5_folder==native.phase5_folder:
                        menu.add_command(label=m.name,command=lambda i=i:self.choose_map_index(i))
                menu.tk_popup(self.cam_button.winfo_rootx(),self.cam_button.winfo_rooty()+self.cam_button.winfo_height())
                return
            number=int(node[2:])
            group=next(g for g in navigation.groups(pack,"") if number in g.indices)
            for i in group.indices:
                menu.add_command(label=f"{i+1:03}  {pack.maps[i].name}",command=lambda i=i:self.open_kp_table(i))
            menu.tk_popup(self.cam_button.winfo_rootx(),self.cam_button.winfo_rooty()+self.cam_button.winfo_height())
            return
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
        for name in self.extra_workspaces():
            menu.add_command(label=name,command=lambda n=name:self.switch_workspace(n))
        menu.tk_popup(self.workspace_button.winfo_rootx(),self.workspace_button.winfo_rooty()+self.workspace_button.winfo_height())
    def toggle_panel(self,key):
        if not self.can_switch_workspace():return
        flag={"telemetry":"runtime_collapsed","graph":"datalog_collapsed"}[key]
        self.prefs[flag]=not self.prefs[flag]
        self.save_display_preferences()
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
    def resize_runtime_header(self,width):
        compact=width < (345 if self.prefs["runtime_style"]=="Custom" else 258)*self.runtime_options.scale
        self.runtime_options.set_compact(compact)
    def runtime_menu(self,e=None):
        if self.runtime_popup:
            self.runtime_popup.close()
            return
        key=None
        if e and e.widget==self.runtime_board.canvas:
            c=self.runtime_board.canvas;x,y=c.canvasx(e.x),c.canvasy(e.y)
            key=next((k for k,(a,b,w,h) in self.runtime_board.rects.items() if a<=x<a+w and b<=y<b+h),None)
        return RuntimeOptions(self,e,key)
    def refresh_runtime_board(self):
        custom=self.prefs["runtime_style"]=="Custom"
        if custom:
            if not self.runtime_tab_btn.winfo_manager():self.runtime_tab_btn.pack(side="left",padx=5)
            self.runtime_tab_btn.config(text=self.active_runtime_tab()["name"]+" ▾")
        else:self.runtime_tab_btn.pack_forget()
        self.resize_runtime_header(self.runtime_options.master.winfo_width())
        self.runtime_board.configure_signals(self.runtime_signals(),self.prefs["runtime_style"],self.active_runtime_tab()["widgets"])
        self.metric=self.runtime_board.views;self.update_metrics(self.data)
    def settings_warning(self,detail):
        if not self.settings_error:
            self.settings_error=True
            messagebox.showwarning("Settings",detail,parent=self.root)
    def save_display_preferences(self):
        if not self.persist_preferences:return
        try:
            appearance.save(self.prefs)
            self.settings_error=False
        except OSError as exc:
            self.settings_warning(f"Could not save all settings in {appearance.settings_path().parent}. "
                                  f"Check folder permissions and free space.\n{exc}")
    def channel_color(self,key):
        return channel_color(self.prefs["channel_colors"],key)
    def open_channel_colors(self,key=None):
        from channel_colors import ChannelColors
        return ChannelColors(self,key)
    def configure_channel_colors(self,colors):
        prefs=appearance.normalize({**self.prefs,"channel_colors":colors})
        if self.persist_preferences:appearance.save(prefs)
        self.prefs=prefs
        self.runtime_board.set_colors(prefs["channel_colors"])
        self.plot_renderer.set_colors(prefs["channel_colors"])
        self.map_log.schedule()
        self.draw_plot()
        if self.log_viewer and not self.log_viewer.closed:self.log_viewer.refresh_colors()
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
        return RuntimeChannels(self)
    def open_map_menu(self):
        menu=tk.Menu(self.root,tearoff=False,bg=PANEL,fg=FG,activebackground=ACCENT,activeforeground="#ffffff")
        menu.add_command(label="Show calibration explorer" if self.prefs.get("explorer_collapsed") else "Hide calibration explorer",command=self.toggle_explorer,state="normal" if self.prefs["sidebar"] else "disabled")
        menu.add_separator()
        options=self.family_indices(self.prefs["active_page"]) if workspace_layout.family(self.prefs["active_page"]) else range(len(self.ws.maps))
        for i in options:
            if not hasattr(self.ws.maps[i],"kp_number") and not getattr(self.ws.maps[i],"phase5_review",False):
                menu.add_command(label=self.ws.maps[i].name,command=lambda i=i:self.choose_map_index(i))
        if getattr(self.ws,"phase5_profile",None):
            menu.add_separator()
            menu.add_command(label="RNA Phase 6 MapPack…",command=self.open_phase5)
        if kp_ui.current(self.ws):
            menu.add_separator()
            menu.add_command(label="Browse MapPack…",command=self.browse_kp)
        menu.tk_popup(self.root.winfo_pointerx(),self.root.winfo_pointery())
    def open_kp_table(self,number,keep_family=False):
        session=kp_ui.current(self.ws)
        if not session:return
        binding=self.ws.kp_binding
        if binding is None:
            self.browse_kp(number)
            return
        if number not in binding.targets:
            messagebox.showinfo("MapPack",binding.errors.get(number,"No matching table."),parent=self.root)
            return
        if self.inline:
            self.commit_inline(0,0)
            if self.inline:return
        if not self.can_switch_workspace() or self.points.drag:return
        target=binding.targets[number]
        table=self.ws.maps[target]
        if not keep_family and (self.prefs["active_page"]!="Tuning" or self.prefs.get("explorer_collapsed")
                or not self.prefs.get("sidebar",True) or self.map_focus):
            self.switch_workspace("Tuning",persist=False)
        if keep_family:
            family=workspace_layout.family(self.prefs["active_page"])
            if family:self.family_choices[family]=table.id
        if not hasattr(table,"kp_number"):
            self.choose_map_index(target)
            self.canvas.focus_set()
            return
        self.end_map_drag()
        self.ws.choose(target)
        self.step.set(f"{table.kp_step:.10f}".rstrip("0").rstrip("."))
        node=map_navigation.Navigation(self.ws).node(target)
        if not self.nav.exists(node):self.finder.query.set("")
        if self.nav.exists(node):
            self.nav.selection_set(node)
            self.nav.see(node)
        self.canvas.xview_moveto(0);self.canvas.yview_moveto(0)
        if self.view!="2D" and min(table.rows,table.cols)==1:self.set_view("2D")
        else:self.draw_map()
        self.canvas.focus_set()

    def choose_map_index(self,i):
        if not 0<=i<len(self.ws.maps):return
        m=self.ws.maps[i]
        if getattr(m,"phase5_review",False):
            if not self.can_switch_workspace():return
            if self.prefs["active_page"]!="Tuning":self.switch_workspace("Tuning",persist=False)
            self.cancel_inline();self.ws.choose(i);self.step.set("1")
            if not self.nav.exists(f"m{i}"):self.finder.query.set("")
            self.canvas.xview_moveto(0);self.canvas.yview_moveto(0)
            if self.nav.exists(f"m{i}"):
                self.nav.selection_set(f"m{i}");self.nav.see(f"m{i}")
            if self.view!="2D" and min(m.rows,m.cols)==1:self.set_view("2D")
            else:self.draw_map()
            return
        if hasattr(m,"kp_number"):
            page=self.prefs["active_page"]
            self.open_kp_table(m.kp_number,keep_family=bool(workspace_layout.family(page) and i in self.family_indices(page)))
            return
        family="Fuel" if m.id.startswith(("fuel","pw")) else "Ignition" if m.id.startswith("ign") else "Lambda"
        self.family_choices[family]=m.id
        active=self.prefs["active_page"]
        if active in workspace_layout.LOG_FAMILIES and workspace_layout.family(active)!=family:
            self.switch_workspace(family+" Log" if family in ("Fuel","Ignition") else family)
            return
        if self.prefs["active_page"] in ("Fuel","Ignition","Lambda") and self.prefs["active_page"]!=family:
            # These three pages have the same layout. Retain collapsed panels and the active view.
            self.prefs["active_page"]=self.last_tuning_page=family
            self.sync_workspace_button()
            self.save_display_preferences()
        self.cancel_inline();self.ws.choose(i)
        self.step.set(str(10**(-m.dp)) if m.dp else "1")
        node=map_navigation.Navigation(self.ws).node(i)
        if not self.nav.exists(node):self.finder.query.set("")
        self.canvas.xview_moveto(0);self.canvas.yview_moveto(0)
        if self.nav.exists(node):self.nav.selection_set(node);self.nav.see(node)
        self.draw_map()
    def _menu(self,parent,**kwargs):
        return tk.Menu(parent,tearoff=False,bg=PANEL,fg=FG,activebackground=ACCENT,activeforeground="#ffffff",
                       disabledforeground=MUTED,font=font_spec(max(9,10+FONT_DELTA)),borderwidth=1,**kwargs)
    def _make_menus(self,strip):
        # Native menus remain the single source of labels, states, shortcuts and actions.
        all_actions={
            "File":[
                ("open_btn","Open BIN…",self.open_bin,"Ctrl+O"),
                ("kp_import","Import MapPack (.kp)…",lambda:kp_ui.choose(self,sys.modules[__name__]),""),
                ("kp_browse","Browse MapPack…",self.browse_kp,""),
                ("phase5_audit","RNA Phase 6 MapPack…",self.open_phase5,""),
                ("hex_dump","Hexdump…",self.open_hexdump,"Ctrl+H"),
                ("import_library","Import Library ZIP…",self.import_library,""),
                ("ori_files","ORI Library…",lambda:self.choose_calibration("ORI"),""),
                ("sd_files","Speed Density…",lambda:self.choose_calibration("SD"),""),
                ("draft_load","Open tuning draft…",lambda: self.tuning_draft(True),""),
                ("demo_btn","Demo profile…",self.choose_demo,""),
                ("save_btn","Save BIN copy…",self.save_bin,"Ctrl+S"),
                ("export_bin","Save edited BIN as…",self.export_edited_bin,"Ctrl+Shift+S"),
                ("close_bin","Close BIN",self.close_bin,"Ctrl+W"),
                ("ribbon_map","Export map CSV…",self.export_map,""),
                ("ribbon_audit","Export edit audit…",self.export_audit,""),
                ("bind_axis","Export BIN axes…",lambda: open_axes(self, True),""),
            ],
            "Edit":[
                ("find_map","Find map",self.focus_search,"Ctrl+F"),
                ("edit_undo","Undo",self.keyboard_undo,"Ctrl+Z"),
                ("edit_all","Select all cells",self.select_all_cells,"Ctrl+A"),
                ("edit_copy","Copy",self.copy_cells,"Ctrl+C"),
                ("edit_paste","Paste",self.paste_cells,"Ctrl+V"),
                ("edit_set","Set value…",lambda: self.edit('set'),""),
                ("edit_interp","Interpolate",self.interpolate,"I"),
                ("map_tools","Map tools",self.toggle_map_tools,""),
                ("edit_axes","Edit demo axes…",lambda: open_axes(self),""),
            ],
            "ECU":[
                ("can_parameters","Honda Auto Scan",self.open_can_parameters,""),
                ("adapter_select","J2534 adapter…",self.open_adapter,""),
                ("ori_compare","ORI / Compare",self.open_ori,""),
                ("dtc_preview","DTC…",self.open_dtc,""),
                ("file_profiles","File profiles…",self.open_file_profiles,""),
                ("program_btn","ECU Programming",self.open_programming,""),
                ("bench_btn","RAM Bench",self.open_bench,""),
            ],
            "Datalog":[
                ("ribbon_signals","Signals & refresh…",self.choose_signals,""),
                ("ribbon_pause","Pause / Resume",self.pause_plot,"P"),
                ("log_analysis","Open log CSV…",self.open_log_csv,""),
                ("ribbon_log","Export log CSV…",self.export_log,""),
                ("engineering_studio","Engineering Studio",self.open_studio,""),
            ],
            "Settings":[
                ("appearance_btn","Appearance",self.open_settings,""),
                ("workspace_visibility","Workspace tabs",self.open_workspace_visibility,""),
                ("layout_menu","Layout",None,""),
                ("settings_folder","Open settings folder",self.open_settings_folder,""),
                ("update_btn","Updates",self.open_update_settings,""),
            ],
        }
        self.tabs={};self.menus={};self.menu_entries={}
        self.layout_var=tk.StringVar(master=self.root,value=self.prefs["active_page"])
        bar=strip.cget("bg")
        self.menu_panel=MenuPanel(self,bar,ACCENT,max(14,min(17,15+FONT_DELTA)))
        for name,actions in all_actions.items():
            mb=tk.Menubutton(strip,text=name,bg=bar,fg=theme_ui.WHITE,activebackground=theme_ui.SELECTED,activeforeground=theme_ui.BLUE,
                             font=font_spec(max(13,min(16,14+FONT_DELTA))),relief="flat",bd=0,highlightthickness=1,
                             highlightbackground=bar,highlightcolor=ACCENT,padx=10 if FlatButton.compact else 12,pady=5,takefocus=True,indicatoron=False,cursor="hand2")
            menu=self._menu(mb,postcommand=self.refresh_menu_states);mb.configure(menu=menu)
            mb.pack(side="left",padx=(1,0),before=self.rate)
            self.menu_panel.attach(mb,name)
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
        if not self.prefs["show_workspace_button"]:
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
            if name in ("kp_import","kp_browse"):
                enable=enable and self.update_idle() and self.can_switch_workspace() and (name=="kp_import" or kp_ui.current(self.ws) is not None)
            if name=="phase5_audit":enable=bool(enable and self.ws.raw is not None and self.ws.name in rna_phase5.SUPPORTED_SW and self.can_switch_workspace())
            if name=="hex_dump":
                enable=bool(enable and self.update_idle() and self.can_switch_workspace() and not hexdump.source_error(self.ws))
            if name=="close_bin":enable=self.can_close_bin()
            if name in ("sd_files","ori_files"):enable=enable and self.collection.path.is_file()
            if name=="find_map":enable=self.can_switch_workspace() and self.prefs["active_page"]!="Logging"
            if name in ("log_analysis","can_parameters"):enable=not self.bench and not self.programming and not self.update_busy
            if name=="dtc_preview":enable=self.can_open_dtc()
            if name=="file_profiles":enable=self.update_idle() and not self.update_busy
            if name=="adapter_select":enable=self.adapter_idle()
            if name=="ori_compare":
                enable=self.can_open_ori()
                menu.entryconfigure(index,label="ORI / Compare"+("  ·  "+self.ori.name[-4:] if self.ori.reference else ""))
            if name=="engineering_studio":enable=self.update_idle() and not self.update_busy and not self.ws.empty
            if name=="log_analysis":enable=enable and not self.studio and self.can_switch_workspace()
            if name=="export_bin":
                enable=bool(enable and self.phase=="idle" and not self.recording and not bin_export.source_error(self.ws))
            if name=="save_btn":
                menu.entryconfigure(index,label="Save tuning draft…" if self.ws.tune_source else "Save BIN copy…")
            if name=="draft_load" or (name=="save_btn" and self.ws.tune_source):
                enable=self.can_save_tuning_draft()
            elif name=="save_btn":enable=enable and not self.ws.protected and self.ws.bin_badge=="ORI BIN" and not self.ws.tune_source
            if name=="edit_undo":enable=self.can_edit_values() and bool(self.ws.undo)
            elif name.startswith("edit_"):enable=self.can_edit()
            if name=="edit_axes" and self.ws.tune_source:enable=False
            if name in ("edit_all","edit_copy"):enable=self.table_visible()
            if name.startswith("ribbon_") and name not in ("ribbon_audit","ribbon_map"):enable=not self.bench and not self.programming and not self.update_busy
            if self.ws.empty and name in ("find_map","map_tools","bind_axis","ribbon_map","ribbon_audit","engineering_studio"):
                enable=False
            menu.entryconfigure(index,state="normal" if enable else "disabled")
    def choose_demo(self):
        if self.phase in ("connecting","live","stopping") or self.bench or self.programming:return
        win=tk.Toplevel(self.root);win.title("Demo workspace");win.configure(bg=BG);win.transient(self.root);win.grab_set()
        label(win,"Demo profile",18,FG,BG).pack(anchor="w",padx=18,pady=(14,9))
        card=frame(win)
        card.pack(fill="x",padx=16,pady=(0,9))
        label(card,"RNA    /    Direct PW    ·    20 × 20    ·    16-bit",14,TEAL).pack(anchor="w",padx=14,pady=(10,4))
        label(card,"TOUT sample    ·    Low and High cam share the same starting values.",10,MUTED).pack(anchor="w",padx=14)
        label(card,"258 log medians    /    51 interpolated    /    91 model values",10,MUTED).pack(anchor="w",padx=14)
        row=frame(card);row.pack(fill="x",padx=14,pady=12)
        cal=ttk.Combobox(row,values=tuple(rna_tout.BIN_SHA256),state="readonly",width=10,font=font_spec(13))
        cal.set(rna_tout.PROFILES.get(self.ws.demo_profile,"Y330"))
        cal.pack(side="left",fill="x",expand=True,padx=(0,10))
        def choose(profile):
            win.destroy()
            self.reset_demo(profile)
        button(row,"Open TOUT demo",lambda:choose(f"RNA-{cal.get()} SD PW"),True).pack(side="right")
        if recovery.folder().is_dir():
            button(win,"Open demo backup…",lambda:(win.destroy(),self.open_demo_backup())).pack(fill="x",padx=16,pady=3)
        for title,profile in (("RNA Y330   ·   Blank Direct PW","RNA-Y330 blank"),("RB7 Z530   ·   Blank Direct PW","RB7-Z530 SD PW"),("Stock Honda   ·   Fuel 8-bit","Stock Honda")):
            button(win,title,lambda p=profile:choose(p)).pack(fill="x",padx=16,pady=3)
        label(win,"Simulation only    ·    TOUT is not validated base PW    ·    Flash locked",10,RED,BG).pack(padx=18,pady=12)
        win.bind("<Escape>",lambda e:win.destroy())
        win.update_idletasks()
        wx=self.root.winfo_rootx()+(self.root.winfo_width()-win.winfo_reqwidth())//2
        wy=self.root.winfo_rooty()+(self.root.winfo_height()-win.winfo_reqheight())//2
        win.geometry(f"+{max(0,wx)}+{max(0,wy)}")
        return win
    def refresh_workspace(self):
        self.project.config(text=self.ws.name)
        self.features.show(ori_features.from_workspace(self.ws),self.canvasbox,self.ws.bin_badge,self.ws.name)
        self.finder.query.set("")
        self.place_workspace()
        self.draw_map()
    def browse_kp(self,index=None):
        session=kp_ui.current(self.ws)
        if session and self.update_idle() and not self.update_busy and not self.root.grab_current():
            return kp_ui.Browser(self,sys.modules[__name__],session[1],session[2],index)
    def open_phase5(self):
        if self.root.grab_current() or not self.update_idle() or self.update_busy or not self.can_switch_workspace():return
        if not getattr(self.ws,"phase5_profile",None):
            messagebox.showinfo("RNA Phase 6 MapPack",getattr(self.ws,"phase5_status","") or
                                "Open a verified supported ORI BIN. Existing native MOD / SD tables are unchanged.",
                                parent=self.root)
            return
        return phase5_ui.AuditWindow(self,sys.modules[__name__])
    def filter_maps(self):
        session=kp_ui.current(self.ws)
        query=self.finder.query.get().strip()
        navigation=map_navigation.Navigation(self.ws)
        if session and session is getattr(self,"_kp_last",None) and self.nav.exists("kp_group"):
            if not self._kp_filtering:
                self._kp_expanded={int(node.rsplit("_",1)[1]) for node in self.nav.get_children("kp_group")
                                   if self.nav.item(node,"open")}
                self._kp_root_open=self.nav.item("kp_group","open")
        else:
            self._kp_expanded=set()
            self._kp_root_open=True
        self._kp_last=session
        self._kp_filtering=bool(query)
        review_root_open=not self.nav.exists("phase5_group") or self.nav.item("phase5_group","open")
        review_expanded={self.nav.item(n,"text") for n in self.nav.get_children("phase5_group") if self.nav.item(n,"open")} if self.nav.exists("phase5_group") else set()
        self.nav.delete(*self.nav.get_children())
        groups={}
        review_groups={}
        for i,m in enumerate(self.ws.maps):
            if not map_navigation.visible_in_explorer(m):continue
            if hasattr(m,"kp_number") or i in navigation.native:continue
            if not match_map(m,query) and not (session and navigation.native_search(i,session[2],query)):continue
            group=map_group(m)
            if map_navigation.phase5(m):
                if "Phase5" not in groups:
                    groups["Phase5"]="phase5_group"
                    count=sum(map_navigation.phase5(t) and map_navigation.visible_in_explorer(t) for t in self.ws.maps)
                    self.nav.insert("","end",iid="phase5_group",text=f"RNA MapPack · {count}",open=bool(query) or bool(review_root_open),tags=("group",))
                if group not in review_groups:
                    node=review_groups[group]="phase5_folder_"+str(len(review_groups))
                    self.nav.insert("phase5_group","end",iid=node,text=group,open=bool(query) or group in review_expanded,tags=("group",))
                changed=any(a!=b for a,b in zip(m.cells,m.original))
                bits=("RO · " if getattr(m,"phase5_review",False) else "")+m.bits.replace(" BE","")
                self.nav.insert(review_groups[group],"end",iid=f"m{i}",text=("• " if changed else "")+m.name,values=(bits,))
                continue
            if group not in groups:
                groups[group]="group"+str(len(groups));self.nav.insert("","end",iid=groups[group],text=group,open=True,tags=("group",))
            changed=not is_live_table(m) and any(a!=b for a,b in zip(m.cells,m.original))
            name=map_label(m)
            self.nav.insert(groups[group],"end",iid=f"m{i}",text=("• " if changed else "")+name,values=(m.bits.replace(" BE",""),))
        if session:
            pack=session[2]
            folders=navigation.groups(pack,query)
            if folders:
                groups["KP"]="kp_group"
                count=sum(len(g.indices) for g in folders)
                self.nav.insert("","end",iid="kp_group",text=f"MapPack · {len(folders)}",
                                values=(str(count),),open=bool(query) or self._kp_root_open,tags=("group",))
                expanded={g.key for g in folders} if query else self._kp_expanded
                kp_ui.populate(self.nav,"kp_group",pack,folders,expanded)
                self.mark_kp_changes()
        node=navigation.node(self.ws.index)
        if self.nav.exists(node):
            self.nav.selection_set(node)
            self.nav.see(node)
        if not groups:self.nav.insert("","end",iid="empty",text="No maps found")
    def choose_match(self):
        ids=[i for i in range(len(self.ws.maps)) if self.nav.exists(f"m{i}")]
        if ids:
            self.choose_map_index(ids[0])
            self.canvas.focus_set()
        elif self.nav.exists("kp_group"):
            folder=self.nav.get_children("kp_group")[0]
            self.open_kp_table(kp_ui.map_index(self.nav.get_children(folder)[0]))
        else:self.root.bell()
        return "break"
    def clear_map_search(self):
        self.finder.query.set("");self.canvas.focus_set();return "break"
    def focus_search(self):
        if self.ws.empty:return
        if not self.can_switch_workspace() or self.prefs["active_page"]=="Logging":return
        if self.map_focus:self.toggle_map_focus()
        if self.prefs.get("explorer_collapsed"):self.toggle_explorer()
        if not self.prefs["sidebar"] or (self.prefs["workspace"] and not self.prefs["workspace"]["explorer"]):self.open_map_menu();return
        self.finder.entry.focus_set();self.finder.entry.select_range(0,"end")
    def select_map(self,event=None):
        selected=self.nav.selection()
        if selected and selected[0]==map_navigation.Navigation(self.ws).node(self.ws.index):return
        kp_index=kp_ui.map_index(selected[0]) if selected else None
        if kp_index is not None:
            if kp_index!=getattr(self.ws.active,"kp_number",None):
                if self.ws.kp_binding is None:self.nav.selection_remove(selected[0])
                self.open_kp_table(kp_index)
            return
        if selected and selected[0].startswith("m"):
            i=int(selected[0][1:])
            if i!=self.ws.index:
                self.choose_map_index(i)
    def show_map_tools(self,visible):
        self.map_tools_visible=bool(visible)
        if visible:
            # Reserve space for the controls before the stacked graph gets its
            # preferred size, even in a short window with Windows scrollbars.
            self.selection.pack(side="bottom",anchor="w",padx=10,pady=(0,5),before=self.canvasbox)
            self.editbar.pack(side="bottom",fill="x",padx=8,pady=(2,3),before=self.canvasbox)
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
        self.stop_table_pan()
        self.stop_edge_scroll();self.cancel_inline();self.view=v;self.surface_drag=None;self.preview_drag=None;self.drag=None
        for name,b in self.view_buttons.items():b.config(bg=ACCENT if name==v else CARD,fg="#ffffff" if name==v else FG)
        if self.prefs["active_page"] in ("Fuel","Ignition","Lambda"):
            self.prefs["family_view"]=v
            self.save_display_preferences()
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
        self.save_display_preferences()
    def draw_preview(self):
        if self.view not in ("Split","Stack") or not self.ws.active or self.preview.winfo_width()<80:return
        c=self.preview;m=self.ws.active;w,h=c.winfo_width(),c.winfo_height()
        if h<70:return
        self.flush_values()
        self.cancel_surface()
        self.points.cancel()
        c.delete("all");vs=[v for v in m.cells if v is not None];lo=min(vs,default=0);hi=max(vs,default=1)
        self.draw_surface(c,m,w,h,lo,hi,compact=True)
    def camera(self):
        return self.surface_yaw,self.surface_elevation,self.surface_zoom

    def cancel_surface(self):
        if self.surface_job is not None:
            self.root.after_cancel(self.surface_job)
            self.surface_job=None

    def request_surface(self):
        # Keep the newest pose, not a backlog of B1-Motion/wheel events.
        if self.surface_job is not None:return
        delay=self.surface_next-time.monotonic()
        if delay<=0:self.paint_camera()
        else:self.surface_job=self.root.after(math.ceil(delay*1000),self.paint_camera)

    def flush_surface(self):
        self.cancel_surface()
        self.paint_camera()

    def paint_camera(self):
        self.surface_job=None
        if self.closing or not self.ws.active or self.view=="2D":return
        c=self.canvas if self.view=="3D" else self.preview
        layer=getattr(c,"surface_layer",None)
        if layer is None or c.surface_map is not self.ws.active:return
        self.surface_next=time.monotonic()+1/60
        if layer.move(c,self.camera()):
            if getattr(self.ws.active,"observed",None):self.j040_points(c,self.ws.active)
            self.points.clear(c)
            self.move_point(c,self.ws.sel)

    def begin_preview_drag(self,e):
        self.preview_drag=None
        if self.points.begin(self.preview,e):return "break"
        self.preview_drag=(e.x,e.y,self.surface_yaw,self.surface_elevation)
        self.surface_next=0.

    def end_preview_drag(self,e=None):
        if self.points.drag:return self.points.finish(e)
        if self.preview_drag and self.surface_job is not None:self.flush_surface()
        self.preview_drag=None

    def drag_preview(self,e):
        if self.points.drag:return self.points.motion(e)
        if self.preview_drag:
            x,y,yaw,elevation=self.preview_drag
            self.surface_yaw=(yaw+(e.x-x)*.6)%360
            self.surface_elevation=max(12,min(75,elevation+(e.y-y)*.4))
            self.request_surface()

    def zoom_preview(self,steps):
        if self.points.drag:return "break"
        zoom=max(.65,min(1.8,self.surface_zoom*1.12**steps))
        if self.surface_zoom!=zoom:
            self.surface_zoom=zoom
            self.request_surface()
        return "break"

    def reset_surface(self):
        self.points.cancel()
        if self.points.canvas() is not None:self.points.clear(self.points.canvas())
        self.surface_drag=self.preview_drag=None
        self.surface_yaw=36.;self.surface_elevation=32.;self.surface_zoom=1.
        self.flush_surface()

    def map_wheel(self,e,direction=None):
        steps=direction if direction is not None else e.delta/120
        if self.view=="3D":return self.zoom_preview(steps)
        if not self.table_visible() or self.table_pan or self.points.drag:return "break"
        c=self.canvas
        _,top,cw,ch=self.map_geom
        across=(getattr(e,"widget",None) is self.xscroll or getattr(e,"state",0)&1
                or (c.canvasy(getattr(e,"y",top))<top and c.xview()!=(0.,1.))
                or c.yview()==(0.,1.))
        # Use pixels instead of truncating partial wheel detents from a touchpad.
        axis=0 if across else 1
        first,last=(c.xview if across else c.yview)()
        if last-first>=1:return "break"
        distance=self.wheel_pixels[axis]-steps*(cw if across else 2*ch)
        pixels=round(distance)
        self.wheel_pixels[axis]=distance-pixels
        if pixels:
            span=c.winfo_width() if across else c.winfo_height()
            (c.xview_moveto if across else c.yview_moveto)(first+pixels*(last-first)/max(1,span))
        return "break"

    def start_table_pan(self,e):
        if (not self.table_visible() or self.drag or self.inline or self.points.drag
                or self.canvas.xview()==(0.,1.)):return "break"
        self.canvas.focus_set()
        self.table_pan=(e.x,self.canvas.canvasx(0),self.canvas.cget("cursor"))
        self.canvas.configure(cursor="sb_h_double_arrow")
        return "break"

    def move_table_pan(self,e):
        if self.table_pan and self.table_visible():
            x,origin,_=self.table_pan
            first,last=self.canvas.xview()
            self.canvas.xview_moveto((origin+x-e.x)*(last-first)/max(1,self.canvas.winfo_width()))
        return "break"

    def stop_table_pan(self,e=None):
        if self.table_pan:
            self.canvas.configure(cursor=self.table_pan[2])
            self.table_pan=None

    def end_map_drag(self,e=None):
        self.stop_table_pan()
        if self.points.drag:return self.points.finish(e)
        if self.surface_drag and self.surface_job is not None:self.flush_surface()
        self.stop_edge_scroll()
        self.flush_selection()
        if self.drag and self.view in ("Stack","Split") and getattr(self.preview,"surface_map",None) is self.ws.active and self.ws.sha is None and not jtrace.tagged(self.ws.active):
            sections(self.preview,self.ws.active,self.ws.sel)
        self.drag=None;self.surface_drag=None

    def move_point(self,c,selection):
        point=c.surface_points.get(selection[2:])
        if self.ws.sha is None and not self.drag and not jtrace.tagged(self.ws.active):sections(c,self.ws.active,selection)
        if point!=c.last_marker:
            for marker,radius in zip(c.surface_marker,(6,5)):
                if point:
                    x,y,_=point
                    c.coords(marker,x-radius,y-radius,x+radius,y+radius)
                if bool(point)!=bool(c.last_marker):
                    c.itemconfigure(marker,state="normal" if point else "hidden")
            c.last_marker=point
        self.surface_readout(c,selection)

    def surface_readout(self,c,selection):
        m=c.surface_map
        drag=self.points.drag
        linked=self.map_log.cell() if self.map_log.page and m is self.ws.active else None
        if not self.map_log.page and jtrace.tagged(m) and m is self.ws.active:
            linked=self.last_cursor
        point=c.surface_points.get(linked)
        if linked is not None and getattr(m,"observed",None):
            point=self.j040_point(c,m,*linked)
        if point!=c.log_point:
            c.log_point=point
            if point:
                x,y,_=point
                c.coords(c.log_marker,x-7,y-7,x+7,y+7)
            c.itemconfigure(c.log_marker,state="normal" if point else "hidden")
        # The moving marker follows telemetry. Keep the editable cell readout on the selection.
        trace=linked is not None and not drag and not self.drag and not self.inline and not getattr(m,"file_ignition",False)
        r,k=linked if trace else selection[2:]
        preview=drag and not drag.browse and drag.canvas is c and drag.key==(r,k) and drag.table is m
        value=drag.current if preview else m.cells[r*m.cols+k]
        state=(r,k,value,trace)
        if state!=c.readout_state:
            changed_axes=c.readout_state is None or c.readout_state[:2]!=(r,k) or c.readout_state[3]!=trace
            c.readout_state=state
            c.surface_value.configure(text=f"{fmt(value,m.display_dp)} {m.unit}".rstrip(),fg=self.prefs["trace_color"] if trace else self.map_colors.readout)
            if not changed_axes:return
            axes=f"{m.x[k]} rpm   /   {m.y[r]} kPa" if self.ws.sha is None or jtrace.has_axes(m) or m.bin_axes else f"Row {r+1}   /   Column {k+1}"
            if hasattr(m,"kp_axes"):
                axes=f"X   {axis_text(m,0,m.x[k])} {m.kp_axes[0]}   /   Y   {axis_text(m,1,m.y[r])} {m.kp_axes[1]}"
            if trace:
                xs,ys=trace_axes(self.ws)
                axes=f"TRACE    {xs[k]:g} rpm   /   {ys[r]:g} kPa"
            c.surface_axes.configure(text=axes)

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
        if self.view in ("Stack","Split"):self.points.clear(self.preview)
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
        c.coords(self.range_halo,x+2,y+2,u-2,v-2)
        c.coords(self.range_edge,x+2,y+2,u-2,v-2)
        ex=left+(k+1)*w;ey=top+(r+1)*h
        c.coords(self.range_handle,ex-5,ey-5,ex,ey)
        self.painted_selection=self.ws.sel
        self.show_selection_value()

    def show_selection_value(self):
        a,b,r,k=self.ws.sel
        m=self.ws.active
        if self.ws.sha is None and not jtrace.tagged(m):
            note=rna_tout.cell_note(m,r*m.cols+k) if self.ws.tout_cal else "Demo axes"
            inc=f"     ·     PgUp / PgDn   ±{m.page_step} {m.unit.split()[0]}" if m.page_step and self.can_edit_values() else ""
            self.map_sub.config(text=f"SELECTED      {m.x[k]} rpm     /     {m.y[r]} kPa     /     {fmt(m.cells[r*m.cols+k],m.display_dp)} {m.unit}       ·       {note}{inc}")

        self.inspector.show(m,self.ws.sel,self.ws.sha is not None)
        count=(abs(a-r)+1)*(abs(b-k)+1)
        i=r*m.cols+k
        if getattr(m,"phase5_review",False):
            raw=getattr(m,"phase6_raw",m.cells)[i]
            self.selection.config(text=f"{count} selected  ·  Row {r+1} / Column {k+1}  ·  {fmt(m.cells[i],m.display_dp)} {m.unit}  ·  Raw {raw}  ·  Read only")
            return
        if hasattr(m,"kp_number"):
            before,after=m.original[i],m.cells[i]
            raw=m.kp_codec.raw(after)
            raw_text=f"{m.kp_codec.raw(before)} → {raw}" if before!=after else str(raw)
            self.selection.config(text=f"{m.bits}  ·  Raw {raw_text}  ·  BIN {fmt(before,m.display_dp)} → Draft {fmt(after,m.display_dp)} {m.unit}  ·  {count} selected  ·  {self.active_changes} changed here")
            return
        if getattr(m,"file_ignition",False):
            sim=self.ws.ram_sim
            note=f"SIM {sim.read(m.id,i):.1f}°" if sim else "RAM OFF"
            if getattr(m,"modified_file_ignition",False) and not self.ws.editable(self.mode,self.phase):
                note="Read only · "+note
            self.selection.config(text=f"{count} selected  ·  {self.change_count} changed  ·  BIN {m.original[i]:.1f}° → Draft {m.cells[i]:.1f}°  ·  {note}")
            return
        if getattr(m,"phase6_native_lambda",False):
            from phase6_scaling import lambda_encode
            status="Local draft · RAM OFF" if self.ws.editable(self.mode,self.phase) else "Read only"
            self.selection.config(text=f"{count} selected  ·  BIN {m.original[i]:.3f} → Draft {m.cells[i]:.3f} λ  ·  Raw {lambda_encode(m.cells[i])}  ·  {status}")
            return
        if getattr(m,"file_lambda",False):
            status="Local draft · RAM OFF" if self.ws.editable(self.mode,self.phase) else "Read only"
            self.selection.config(text=f"{count} selected  ·  {self.change_count} changed  ·  BIN {m.original[i]:.0f} → Draft {m.cells[i]:.0f} raw  ·  {status}")
            return
        if jtrace.tagged(m) and not jtrace.has_axes(m):
            self.selection.config(text=f"Row {r+1}  /  Column {k+1}  ·  {fmt(m.cells[i],m.display_dp)} {m.unit}  ·  Read only")
            return
        if jtrace.tagged(m):
            self.selection.config(text=f"Selected   {m.x[k]} rpm  /  {m.y[r]:g} kPa  ·  {fmt(m.cells[i],m.display_dp)} {m.unit}  ·  Read only")
            return
        self.selection.config(text=f"{count} selected  ·  {self.change_count} changed  ·  Original {fmt(m.original[i],m.display_dp)} → {fmt(m.cells[i],m.display_dp)}  ·  {'Demo only' if self.ws.sha is None else 'Local draft' if self.ws.tune_source else 'Read-only source'}")

    def draw_surface(self,c,m,w,h,lo,hi,compact=False):
        c.configure(scrollregion=(0,0,w,h));c.xview_moveto(0);c.yview_moveto(0)
        axes=trace_axes(self.ws) if self.ws.sha is None or self.map_log.page or jtrace.has_axes(m) or m.bin_axes else None
        observed=getattr(m,"observed",None)
        if observed:lo,hi=m.lo,m.hi
        if hasattr(m,"kp_axes"):axes=(m.x,m.y)
        mesh=SurfaceMesh([None]*len(m.cells) if observed else m.cells,m.rows,m.cols,*(axes or (None,None)))
        names=("RPM","MAP (kPa)") if axes else ("Column","Row")
        if hasattr(m,"kp_axes"):names=m.kp_axes
        def tint(value):return heat_fill(value,lo,hi,self.map_colors.card)
        c.surface_layer=SurfaceLayer(c,mesh,w,h,self.camera(),(self.map_colors.line,self.map_colors.panel,self.map_colors.muted,self.map_colors.fg),names,font_spec(9),tint)
        if hasattr(c,"cuts"):del c.cuts
        c.surface_map=m
        self.points.clear(c)
        c.surface_marker=(c.create_oval(0,0,0,0,fill=self.map_colors.accent,outline="#172032",width=3,tags="selected_point"),
                          c.create_oval(0,0,0,0,outline="#ffffff",width=2,tags="selected_point"))
        c.log_marker=c.create_oval(0,0,0,0,fill=self.prefs["trace_color"],outline="#192635",width=3,state="hidden",tags="log_trace")
        c.log_point=None
        c.last_marker=None
        for item in c.surface_marker:c.itemconfigure(item,state="hidden")
        c.readout_state=None
        large=w>=340 and h>=215
        # A separate numeric widget keeps edits from repainting the whole mesh
        # between the selected vertex and the upper left corner.
        if not hasattr(c,"surface_value"):
            c.readout_box=tk.Frame(c,bd=0,highlightthickness=0)
            c.surface_value=tk.Label(c.readout_box,bd=0,highlightthickness=0,padx=0,pady=0,anchor="w")
            c.surface_axes=tk.Label(c.readout_box,bd=0,highlightthickness=0,padx=0,pady=0,anchor="w")
            c.surface_value.pack(anchor="w");c.surface_axes.pack(anchor="w")
        bg=c.cget("bg")
        c.readout_box.configure(bg=bg)
        c.surface_value.configure(font=font_spec(29 if large else 20),fg=self.map_colors.readout,bg=bg)
        c.surface_axes.configure(font=font_spec(11 if large else 9),fg=self.map_colors.fg,bg=bg)
        c.create_window(13,3,anchor="nw",window=c.readout_box,tags="surface_value")
        if observed:self.j040_points(c,m)
        self.move_point(c,self.ws.sel)
        if not observed:self.surface_legend(c,m,lo,hi,True)
        help_text="Drag point to edit   ·   Shift to browse" if self.can_edit_values() else "Inspect point"
        if w>510:help_text+="   /   Rotate   ·   Wheel zoom"
        if w>=370:c.create_text(w-12,h-7,text=help_text,anchor="se",fill=self.map_colors.muted,font=font_spec(9))
        if observed:c.create_text(w-10,12,text="Recorded points",anchor="ne",fill=TEAL,font=font_spec(9))
        elif not mesh.faces:c.create_text(w/2,h/2,text="No valid surface values",fill=self.map_colors.muted,font=font_spec(11))

    def surface_legend(self,c,m,lo,hi,initial=False):
        w,h=c.surface_layer.size
        full=w>=540 and h>=140 and lo!=hi
        labels=(fmt(lo,m.display_dp),fmt(hi,m.display_dp)+" "+m.unit) if full else (f"Min {fmt(lo,m.display_dp)}  /  Max {fmt(hi,m.display_dp)}  ·  {m.unit}",)
        if not initial:
            if len(labels)==len(c.legend):
                for item,text in zip(c.legend,labels):c.itemconfigure(item,text=text)
                return
            for item in c.legend_items:c.delete(item)
        start=c.find_all()[-1]
        if full:
            low=c.create_text(w-188,22,text=labels[0],anchor="e",fill=self.map_colors.muted,font=table_spec(10))
            ramp(c,w-178,20,93,hex_color)
            high=c.create_text(w-75,22,text=labels[1],anchor="w",fill=self.map_colors.muted,font=table_spec(10))
            c.legend=(low,high)
        else:
            c.legend=(c.create_text(w-12,12,text=labels[0],anchor="ne",fill=self.map_colors.muted,font=font_spec(9),state="normal" if w>=340 else "hidden"),)
        items=c.find_all()
        c.legend_items=items[items.index(start)+1:]

    def canvas_resized(self,e):
        size=(e.width,e.height)
        if size!=self._canvas_size:
            self._canvas_size=size
            self.draw_map()
    def draw_map(self):
        if not hasattr(self,"canvas"):return
        self.stop_table_pan()
        self.wheel_pixels=[0.,0.]
        self.cancel_values()
        self.cancel_surface()
        self.grid_items=[]
        self.points.drag=None
        self.cancel_inline();c=self.canvas;c.delete("all");m=self.ws.active
        c.surface_layer=None
        if not m or self.view not in ("Stack","Split"):
            self.preview.surface_map=None
            self.preview.surface_layer=None
        w=max(1,c.winfo_width());h=max(1,c.winfo_height());self.last_cursor=None
        self.map_geom=None
        self.grid_map=m
        self.painted_selection=None
        if not m or self.view=="3D":self.inspector.show(m,self.ws.sel,self.ws.sha is not None)
        if m is None:
            self.preview.delete("all")
            if self.ws.empty:
                for surface in (c,self.preview):
                    surface.surface_map=surface.surface_layer=None
                    surface.surface_points={}
                c.configure(scrollregion=(0,0,w,h))
                for label in (self.map_title,self.map_sub,self.map_size,self.info,self.selection,self.cam_button):
                    label.config(text="")
                self.refresh_controls()
                return
            c.configure(scrollregion=(0,0,w,h));self.map_title.config(text=self.ws.name)
            self.map_size.config(text="No map")
            source=self.ws.bin_note or self.ws.tune_source or self.ws.bin_badge
            self.cam_button.config(text="Table ▾")
            self.map_sub.config(text=source+"    /    1 MiB    /    SHA-256    "+self.ws.sha[:16]+"…")
            c.create_text(w/2,h/2,text=self.ws.name+"    /    "+source+"\n"+self.ws.table_status,fill=self.map_colors.muted,font=font_spec(13),justify="center",width=max(100,w-20))
            self.info.config(text=source+" · read-only")
            self.selection.config(text="No map selected");self.refresh_controls();return
        self.map_title.config(text=(self.ws.tout_cal+" TOUT demo   /   " if self.ws.tout_cal else "")+m.name)
        name=m.name.split(" · ")[-1];self.cam_button.config(text=name+" ▾" if len(name)<16 else "Table ▾")
        self.map_size.config(text=f"{m.cols} × {m.rows} · {m.bits}")
        self.map_sub.config(text=f"{m.cols*m.rows} cells  ·  {m.unit}   /   {'DEMO — axes / scaling not validated' if self.ws.sha is None else 'READ ONLY — axes unverified'}")
        if jtrace.tagged(m):self.map_sub.config(text="J040   /   RPM × MAP   /   Read only" if jtrace.has_axes(m) else "J040   /   INDEX · check BIN axes   /   Read only")
        elif m.bin_axes:self.map_sub.config(text="RPM × MAP (kPa)   /   BIN   /   Read only")
        if self.ws.tune_source and not jtrace.tagged(m):
            source="Workshop variant" if self.ws.tune_source=="Imported ECU BIN" and self.features.features.source=="FILE PROFILE" else self.ws.tune_source
            if self.ws.bin_note:source=self.ws.bin_note
            units="0.1° · Local draft" if m.indexed_ignition else "λ candidate · Local draft" if getattr(m,"phase6_native_lambda",False) else "Raw · Local draft"
            if getattr(m,"sd_model",False):
                units="ms · Model · Local draft"
                source=("Protected · " if self.ws.protected else "")+"BENCH ONLY · Checksum unchecked"
            axis_label="RPM × MAP (kPa)" if m.bin_axes else "INDEX · check axes"
            self.map_sub.config(text=f"{axis_label}    /    {units}    /    {source}")
        if getattr(m,"phase5_review",False):
            self.map_sub.config(text=f"Phase {6 if hasattr(m,'phase6_note') else 5}   /   {m.phase5_kind}   /   ORI snapshot · Read only")
            self.info.config(text=f"{m.phase5_id}  ·  Offset 0x{m.offset:X}\n"+getattr(m,"phase6_note","Raw unsigned · Scaling / function unverified"))
        elif hasattr(m,"kp_number"):
            status="Local draft" if self.can_edit_values() else "Read only"
            if self.ws.sd_model:status+=" · Bench only"
            self.map_sub.config(text=f"KP   /   {m.kp_folder}   /   {m.kp_axes[0]} × {m.kp_axes[1]}   /   {m.unit}   /   {status}")
            self.info.config(text=f"MapPack   /   #{m.kp_number+1:03}\n{status}")
        else:
            self.info.config(text=(f"Offset  0x{m.offset:X}\n" if m.offset is not None and not jtrace.tagged(m) else "")+getattr(m,"phase6_note","No calibration transferred"))
        values=[v for v in m.cells if v is not None];lo=min(values,default=0);hi=max(values,default=1)
        if getattr(m,"observed",None):lo,hi=m.lo,m.hi
        self.map_limits=lo,hi
        self.painted_cells=m.cells[:]
        self.active_changes=sum(x!=y for x,y in zip(m.cells,m.original))
        self.change_count=len(self.ws.changes())
        self.undo_available=bool(self.ws.undo)
        def tint(v):return heat_fill(v,lo,hi,self.map_colors.card)
        if self.view=="3D":
            self.draw_surface(c,m,w,h,lo,hi)
        else:
            zoom=self.prefs["cell_zoom"]
            size=max(7,round(self.prefs["cell_font"]*zoom/100))
            # A font.configure() during a resize can invalidate the entire Tk layout.
            def sized_font(pt):
                if pt not in self.table_fonts:self.table_fonts[pt]=new_table_font(pt,self.root)
                return self.table_fonts[pt]
            cell_font=sized_font(size)
            scale=float(self.root.tk.call("tk","scaling"))/(96/72)
            axes=trace_axes(self.ws) if self.ws.sha is None or self.map_log.page or jtrace.has_axes(m) or m.bin_axes else None
            if hasattr(m,"kp_axes"):axes=(m.x,m.y)
            corner="kPa / rpm" if axes else "INDEX"
            if hasattr(m,"kp_axes"):
                corner="INDEX" if m.kp_axes==("Index","Index") else f"{m.kp_axes[1][:8]} / {m.kp_axes[0][:8]}"
            xlabels=[axis_text(m,0,v) if hasattr(m,"kp_axes") else f"{v:g}" for v in axes[0]] if axes else [str(k+1) for k in range(m.cols)]
            ylabels=[axis_text(m,1,v) if hasattr(m,"kp_axes") else f"{v:g}" for v in axes[1]] if axes else [str(r+1) for r in range(m.rows)]
            left,top,cw,ch=compact_table_geometry(scale,zoom,max(cell_font.measure(fmt(min(values,default=0),m.display_dp)),cell_font.measure(fmt(max(values,default=0),m.display_dp))),max(map(self.axis_font.measure,xlabels)),max([self.axis_font.measure(corner),*map(self.axis_font.measure,ylabels)]),cell_font.metrics("linespace"),self.axis_font.metrics("linespace"))
            if zoom==100 or self.map_focus:
                left=max(left,round(60*scale))
                top=max(top,round(28*scale))
                # Prefer a full row when the longest label and number both fit.
                min_cell=max(round(37*scale),max(map(self.axis_font.measure,xlabels))+7,
                             cell_font.measure(fmt(lo,m.display_dp))+8,cell_font.measure(fmt(hi,m.display_dp))+8)
                cw=max(min_cell if zoom==100 else cw,(w-left-7)//m.cols)
                capacity=self.canvasbox.winfo_height()*.53 if self.view=="Stack" else h
                ch=max(ch,min(round(65*scale),int((capacity-top-5)//m.rows)))

            if self.ws.editable(self.mode,self.phase):
                # Keep column positions fixed as values cross a digit boundary.
                cw=max(cw,max(cell_font.measure(fmt(v,m.display_dp)) for v in (m.lo,m.hi))+8)
            axis_font=self.axis_font
            if self.map_log.page and self.view=="Split" and zoom==100:
                # Keep the breakpoints in view as the log traverses the whole map.
                left=max(round(46*scale),axis_font.measure("kPa / rpm")+6,max(map(axis_font.measure,ylabels))+6)
                top=max(axis_font.metrics("linespace")+3,round(21*scale))
                cw=max(1,(w-left-7)//m.cols)
                ch=max(1,min(round(65*scale),(h-top-5)//m.rows))
                samples=[fmt(v,m.display_dp) for v in (lo,hi,m.lo,m.hi) if v is not None]
                while size>7 and (cell_font.metrics("linespace")>ch or max(map(cell_font.measure,samples))+4>cw):
                    size-=1
                    cell_font=sized_font(size)
                if axis_font.metrics("linespace")>ch or max(map(axis_font.measure,xlabels))+4>cw:
                    axis_font=cell_font
                cw=max(cw,max(map(cell_font.measure,samples))+4,max(map(axis_font.measure,xlabels))+4)
                ch=max(ch,cell_font.metrics("linespace"))
            c.configure(scrollregion=(0,0,left+m.cols*cw+7,top+m.rows*ch+5))
            self.map_font=cell_font
            self.map_geom=(left,top,cw,ch)
            self.resize_stack()
            c.create_rectangle(0,0,left+m.cols*cw,top,fill=self.map_colors.card,outline=self.map_colors.line)
            c.create_text(left/2,top/2,text=corner,tags="axis_corner",fill=self.map_colors.muted,font=font_spec(8))
            c.create_rectangle(0,top,left,top+m.rows*ch,fill=self.map_colors.card,outline=self.map_colors.line)
            fill=blend_color(self.map_colors.card,self.map_colors.accent,.58)
            self.col_fill=c.create_rectangle(0,0,0,0,fill=fill,outline=self.map_colors.line,tags="axis_selection")
            self.row_fill=c.create_rectangle(0,0,0,0,fill=fill,outline=self.map_colors.line,tags="axis_selection")
            for k in range(m.cols):
                c.create_text(left+(k+.5)*cw,top/2,text=xlabels[k],tags="axis_rpm",fill=self.map_colors.fg,font=axis_font)
            for r in range(m.rows):
                c.create_text(left*.5,top+(r+.5)*ch,text=ylabels[r],tags="axis_load",fill=self.map_colors.fg,font=axis_font)
                for k in range(m.cols):
                    i=r*m.cols+k;v=m.cells[i];x=left+k*cw;y=top+r*ch
                    fill=tint(v)
                    rect=c.create_rectangle(x,y,x+cw,y+ch,fill=fill,outline=self.map_colors.line if v is None else "#060c12" if HEATMAP=="Cool" else "#233540",width=1,tags=("map",))
                    dot=c.create_oval(x+3,y+3,x+8,y+8,fill=heat_ink(),outline="") if v!=m.original[i] else None
                    label_id=c.create_text(x+cw/2,y+ch/2,text=fmt(v,m.display_dp),tags=f"cell_{i}",fill=self.map_colors.fg if v is None else heat_ink(),font=cell_font)
                    self.grid_items.append([rect,label_id,dot,fill])
            self.range_halo=c.create_rectangle(0,0,0,0,outline="#061222",width=5,tags="range")
            self.range_edge=c.create_rectangle(0,0,0,0,outline="#ffffff",width=2,tags="range")
            self.range_handle=c.create_rectangle(0,0,0,0,outline="",fill=self.map_colors.accent,tags="range")
            self.paint_selection()
        self.mark_map_changes(m)
        self.update_map_cursor()
        if self.view in ("Split","Stack"):self.draw_preview()
        self.refresh_controls()

    def mark_kp_changes(self):
        binding=self.ws.kp_binding
        if not binding:return
        for number,target in binding.targets.items():
            node=f"kp{number}"
            if not self.nav.exists(node):continue
            table=self.ws.maps[target]
            mark="• " if table.cells!=table.original else ""
            caption=f"{mark}{number+1:03}  {self.ws.kp_session[2].maps[number].name}"
            if self.nav.item(node,"text")!=caption:self.nav.item(node,text=caption)
        for i,m in enumerate(self.ws.maps[:binding.base]):
            if self.nav.exists(f"m{i}") and m.offset is not None:
                old=self.nav.item(f"m{i}","text")
                new=("• " if m.cells!=m.original else "")+old.removeprefix("• ")
                if old!=new:self.nav.item(f"m{i}",text=new)
    def mark_map_changes(self,m):
        if self.ws.kp_binding:self.mark_kp_changes()
        title=map_label(m)
        if self.nav.exists(f"m{self.ws.index}"):
            self.nav.item(f"m{self.ws.index}",text=("• " if self.active_changes and not is_live_table(m) else "")+title)

    def cancel_values(self):
        if self.value_job is not None:self.root.after_cancel(self.value_job)
        self.value_job=None
        self.value_tip=None

    def request_values(self,before=None):
        # Every key is applied to the model immediately. Only the drawing is coalesced.
        self.value_tip=(self.ws.sel,before) if self.view=="3D" or self.root.focus_get() is self.preview else None
        if self.value_job is None:self.value_job=self.root.after_idle(self.flush_values)

    def flush_values(self):
        if self.value_job is None:return
        tip=self.value_tip
        self.cancel_values()
        m=self.ws.active
        if self.closing or m is None or m is not self.grid_map:return
        changed={i for i,(a,b) in enumerate(zip(self.painted_cells,m.cells)) if a!=b}
        if changed:
            self.paint_values(m,changed,tip is not None and tip[0]==self.ws.sel)
        elif self.map_geom and self.painted_selection!=self.ws.sel:
            self.flush_selection()
        if self.undo_available!=bool(self.ws.undo):
            self.undo_available=bool(self.ws.undo)
            self.edit_buttons[4].config(state="normal" if self.can_edit() and self.undo_available else "disabled")
            menu,index=self.menu_entries["edit_undo"]
            menu.entryconfigure(index,state="normal" if self.can_edit_values() and self.undo_available else "disabled")
        if tip and tip[0]==self.ws.sel:self.points.selected_label(tip[1])

    def paint_values(self,m,changed,keep_tip):
        # Editable tables are dense. A topology change needs the usual full rebuild.
        if any(v is None for v in m.cells):return self.draw_map()
        lo,hi=min(m.cells),max(m.cells)
        limits=lo,hi
        rescale=limits!=self.map_limits
        shift=lo-self.map_limits[0]
        translated=(len(changed)==len(m.cells) and
                    all(abs((x-old)-shift)<1e-10 for x,old in zip(m.cells,self.painted_cells)))
        delta=sum((m.cells[i]!=m.original[i])-(self.painted_cells[i]!=m.original[i]) for i in changed)
        was_changed=bool(self.active_changes)
        self.active_changes+=delta
        self.change_count+=delta
        if self.ws.kp_binding:
            self.change_count=len(self.ws.changes())
            self.mark_kp_changes()
        elif was_changed!=bool(self.active_changes):self.mark_map_changes(m)
        if self.map_geom:
            self.patch_grid(m,changed,lo,hi,rescale,translated)
            self.map_limits=limits
            if self.painted_selection!=self.ws.sel:self.paint_selection()
            else:self.show_selection_value()
            if self.last_cursor is not None and (rescale or any(r*m.cols+k in changed for r,k in self.trace_cells)):
                self.last_cursor=None
                self.update_map_cursor()
        else:self.inspector.show(m,self.ws.sel,self.ws.sha is not None)
        c=self.points.canvas()
        if c is not None and getattr(c,"surface_map",None) is m and c.surface_layer:
            def tint(value):return heat_fill(value,lo,hi,self.map_colors.card)
            c.surface_layer.update_values(c,m,changed,limits,tint,translated)
            c.delete("vertex_hover")
            c.hover_key=None
            if not keep_tip and getattr(c,"point_tip",None):self.points.clear(c)
            if rescale:self.surface_legend(c,m,lo,hi)
            c.section_layout=None
            self.move_point(c,self.ws.sel)
        self.map_limits=limits
        self.painted_cells=m.cells[:]

    def patch_grid(self,m,changed,lo,hi,rescale,translated):
        c=self.canvas
        call,path=c.tk.call,c._w
        left,top,cw,ch=self.map_geom
        # Group new edit markers into one stacking operation, even on Ctrl+A.
        added=False
        for i in (range(len(m.cells)) if rescale else changed):
            item=self.grid_items[i]
            rect,text,dot,old_fill=item
            v=m.cells[i]
            fill=old_fill if translated else heat_fill(v,lo,hi,self.map_colors.card)
            if fill!=old_fill:
                call(path,"itemconfigure",rect,"-fill",fill)
                item[3]=fill
            if i not in changed:continue
            call(path,"itemconfigure",text,"-text",fmt(v,m.display_dp))
            edited=v!=m.original[i]
            if edited==(self.painted_cells[i]!=m.original[i]):continue
            if dot is None:
                r,k=divmod(i,m.cols)
                x,y=left+k*cw,top+r*ch
                item[2]=c.create_oval(x+3,y+3,x+8,y+8,fill=heat_ink(),outline="",tags="edit_dot")
                added=True
            else:call(path,"itemconfigure",dot,"-state","normal" if edited else "hidden")
        if added:
            c.tag_raise("cursor")
            c.tag_raise("range")
            if self.inline:c.tag_raise("inline")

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
        if self.table_pan:return "break"
        if self.view=="3D":
            self.surface_drag=None
            if self.points.begin(self.canvas,e):return "break"
            self.surface_drag=(e.x,e.y,self.surface_yaw,self.surface_elevation)
            self.surface_next=0.
            return "break"
        if self.table_visible() and self.canvas.canvasy(e.y)<self.map_geom[1]:
            return self.start_table_pan(e)
        cell=self.cell_at(e.x,e.y)
        if cell is None:return
        self.canvas.focus_set();self.drag=cell;self.drag_map=self.ws.active
        if e.state&1:self.drag=self.ws.sel[:2]
        self.selection_changed((*self.drag,*cell))
    def drag_cell(self,e):
        if self.table_pan:return self.move_table_pan(e)
        if self.points.drag:return self.points.motion(e)
        if self.view=="3D":
            if self.surface_drag:
                x,y,yaw,elev=self.surface_drag
                self.surface_yaw=(yaw+(e.x-x)*.6)%360
                self.surface_elevation=max(12,min(82,elev+(e.y-y)*.45))
                self.request_surface()
            return "break"
        if self.drag:
            self.edge_pointer=(e.x,e.y)
            self.drag_to_edge()
    def key_cell(self,dr,dc,shift,widget=None):
        if not self.ws.active or self.points.drag:return "break"
        surface=self.view=="3D" or (self.view in ("Stack","Split") and widget is self.preview)
        if surface:
            if self.surface_job is not None:self.flush_surface()
            dr,dc=screen_step(self.surface_yaw,dr,dc)
        a,b,r,k=self.ws.sel
        r=max(0,min(self.ws.active.rows-1,r+dr))
        k=max(0,min(self.ws.active.cols-1,k+dc))
        if surface:
            self.points.select(self.points.canvas(),(r,k))
        else:
            self.selection_changed((a if shift else r,b if shift else k,r,k))
            self.reveal_cell(r,k)
        return "break"
    def reveal_cell(self,r,k):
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
    def can_edit_values(self):
        return (not self.studio and not (self.log_viewer and self.log_viewer.visible)
                and not self.bench and not self.programming and not self.update_busy
                and self.ws.editable(self.mode,self.phase))
    def can_edit(self):return self.view in ("2D","Split","Stack") and self.can_edit_values()
    def begin_inline(self,initial):
        if not self.can_edit() or not self.map_geom:return "break"
        self.cancel_inline();a,b,_,_=self.ws.sel;r,k=a,b
        left,top,cw,ch=self.map_geom
        entry=tk.Entry(self.canvas,bg=self.map_colors.panel,fg=self.map_colors.fg,insertbackground=self.map_colors.fg,font=table_spec(self.prefs["cell_font"]+1),justify="center",relief="solid",bd=1)
        self.inline=entry
        self.canvas.create_window(left+(k+.5)*cw,top+(r+.5)*ch,window=entry,width=max(30,cw-4),height=max(19,ch-4),tags="inline")
        self.inline_kp_text=None
        if initial is None:
            m=self.ws.active
            text=fmt(m.cells[r*m.cols+k],m.display_dp)
            if hasattr(m,"kp_number"):self.inline_kp_text=text
            entry.insert(0,text);entry.select_range(0,"end")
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
        # An untouched rounded preview must never become an edit, including on Tab.
        try:
            text=self.inline.get()
            if text!=getattr(self,"inline_kp_text",None):
                self.ws.edit("set",float(text),self.mode,self.phase)
        except ValueError:
            self.inline.config(bg="#ffe2dc",fg="#912b26");self.root.bell();return "break"
        self.cancel_inline(True)
        self.request_values()
        # A committed inline editor hands focus to the next cell immediately.
        self.flush_values()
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
        if self.can_edit() and not self.points.drag:self.edit(op)
        return "break"
    def page_key(self,op):
        if self.inline or self.points.drag or not self.can_edit_values():return "break"
        table=self.ws.active
        step=table.page_step
        r,k=self.ws.sel[2:]
        before=table.cells[r*table.cols+k]
        try:
            if not self.ws.edit(op,step if step is not None else float(self.step.get()),self.mode,self.phase):return "break"
        except ValueError as exc:
            messagebox.showwarning("Edit",str(exc),parent=self.root)
            return "break"
        self.request_values(before)
        return "break"
    def keyboard_undo(self):
        if self.points.drag:return self.points.cancel()
        if self.can_edit_values() and self.ws.undo:
            table,selection=self.ws.active,self.ws.sel
            same_map=self.ws.undo[-1][0]==self.ws.index
            self.ws.revert(self.mode,self.phase)
            if self.ws.active is table and selection[:2]==selection[2:]:self.ws.select(*selection)
            if same_map:self.request_values()
            else:self.refresh_workspace()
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
            try:self.ws.paste_text(self.root.clipboard_get(),self.mode,self.phase);self.request_values()
            except (ValueError,tk.TclError) as e:messagebox.showwarning("Paste",str(e),parent=self.root)
        return "break"
    def interpolate(self):
        if self.can_edit():self.ws.interpolate(self.mode,self.phase);self.request_values()
        return "break"
    def set_trace_delay(self,event=None):
        try:ms=max(0,min(2000,int(self.trace_delay_var.get())))
        except ValueError:ms=self.prefs["trace_delay_ms"]
        self.canvas.delete("cursor");self.trace_delay_var.set(str(ms));self.prefs["trace_delay_ms"]=ms;self.trace_cells.clear();self.last_cursor=None;self.last_trace_time=0
        self.save_display_preferences()
        self.update_map_cursor()
        return "break"
    def toggle_trace(self):
        self.prefs["trace_enabled"]=not self.prefs["trace_enabled"];self.trace_toggle_btn.config(text="Trace ON" if self.prefs["trace_enabled"] else "Trace OFF")
        self.save_display_preferences()
        self.trace_cells.clear();self.last_cursor=None;self.last_trace_time=0;self.canvas.delete("cursor");self.update_map_cursor()
    def j040_point(self,c,m,r,k):
        x=1.5*((m.x[k]-m.x[0])/(m.x[-1]-m.x[0])-.5)
        y=(m.y[r]-m.y[0])/(m.y[-1]-m.y[0])-.5
        v=m.cells[r*m.cols+k]
        z=0 if v is None else .08+.77*max(0,min(1,(v-m.lo)/(m.hi-m.lo)))
        return c.surface_layer.project_point(x,y,z)

    def j040_points(self,c,m):
        # Sparse readings are discrete points. No surface interpolation across missing samples.
        c.delete("j040_dot")
        for i,v in enumerate(m.cells):
            if v is None:continue
            x,y,_=self.j040_point(c,m,*divmod(i,m.cols))
            c.create_oval(x-3,y-3,x+3,y+3,fill=hex_color((v-m.lo)/(m.hi-m.lo)),
                          outline=self.map_colors.line,tags="j040_dot")
        c.tag_raise("log_trace")

    def j040_values(self):
        m=self.ws.active
        if m.id not in self.jtrace.dirty or m is not getattr(self,"grid_map",None):return
        self.jtrace.dirty.discard(m.id)
        if self.map_geom:
            for i,v in enumerate(m.cells):
                if v==self.painted_cells[i]:continue
                rect,label,_,_=self.grid_items[i]
                fill=heat_fill(v,m.lo,m.hi,self.map_colors.card)
                self.canvas.itemconfigure(rect,fill=fill)
                self.canvas.itemconfigure(label,text=fmt(v,m.display_dp),fill=self.map_colors.fg if v is None else heat_ink())
                self.painted_cells[i]=v
                if divmod(i,m.cols)==self.last_cursor:self.last_cursor=None
            self.show_selection_value()
        c=self.points.canvas()
        if c and getattr(c,"surface_map",None) is m and c.surface_layer:
            self.j040_points(c,m)
            self.surface_readout(c,self.ws.sel)

    def sim_menu(self):
        menu=self._menu(self.sim_button)
        if self.ws.ram_sim is None:
            menu.add_command(label="Start offline RAM simulation",command=lambda:self.sim_action("start"))
        else:
            replay=self.ws.ram_sim.replay
            menu.add_command(label="Replay RPM / MAP CSV…",command=lambda:self.sim_action("load"))
            if replay:
                menu.add_command(label="Resume replay" if replay.paused is not None else "Pause replay",command=lambda:self.sim_action("pause"))
                menu.add_command(label="Restart replay",command=lambda:self.sim_action("restart"))
                menu.add_command(label="Clear replay",command=lambda:self.sim_action("clear"))
            menu.add_separator()
            for key,title in (("verify","Verify both tables"),("reset","Reset both to BIN…"),("stop","Stop simulation · keep draft")):
                menu.add_command(label=title,command=lambda k=key:self.sim_action(k))
        menu.tk_popup(self.sim_button.winfo_rootx(),self.sim_button.winfo_rooty()+self.sim_button.winfo_height())
    def sim_action(self,key):
        if self.inline or self.drag or self.points.drag or self.phase!="idle" or self.mode not in ("offline","hardware"):return
        try:
            sim=self.ws.ram_sim
            if key=="start":
                if not self.adapter_idle() or self.ori_queue:raise ValueError("Finish the active operation before simulation.")
                self.ws.start_ram_sim("offline",self.phase)
                self.mode="offline"
            elif sim is None:return
            elif key=="load":
                from log_model import LogData
                from j040_sim import Replay
                path=filedialog.askopenfilename(parent=self.root,title="Replay RPM / MAP",filetypes=[("Log CSV","*.csv")])
                if not path:return
                log=LogData.from_csv(path)
                sim.replay=Replay(log,time.monotonic())
            elif key=="pause" and sim.replay:sim.replay.toggle(time.monotonic())
            elif key=="restart" and sim.replay:
                sim.replay.start=time.monotonic()
                sim.replay.paused=None
            elif key=="clear":sim.replay=None
            elif key=="stop":self.ws.ram_sim=None
            elif key=="reset":
                if not ask_dark(self.root,"Reset both ignition maps?","Restore Low and High from the original BIN in the draft and simulator. Undo is available.","Reset both",caption="OFFLINE SIMULATION"):return
                self.ws.reset_ram_sim()
            elif key=="verify":
                sim=self.ws.ram_sim
                if not sim or not sim.verify() or any(sim.read(m.id,i)!=v for m in self.ws.maps if getattr(m,"file_ignition",False) for i,v in enumerate(m.cells)):
                    raise ValueError("Draft and simulated memory differ.")
                messagebox.showinfo("Offline RAM","Verified 400 cells / 800 bytes. No ECU connection.",parent=self.root)
            self.refresh_workspace();self.refresh_controls()
        except (ValueError,OSError,csv.Error) as exc:messagebox.showerror("Offline RAM",str(exc),parent=self.root)
    def j040_cursor(self):
        m=self.ws.active
        cell,status=self.jtrace.position(time.monotonic(),self.prefs["trace_delay_ms"],self.prefs["trace_enabled"],m.log_axes)
        if self.ws.ram_sim and getattr(m,"file_ignition",False):
            sim=self.ws.ram_sim
            row,col=self.ws.sel[:2]
            value=sim.read(m.id,row*m.cols+col)
            caption=f"SIM {value:.1f}° · Low {sim.edited[0]} / High {sim.edited[1]}"
            cell,status=None,"Verified"
            if sim.replay:cell,status=sim.replay.position(time.monotonic(),self.prefs["trace_delay_ms"],self.prefs["trace_enabled"])
            if not sim.verify():cell,status=None,"MISMATCH"
        elif getattr(m,"file_lambda",False):
            unit="λ candidate" if getattr(m,"phase6_native_lambda",False) else "8-bit raw"
            caption=f"BIN · {unit} · Local draft · RAM OFF" if self.ws.editable(self.mode,self.phase) else f"BIN · {unit} · Read only · RAM OFF"
        elif self.ws.bin_badge=="MOD BIN":
            caption="J040 file · 0.1° · Local draft · RAM OFF" if self.ws.editable(self.mode,self.phase) else "J040 file · Read only · RAM OFF"
        elif getattr(m,"file_ignition",False):caption="BIN · 0.1° · Local draft · RAM OFF"
        elif m.id=="ignLive" and self.ws.raw is None:caption="Timing log · Import J040 ORI for Low / High"
        else:caption="Last observed" if getattr(m,"observed",None) else "Local ORI · raw"
        text=f"J040   /   {caption}   /   {status}"
        if self.map_sub.cget("text")!=text:self.map_sub.config(text=text)
        if self.last_cursor==cell and (cell is not None or not self.trace_cells):
            if cell is None:
                c=self.points.canvas()
                if c and getattr(c,"surface_map",None) is m and c.surface_layer and c.log_point:
                    self.surface_readout(c,self.ws.sel)
            return
        self.canvas.delete("cursor");self.trace_cells.clear();self.last_cursor=cell
        if cell is not None and self.map_geom:
            self.trace_cells[cell]=0
            self.paint_trace(m,*cell)
            if not (self.drag or self.inline or self.table_pan or self.points.drag):self.reveal_cell(*cell)
        c=self.points.canvas()
        if c and getattr(c,"surface_map",None) is m and c.surface_layer:
            self.surface_readout(c,self.ws.sel)

    def trace_log(self):
        panel=self.map_log;m=self.ws.active
        cell=panel.cell()
        if not self.prefs["trace_enabled"]:status="Trace off"
        elif trace_axes(self.ws) is None:status="Link RPM / MAP axes"
        elif panel.index is None:status="No sample"
        elif panel.value("rpm") is None or panel.value("map") is None:status="Missing RPM or MAP"
        elif cell is None:status="Outside map"
        else:
            r,k=cell
            xs,ys=trace_axes(self.ws)
            status=f"TRACE    {xs[k]:g} rpm    ×    {ys[r]:g} kPa"
        panel.set_status(status)
        surface=self.points.canvas()
        if surface and getattr(surface,"surface_map",None) is m and surface.surface_layer:
            self.surface_readout(surface,self.ws.sel)
        if self.last_cursor==cell and (cell is None or self.trace_cells or not self.map_geom):return
        self.canvas.delete("cursor");self.trace_cells.clear();self.last_cursor=cell
        if cell is not None and self.map_geom:
            self.trace_cells[cell]=0
            self.paint_trace(m,*cell)
            if not (self.inline or self.drag or self.table_pan or self.points.drag):
                self.reveal_cell(*cell)

    def update_map_cursor(self):
        if jtrace.ready(self.ws):self.j040_values()
        if self.map_log.page and self.ws.active and self.prefs["active_page"]==self.map_log.page:
            self.trace_log()
            return
        if jtrace.ready(self.ws):
            self.j040_cursor()
            return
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
        self.paint_trace(m,r,k)

    def paint_trace(self,m,r,k):
        a,b,cw,ch=self.map_geom;color=self.prefs["trace_color"]
        lo,hi=self.map_limits
        if self.map_log.page or jtrace.tagged(m):
            x=a+k*cw;y=b+r*ch
            self.canvas.create_line(x+1,b-2,x+cw-1,b-2,width=3,fill=color,tags="cursor")
            self.canvas.create_line(a-2,y+1,a-2,y+ch-1,width=3,fill=color,tags="cursor")
        for rr,kk in [p for p in self.trace_cells if p!=(r,k)]+[(r,k)]:
            i=rr*m.cols+kk;v=m.cells[i]
            g=self.points.drag
            if g and not g.browse and (rr,kk)==g.key:v=g.current
            x=a+kk*cw;y=b+rr*ch;current=(rr,kk)==(r,k)
            base=heat_fill(v,lo,hi,self.map_colors.card)
            fill,ink=highlight_color(base,color,1.0 if current else .48)
            self.canvas.create_rectangle(x+1,y+1,x+cw-1,y+ch-1,fill=fill,outline="#14213d" if current else fill,width=3 if current else 1,tags=("cursor","trace_fill"))
            if m.cells[i]!=m.original[i]:self.canvas.create_oval(x+4,y+4,x+8,y+8,fill=ink,outline="",tags="cursor")
            self.canvas.create_text(x+cw/2,y+ch/2,text=fmt(v,m.display_dp),fill=ink,font=self.map_font,tags=("cursor",f"cell_{i}"))
        self.canvas.tag_raise("range")
        if self.inline:self.canvas.tag_raise("inline")
    def edit(self,op):
        if not self.can_edit():return "break"
        try:
            if op=="interpolate":self.interpolate()
            elif op=="undo":self.keyboard_undo()
            else:
                if self.ws.edit(op,0 if op=="reset" else float(self.step.get()),self.mode,self.phase):
                    self.request_values()
        except ValueError as e:messagebox.showwarning("Edit",str(e),parent=self.root)
    def refresh_controls(self):
        self.focus_button.config(state="disabled" if self.ws.empty or self.prefs["active_page"]=="Logging" else "normal")
        if not hasattr(self,"edit_buttons"):return
        busy=self.phase in ("connecting","live","stopping") or bool(self.bench) or bool(self.programming) or bool(self.studio)
        if self.ws.ram_sim or (self.mode in ("offline","hardware") and self.phase=="idle"
                and self.ws.sha==jtrace.DIGEST and getattr(self.ws.active,"file_ignition",False)):
            self.sim_button.config(text="SIM ON ▾" if self.ws.ram_sim else "Sim RAM ▾")
            if not self.sim_button.winfo_manager():self.sim_button.pack(side="right",before=self.map_sub,padx=3)
        else:self.sim_button.pack_forget()
        self.refresh_menu_states()
        connected=self.phase in ("connecting","live")
        self.connect_btn.config(text="Cancel scan  F3" if self.phase=="connecting" else "OBD2 Disconnect  F3" if connected else "OBD2 Stopping…" if self.phase=="stopping" else "OBD2 Connect  F3",
                                state="disabled" if self.phase=="stopping" or self.bench or self.programming or self.studio or self.update_busy else "normal")
        self.empty_workspace.prompt.set_phase(self.phase,self.connect_btn.cget("state")=="normal")
        self.combo.config(state="disabled" if busy else "normal")
        edit=self.can_edit()
        self.step_entry.config(state="normal" if edit else "disabled")
        for b in self.edit_buttons:b.config(state="normal" if edit else "disabled")
        if not self.ws.undo:self.edit_buttons[4].config(state="disabled")
        self.rec_btn.config(state="normal" if (self.mode=="demo" or self.phase=="live") and not (self.bench or self.programming or self.studio or self.update_busy) else "disabled")
        self.refresh_record_button()
    def _clear_data(self):
        self.jtrace.reset()
        self.map_log.reset_live()
        self.stop_record();self.history.clear();self.data={};self.last_cursor=None;self.plot_frozen=False;self.review=[];self.pause_btn.config(text="Pause [P]");self.timeline.config(state="disabled");self.timeline.pack_forget();self.demo_samples.clear();self.trace_cells.clear();self.trace_key=None
        self.update_metrics({});self.draw_plot();self.lastseq=-1;self.lastsample=0;self.next_demo=0.;self.next_plot=0.;self.plot_frames.clear()
    def reset_demo(self,profile="Stock Honda",*,confirmed=False):
        if not confirmed and self.ws.unsaved() and not messagebox.askyesno("Reset demo","Discard current edits?",parent=self.root):return
        self.ecu_notice.hide();self.mode="demo";self.phase="idle";self.ws.demo(profile);self.tune_review=None;self.bin_path=None;self._clear_data();self.starttime=time.monotonic()
        self.step.set("0.001" if profile in SD_DEMOS else "1");self.trace_cells.clear();self.trace_key=None;self.canvas.xview_moveto(0);self.canvas.yview_moveto(0);self.refresh_workspace();self.refresh_controls()
        if profile in rna_tout.PROFILES:
            self.family_choices["Fuel"]="pwLow"
            if self.prefs["active_page"]!="Fuel":
                self.switch_workspace("Fuel",persist="Fuel" in workspace_layout.page_names(self.prefs))
                return
        if workspace_layout.family(self.prefs["active_page"]):self.activate_workspace()
    def can_close_bin(self):
        return not (self.ws.empty or self.closing or self.update_busy or self.bench or self.programming
                    or self.studio or self.points.drag or self.drag or self.panel_drag or self.divider.drag)

    def backup_edits(self):
        if self.inline:
            self.commit_inline(0,0)
            if self.inline:raise ValueError("Finish or cancel the current cell edit first.")
        return recovery.backup(self.ws)

    def close_bin(self):
        if not self.can_close_bin():return
        try:
            saved=self.backup_edits()
        except (OSError,ValueError,OverflowError) as exc:
            messagebox.showerror("Close BIN",f"File kept open. Could not save edits.\n{exc}",parent=self.root)
            return
        self.cancel_surface();self.cancel_values();self.end_map_drag()
        self.points.cancel();self.surface_drag=self.preview_drag=None
        self.map_focus=False;self.focus_button.config(text="Focus  F11",bg=CARD)
        self.show_map_tools(False)
        self.ws.close_bin()
        self.bin_path=self.tune_review=None
        self.ori_queue=None;self.ori=Review()
        self.family_choices.clear()
        self.trace_cells.clear();self.trace_key=None
        self.drag_map=None;self.painted_cells=[];self.undo_available=False
        self.change_count=self.active_changes=0
        if self.mode=="demo" and not self.recording:
            self.mode="offline";self._clear_data()
        if self.prefs["active_page"] in ("Logging","Datalog"):
            self.switch_workspace("Tuning",persist=False)
        self.refresh_workspace();self.refresh_controls()
        self.root.focus_set()
        if saved:self.set_update_text("Backup saved · Recovery")

    def open_demo_backup(self):
        path=filedialog.askopenfilename(parent=self.root,initialdir=str(recovery.folder()),
            filetypes=[("Didis demo backup","*.demo.json")])
        if not path:return
        try:
            restored=recovery.read_demo(Path(path))
            self.backup_edits()
        except (OSError,ValueError,OverflowError,RecursionError) as exc:
            messagebox.showerror("Demo backup",str(exc),parent=self.root);return
        self.reset_demo(restored.demo_profile,confirmed=True)
        self.ws=restored
        self.refresh_workspace();self.choose_map_index(restored.index);self.refresh_controls()

    def import_library(self):
        path=filedialog.askopenfilename(parent=self.root,title="Select the original private resource ZIP",
                                        filetypes=[("DidisTuningSuite library","*.zip")])
        if not path:return
        try:
            added=self.collection.import_zip(path)
        except ORI_ERRORS as exc:
            messagebox.showerror("Library",str(exc),parent=self.root)
            return
        self.refresh_menu_states()
        status="Library installed for this Windows account." if added else "Library already installed."
        if self.collection.profile.is_file():
            if rna_phase5.attach(self.ws):
                self.refresh_workspace();self.refresh_controls()
                status+="\nRNA MapPack loaded into the current ORI."
            else:
                status+="\nRNA MapPack loads automatically when opening an exact supported ORI."
        messagebox.showinfo("Library",status+"\nChoose File → ORI Library or File → Speed Density.",parent=self.root)

    def choose_calibration(self,kind):
        try:ids=self.collection.available(kind)
        except ORI_ERRORS as exc:
            messagebox.showerror("Library",str(exc),parent=self.root);return
        title="Speed Density" if kind=="SD" else "ORI Library"
        win=tk.Toplevel(self.root)
        win.title(PRODUCT_NAME+"  /  "+title)
        win.withdraw();win.transient(self.root);win.configure(bg=BG)
        body=frame(win,BG);body.pack(fill="both",expand=True,padx=22,pady=20)
        label(body,"HONDA   /   RNA     ·     "+str(len(ids))+" FILES",11,TEAL,BG).pack(anchor="w")
        label(body,title,22,FG,BG).pack(anchor="w",pady=(2,4))
        label(body,"20 × 20   ·   Low / High   ·   Bench only" if kind=="SD" else "Ignition / Lambda · RNA Phase 6 MapPack",12,MUTED,BG).pack(anchor="w")
        grid=frame(body,BG);grid.pack(fill="x",pady=14)
        def select(cal):
            win.destroy()
            self.open_bin(bundled=(kind,cal))
        for i,cal in enumerate(ids):
            b=button(grid,"   37805-RNA-"+cal+"   ",lambda value=cal:select(value))
            b.grid(row=i//2,column=i%2,padx=(0,10) if i%2==0 else 0,pady=4,sticky="ew")
            if not i:first=b
        bar=frame(body,BG);bar.pack(fill="x")
        label(bar,"Protected    /    RAM & Flash locked",10,MUTED,BG).pack(side="left")
        button(bar,"Close",win.destroy).pack(side="right")
        win.bind("<Escape>",lambda e:win.destroy())
        win.update_idletasks()
        x=self.root.winfo_rootx()+(self.root.winfo_width()-win.winfo_reqwidth())//2
        y=self.root.winfo_rooty()+(self.root.winfo_height()-win.winfo_reqheight())//2
        win.geometry(f"+{max(0,x)}+{max(0,y)}")
        win.deiconify();win.grab_set();first.focus_set()
        titlebar_theme(win,self.prefs)

    def open_bin(self,*,bundled=None):
        notice=None
        try:
            protected=bundled is not None
            if protected:
                kind,cal=bundled
                raw=self.collection.read(kind,cal)
                p=None
                label_name=kind+" · "+cal
            else:
                path=filedialog.askopenfilename(parent=self.root,filetypes=[("Firmware BIN","*.bin")])
                if not path:return
                p=Path(path)
                if p.suffix.lower()!=".bin":raise ValueError("Select a firmware BIN file (.bin).")
                if p.stat().st_size!=1048576:raise ValueError("Expected a full 1 MiB BIN (1,048,576 bytes).")
                raw=p.read_bytes()
                label_name=p.name
            # The map loader announces only an exact supported ORI with an
            # authenticated bundled catalog, never an unknown/modified BIN.
            try:
                name=verified_name(raw)
                found=name in rna_phase5.SUPPORTED_SW and name in rna_phase5.catalog()
            except (ValueError,OSError,KeyError,TypeError):
                found=False
            if found:
                previous=getattr(self,"_mappack_notice",None)
                if previous is not None:previous.close()
                notice=MapPackNotice(self.root,name,self.runtime_board_palette)
                self._mappack_notice=notice
            # Authenticate before replacing any open workspace or draft.
            try:
                review,opened=open_candidate(self.ori_root,raw,label_name,protected=protected)
            except ValueError:
                if protected:raise
                demo=rna_tout.identify(raw)
                if not demo:raise
                self.reset_demo(demo)
                return
            if self.ws.unsaved() and not messagebox.askyesno("Open BIN","Discard current edits?",parent=self.root):return
            self.mode="offline";self.phase="idle";self._clear_data()
            self.ori=review or Review(status=opened.bin_note)
            if opened.maps and opened.active.id=="ign0":self.family_choices["Ignition"]="ign0"
            if opened.sd_model:self.family_choices["Fuel"]="pwLow"
            self.enter_tuning(opened,self.ori)
            self.bin_path=p
            if opened.sd_model:self.switch_workspace("Fuel",persist=False)
            elif opened.maps and opened.active.id=="ign0":self.switch_workspace("Ignition",persist=False)
            if opened.phase5_profile:
                # Reveal the existing grouped explorer, without saving a new
                # global workspace preference or requiring another menu action.
                self.prefs["explorer_collapsed"]=False
                self.place_workspace();self.draw_map()
                if notice:
                    notice.complete(opened.name,sum(bool(getattr(m,"phase5_review",False) or getattr(m,"phase5_native",False)) for m in opened.maps))
                    notice=None
        except ORI_ERRORS as e:messagebox.showerror("BIN",str(e),parent=self.root)
        finally:
            if notice:notice.close()
    def enter_tuning(self,workspace,review=None):
        # The new source is a local snapshot. Keep the active logger and its recording.
        self.cancel_inline()
        self.end_map_drag()
        self.ecu_notice.hide()
        if self.mode=="demo":
            self.mode="offline"
            self._clear_data()
        self.ws=workspace
        self.tune_review=review or self.ori
        self.bin_path=None
        if jtrace.ready(self.ws):self.family_choices["Ignition"]="ignA"
        self.step.set("0.001" if getattr(self.ws.active,"sd_model",False) else "0.1" if jtrace.ready(self.ws) or getattr(self.ws.active,"indexed_ignition",False) else "1")
        self.trace_cells.clear()
        self.trace_key=None
        self.canvas.xview_moveto(0)
        self.canvas.yview_moveto(0)
        self.refresh_workspace()
        self.switch_workspace("Ignition" if jtrace.ready(self.ws) else "Tuning",persist=False)
        self.refresh_controls()
        self.canvas.focus_set()

    def can_save_tuning_draft(self):
        if not (self.ws.tune_source and self.ws.active and self.can_switch_workspace()):
            return False
        if self.ws.bin_badge=="MOD BIN" and jtrace.ready(self.ws) and not self.ws.sd_model and not self.ws.kp_binding:
            return any(self.ws._can_edit_map(m,"offline","idle") for m in self.ws.maps)
        return True

    def tuning_draft(self,load=False):
        if not self.can_save_tuning_draft():return
        size_limit=32*1024*1024 if self.ws.kp_binding else 1024*1024
        options=dict(parent=self.root,filetypes=[("Didis tuning draft","*.dts.json")])
        if load:
            if recovery.folder().is_dir():options["initialdir"]=str(recovery.folder())
            path=filedialog.askopenfilename(**options)
        else:
            path=filedialog.asksaveasfilename(**options,defaultextension=".dts.json",
                initialfile=self.ws.name+("_KP" if self.ws.kp_binding else "_ORI" if self.ws.tune_source=="Fresh ORI" else "_ECU")+".dts.json")
        if not path:return
        try:
            dest=Path(path)
            if not dest.name.lower().endswith(".dts.json"):raise ValueError("Use the .dts.json extension")
            if load:
                if dest.stat().st_size>size_limit:raise ValueError("Draft is too large")
                doc=json.loads(dest.read_text(encoding="utf-8"))
                if self.ws.unsaved() and not ask_dark(self.root,"Replace unsaved edits?",
                        "Loading this draft replaces your working table values.","Load draft",caption="TUNING"):return
                self.ws.restore_draft(doc,self.mode,self.phase)
                self.refresh_workspace()
                self.refresh_controls()
            else:
                doc=self.ws.draft()
                # Only allow replacing a draft for this same source, never a BIN.
                if dest.exists():
                    if dest.stat().st_size>size_limit:raise ValueError("Choose a new filename")
                    previous=json.loads(dest.read_text(encoding="utf-8"))
                    if (not isinstance(previous,dict) or any(previous.get(k)!=doc[k] for k in ("format","sha256","calibration"))
                        or previous.get("kp_sha256")!=doc.get("kp_sha256")
                        or (previous.get("source")=="Fresh ORI")!=(doc["source"]=="Fresh ORI")):
                        raise ValueError("Choose a new filename for this source")
                import tempfile
                with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False) as tmp:
                    temp=Path(tmp.name)
                try:
                    content=json.dumps(doc,indent=None if self.ws.kp_binding else 2,allow_nan=False).encode("utf-8")
                    if len(content)>size_limit:raise ValueError("Draft is too large")
                    temp.write_bytes(content)
                    temp.replace(dest)
                finally:temp.unlink(missing_ok=True)
                self.ws.saved_edits=self.ws.changes()
            self.info.config(text=("Draft opened" if load else "Draft saved")+"\n"+dest.name)
        except (OSError,ValueError,RecursionError) as e:messagebox.showerror("Tuning draft",str(e),parent=self.root)

    def export_edited_bin(self):
        title="Save edited BIN as"
        if self.inline:
            self.commit_inline(0,0)
            if self.inline:return
        if (self.phase!="idle" or not self.update_idle() or not self.can_switch_workspace()
                or self.points.drag or self.drag or self.ori_queue):
            messagebox.showinfo(title,"Finish editing, stop logging and disconnect before exporting.",parent=self.root)
            return
        ws=self.ws
        source=self.bin_path
        try:
            export=bin_export.prepare(ws)
            name=source.stem if source else ws.name
            path=filedialog.asksaveasfilename(parent=self.root,title=title+"  /  Checksum unchecked",
                initialfile=name+"_MOD_UNCHECKED.bin",defaultextension=".bin",
                filetypes=[("Firmware BIN","*.bin")],confirmoverwrite=False)
            if not path:return
            if ws is not self.ws or self.phase!="idle" or self.update_busy:
                raise ValueError("Workspace changed. Try again.")
            bin_export.write_new(export,path,source)
            self.info.config(text=f"BIN saved · {export.changed_bytes:,} bytes changed\nChecksum unchecked")
            messagebox.showinfo(title,
                f"{Path(path).name}\n1 MiB   /   {export.changed_bytes:,} bytes changed   /   {export.tables} table views\n"
                "Checksum not calculated or verified. The original BIN and draft are unchanged.",parent=self.root)
        except (ValueError,OSError,OverflowError) as exc:
            messagebox.showerror(title,str(exc),parent=self.root)

    def save_bin(self,as_new=False):
        if self.ws.tune_source:return self.tuning_draft()
        if self.ws.protected or self.ws.bin_badge!="ORI BIN":return
        # Saving a reference copy is not writing an edited calibration.
        path=filedialog.asksaveasfilename(parent=self.root,defaultextension=".bin",initialfile=self.ws.name+"_REFERENCE_COPY.bin",filetypes=[("Firmware BIN","*.bin")])
        if not path:return
        try:
            if self.bin_path and Path(path).resolve()==self.bin_path.resolve():raise ValueError("Choose a different path; original BIN protected.")
            self.ws.save_bin_copy(path)
            messagebox.showinfo("Save BIN","Exact original reference copy saved. No candidate maps patched; ECU checksum algorithm not validated.",parent=self.root)
        except (ValueError,OSError) as e:messagebox.showerror("Save BIN",str(e),parent=self.root)
    def open_studio(self):
        if self.studio or self.ws.empty:return
        if not self.update_idle() or self.update_busy:return
        if self.prefs["active_page"]=="Logging":self.switch_workspace(self.tuning_fallback())
        self.studio=EngineeringStudio(self);self.refresh_controls()
    def adapter_idle(self):
        return (self.update_idle() and not self.update_busy and
                self.session.snapshot().get("phase") not in ("connecting","live","stopping") and
                not (self.session.worker and self.session.worker.is_alive()))
    def open_adapter(self):
        if not self.adapter_idle() or self.root.grab_current():return
        from adapter_ui import AdapterWindow
        self.programming=AdapterWindow(self)
        titlebar_theme(self.programming.win,self.prefs)
        self.refresh_controls()
    def open_file_profiles(self):
        if not self.update_idle() or self.update_busy or self.root.grab_current():return
        from ori_profile_setup import Setup
        win=tk.Toplevel(self.root)
        win.withdraw()
        win.transient(self.root)
        self.file_profiles=Setup(win)
        titlebar_theme(win,self.prefs)
        win.update_idletasks()
        x=max(0,self.root.winfo_rootx()+(self.root.winfo_width()-win.winfo_reqwidth())//2)
        y=max(0,self.root.winfo_rooty()+(self.root.winfo_height()-win.winfo_reqheight())//2)
        win.geometry(f"+{x}+{y}")
        win.bind("<Escape>",lambda event:win.destroy())
        win.deiconify()
        win.grab_set()
        win.focus_set()

    def open_tips(self):
        from tips_ui import TipsWindow,start_topic
        current=self.programming
        if isinstance(current,TipsWindow):
            current.win.lift()
            return
        if self.closing or self.update_busy or self.bench or current or self.studio or self.drag or self.panel_drag:return
        if self.phase in ("connecting","stopping") or self.root.grab_current():return
        def finished():
            self.programming=None
            self.refresh_controls()
        topic=start_topic(self.prefs["active_page"],self.view,self.ws.empty)
        focus=self.root.focus_get()
        if focus==self.preview:topic="surface"
        elif focus==self.runtime_board.canvas:topic="runtime"
        elif focus==self.plot:topic="log"
        self.programming=TipsWindow(self.root,topic,finished)
        titlebar_theme(self.programming.win,self.prefs)
        self.refresh_controls()

    def can_open_dtc(self):
        return (not self.ws.empty and self.can_switch_workspace() and not self.drag and not self.closing
                and self.phase not in ("connecting","stopping")
                and (self.ws.raw is None or self.ws.name in RNA_NAMES or "dtc_off" in self.features.features.keys))
    def open_dtc(self):
        if not self.can_open_dtc():return
        from dtc_preview import for_workspace
        from dtc_ui import DtcPage
        def finished():
            self.programming=None
            self.refresh_controls()
        try:
            review=self.tune_review or self.ori
            if self.ws.raw is None or self.ws.name in RNA_NAMES:
                from rna_main_ui import MainReview
                other=None
                if self.ws.raw is not None and review and review.name==self.ws.name:
                    if self.ws.raw==review.reference:other=review.readback
                    elif self.ws.raw==review.readback:other=review.reference
                self.programming=MainReview(self.root,self.ws.raw,finished,other)
            else:
                sources=for_workspace(self.ws,review)
                self.programming=DtcPage(self.root,sources,finished)
            titlebar_theme(self.programming.win,self.prefs)
            self.refresh_controls()
        except (ValueError,OSError,RecursionError) as exc:
            messagebox.showerror("DTC",str(exc),parent=self.root)

    def open_programming(self):
        if self.studio or self.ws.ram_sim:return
        if self.phase in ("connecting","live","stopping") or self.bench or self.update_busy or self.programming:return
        self.programming=ProgrammingWindow(self);self.refresh_controls()
    def can_open_ori(self):
        return not (self.ws.ram_sim or self.ori_queue or self.update_busy or self.bench or self.studio or self.programming
                    or self.phase in ("connecting","stopping"))
    def open_ori(self):
        if not self.can_open_ori():return
        self.programming=OriWindow(self)
        self.refresh_controls()
    def offer_matched_tune(self,review):
        if self.closing or self.ori is not review or self.phase!="live" or self.session.snapshot()["phase"]!="live":return
        if self.root.grab_current() or not self.can_switch_workspace() or self.drag:
            self.root.after(175,lambda:self.offer_matched_tune(review))
            return
        if self.can_open_ori():
            self.open_ori()
            self.programming.offer_tune()

    def attach_j040_original(self,raw):
        if not jtrace.attach_original(self.ws,raw):return
        self.tune_review=self.ori
        self.family_choices["Ignition"]="ignA"
        if getattr(self.ws.active,"file_ignition",False):self.step.set("0.1")
        self.trace_cells.clear();self.last_cursor=None
        self.refresh_workspace();self.refresh_controls()

    def find_ori(self,scan):
        # A fresh queue per scan isolates late disk reads after F3 reconnects.
        result=self.ori_queue=queue.Queue()
        root=self.ori_root
        def worker():result.put(Review.scanned(root,scan))
        threading.Thread(target=worker,daemon=True).start()
        def finish():
            if self.closing or result is not self.ori_queue:return
            try:self.ori=result.get_nowait()
            except queue.Empty:
                self.root.after(40,finish)
                return
            self.ori_queue=None
            self.refresh_controls()
            state=self.session.snapshot()
            if self.phase==state["phase"]=="live":
                line=("Local ORI    /    "+self.ori.name+"    /    1 MiB") if self.ori.reference else "ORI    /    "+self.ori.status
                self.ecu_notice.show("live",self.live_notice(state["message"]+"\n"+line))
                if self.jtrace.active and jtrace.ready(self.ws):
                    if self.ori.reference and self.ws.raw is None and not self.drag and not self.points.drag:
                        self.attach_j040_original(self.ori.reference)
                    return
                if self.ori.reference:self.offer_matched_tune(self.ori)
        self.root.after(40,finish)
    def open_hexdump(self):
        if self.root.grab_current() or not self.update_idle() or self.update_busy or not self.can_switch_workspace():return
        problem=hexdump.source_error(self.ws)
        if problem:
            messagebox.showinfo("Hexdump",problem,parent=self.root);return
        try:return hexdump_ui.HexdumpWindow(self,sys.modules[__name__])
        except (ValueError,OSError) as exc:messagebox.showerror("Hexdump",str(exc),parent=self.root)
    def shortcuts(self):
        def key(e,fn,allow_entry=False):
            if e.widget.winfo_toplevel()!=self.root:return
            if not allow_entry and isinstance(e.widget,(tk.Entry,ttk.Entry,ttk.Combobox,tk.Text)):return
            fn();return "break"
        self.root.bind("<Control-f>",lambda e:key(e,self.focus_search))
        self.root.bind("<Control-h>",lambda e:key(e,self.open_hexdump,True))
        self.root.bind("<F1>",lambda e:key(e,self.open_tips,True))
        self.root.bind("<F11>",lambda e:key(e,self.toggle_map_focus))
        self.root.bind("<Escape>",lambda e:key(e,self.toggle_map_focus) if self.map_focus else None)
        bind_f3(self.root,self.toggle_connection)
        for k,fn in (("r",self.record),("R",self.record),("p",self.pause_plot),("P",self.pause_plot)):
            self.root.bind("<"+k+">",lambda e,fn=fn:key(e,fn))
        self.root.bind("<bracketleft>",lambda e:key(e,lambda:self.cycle_workspace(-1)))
        self.root.bind("<bracketright>",lambda e:key(e,lambda:self.cycle_workspace(1)))
        self.root.bind("<Control-o>",lambda e:key(e,self.open_bin_short,True))
        self.root.bind("<Control-w>",lambda e:key(e,self.close_bin,True))
        self.root.bind("<Control-s>",lambda e:key(e,self.save_bin_short,True))
        self.root.bind("<Control-Shift-S>",lambda e:key(e,self.export_edited_bin,True))
    def open_bin_short(self):
        if self.studio:return
        if not self.bench and not self.programming and not self.update_busy and self.phase not in ("live","connecting","stopping"):self.open_bin()
    def save_bin_short(self):
        if self.inline:
            self.commit_inline(0,0)
            if self.inline:return
        if self.ws.tune_source:return self.tuning_draft()
        if self.studio:return
        if not self.bench and not self.programming and self.phase not in ("live","connecting","stopping"):self.save_bin(True)
    def toggle_connection(self):
        if self.bench or self.programming or self.studio or self.update_busy:return
        if self.phase=="stopping":return
        if self.phase in ("live","connecting"):self.disconnect()
        else:self.connect()
    def open_settings_folder(self):
        folder=appearance.settings_path().parent
        try:
            folder.mkdir(parents=True,exist_ok=True)
            if os.name=="nt":os.startfile(str(folder))
            else:messagebox.showinfo("Settings folder",str(folder),parent=self.root)
        except OSError as exc:
            messagebox.showerror("Settings folder",str(exc),parent=self.root)
    def open_settings(self):
        if self.settings and self.settings.winfo_exists():self.settings.lift();return
        if self.bench or self.programming or self.studio or self.update_busy:return
        self.settings_controller=SettingsWindow(self)
        self.settings=self.settings_controller.win
        titlebar_theme(self.settings,self.prefs)
    def apply_preferences(self,data):
        self.menu_panel.close()
        self.cancel_values();self.cancel_surface();self.divider.cancel();self.end_map_drag();self.map_focus=False;self.cancel_inline();self.panel_drag=None;self.trace_cells.clear();self.trace_key=None;self.saved_transport=self.transport.get();self.prefs=appearance.normalize(data);set_palette(self.prefs)
        saved_log=None
        previous_log=self.map_log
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
        if previous_log.source!="live" and previous_log.data.count:
            panel=self.map_log
            panel.set_data(previous_log.data,previous_log.source)
            panel.start,panel.end=previous_log.start,previous_log.end
            panel.index,panel.pinned=previous_log.index,previous_log.pinned
        if self.prefs["active_page"] in workspace_layout.TABS:self.activate_workspace()
        self.update_metrics(self.data);self.draw_plot();titlebar_theme(self.root,self.prefs)
    def open_workspace_editor(self):
        if not self.update_idle() or self.update_busy:return
        def apply(data):
            data={**data,"active_page":"Custom"}
            try:
                if self.persist_preferences:appearance.save(data)
            except OSError as e:messagebox.showerror("Workspace",str(e),parent=self.root);return
            self.apply_preferences(data)
        WorkspaceEditor(self.root,self.prefs,appearance.PALETTES[self.prefs["theme"]],apply)
    def update_idle(self):
        return not (self.closing or self.bench or self.programming or self.studio or self.recording or self.phase in ("live","connecting","stopping"))
    def update_safe_restart(self):
        # A loaded file or a finished recording is recoverable. Never interrupt
        # hardware I/O or an in-progress mouse gesture, editor or dialog.
        return (self.update_idle() and not self.update_busy and not self.root.grab_current()
                and not (self.inline or self.drag or self.table_pan or self.points.drag or self.panel_drag
                         or self.surface_drag or self.preview_drag or self.divider.drag or self.ori_queue)
                and not (self.session.worker and self.session.worker.is_alive())
                and self.session.snapshot()["phase"] not in ("live","connecting","stopping")
                and not any(isinstance(w,tk.Toplevel) and w.winfo_viewable() for w in self.root.winfo_children()))
    def set_update_text(self,text):
        self.update_text=text
        if hasattr(self,"update_label"):self.update_label.config(text=text)
    def open_update_settings(self):
        if DRAFT:
            messagebox.showinfo("Local draft","This is a private draft. Automatic downloads and installs are disabled. Your existing stable installation is unchanged.",parent=self.root);return
        if self.update_busy:return
        win=tk.Toplevel(self.root);win.title("Software updates");win.transient(self.root);win.configure(bg=BG);win.grab_set()
        label(win,"AUTOMATIC UPDATES",16,TEAL,BG).pack(anchor="w",padx=18,pady=(14,6))
        label(win,f"Installed version: {VERSION} · Build {BUILD}.{ATTEMPT}",10,FG,BG).pack(anchor="w",padx=18)
        label(win,"Public GitHub releases · no login needed",10,MUTED,BG).pack(anchor="w",padx=18,pady=5)
        auto=tk.BooleanVar(value=self.prefs["auto_update"]);install=tk.BooleanVar(value=self.prefs["auto_install"])
        for txt,var in (("Check and download automatically",auto),("Install and restart automatically when safe",install)):
            row=frame(win,BG);row.pack(fill="x",padx=18,pady=3)
            label(row,txt,11,FG,BG).pack(side="left")
            Switch(row,var,appearance.PALETTES[self.prefs["theme"]]).pack(side="right")
        label(win,"Check & install closes this app automatically, then reopens it. Edits are saved in Recovery. Stop recording and disconnect the ECU first. Unsigned installer with SHA-256 verification.",10,MUTED,BG,wraplength=430,justify="left").pack(anchor="w",padx=18,pady=8)
        def save(check=False):
            data={**self.prefs,"auto_update":auto.get(),"auto_install":install.get()}
            try:
                if self.persist_preferences:appearance.save(data)
            except OSError as e:messagebox.showerror("Updates",str(e),parent=win);return
            self.prefs=data;win.destroy()
            if check:self.check_updates()
        label(win,"DIDIS 2.0   /   WINDOWS x64",12,TEAL,BG).pack(anchor="w",padx=18,pady=(8,3))
        def preview():
            win.destroy()
            self.get_preview30()
        if updater.preview_supported():
            button(win,"Install Preview 30 (x64)",preview,True).pack(fill="x",padx=18,pady=4)
            label(win,"Separate installation. Keeps version 1 and its settings.",10,MUTED,BG).pack(anchor="w",padx=18,pady=(0,10))
        else:
            label(win,"Preview 30 requires Windows 10 or 11 x64.",10,MUTED,BG).pack(anchor="w",padx=18,pady=(0,10))
        actions=frame(win,BG);actions.pack(fill="x",padx=18,pady=(4,14))
        button(actions,"Save settings",save).pack(side="left")
        button(actions,"Install downloaded update" if self.pending_update else "Check & install",lambda:save(True),True).pack(side="right")
    def get_preview30(self):
        if DRAFT or self.update_busy or not updater.preview_supported():return
        if not self.update_idle() or self.pending_update or self.ws.ram_sim:
            messagebox.showinfo("Preview 30","Finish any pending v1 update, stop logging or simulation and disconnect the ECU first.",parent=self.root)
            return
        if not messagebox.askyesno("DidisTuningSuite 2.0 Preview 30",
            "Download and open the unsigned Windows x64 setup from GitHub (about 75 MiB)?\n\n"
            "Version 1 stays installed. Save work first. Private files and drafts are not migrated. "
            "Open your BIN in version 2. Protected resources require a Service Key.",parent=self.root):return
        self.update_manual=True;self.update_busy=True;self.update_pct=0;self.refresh_controls()
        self.set_update_text("Downloading Preview 30…")
        def work():
            try:
                def progress(n,total):self.update_pct=int(n*100/total)
                self.updates.put(("preview30",updater.download_preview(progress)))
            except Exception as e:self.updates.put(("error",str(e)))
        threading.Thread(target=work,daemon=True).start()
        self.root.after(100,self.poll_update)
    def auto_check_updates(self):
        if self.closing:return
        if self.prefs["auto_update"] and self.update_idle() and not self.root.grab_current():
            if self.pending_update:
                if self.prefs["auto_install"]:self.install_update(False)
            elif not self.update_busy:self.check_updates(False)
        self.root.after(30*60*1000,self.auto_check_updates)
    def check_updates(self,manual=True):
        if DRAFT:
            if manual:self.open_update_settings()
            return
        if self.update_busy:return
        if not self.update_idle():
            if manual:self.set_update_text("Finish recording and disconnect before updating")
            return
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
        elif kind=="preview30":
            try:
                if not self.update_safe_restart() or self.ws.ram_sim:
                    raise RuntimeError("Close dialogs, finish editing and disconnect the ECU, then retry.")
                updater.launch_preview(value)
                self.set_update_text("Preview 30 setup opened")
            except Exception as e:
                self.set_update_text("Preview 30 setup paused")
                messagebox.showerror("Preview 30",str(e),parent=self.root)
        elif kind=="current":
            self.set_update_text("Up to date")
            if self.update_manual:messagebox.showinfo("Updates","No newer release found.",parent=self.root)
        elif kind=="ready":
            self.pending_update=value;self.set_update_text("Update ready · Settings → Updates")
            if self.update_manual or self.prefs["auto_install"]:self.install_update(self.update_manual)
    def retry_pending_update(self):
        self.update_retry=None
        if self.pending_update and not self.closing and self.prefs["auto_install"]:
            self.install_update(False)
    def install_update(self,manual=True):
        if not self.pending_update or self.closing:return
        if not self.update_safe_restart():
            self.set_update_text("Update ready · waiting for idle")
            if self.prefs["auto_install"] and not getattr(self,"update_retry",None):
                self.update_retry=self.root.after(3000,self.retry_pending_update)
            elif manual:
                messagebox.showinfo("Update ready","Finish editing or recording, close other dialogs and disconnect the ECU. Choose Install downloaded update to continue.",parent=self.root)
            return
        try:
            self.backup_edits()
            last=getattr(self,"last_saved_log",None)
            if self.log and (getattr(self,"log_save_failed",False) or not last or not last.is_file()):
                self.last_saved_log=record_store.save(self.log)
                self.log_save_failed=False
            updater.launch_install(self.pending_update)
        except Exception as e:
            self.set_update_text("Update paused · work kept open")
            messagebox.showerror("Update paused",f"The tuner will stay open.\n{e}",parent=self.root)
            return
        self.closing=True
        updater.exit_for_update()
    def connect(self):
        if self.ws.ram_sim:
            messagebox.showinfo("Offline RAM","Stop simulation from SIM ON before connecting. Your draft will be kept.",parent=self.root)
            return
        if self.update_busy or self.bench or self.programming or self.phase in ("live","connecting","stopping"):return
        self.ori_queue=None
        self.ori=Review()
        key=self.transport.get()
        match_engine=self.prefs.get("engine_ref_auto",False) and key not in ("can11","can11f")
        profiles=[p for p in self.prefs["honda_profiles"] if
                  (p=="at_da1d" and key=="can29_11") or
                  (p=="fuel_da60" and key not in ("can11","can11f"))]
        try:
            self.mode="hardware"
            self._clear_data()
            self.session.start(key,profiles,"AT" if key=="can29_11" else "Auto",match_engine,
                               j040_auto=self.prefs.get("j040_auto",True))
        except Exception as exc:
            self.session.update(phase="error",message=str(exc),data={},raw={},scan={},probes={},inventory={})
            self.connection_phase("error",str(exc))
            return
        self.connection_phase("connecting",passthru.driver_label()+"   ·   Checking CAN responses   ·   F3 to cancel")

    def disconnect(self):
        self.session.disconnect()
        self.connection_phase("stopping","Closing the J2534 connection…")
        self.stop_record();self.data={}

    def connection_phase(self,phase,message):
        self.phase=phase
        if phase=="live":
            scan=self.session.snapshot()["scan"]
            self.jtrace.reset(scan)
            if self.jtrace.active and not (self.inline or self.drag or self.points.drag) and jtrace.open_live(self.ws):
                if self.ws.raw is not None:self.tune_review=self.ori
                self.trace_cells.clear();self.trace_key=None;self.last_cursor=None
                self.refresh_workspace()
                if workspace_layout.family(self.prefs["active_page"]):self.activate_workspace()
            self.find_ori(scan)
        else:
            self.jtrace.reset()
            if jtrace.ready(self.ws):self.update_map_cursor()
        if self.session.snapshot().get("close_failed"):self.programming_hardware_fault=True
        self.refresh_controls()
        detail="ECU disconnected   ·   F3 to reconnect" if phase=="idle" else message
        self.ecu_notice.show(phase,self.live_notice(detail) if phase=="live" else detail)
        self.update_connection_banner(phase,detail,scan if phase=="live" else None)

    def live_notice(self,detail):
        # Keep workspace warnings in the connection notice, separate from the ECU number.
        if self.jtrace.active and not jtrace.ready(self.ws):
            return detail+"\nJ040   /   Current project retained. Save and close it, then reconnect for live grids."
        if self.ws.tune_source and self.ori is not self.tune_review:
            return detail+"\nPrevious local draft    /    "+self.ws.name+"    ·    Separate from this connection"
        return detail

    def update_connection_banner(self,phase,message,scan=None):
        color={"live":TEAL,"error":RED,"idle":MUTED}.get(phase,ACCENT)
        if phase=="live":
            # Use only the current ECU identity, never a local BIN or the previous connection.
            message=(scan or {}).get("software_id") or "—"
        self.set_banner(phase,PHASE_TITLE[phase],message,color)

    def update_metrics(self,data):
        for k,_,_,dp in METRICS:
            if k not in self.metric:continue
            v=data.get(k);self.metric[k].config(text=fmt(v,dp),fg=self.channel_color(k))
    def add_sample(self,data,stamp,source,raw=None,event=None):
        now=event["_t"] if event is not None else time.monotonic();self.lastsample=time.monotonic();self.data=display_sample(data)
        if event is not None and source=="ecu_obd":
            self.jtrace.ingest(self.ws,event,self.data)
        self.history.append({"_t":now,**self.data})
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
        self.save_display_preferences();self.plot_scroller.command("moveto",0);self.draw_plot()
    def graph_context(self,e):
        key=self.plot_renderer.channel_at(self.plot.canvasx(e.x),self.plot.canvasy(e.y))
        menu=self._menu(self.root)
        menu.add_command(label=(METRIC_BY_KEY[key][1]+" color…" if key else "Channel colors…"),command=lambda:self.open_channel_colors(key))
        menu.add_separator()
        menu.add_command(label="Edit graph groups…",command=self.open_graph_groups)
        menu.add_command(label="Signals / refresh…",command=self.choose_signals)
        for mode in ("Groups","Stacked","Overlay","Auto"):
            menu.add_command(label=("●  " if self.prefs["graph_mode"]==mode else "")+mode,command=lambda m=mode:self.set_graph_mode(m))
        menu.tk_popup(e.x_root,e.y_root)
    def set_graph_mode(self,mode):
        self.prefs=appearance.normalize({**self.prefs,"graph_mode":mode});self.save_display_preferences()
        self.plot_scroller.command("moveto",0);self.draw_plot()
    def plot_scroll_event(self,*args):
        self.plot_scroller.command(*args)
    def choose_signals(self):
        d=Designer(self,"Datalog · Graph signals","790x680")
        title=d.frame(d.win);title.pack(fill="x",padx=12,pady=10)
        d.label(title,"Graph signals",17).pack(anchor="w");d.label(title,"Choose a tuning group or search by name.",9,d.muted).pack(anchor="w")
        settings=d.frame(d.win);settings.pack(side="bottom",fill="x",padx=12,pady=10)
        refresh=tk.IntVar(value=self.prefs["plot_fps"]);window=tk.IntVar(value=self.prefs["plot_window_s"]);graph_mode=tk.StringVar(value=self.prefs["graph_mode"])
        for text,var,choices in (("Display refresh (FPS)",refresh,(30,45,60)),("Time window (seconds)",window,(5,10,20)),("Graph layout",graph_mode,("Auto","Stacked","Overlay","Groups"))):
            row=d.frame(settings);row.pack(fill="x",pady=3);d.label(row,text,9,d.muted).pack(side="left",padx=(0,6))
            ttk.Combobox(row,textvariable=var,values=choices,width=16,state="readonly").pack(side="right")
        def done():
            keys=picker.selected()
            if len(keys)>MAX_GRAPH_CHANNELS:return d.warning(f"Choose up to {MAX_GRAPH_CHANNELS} overlay signals. Use Graph Groups for more.")
            self.plot_keys=set(keys);self.prefs.update(plot_signals=list(keys),plot_fps=refresh.get(),plot_window_s=window.get(),graph_mode=graph_mode.get())
            self.save_display_preferences();self.next_plot=0.;self.plot_scroller.command("moveto",0);self.draw_plot();d.win.destroy()
        d.btn(settings,"Apply & save",done,True).pack(side="right",pady=(6,0))
        d.btn(settings,"Cancel",d.win.destroy).pack(side="right",padx=6,pady=(6,0))
        body=d.frame(d.win);body.pack(fill="both",expand=True,padx=12)
        picker=ChannelPicker(d,body,[s[0] for s in SERIES],self.plot_keys)
    def pause_plot(self):
        if self.map_log.page:
            self.map_log.pause()
            return
        if self.log_viewer and self.log_viewer.visible:
            viewer=self.log_viewer
            viewer.canvas.focus_set()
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
        if self.prefs["active_page"] in workspace_layout.LOG_FAMILIES:
            self.plot_dirty=False
            return
        self.plot_dirty=False
        selected=[(k,n,scale,self.channel_color(k)) for k,n,scale,_ in SERIES if k in self.plot_keys]
        w,h=self.plot.winfo_width(),self.plot.winfo_height()
        grouped=self.prefs["graph_mode"]=="Groups"
        if grouped:
            groups=self.prefs["graph_groups"]
            if not self.plot_renderer.prepare_groups(w,h,groups):return
            logical=self.plot_renderer.logical_height
            scroll=logical>h+2
            if scroll!=self.group_scroll_shown:
                self.group_scroll_shown=scroll
                if scroll:self.plot_scroll.pack(side="right",fill="y",before=self.plot)
                else:self.plot_scroll.pack_forget()
            extent=(w,logical)
            if self.plot_extent!=extent:self.plot_extent=extent;self.plot.configure(scrollregion=(0,0,*extent))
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
            keys=tuple((key,color) for key,_,_,color in selected) if not self.plot_renderer.stacked else ()
            suffix="native units" if self.plot_renderer.stacked else "normalized %"
        if keys!=self.graph_legend_keys:
            self.graph_legend_keys=keys
            for item in self.plot_legend.winfo_children():item.destroy()
            shown=selected if keys else []
            for key,name,_,color in shown[:4]:
                chip=label(self.plot_legend,"● "+name,9,color,self.plot_legend.cget("bg"))
                chip.pack(side="left",padx=3)
                chip.bind("<Button-3>",lambda e,k=key:self.open_channel_colors(k))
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
                demo_lambda=1.0-.13*a*a+.014*math.sin(t*1.7)
                self.add_sample({"lambda":demo_lambda,"afr":14.7*demo_lambda,"rpm":round(800+a*5800),"map":30+b*75,"tps":4+a*75,"ign":10+20*a,
                  "stft":1.4+2.8*math.sin(t),"ltft":1.2,"ect":86,"iat":31,"maf":3.5+a*84,
                  "load":18+b*80,"speed":0,"loop":"OPEN" if a>.75 else "CLOSED"},
                  datetime.now(timezone.utc).isoformat(),"simulation")
            self.set_banner("SIMULATION","SIMULATION","Demo signals — no ECU attached",ACCENT)
        elif self.mode=="hardware":
            source="OBD";s=self.session.snapshot()
            if s["phase"]!=self.phase:self.connection_phase(s["phase"],s["message"])
            self.update_connection_banner(s["phase"],s["message"],s.get("scan"))
            events=self.session.drain_samples()
            for event in events:self.add_sample(event["data"],event["stamp"],"ecu_obd",event["raw"],event)
            if s["phase"]=="live":
                self.lastseq=s["seq"]
                if now-self.lastsample>3.5:self.data={}
            else:self.data={}
            if s["phase"]!="live" and self.recording:self.stop_record()
        elif self.ws.ram_sim:self.set_banner("SIM","OFFLINE","J040   /   RAM simulation   ·   800 bytes   ·   ECU disconnected",TEAL)
        elif self.ws.empty:self.set_banner("EMPTY","OFFLINE","No BIN open",MUTED)
        elif self.ws.bin_note:self.set_banner("OFFLINE","OFFLINE",self.ws.name+"    /    "+self.ws.bin_note,MUTED)
        else:self.set_banner("OFFLINE","OFFLINE",self.ws.tune_source+"   /   Local draft" if self.ws.tune_source else "Reference BIN / no connection",MUTED)
        if now-self.last_metric>=.033:
            self.last_metric=now;self.update_metrics(self.data);
            if not self.map_log.page and not (self.log_viewer and self.log_viewer.visible) and not self.studio:self.update_map_cursor()
        if self.map_log.page and self.map_log.winfo_ismapped():self.map_log.tick(now)
        # Acquisition continues regardless of graph state. Advance a fixed deadline,
        # not "interval after work", and stop painting if frozen or hidden.
        if self.prefs["plot"] and self.plot.winfo_ismapped() and not (self.log_viewer and self.log_viewer.visible) and not self.studio:
            moving=not self.map_log.page and not self.plot_frozen and bool(self.history) and (self.mode=="demo" or self.phase=="live")
            if not self.map_log.page and (self.plot_dirty or moving) and now>=self.next_plot:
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
            graph=f"  |  Graph {rate(self.plot_frames):.0f} FPS" if not self.map_log.page and self.prefs["plot"] and self.plot.winfo_ismapped() and not self.plot_frozen else ""
            self.record_meter.config(text=f"{len(self.log):,} samples" if self.recording else "")
            self.rate.config(text=f"{detail}{graph}  |  UI {ui:.0f} Hz")
        # Charge rendering to this tick, keeping room for keyboard and pointer events.
        wait=max(2,8-int((time.monotonic()-now)*1000))
        self.root.after(wait,self.tick)
    def open_log_csv(self):
        if self.studio or not self.can_switch_workspace():return
        self.open_log_viewer()
        if self.log_viewer and self.log_viewer.visible:self.log_viewer.open_csv()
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
        self.log_save_failed=False;self.last_saved_log=None;self.log=[];self.last_log_label=0;self.recording=True;self.logsource="simulation" if self.mode=="demo" else "ecu_obd"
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
        if jtrace.has_axes(m):hdr=["J040 kPa / rpm",*m.x]
        elif m.bin_axes:hdr=[self.ws.name+" kPa / rpm",*m.x]
        rows=[hdr]+[[m.y[r] if self.ws.sha is None or jtrace.has_axes(m) or m.bin_axes else r+1,*m.cells[r*m.cols:(r+1)*m.cols]] for r in range(m.rows)]
        if hasattr(m,"kp_axes"):
            rows=[["KP Y / X",*m.x]]+[[m.y[r],*m.cells[r*m.cols:(r+1)*m.cols]] for r in range(m.rows)]
        self.export_csv("DidisTuningSuite_"+m.id+".csv",rows)
    def export_log(self):
        if not self.log:messagebox.showinfo("Log","No recorded samples.",parent=self.root);return
        if self.export_csv("DidisTuningSuite_"+self.logsource+"_log.csv",record_store.rows(self.log)):
            self.log_save_failed=False
    def export_audit(self):
        path=filedialog.asksaveasfilename(parent=self.root,defaultextension=".json",initialfile="DidisTuningSuite_edit_audit.json",filetypes=[("JSON","*.json")])
        if path:
            try:Path(path).write_text(json.dumps({"sourceHash":self.ws.sha,"note":self.ws.tune_source or "Offline simulation edits only; not ECU write data","changes":self.ws.changes()},indent=2),encoding="utf-8")
            except OSError as e:messagebox.showerror("Audit",str(e),parent=self.root)
    def open_bench(self):
        if self.ws.ram_sim or self.update_busy or self.studio or self.bench or self.phase in ("live","connecting","stopping"):return
        self.bench=BenchWindow(self);self.refresh_controls()
    def close(self):
        if self.ws.tune_source and (self.ws.unsaved() or self.inline) and not ask_dark(self.root,"Unsaved tuning draft",
                "Close without saving your changes? Cancel to save with Ctrl+S first.","Discard",caption="TUNING"):return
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
        self.menu_panel.close()
        self.cancel_values();self.cancel_surface();self.closing=True;self.session.disconnect();deadline=time.monotonic()+5
        def wait():
            if self.session.worker and self.session.worker.is_alive() and time.monotonic()<deadline:self.root.after(50,wait)
            else:self.root.destroy()
        wait()

class BenchWindow:
    def __init__(self,app):
        self.app=app;self.running=False;self.profile=None;self.sha=None;self.samples=[];self.q=queue.Queue()
        self.win=tk.Toplevel(app.root);self.win.title("RNA / RB7 — RAM Bench Probe (READ ONLY)");self.win.geometry("680x490")
        self.win.configure(bg=BG);self.win.transient(app.root);self.win.update_idletasks();self.win.grab_set();self.win.protocol("WM_DELETE_WINDOW",self.close)
        label(self.win,"RAM BENCH PROBE",17,TEAL,BG).pack(anchor="w",padx=18,pady=(16,4))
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
            stage("Offline simulator")
            from j040_sim import IgnitionSim
            probe=IgnitionSim(bytes(800))
            probe.apply({"ignA":[0.1]*200})
            assert probe.verify() and probe.read("ignA",199)==0.1 and probe.read("ignB",0)==0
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
            assert app.status.master==app.focus_button.master==app.ribbon
            assert app.tabs["File"].master==app.rate.master==app.update_label.master==app.lock_label.master
            assert app.rec_btn.master==app.ribbon and app.connect_btn.cget("text").startswith("OBD2 Connect")
            assert app.map_size.cget("text").startswith("20 × 20")
            old_width=app.workspace_widgets["map"].winfo_width();app.toggle_explorer();root.update_idletasks()
            assert not app.workspace_widgets["explorer"].winfo_ismapped() and app.workspace_widgets["map"].winfo_width()>old_width
            app.toggle_explorer();root.update_idletasks();assert app.workspace_widgets["explorer"].winfo_ismapped()
            assert not hasattr(app,"page_buttons")
            app.toggle_map_tools();root.update_idletasks();assert app.editbar.winfo_ismapped()
            app.toggle_map_tools();root.update_idletasks();assert not app.editbar.winfo_ismapped()
            assert app.ws.active.rows==20 and app.ws.active.bits=="16-bit BE"
            assert app.ws.tout_cal=="Y330" and app.ws.active.cells==[v/1000 for v in rna_tout.PW_RAW]
            stage("SD demo");app.ws.select(19,19,19,19);app.ws.edit("set",2.123);assert app.ws.active.cells[-1]==2.123;app.ws.revert()
            app.ws.demo("RB7-Z530 SD PW");app.refresh_workspace();assert app.ws.active.offset==0x7EF00
            stage("Dropdown menus")
            assert app.tabs.keys()=={"File","Edit","ECU","Datalog","Settings"}
            assert not hasattr(app,"ribbon_controls")
            assert all(str(b.cget("menu"))==str(app.menus[k]) for k,b in app.tabs.items())
            assert all(not m.winfo_ismapped() for m in app.menus.values())
            menu,index=app.menu_entries["save_btn"];assert menu.entrycget(index,"state")=="disabled"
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
            assert not any(app.layout_menu.type(i)=="radiobutton" for i in range(app.layout_menu.index("end")+1))
            assert "Datalog" in app.extra_workspaces() and set(app.extra_workspaces()).isdisjoint(workspace_layout.TABS)
            app.prefs["show_workspace_button"]=False
            app.sync_workspace_button();app.refresh_layout_menu()
            target=next(i for i in range(app.layout_menu.index("end")+1) if app.layout_menu.type(i)=="radiobutton" and app.layout_menu.entrycget(i,"label")=="Datalog")
            app.layout_menu.invoke(target);root.update_idletasks();assert app.prefs["active_page"]=="Datalog"
            app.prefs["show_workspace_button"]=True
            app.sync_workspace_button();app.refresh_layout_menu()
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
            stage("MapPack resource")
            profiles=rna_phase5.catalog()
            assert set(profiles)==set(rna_phase5.SUPPORTED_SW) and sum(len(p["entries"]) for p in profiles.values())==1248
            notice=MapPackNotice(root,"37805-RNA-Y330",app.runtime_board_palette)
            assert notice.title.cget("text")=="MAPPACK FOUND"
            notice.complete("37805-RNA-Y330",123)
            assert notice.title.cget("text")=="MAPPACK READY"
            notice.close()
            import phase6_scaling
            assert set(phase6_scaling.catalog())==set(profiles)
            result["mappack_catalog"]=True
            result["phase6_scaling"]=True
            stage("Bench");app.open_bench();root.update();assert app.bench and not app.bench.running;app.bench.close()
            if callback_errors:raise RuntimeError(callback_errors[0])
            result.update(pass_=True, map_count=len(app.ws.maps), canvas_items=len(app.canvas.find_all()),keyboard_edit=True,interpolate=True,theme_switch=True,record_pause=True,sd_demo=True,ribbon_tabs=True,dropdown_menus=True,programming_locked=True,modern_chrome=app.chrome.enabled,native_caption=not bool(root.overrideredirect()),trace=True,workspace_editor=True,responsive_runtime=True,workspace_pages=True,retained_graph=True)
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
        if not args.bench_probe:
            try:app.collection.prepare()
            except ORI_ERRORS as exc:
                messagebox.showwarning("Calibration library","Could not initialize protected resources. Extract the complete ZIP into a writable folder.\n"+str(exc),parent=root)
        boot.finish(app,(lambda:root.after(100,app.open_bench)) if args.bench_probe else None)
    except Exception as exc:
        if boot.window.winfo_exists():boot.window.destroy()
        messagebox.showerror(PRODUCT_NAME,f"Could not start the desktop.\n{exc}",parent=root)
        root.destroy();raise
    root.mainloop();return 0

if __name__=="__main__":raise SystemExit(main())

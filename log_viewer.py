"""Non-modal desktop log analysis. Reads only captured data and CSV files."""
from display_config import TRACE_WIDTH
from smooth_scroll import PixelScroll
import csv, queue, threading, time
from copy import deepcopy
from tkinter import simpledialog
from zipfile import ZipFile,BadZipFile
from tuning_channels import TUNING_KEYS,PRIMARY,channel_key,EXTRA
from timeplot import NAMES,COLORS,normalize_groups,group,auto_layout,padded,plot_lanes
from log_model import MAX_FILE
from modern_ui import rounded
from font_style import new_font
from font_style import font_spec, table_spec
from record_store import log_dir
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
from log_model import LogData,PREFERRED,view_range,reveal_time,time_jump
from modern_ui import FlatButton
from font_style import SPORT

BG="#000000";PANEL="#101010";CARD="#252323";GRID="#39312d";FG="#f5f4f2";MUTED="#aaa5a2";ACCENT="#ffac72"
FONT=SPORT;MONO=SPORT

def text(parent,value="",size=10,color=None,bg=None,**kw):
    return tk.Label(parent,text=value,fg=color or FG,bg=bg or PANEL,font=font_spec(size),**kw)
def frame(parent,bg=None,**kw):return tk.Frame(parent,bg=bg or PANEL,**kw)
def button(parent,name,fn,primary=False):
    return FlatButton(parent,name,fn,ACCENT if primary else CARD,"#102235" if primary else FG,GRID,MUTED,FONT,10,primary)
def fmt(value,dp=1):return "—" if value is None else f"{value:.{dp}f}"
def clock(sec):
    sec=max(0.,sec)
    return f"{int(sec//60):02d}:{sec%60:06.3f}"

class LogViewer:
    """Review an independent snapshot or follow the recorded list. No live ECU commands."""
    def __init__(self,app):
        self.app=app;self.win=tk.Frame(app.body,bg=BG);self.win.place(relwidth=1,relheight=1);self.win.lift();self.visible=True
        self.data=LogData();self.record_ref=None;self.current=True;self.imports=queue.Queue();self.import_busy=False
        self.follow=tk.BooleanVar(master=self.win,value=True);self.playing=False;self.play_time=0.;self.play_clock=0.
        self.start=0.;self.end=1.;self.cursor=0.;self.selected=[];self.choices={};self.choice_signature=();self.selection_explicit=False;self.parameter_menu=None;self.channel_dialog=None;self.dialog_refresh=None
        self.cards={};self.parameter_labels={};self.parameter_rows={};self.cursor_labels={};self.plot_rect=None;self.render_job=None;self.timer=None;self.closed=False;self.last_sync=0.
        self.speed=tk.StringVar(master=self.win,value="1×");self._widgets()
        self.load_current();self.timer=self.win.after(33 if self.playing else 100,self.tick)

    def _widgets(self):
        self.properties=None
        self.groups=[]
        self.layout=self.app.prefs.get("log_layout","Auto")
        self.layouts=deepcopy(self.app.prefs.get("log_layouts",{}))
        self.chips_visible=True
        self.files_visible=True
        self.drag_plot=None
        self.index_step=1
        self.paths={}
        self.external=[]
        self.last_file=None
        self.overview_key=None
        self.stats_cache={}
        self.chip_font=new_font(10,self.win)
        self.chart_font=new_font(10,self.win)
        self.value_font=new_font(21,self.win)
        self.caption_font=new_font(9,self.win)
        self.plot_signature=None
        self.line_height=self.chart_font.metrics("linespace")+1
        mast=frame(self.win,"#191919")
        mast.pack(fill="x")
        button(mast,"‹   Tune",self.app.back_to_tune).pack(side="left",padx=(8,6),pady=6)
        self.source=text(mast,"Timeplot",13,FG,"#191919",anchor="w")
        for title,cmd in (("Import ZIP",self.open_zip),("Report",self.report),("Whole file",self.fit)):
            b=button(mast,title,cmd)
            b.config(bg="#191919",fg=ACCENT)
            b.pack(side="right",padx=3)
        self.step_btn=button(mast,"← →   1 row   ▾",self.step_menu)
        self.step_btn.pack(side="right",padx=3)
        self.follow_btn=button(mast,"Follow recording",self.toggle_follow)
        self.follow_btn.pack(side="right",padx=3)
        self.follow_trace=self.follow.trace_add("write",lambda *a:self.refresh_follow_button())
        self.refresh_follow_button()
        self.play_btn=button(mast,"Play  Space",self.toggle_play);self.play_btn.pack(side="right",padx=3)
        self.speed_btn=button(mast,"1×  ▾",self.speed_menu)
        self.speed_btn.pack(side="right",padx=3)
        self.source.pack(side="left",fill="x",expand=True,padx=5)
        content=frame(self.win,BG);content.pack(fill="both",expand=True)
        self.file_panel=frame(content,PANEL,highlightthickness=1,highlightbackground=GRID)
        self.file_panel.pack(side="left",fill="y");self.file_panel.pack_propagate(False)
        head=frame(self.file_panel);head.pack(fill="x",padx=6,pady=6)
        button(head,"Open CSV…",self.open_csv,True).pack(side="left",fill="x",expand=True)
        button(head,"‹",self.toggle_files).pack(side="right",padx=(5,0))
        self.file_show=button(content,"›",self.toggle_files)
        button(self.file_panel,"Current recording",self.load_current).pack(fill="x",padx=6,pady=(0,6))
        header=frame(self.file_panel);header.pack(fill="x",padx=8,pady=3)
        text(header,"LOG FILES",10,MUTED).pack(side="left")
        b=button(header,"Refresh",self.refresh_files);b.config(bg=PANEL,fg=ACCENT);b.pack(side="right")
        style=ttk.Style(self.win)
        style.configure("Runs.Treeview",font=table_spec(10),background=PANEL,fieldbackground=PANEL,foreground=FG,
                        borderwidth=0,relief="flat",rowheight=self.line_height+7)
        style.map("Runs.Treeview",foreground=[("selected",ACCENT)],background=[("selected","#42291a")])
        self.files=ttk.Treeview(self.file_panel,style="Runs.Treeview",show="tree",selectmode="browse")
        self.files.column("#0",width=100,minwidth=65,stretch=True)
        self.files.tag_configure("folder",font=font_spec(10),foreground="#f0c19f")
        self.files.pack(fill="both",expand=True,padx=3)
        self.files.bind("<MouseWheel>",lambda e:self.files.yview_scroll(-1 if e.delta>0 else 1,"units") or "break")
        self.files.bind("<ButtonRelease-1>",self.select_file)
        self.files.bind("<Return>",lambda e:self.select_file())
        self.refresh_files()
        sidebar=frame(content,PANEL,highlightthickness=1,highlightbackground=GRID)
        sidebar.pack(side="right",fill="y");sidebar.pack_propagate(False)
        def resize(e):
            self.file_panel.config(width=max(156,min(230,round(e.width*.135))))
            sidebar.config(width=max(186,min(268,round(e.width*.155))))
        content.bind("<Configure>",resize)
        title=frame(sidebar,"#1e1e1e")
        title.pack(fill="x")
        self.show_extra=False
        self.more_channels=button(title,"More",self.toggle_extras)
        heading=text(title,"Parameter List",12,FG,"#1e1e1e")
        heading.pack(anchor="w",padx=9,pady=(8,0))
        self.cursor_time=text(title,"Cursor —",10,MUTED,"#1e1e1e");self.cursor_time.pack(anchor="w",padx=9,pady=(1,7))
        self.choice_canvas=tk.Canvas(sidebar,bg=PANEL,bd=0,highlightthickness=0,width=150)
        self.choice_canvas.pack(side="left",fill="both",expand=True,padx=(3,0))
        self.choice_body=frame(self.choice_canvas);self.choice_inner=self.choice_canvas.create_window(0,0,anchor="nw",window=self.choice_body)
        self.choice_body.bind("<Configure>",lambda e:self.choice_canvas.configure(scrollregion=self.choice_canvas.bbox("all")))
        self.choice_canvas.bind("<Configure>",lambda e:self.choice_canvas.itemconfigure(self.choice_inner,width=e.width))
        self.parameter_scroller=PixelScroll(self.choice_canvas,self.line_height+4)
        self.parameter_bar=ttk.Scrollbar(sidebar,orient="vertical",command=self.parameter_scroller.command,style="Vertical.Modern.TScrollbar")
        def parameter_thumb(first,last):
            bar=self.parameter_bar
            if float(first)>0 or float(last)<1:
                if not bar.winfo_manager():bar.pack(side="right",fill="y",before=self.choice_canvas)
                bar.set(first,last)
            elif bar.winfo_manager():bar.pack_forget()
        self.choice_canvas.configure(yscrollcommand=parameter_thumb)
        self.parameter_scroller.bind_wheel(self.parameter_bar)
        for widget in (sidebar,title,heading,self.cursor_time,self.choice_canvas,self.choice_body):self.bind_parameter_context(widget)
        self.center=center=frame(content,BG);center.pack(side="left",fill="both",expand=True,padx=7)
        bar=frame(center,BG);bar.pack(fill="x",pady=6)
        text(bar,"Logger Layout",10,MUTED,BG).pack(side="left",padx=(1,6))
        self.layout_btn=button(bar,self.layout+"     ▾",self.layout_menu);self.layout_btn.pack(side="left")
        self.chips_btn=button(bar,"Hide values",self.toggle_chips);self.chips_btn.pack(side="left",padx=6)
        b=button(bar,"Graph Properties",self.show_properties);b.config(fg=ACCENT)
        b.pack(side="right",padx=(4,0))
        self.range_label=text(bar,"",10,MUTED,BG,anchor="e");self.range_label.pack(side="right",fill="x",expand=True,padx=4)
        self.chips=tk.Canvas(center,bg=BG,height=1,highlightthickness=0,bd=0,cursor="hand2")
        self.chips.pack(fill="x",pady=(0,4))
        self.chips.bind("<Configure>",lambda e:self.draw_chips())
        self.chips.bind("<Button-1>",self.chip_click)
        self.chips.bind("<Button-3>",lambda e:self.chip_click(e,True))
        for seq in ("<Button-4>","<Button-5>","<MouseWheel>"):
            self.chips.bind(seq,lambda e:self.chips.yview_scroll(-1 if e.num==4 or e.delta>0 else 1,"units"))
        self.notice=text(center,"",9,MUTED,BG,anchor="w");self.notice.pack(side="bottom",fill="x",pady=(1,3))
        self.overview=tk.Canvas(center,bg=BG,highlightthickness=0,bd=0,height=67,cursor="hand2")
        self.overview.pack(side="bottom",fill="x")
        self.overview.bind("<Configure>",lambda e:self.mark_draw())
        self.overview.bind("<Button-1>",self.pan_event);self.overview.bind("<B1-Motion>",self.pan_event)
        self.chart=chart=frame(center,BG);chart.pack(fill="both",expand=True)
        self.canvas=tk.Canvas(chart,bg=BG,highlightthickness=0,bd=0,cursor="crosshair",takefocus=True)
        self.scroll=ttk.Scrollbar(chart,orient="vertical",command=self.canvas.yview,style="Vertical.Modern.TScrollbar")
        # Isolate the moving readouts from the dense trace canvas. Otherwise Tk
        # invalidates the whole rectangle from the first value to the cursor.
        self.value_canvas=tk.Canvas(self.canvas,bg="#0c1117",bd=0,highlightthickness=0)
        self.value_canvas.bind("<MouseWheel>",lambda e:self.canvas.yview_scroll(-int(e.delta/120),"units"))
        self.value_canvas.bind("<Button-4>",lambda e:self.canvas.yview_scroll(-1,"units"))
        self.value_canvas.bind("<Button-5>",lambda e:self.canvas.yview_scroll(1,"units"))
        self.value_canvas.bind("<Button-3>",lambda e:self.show_properties())
        self.value_canvas.bind("<Button-1>",lambda e:self.canvas.focus_set())
        def sync_scroll(first,last):
            self.scroll.set(first,last)
            self.value_canvas.yview_moveto(first)
        self.canvas.configure(yscrollcommand=sync_scroll);self.canvas.pack(side="left",fill="both",expand=True)
        self.canvas.bind("<Configure>",lambda e:self.mark_draw())
        self.canvas.bind("<Button-1>",self.begin_plot)
        self.canvas.bind("<Double-Button-1>",self.reset_plot)
        self.canvas.bind("<Button-3>",self.begin_plot)
        for n in (1,3):
            self.canvas.bind(f"<B{n}-Motion>",self.motion_plot)
            self.canvas.bind(f"<ButtonRelease-{n}>",self.end_plot)
        self.canvas.bind("<Shift-F10>",lambda e:self.show_properties())
        self.canvas.bind("<Escape>",lambda e:self.cancel_plot())
        self.canvas.bind("<MouseWheel>",self.wheel)
        self.canvas.bind("<Button-4>",lambda e:self.zoom(.8,self.time_at(e.x)))
        self.canvas.bind("<Button-5>",lambda e:self.zoom(1.25,self.time_at(e.x)))
        self.canvas.bind("<space>",lambda e:self.key(e,self.toggle_play))
        self.canvas.bind("<Left>",lambda e:self.key(e,lambda:self.step(-self.index_step)))
        self.canvas.bind("<Right>",lambda e:self.key(e,lambda:self.step(self.index_step)))
        self.canvas.bind("<Shift-Left>",lambda e:self.key(e,lambda:self.jump(-1)))
        self.canvas.bind("<Shift-Right>",lambda e:self.key(e,lambda:self.jump(1)))
        self.canvas.bind("<Up>",lambda e:self.key(e,lambda:self.key_zoom(.8)))
        self.canvas.bind("<Down>",lambda e:self.key(e,lambda:self.key_zoom(1.25)))
        self.canvas.bind("<Home>",lambda e:self.key(e,lambda:self.step(-self.data.count)))
        self.canvas.bind("<End>",lambda e:self.key(e,lambda:self.step(self.data.count)))

    def name(self,key):
        base=PRIMARY.get(key)
        if base and channel_key(self.data.columns,base)==key:
            return NAMES.get(base,EXTRA[base][0])+(" · REF" if key.startswith("h_") else "")
        return NAMES.get(key,self.data.channels[key].label)

    def color(self,key):
        base=PRIMARY.get(key,key)
        colors=self.app.prefs["channel_colors"]
        return colors.get(key) or colors.get(base) or COLORS.get(base) or self.data.channels[key].color

    def popup(self,button,entries):
        m=tk.Menu(self.win,tearoff=False,bg=CARD,fg=FG,activebackground=ACCENT,activeforeground=BG,font=font_spec(11))
        for title,fn in entries:
            if title:m.add_command(label=title,command=fn)
            else:m.add_separator()
        m.tk_popup(button.winfo_rootx(),button.winfo_rooty()+button.winfo_height())

    def step_menu(self):
        def set_step(n):
            self.index_step=n
            self.step_btn.config(text=f"← →   {n} row"+("s" if n>1 else "")+"   ▾")
        self.popup(self.step_btn,[(str(n),lambda n=n:set_step(n)) for n in (1,5,10,50,100)])

    def speed_menu(self):
        def set_speed(speed):
            self.speed.set(speed);self.speed_btn.config(text=speed+"  ▾")
        self.popup(self.speed_btn,[(v,lambda v=v:set_speed(v)) for v in ("0.25×","0.5×","1×","2×","4×")])

    def toggle_files(self):
        if self.files_visible:
            self.file_panel.pack_forget()
            self.file_show.pack(side="left",before=self.center,anchor="n",pady=6)
        else:
            self.file_show.pack_forget()
            self.file_panel.pack(side="left",before=self.center,fill="y")
        self.files_visible=not self.files_visible

    def toggle_chips(self):
        if self.chips_visible:self.chips.pack_forget()
        else:self.chips.pack(fill="x",before=self.chart,pady=(0,4))
        self.chips_visible=not self.chips_visible
        self.draw_chips()

    def toggle_extras(self):
        self.show_extra=not self.show_extra
        self.sync_selection()
    def display_keys(self):
        preferred={actual for k in TUNING_KEYS if (actual:=channel_key(self.choices,k))}
        preferred.update(self.selected)
        return preferred or set(self.choices)
    def draw_chips(self):
        c=self.chips;w=c.winfo_width()
        visible=set(self.choices) if self.show_extra else self.display_keys()
        self.chips_btn.config(text=f"{'Hide' if self.chips_visible else 'Show'} values  {len(self.selected)}/{len(visible)}")
        if w<90 or not self.chips_visible:return
        c.delete("all");self.hit_chips=[]
        x=y=0;h=self.line_height+10
        active=set(self.selected)
        for k in self.choices:
            if k not in visible:continue
            label=self.name(k)
            width=min(w,self.chip_font.measure(label)+32)
            if x and x+width>w:x=0;y+=h+4
            on=k in active
            rounded(c,x+1,y+1,x+width-1,y+h-1,7,fill="#593926" if on else "#171616",outline="#85593d" if on else "#4c3c34")
            if on:c.create_oval(x+8,y+h/2-4,x+16,y+h/2+4,fill=self.color(k),outline="")
            c.create_text(x+width/2+(5 if on else 0),y+h/2,text=label,fill="#ffe6d5" if on else "#d3c8c1",font=self.chip_font)
            self.hit_chips.append((x,y,x+width,y+h,k))
            x+=width+5
        total=y+h if self.choices else 1
        c.configure(height=min(total,3*h+8),yscrollincrement=h+4,scrollregion=(0,0,w,total))

    def chip_click(self,e,right=False):
        y=self.chips.canvasy(e.y)
        for x0,y0,x1,y1,k in self.hit_chips:
            if x0<=e.x<=x1 and y0<=y<=y1:
                if right:self.app.open_channel_colors(k)
                else:self.toggle_graph(k,k not in self.selected)
                return "break"

    def layout_menu(self):
        entries=[(name,lambda n=name:self.pick_layout(n)) for name in ("Auto",*self.layouts)]
        entries.extend([("",None),("Save layout as…",self.save_layout)])
        if self.layout in self.layouts:entries.append(("Delete layout",self.delete_layout))
        self.popup(self.layout_btn,entries)

    def save_layout(self):
        name=simpledialog.askstring("Logger Layout","Layout name",parent=self.win,initialvalue=f"Layout {len(self.layouts)+1}")
        if not name:return
        name=name.strip()
        if not name or len(name)>48 or name=="Auto" or (len(self.layouts)>=40 and name not in self.layouts):
            messagebox.showerror("Layout","Choose a name up to 48 characters. Up to 40 layouts.",parent=self.win);return
        if name in self.layouts and not messagebox.askyesno("Layout","Replace the existing layout?",parent=self.win):return
        self.layout=name
        self.apply_groups(self.groups)

    def delete_layout(self):
        if self.layout in self.layouts and messagebox.askyesno("Layout","Remove this layout? Recorded data will be kept.",parent=self.win):
            del self.layouts[self.layout]
            self.pick_layout("Auto")

    def pick_layout(self,name):
        self.layout=name
        self.selection_explicit=False
        self.choice_signature=None
        self.store_layouts()
        self.rebuild_channels();self.mark_draw()

    def store_layouts(self):
        self.app.prefs.update(log_layout=self.layout,log_layouts=deepcopy(self.layouts))
        self.app.save_display_preferences()

    def show_properties(self,focus=0):
        if self.properties:
            self.properties.win.lift();return
        if not self.choices:
            self.notice.config(text="Open a recorded file or press R before adding channels.")
            return
        from graph_properties import GraphProperties
        self.properties=GraphProperties(self,focus)

    def apply_groups(self,groups):
        self.groups=normalize_groups(groups,self.choices)
        if self.layout=="Auto":
            name=next((f"Layout {i}" for i in range(1,41) if f"Layout {i}" not in self.layouts),None)
            if name and len(self.layouts)<40:self.layout=name
        if self.layout!="Auto":
            # Don't silently drop the other channels of a saved layout on a sparse log.
            missing=normalize_groups(self.layouts.get(self.layout,[]),
                {k for g in self.layouts.get(self.layout,[]) for k in g["keys"] if k not in self.choices})
            self.layouts[self.layout]=deepcopy(self.groups)+missing
            self.store_layouts()
        self.selection_explicit=True
        self.sync_selection()
        self.mark_draw()

    def sync_selection(self):
        self.selected=list(dict.fromkeys(k for g in self.groups for k in g["keys"]))
        visible=self.display_keys()
        if set(self.choices)-visible:
            self.more_channels.config(text="Less" if self.show_extra else "More")
            self.more_channels.pack(side="right",padx=4)
        else:self.more_channels.pack_forget()
        for k,v in self.choices.items():
            v.set(k in self.selected)
            row=self.parameter_rows[k]
            if self.show_extra or k in visible:
                if not row.winfo_manager():row.pack(fill="x")
            else:row.pack_forget()
            col=self.color(k) if k in self.selected else MUTED
            self.param_names[k].config(text=("●  " if k in self.selected else "")+self.name(k),fg=col)
            self.parameter_labels[k].config(fg=self.color(k) if k in self.selected else FG)
        self.layout_btn.config(text=self.layout+"     ▾")
        self.draw_chips()
        self.cards={k:self.parameter_labels[k] for k in self.selected}
        if self.dialog_refresh:self.dialog_refresh()


    def key(self,e,fn):
        if isinstance(e.widget,(tk.Entry,ttk.Combobox,tk.Text,ttk.Entry)):return
        fn();return "break"
    def show(self):
        self.visible=True;self.win.place(relwidth=1,relheight=1);self.win.lift();self.mark_draw();self.canvas.focus_set()
    def hide(self):
        if self.properties:self.properties.close()
        self.visible=False;self.stop_play();self.win.place_forget()
    def close(self,navigate=True):
        if self.closed:return
        self.closed=True
        if self.properties:self.properties.close()
        self.close_channel_dialog()
        if self.parameter_menu is not None:
            try:self.parameter_menu.destroy()
            except tk.TclError:pass
        try:self.follow.trace_remove("write",self.follow_trace)
        except tk.TclError:pass
        for job in (self.timer,self.render_job):
            if job is not None:
                try:self.win.after_cancel(job)
                except tk.TclError:pass
        if getattr(self.app,"log_viewer",None) is self:self.app.log_viewer=None
        self.win.destroy()
        if navigate and self.app.prefs.get("active_page")=="Logging":self.app.back_to_tune()

    def refresh_files(self):
        self.paths={}
        self.files.delete(*self.files.get_children())
        entries={}
        for path,member in self.external:
            name=path.name if member else path.parent.name
            entries.setdefault(name,[]).append((path,member))
        folder=log_dir()
        try:
            paths=list(folder.glob("*.csv"))
            paths.extend(folder.glob("*/*.csv"))
            for p in sorted(paths,reverse=True):
                if (p,None) in self.external:continue
                groupname=p.parent.name if p.parent!=folder else ("Simulation" if "_Simulation_" in p.name else "Honda" if "_Honda_" in p.name else "Local files")
                entries.setdefault(groupname,[]).append((p,None))
        except OSError:pass
        for i,(name,items) in enumerate(entries.items()):
            node=self.files.insert("","end",text=f"{name}   ({len(items)})",open=i==0 or len(entries)<=3,tags=("folder",))
            for p,member in items:
                stem=Path(member or p.name).stem
                if not member and p.parent==folder and len(stem)>16 and stem[:8].isdigit():
                    stem=f"{stem[:4]}-{stem[4:6]}-{stem[6:8]}   {stem[9:11]}:{stem[11:13]}:{stem[13:15]}"
                item=self.files.insert(node,"end",text=stem)
                self.paths[item]=(p,member)
                if (p,member)==self.last_file:self.files.selection_set(item);self.files.see(item)
        if not entries:self.files.insert("","end",text="No saved logs")
        self.last_saved=getattr(self.app,"last_saved_log",None)

    def select_file(self,event=None):
        item=self.files.identify_row(event.y) if event else self.files.focus()
        if item in self.paths:self.import_file(*self.paths[item])

    def open_csv(self):
        if self.import_busy:return
        path=filedialog.askopenfilename(parent=self.win,initialdir=str(log_dir()) if log_dir().is_dir() else "",filetypes=[("Datalog CSV","*.csv"),("All files","*.*")])
        if path:self.import_file(Path(path),None)

    def open_zip(self):
        if self.import_busy:return
        path=filedialog.askopenfilename(parent=self.win,filetypes=[("CSV archive","*.zip")])
        if not path:return
        p=Path(path)
        try:
            if p.stat().st_size>MAX_FILE:raise ValueError("Log archive exceeds 100 MB.")
            with ZipFile(p) as z:
                members=[m.filename for m in z.infolist() if not m.is_dir() and m.filename.lower().endswith(".csv") and m.file_size<=MAX_FILE]
                if not members:raise ValueError("No supported CSV files in ZIP.")
                if len(members)>1000 or len(members)!=len(set(members)):raise ValueError("Too many files or duplicate names.")
            self.external=[(p,k) for k in members]+[item for item in self.external if item[0]!=p]
            self.refresh_files()
            self.import_file(p,members[0])
        except (ValueError,OSError,BadZipFile) as e:messagebox.showerror("Import ZIP",str(e),parent=self.win)

    def import_file(self,path,member):
        if self.import_busy:return
        self.import_busy=True
        self.notice.config(text="Reading CSV…")
        self.follow.set(False);self.stop_play()
        def work():
            try:
                data=LogData.from_zip(path,member) if member else LogData.from_csv(path)
                self.imports.put((True,(data,path,member)))
            except Exception as exc:self.imports.put((False,str(exc)))
        threading.Thread(target=work,daemon=True).start()

    def report(self):
        if not self.selected or not self.data.count:
            self.notice.config(text="Select channels in a recording to export a report.");return
        path=filedialog.asksaveasfilename(parent=self.win,initialfile="Timeplot_summary.csv",defaultextension=".csv",filetypes=[("CSV","*.csv")])
        if not path:return
        if any(Path(path).resolve()==p.resolve() for p,member in self.paths.values()):
            messagebox.showerror("Report","Choose a different filename from the source.",parent=self.win);return
        try:
            with Path(path).open("w",encoding="utf-8-sig",newline="") as f:
                writer=csv.writer(f)
                writer.writerow(("Channel","Units","Start (s)","End (s)","Min","Max","Mean","Cursor (s)","Value","Source"))
                i=self.data.nearest(self.cursor)
                for k in self.selected:
                    stats=self.data.stats(k,self.start,self.end) or ("","","")
                    writer.writerow([self.name(k),self.data.channels[k].unit,self.start,self.end,*stats,self.data.times[i],self.data.columns[k][i],self.data.source])
            self.notice.config(text="Saved   /   "+path)
        except OSError as e:messagebox.showerror("Report",str(e),parent=self.win)


    def load_current(self):
        if self.import_busy:return
        self.stop_play();self.current=True;self.last_file=None;self.record_ref=self.app.log
        self.data=LogData.from_records(self.app.log)
        self.follow_btn.config(state="normal");self.follow.set(True)
        self.new_dataset()
    def new_dataset(self):
        self.stats_cache.clear();self.choice_signature=None;self.overview_key=None
        self.canvas.yview_moveto(0)
        if self.current:self.files.selection_remove(*self.files.selection())
        self.cursor=self.data.duration if self.current and self.follow.get() else 0.
        self.start,self.end=view_range(self.data.duration,0,max(.001,self.data.duration))
        self.rebuild_channels();self.draw()
    def refresh_current(self):
        if not self.current or not self.follow.get() or self.import_busy:return
        if self.record_ref is not self.app.log or len(self.app.log)<self.data.count:
            self.load_current();return
        if len(self.app.log)==self.data.count:return
        self.stats_cache.clear()
        for i in range(self.data.count,len(self.app.log)):self.data.append_record(self.app.log[i])
        self.cursor=self.data.duration
        self.start,self.end=view_range(self.data.duration,0,max(.001,self.data.duration))
        self.rebuild_channels();self.draw()
    def refresh_follow_button(self):
        active=self.follow.get()
        self.follow_btn.config(text="Follow: ON" if active else "Follow: OFF",bg=ACCENT if active else CARD,fg=BG if active else FG)
    def toggle_follow(self):
        self.follow.set(not self.follow.get());self.change_follow()
    def change_follow(self):
        if self.follow.get():
            self.stop_play();self.refresh_current()
    def bind_parameter_context(self,w,key=None):
        w.bind("<Button-3>",lambda e,k=key:self.post_parameter_menu(e,k))
        self.parameter_scroller.bind_wheel(w)
    def build_parameter_menu(self,key=None):
        if self.parameter_menu is not None:
            try:self.parameter_menu.destroy()
            except tk.TclError:pass
        menu=tk.Menu(self.win,tearoff=False,bg=CARD,fg=FG,activebackground=ACCENT,activeforeground=BG,disabledforeground=MUTED,font=font_spec(10),borderwidth=1,relief="flat")
        self.parameter_menu=menu
        if key in self.choices:
            ch=self.data.channels[key]
            menu.add_command(label=ch.label,state="disabled")
            menu.add_separator()
            if key in self.selected:
                menu.add_command(label="Hide from graph",command=lambda:self.toggle_graph(key,False))
            else:
                menu.add_command(label="Show on graph",command=lambda:self.toggle_graph(key,True))
            menu.add_command(label="Channel colors…",command=lambda:self.app.open_channel_colors(key))
            menu.add_command(label="Show only this parameter",command=lambda:self.set_graph_channels([key]))
            menu.add_separator()
        menu.add_command(label="Choose graph channels…",command=self.open_graph_picker,state="normal" if self.choices else "disabled")
        menu.add_command(label="Hide all graphs",command=lambda:self.set_graph_channels([]),state="normal" if self.selected else "disabled")
        return menu
    def post_parameter_menu(self,e,key=None):
        menu=self.build_parameter_menu(key)
        try:menu.tk_popup(e.x_root,e.y_root)
        finally:menu.grab_release()
        return "break"
    def graph_context(self,e):
        y=self.canvas.canvasy(e.y)
        index=next((i for i,(a,b) in enumerate(getattr(self,"lanes",())) if a<=y<b),0)
        self.show_properties(index)
        return "break"
    def set_graph_channels(self,keys):
        wanted=set(keys)
        for k,v in self.choices.items():v.set(k in wanted)
        self.choose()
    def toggle_graph(self,key,enable):
        wanted=set(self.selected)
        if enable:wanted.add(key)
        else:wanted.discard(key)
        self.set_graph_channels(wanted)
    def close_channel_dialog(self):
        w=self.channel_dialog;self.channel_dialog=None;self.dialog_refresh=None
        if w is not None:
            try:w.destroy()
            except tk.TclError:pass
    def open_graph_picker(self):
        """Right-click channel chooser: two lists, with no checkboxes."""
        if self.channel_dialog is not None and self.channel_dialog.winfo_exists():
            self.channel_dialog.lift();self.channel_dialog.focus_set();return
        if not self.choices:return
        win=tk.Toplevel(self.win);self.channel_dialog=win
        win.title("Log analysis · Graph channels");win.configure(bg=BG);win.transient(self.win.winfo_toplevel())
        width,height=700,470
        self.win.update_idletasks()
        x=max(0,self.win.winfo_rootx()+(self.win.winfo_width()-width)//2);y=max(0,self.win.winfo_rooty()+(self.win.winfo_height()-height)//2)
        win.geometry(f"{width}x{height}+{x}+{y}");win.minsize(560,360);win.grab_set();win.protocol("WM_DELETE_WINDOW",self.close_channel_dialog)
        head=frame(win);head.pack(fill="x",padx=12,pady=12)
        text(head,"Graph channels",16,FG).pack(anchor="w",padx=8,pady=(4,8))
        search=tk.StringVar(master=win)
        finder=frame(win);finder.pack(fill="x",padx=12,pady=(0,8))
        text(finder,"Search",9,MUTED).pack(side="left",padx=8)
        entry=tk.Entry(finder,textvariable=search,bg=CARD,fg=FG,insertbackground=FG,relief="flat",highlightthickness=1,highlightbackground=GRID,highlightcolor=ACCENT,font=font_spec(10));entry.pack(side="left",fill="x",expand=True,ipady=6)
        footer=frame(win);footer.pack(fill="x",side="bottom",padx=12,pady=10)
        button(footer,"Done",self.close_channel_dialog,True).pack(side="right")
        body=frame(win);body.pack(fill="both",expand=True,padx=12)
        panes={};lists={};keys={}
        for side,title in (("available","Available parameters"),("shown","On graph")):
            pane=frame(body);pane.pack(side="left",fill="both",expand=True,padx=4)
            panes[side]=pane;text(pane,title,10,FG).pack(anchor="w",padx=3,pady=5)
            box=frame(pane);box.pack(fill="both",expand=True)
            lst=tk.Listbox(box,bg=CARD,fg=FG,selectbackground=ACCENT,selectforeground=BG,highlightthickness=0,relief="flat",exportselection=False,selectmode="extended",font=font_spec(10))
            sb=ttk.Scrollbar(box,orient="vertical",command=lst.yview,style="Vertical.Modern.TScrollbar");sb.pack(side="right",fill="y")
            lst.configure(yscrollcommand=sb.set);lst.pack(side="left",fill="both",expand=True);lists[side]=lst
        def refresh():
            query=search.get().strip().lower();selected=set(self.selected)
            for side,lst in lists.items():
                keep={keys.get(side,[])[i] for i in lst.curselection() if i<len(keys.get(side,[]))}
                values=[k for k in self.choices if (k in selected)==(side=="shown") and all(t in (k+" "+self.data.channels[k].label+" "+self.data.channels[k].unit).lower() for t in query.split())]
                keys[side]=values;lst.delete(0,"end")
                for i,k in enumerate(values):
                    ch=self.data.channels[k];lst.insert("end",ch.label+("  ·  "+ch.unit if ch.unit else ""))
                    if k in keep:lst.selection_set(i)
        def transfer(side):
            ids=[keys[side][i] for i in lists[side].curselection()]
            if not ids:return
            chosen=set(self.selected)
            if side=="available":chosen.update(ids)
            else:chosen.difference_update(ids)
            self.set_graph_channels(chosen);refresh()
        button(panes["available"],"Show on graph →",lambda:transfer("available"),True).pack(anchor="e",pady=(6,3))
        button(panes["shown"],"← Hide from graph",lambda:transfer("shown")).pack(anchor="w",pady=(6,3))
        lists["available"].bind("<Double-Button-1>",lambda e:transfer("available"))
        lists["shown"].bind("<Double-Button-1>",lambda e:transfer("shown"))
        search.trace_add("write",lambda *a:refresh());self.dialog_refresh=refresh;refresh();entry.focus_set()
        # Keep the chooser keyboard accessible.
        win.bind("<Escape>",lambda e:self.close_channel_dialog())
    def refresh_colors(self):
        self.choice_signature=None
        self.rebuild_channels()
        self.draw()
    def rebuild_channels(self):
        available=tuple(k for k in self.data.channels if k in self.data.columns)
        ordered=tuple(dict.fromkeys(k for k in (*NAMES,*PREFERRED,*available) if k in available))
        if ordered==self.choice_signature:return
        if self.layout in self.layouts:
            self.groups=normalize_groups(self.layouts[self.layout],ordered)
        elif not self.selection_explicit:self.groups=auto_layout(ordered)
        else:self.groups=normalize_groups(self.groups,ordered)
        self.parameter_scroller.stop()
        self.choice_signature=ordered
        self.choices={};self.parameter_labels={};self.parameter_rows={};self.param_names={}
        for child in self.choice_body.winfo_children():child.destroy()
        if not ordered:text(self.choice_body,"No recorded channels",10,MUTED).pack(anchor="w",padx=5,pady=10)
        for i,k in enumerate(ordered):
            self.choices[k]=tk.BooleanVar(master=self.win,value=False)
            row_bg=PANEL if i%2==0 else "#131313"
            hover_bg="#31251e"
            row=frame(self.choice_body,row_bg);row.pack(fill="x")
            val=text(row,"—",10,FG,row_bg,anchor="e");val.config(font=table_spec(11))
            val.pack(side="right",padx=(1,6),pady=3)
            name=text(row,self.name(k),10,FG,row_bg,anchor="w")
            name.pack(side="left",fill="x",expand=True,padx=(5,1),pady=3)
            self.parameter_labels[k]=val;self.parameter_rows[k]=row;self.param_names[k]=name
            for widget in (row,name,val):
                self.bind_parameter_context(widget,k)
                widget.bind("<Enter>",lambda e,r=row,n=name,v=val,b=hover_bg:[x.configure(bg=b) for x in (r,n,v)])
                widget.bind("<Leave>",lambda e,r=row,n=name,v=val,b=row_bg:[x.configure(bg=b) for x in (r,n,v)])
        self.sync_selection()

    def choose(self):
        wanted=[k for k,v in self.choices.items() if v.get()]
        groups=normalize_groups(self.groups,wanted)
        shown={k for g in groups for k in g["keys"]}
        groups.extend(group([k]) for k in wanted if k not in shown)
        self.apply_groups(groups)

    def begin_plot(self,e):
        self.canvas.focus_set()
        ctrl=bool(e.state&4)
        self.drag_plot=(e.x,e.y,self.start,self.end,e.num==3 or ctrl,e.num==3)
        return "break"

    def cancel_plot(self):
        self.drag_plot=None
        self.canvas.delete("zoom_box")
        return "break"

    def reset_plot(self,e):
        self.cancel_plot();self.fit()
        return "break"

    def motion_plot(self,e):
        if not self.drag_plot or not self.plot_rect:return
        x,y,start,end,pan,right=self.drag_plot
        if abs(e.x-x)<4 and abs(e.y-y)<4:return
        if self.follow.get():self.follow.set(False)
        if self.playing:self.stop_play()
        l,r,h=self.plot_rect
        if pan:
            delta=(e.x-x)*(end-start)/max(1,r-l)
            self.start,self.end=view_range(self.data.duration,start-delta,end-start)
            self.mark_draw()
        else:
            self.canvas.delete("zoom_box")
            self.canvas.create_rectangle(max(l,min(x,r)),0,max(l,min(e.x,r)),h,fill="#ffad72",stipple="gray25",outline=ACCENT,tags="zoom_box")
        return "break"

    def end_plot(self,e):
        if not self.drag_plot:return
        x,y,start,end,pan,right=self.drag_plot
        if abs(e.x-x)>=5:self.motion_plot(e)
        self.cancel_plot()
        if abs(e.x-x)<5:
            if right:
                if abs(e.y-y)<5:self.graph_context(e)
            elif self.plot_rect:self.seek_event(e)
        elif not pan and self.plot_rect:
            lo,hi=sorted((self.time_at(x),self.time_at(e.x)))
            self.follow.set(False);self.stop_play()
            self.start,self.end=view_range(self.data.duration,lo,hi-lo)
            self.mark_draw()
        return "break"


    def mark_draw(self):
        if self.render_job is None and not self.closed and self.visible:
            self.render_job=self.win.after(12,self.draw)

    def stats(self,k):
        token=(self.data.count,k)
        if token not in self.stats_cache:
            self.stats_cache[token]=self.data.stats(k,0,self.data.duration)
        return self.stats_cache[token]

    def draw(self):
        if self.render_job is not None:self.win.after_cancel(self.render_job)
        self.render_job=None
        if self.closed or not self.visible:return
        c=self.canvas
        w=c.winfo_width();h=c.winfo_height()
        if w<100 or h<50:return
        self.source.config(text="Timeplot   ·   "+self.data.name+"   /   "+(self.data.source if self.data.count else "No samples"))
        self.range_label.config(text=f"{self.data.count:,} rows    /    {clock(self.start)[:-2]} – {clock(self.end)[:-2]}")
        left=min(w//3,154 if w>=650 else 121)
        right=w-3
        stride=self.value_font.metrics("linespace")+self.caption_font.metrics("linespace")+3
        self.lanes=plot_lanes(self.groups,h-2,stride-8)
        if not self.lanes or not self.data.count:
            self.plot_signature=None;self.plot_rect=None;self.cursor_labels={};self.cursor_items=[]
            c.delete("all");self.value_canvas.place_forget()
            self.scroll.pack_forget()
            c.configure(scrollregion=(0,0,w,h))
            c.create_text(w/2,h/2,text="No recorded samples yet\nPress R to start recording or open a CSV file." if not self.data.count else "Click a channel above or right-click for Graph Properties.",fill=MUTED,font=font_spec(13),justify="center",width=w-35)
            self.draw_overview();self.update_cursor();return
        total=self.lanes[-1][1]
        signature=(w,h,id(self.data),tuple(self.lanes),tuple(
            tuple((k,self.color(k),str(g["ranges"].get(k))) for k in g["keys"]) for g in self.groups))
        if signature!=self.plot_signature:
            self.plot_signature=signature
            self.build_lanes(left,right,total,w,h)
        for token,(key,mode,rect,stats_item) in self.trace_lanes.items():
            ch=self.data.channels[key]
            stats=self.stats(key) if self.start==0 and self.end>=self.data.duration else self.data.stats(key,self.start,self.end)
            runs=[]
            if stats:
                low,high,mean=stats
                summary=f"▼ {fmt(low,ch.dp)}    ▲ {fmt(high,ch.dp)}    AVG {fmt(mean,ch.dp)}"
                if isinstance(mode,list):summary=f"[{mode[0]:g} – {mode[1]:g}]     "+summary
                elif mode=="file":summary="[file]     "+summary
                lo,hi=mode if isinstance(mode,list) else padded(self.stats(key) if mode=="file" else stats,ch.dp)
                runs=self.data.plot_runs(key,self.start,self.end,rect,low=lo,high=hi)
            else:summary="No samples"
            if self.lane_stats.get(token)!=summary:
                self.lane_stats[token]=summary
                c.itemconfigure(stats_item,text=summary)
            self.update_runs(token,key,runs)
        self.draw_overview();self.update_cursor()

    def build_lanes(self,left,right,total,w,h):
        c=self.canvas;c.delete("all")
        self.cursor_labels={};self.cursor_items=[];self.cursor_values={}
        self.trace_lanes={};self.trace_pool={};self.lane_stats={}
        if total>h:
            if not self.scroll.winfo_manager():self.scroll.pack(side="right",fill="y",before=self.canvas)
        else:self.scroll.pack_forget()
        self.plot_rect=(left,right,total)
        c.configure(scrollregion=(0,0,w,total))
        labels=self.value_canvas;labels.delete("all")
        labels.configure(scrollregion=(0,0,left,total))
        labels.place(x=0,y=0,width=left,height=h)
        labels.yview_moveto(c.yview()[0])
        for j in range(11):
            x=left+(right-left)*j/10
            c.create_line(x,0,x,total,fill="#262c32")
        for index,(g,(y0,y1)) in enumerate(zip(self.groups,self.lanes)):
            keys=g["keys"];span=(y1-y0)/len(keys)
            yt=y0+len(keys)*self.line_height+4;yb=y1-5
            c.create_line(left,y0,right,y0,fill=GRID)
            labels.create_line(0,y0,left,y0,fill=GRID)
            c.create_line(left,(yt+yb)/2,right,(yt+yb)/2,fill="#242424",dash=(2,5))
            for j,k in enumerate(keys):
                token=(index,k);ch=self.data.channels[k];col=self.color(k)
                mid=y0+(j+.5)*span
                title=self.name(k)+(f"  /  {ch.unit}" if ch.unit and ch.unit.lower()!=self.name(k).lower() else "")
                if self.caption_font.measure(title)>left-19:
                    base=self.name(k)
                    while len(base)>2 and self.caption_font.measure(base+"…  "+ch.unit)>left-19:base=base[:-1]
                    title=base+"…  "+ch.unit
                cap=self.caption_font.metrics("linespace")
                height=self.value_font.metrics("linespace")
                y=mid-(cap+height)/2
                labels.create_text(12,y,text=title,anchor="nw",fill="#c1cbd4",font=self.caption_font)
                item=labels.create_text(11,y+cap,text="—",anchor="nw",fill=col,font=self.value_font,tags="log_value")
                self.cursor_labels[k]=item;self.cursor_items.append((k,item))
                stats_item=c.create_text(right-7,y0+3+j*self.line_height,anchor="ne",fill=col,font=self.chart_font)
                self.trace_lanes[token]=(k,g["ranges"].get(k),(left,yt,right,yb),stats_item)
        self.cursor_line=c.create_line(left,0,left,total,fill="#ffdd5d",width=1,tags="cursor")

    def update_runs(self,token,key,runs):
        """Keep traces while panning. Recycle only matching geometry across data gaps."""
        c=self.canvas
        pool=self.trace_pool.setdefault(token,[])
        for i,run in enumerate(runs):
            line=len(run)>1
            if line:coords=tuple(v for point in run for v in point)
            else:
                x,y=run[0];coords=(x-1.5,y-1.5,x+1.5,y+1.5)
            if i<len(pool) and pool[i][0]==line:
                c.tk.call(c._w,"coords",pool[i][1],*coords)
                continue
            tags=("recorded_trace",f"lane_{token[0]}")
            if line:item=c.create_line(*coords,fill=self.color(key),width=TRACE_WIDTH,tags=tags)
            else:item=c.create_oval(*coords,fill=self.color(key),outline="",tags=tags)
            c.tag_lower(item,self.cursor_line)
            if i==len(pool):pool.append((line,item))
            else:
                c.delete(pool[i][1]);pool[i]=(line,item)
        while len(pool)>len(runs):c.delete(pool.pop()[1])

    def draw_overview(self):
        c=self.overview;w=c.winfo_width();h=c.winfo_height()
        left,right=self.plot_rect[:2] if self.plot_rect else (2,max(3,w-3))
        self.overview_rect=(left,right)
        total=max(.001,self.data.duration)
        key="rpm" if "rpm" in self.data.columns else next(iter(self.data.columns),None)
        token=(id(self.data),self.data.count,key,w,h,left,right)
        if self.overview_key!=token:
            c.delete("all")
            self.overview_key=token
            if left>90:
                c.create_text(12,9,text="TIME",anchor="w",font=self.caption_font,fill=MUTED)
                c.create_text(12,20+(h-20)/2,text="Navigator",anchor="w",font=self.chart_font,fill=FG)
            c.create_rectangle(left,20,right,h-2,outline="#575757",fill="#25282e")
            if key:
                stats=self.stats(key)
                if stats:
                    lo,hi,_=stats
                    for run in self.data.plot_runs(key,0,total,(left,23,right,h-4),low=min(lo,0),high=max(lo+.001,hi)):
                        if len(run)>1:
                            c.create_polygon((run[0][0],h-4),*run,(run[-1][0],h-4),fill="#5d99dc",outline="")
            self.shade1=c.create_rectangle(0,0,0,0,fill="#0b0d14",stipple="gray50",outline="")
            self.shade2=c.create_rectangle(0,0,0,0,fill="#0b0d14",stipple="gray50",outline="")
            self.window_box=c.create_rectangle(0,0,0,0,outline="#e5e5e5",width=1.5)
            self.overview_cursor=c.create_line(left,20,left,h-2,fill="#ffdd5d",width=1)
        x0=left+self.start/total*(right-left);x1=left+min(1,self.end/total)*(right-left)
        c.coords(self.shade1,left,21,x0,h-3);c.coords(self.shade2,x1,21,right,h-3)
        c.coords(self.window_box,x0,20,x1,h-2)
        c.delete("time")
        ticks=10 if w>=720 else 5
        for i in range(ticks+1):
            t=self.start+(self.end-self.start)*i/ticks
            c.create_text(left+(right-left)*i/ticks,9,text=clock(t)[:-2],fill=MUTED,font=table_spec(9),
                          anchor="w" if i==0 else "e" if i==ticks else "center",tags="time")

    def update_cursor(self):
        i=self.data.nearest(self.cursor);t=self.data.times[i] if i is not None else None
        self.cursor_time.config(text=f"{clock(t)}   /   Row {i+1:,}" if t is not None else "Click on the graph")
        for k,val in self.parameter_labels.items():
            ch=self.data.channels[k];v=self.data.columns[k][i] if i is not None else None
            output=f"{fmt(v,ch.dp)} {ch.unit}" if v is not None else "—"
            if val.cget("text")!=output:val.config(text=output)
        if self.plot_rect and i is not None:
            left,right,total=self.plot_rect
            x=left+(t-self.start)/max(.001,self.end-self.start)*(right-left)
            for k,item in self.cursor_items:
                output=fmt(self.data.columns[k][i],self.data.channels[k].dp) if left<=x<=right else "—"
                if self.cursor_values.get(item)!=output:
                    self.value_canvas.itemconfigure(item,text=output)
                    self.cursor_values[item]=output
            self.canvas.coords(self.cursor_line,x,0,x,total)
            self.canvas.itemconfigure(self.cursor_line,state="normal" if left<=x<=right else "hidden")
        if hasattr(self,"overview_cursor") and i is not None:
            left,right=self.overview_rect;x=left+t/max(.001,self.data.duration)*(right-left)
            self.overview.coords(self.overview_cursor,x,20,x,self.overview.winfo_height()-2)

    def time_at(self,x):
        if not self.plot_rect:return self.cursor
        left,right,_=self.plot_rect
        return self.start+max(0,min(1,(x-left)/(right-left)))*(self.end-self.start)
    def seek_event(self,e):
        self.canvas.focus_set();self.seek(self.time_at(e.x));return "break"
    def seek(self,t):
        if self.follow.get():self.follow.set(False)
        if self.playing:self.stop_play()
        self.cursor=max(0.,min(self.data.duration,t));self.update_cursor()
    def step(self,direction):
        i=self.data.nearest(self.cursor)
        if i is None:return
        t=self.data.times[max(0,min(self.data.count-1,i+direction))]
        self.seek(t)
        if t<self.start or t>self.end:
            self.start,self.end=reveal_time(self.data.duration,self.start,self.end,t)
            self.mark_draw()
    def jump(self,direction):
        i=self.data.nearest(self.cursor)
        if i is not None:
            self.step(time_jump(self.data,i,self.end-self.start,direction)-i)
    def key_zoom(self,factor):
        if self.playing:self.stop_play()
        self.zoom(factor)
    def fit(self):
        self.canvas.yview_moveto(0)
        self.start,self.end=view_range(self.data.duration,0,max(.001,self.data.duration));self.draw()
    def zoom(self,factor,anchor=None):
        if not self.data.count:return
        self.follow.set(False);span=self.end-self.start;anchor=self.cursor if anchor is None else anchor
        fraction=max(0.,min(1.,(anchor-self.start)/span));new_span=span*factor
        self.start,self.end=view_range(self.data.duration,anchor-fraction*new_span,new_span);self.mark_draw()
    def wheel(self,e):
        if e.state&1:self.canvas.yview_scroll(-int(e.delta/120),"units")
        else:self.zoom(.8**(e.delta/120),self.time_at(e.x))
        return "break"
    def pan_event(self,e):
        if not self.data.count or not hasattr(self,"overview_rect"):return
        self.follow.set(False);self.stop_play();left,right=self.overview_rect
        t=max(0,min(1,(e.x-left)/max(1,right-left)))*self.data.duration
        span=self.end-self.start;self.start,self.end=view_range(self.data.duration,t-span/2,span)
        self.cursor=t;self.mark_draw()
    def stop_play(self):
        self.playing=False;self.play_btn.config(text="Play  Space")
    def toggle_play(self):
        if self.playing:self.stop_play();return
        if self.data.count<2:return
        self.follow.set(False);self.playing=True;self.play_clock=time.monotonic()
        self.play_time=self.cursor if self.cursor<self.data.duration else 0.
        self.play_btn.config(text="Pause  Space")
    def tick(self):
        if self.closed:return
        now=time.monotonic()
        try:ok,value=self.imports.get_nowait()
        except queue.Empty:pass
        else:
            self.import_busy=False;self.last_sync=0.
            if ok:
                self.data,p,member=value
                self.last_file=(p,member)
                if self.last_file not in self.external and p.parent!=log_dir():self.external.insert(0,self.last_file)
                self.refresh_files()
                self.current=False;self.record_ref=None;self.follow.set(False);self.follow_btn.config(state="disabled")
                self.new_dataset()
            else:messagebox.showerror("Log import",value,parent=self.win)
        if self.visible and now-self.last_sync>=1:
            self.last_sync=now
            if self.last_saved!=getattr(self.app,"last_saved_log",None):self.refresh_files()
            if not self.properties:self.refresh_current()
            status="RECORDING" if self.app.recording else "STOPPED"
            if not self.import_busy:self.notice.config(text=f"{status}   /   P  Pause / resume    ·    ← →  Step    ·    ↑ ↓  Zoom    ·    Drag to zoom    ·    Double-click to fit    ·    Right-click for properties    ·    Ctrl + drag to pan    ·    Wheel to zoom    ·    Drag navigator to jump")
        if self.playing:
            factor=float(self.speed.get().rstrip("×"))
            self.play_time=min(self.data.duration,self.play_time+(now-self.play_clock)*factor);self.play_clock=now;self.cursor=self.play_time
            if self.cursor<self.start or self.cursor>self.end:
                self.start,self.end=view_range(self.data.duration,self.cursor-(self.end-self.start)*.2,self.end-self.start);self.draw()
            else:self.update_cursor()
            if self.play_time>=self.data.duration:self.stop_play()
        self.timer=self.win.after(33 if self.playing else 100,self.tick)

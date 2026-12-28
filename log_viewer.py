"""Non-modal desktop log analysis. Reads only captured data and CSV files."""
import csv, queue, threading, time
from font_style import font_spec, table_spec
from build_info import PRODUCT_NAME
from record_store import log_dir
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
from log_model import LogData,PREFERRED,view_range,pixel_runs
from modern_ui import FlatButton,blend_color
from font_style import heading as title_font, SPORT

BG="#0b1421";PANEL="#132133";CARD="#1b2e42";GRID="#293c53";FG="#edf4fb";MUTED="#91a6bd";ACCENT="#45d5bc"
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
        global BG,PANEL,CARD,GRID,FG,MUTED,ACCENT,FONT
        FONT=SPORT
        if app.prefs.get("theme")=="Track Black":
            BG,PANEL,CARD,GRID,FG,MUTED,ACCENT=("#000000","#10151b","#1b232c","#2b3642","#eff5fa","#a2b3c6","#54dfc7")
        else:
            BG,PANEL,CARD,GRID,FG,MUTED,ACCENT=("#0b1421","#132133","#1b2e42","#293c53","#edf4fb","#91a6bd","#45d5bc")
        self.app=app;self.win=tk.Frame(app.body,bg=BG);self.win.place(relwidth=1,relheight=1);self.win.lift();self.visible=True
        self.data=LogData();self.record_ref=None;self.current=True;self.imports=queue.Queue();self.import_busy=False
        self.follow=tk.BooleanVar(master=self.win,value=True);self.playing=False;self.play_time=0.;self.play_clock=0.
        self.start=0.;self.end=1.;self.cursor=0.;self.selected=[];self.choices={};self.choice_signature=();self.selection_explicit=False;self.parameter_menu=None;self.channel_dialog=None;self.dialog_refresh=None
        self.cards={};self.parameter_labels={};self.parameter_rows={};self.cursor_labels={};self.plot_rect=None;self.render_job=None;self.timer=None;self.closed=False;self.last_sync=0.
        self.speed=tk.StringVar(master=self.win,value="1×");self._widgets()
        self.load_current();self.timer=self.win.after(100,self.tick)

    def _widgets(self):
        mast=frame(self.win,BG);mast.pack(fill="x",padx=18,pady=(14,6))
        brand=text(mast,"Log analysis",16,FG,BG);brand.config(font=title_font(FONT,18));brand.pack(side="left")
        button(mast,"Back to tune",self.app.back_to_tune).pack(side="right",padx=(8,0))
        self.source=text(mast,"Recorded data",10,ACCENT,BG);self.source.pack(side="right")
        tools=frame(self.win);tools.pack(fill="x",padx=12,pady=(0,8))
        for name,fn,primary in (("Current log",self.load_current,True),("Open CSV",self.open_csv,False),
                                ("Fit",self.fit,False),("Zoom +",lambda:self.zoom(.5),False),("Zoom −",lambda:self.zoom(2.),False)):
            button(tools,name,fn,primary).pack(side="left",padx=3,pady=6)
        self.play_btn=button(tools,"Play  Space",self.toggle_play);self.play_btn.pack(side="left",padx=(10,3),pady=6)
        speeds=ttk.Combobox(tools,textvariable=self.speed,values=("0.25×","0.5×","1×","2×","4×"),state="readonly",width=6)
        speeds.pack(side="left",padx=4)
        self.follow_btn=button(tools,"Follow recording",self.toggle_follow)
        self.follow_btn.pack(side="right",padx=10)
        self.follow_trace=self.follow.trace_add("write",lambda *a:self.refresh_follow_button())
        self.refresh_follow_button()
        content=frame(self.win,BG);content.pack(fill="both",expand=True,padx=12)
        sidebar=frame(content);sidebar.pack(side="right",fill="y",padx=(8,0));sidebar.config(width=288);sidebar.pack_propagate(False)
        title=frame(sidebar);title.pack(fill="x",padx=10,pady=(12,8))
        heading=text(title,"PARAMETERS",11,ACCENT);heading.config(font=title_font(FONT,12));heading.pack(side="left")
        value_head=text(title,"Value",9,MUTED);value_head.pack(side="right")
        for widget in (title,heading,value_head):self.bind_parameter_context(widget)
        self.choice_canvas=tk.Canvas(sidebar,bg=PANEL,bd=0,highlightthickness=0,width=164)
        self.choice_canvas.pack(side="left",fill="both",expand=True,padx=(5,0))
        side_scroll=ttk.Scrollbar(sidebar,orient="vertical",command=self.choice_canvas.yview,style="Vertical.Modern.TScrollbar");side_scroll.pack(side="right",fill="y")
        self.choice_canvas.config(yscrollcommand=side_scroll.set)
        self.choice_body=frame(self.choice_canvas);self.choice_inner=self.choice_canvas.create_window(0,0,anchor="nw",window=self.choice_body)
        self.choice_body.bind("<Configure>",lambda e:self.choice_canvas.configure(scrollregion=self.choice_canvas.bbox("all")))
        self.choice_canvas.bind("<Configure>",lambda e:self.choice_canvas.itemconfigure(self.choice_inner,width=e.width))
        self.bind_parameter_context(sidebar)
        self.bind_parameter_context(self.choice_canvas)
        self.bind_parameter_context(self.choice_body)
        center=frame(content);center.pack(side="left",fill="both",expand=True)
        bar=frame(center);bar.pack(fill="x")
        self.range_label=text(bar,"No samples",10,MUTED);self.range_label.pack(side="left",padx=10,pady=8)
        self.cursor_time=text(bar,"Cursor —",11,ACCENT);self.cursor_time.pack(side="right",padx=12)
        chart=frame(center);chart.pack(fill="both",expand=True)
        self.canvas=tk.Canvas(chart,bg=BG,highlightthickness=0,bd=0,cursor="crosshair",takefocus=True)
        sy=ttk.Scrollbar(chart,orient="vertical",command=self.canvas.yview,style="Vertical.Modern.TScrollbar");sy.pack(side="right",fill="y")
        self.canvas.configure(yscrollcommand=sy.set);self.canvas.pack(side="left",fill="both",expand=True)
        self.canvas.bind("<Configure>",lambda e:self.mark_draw())
        self.canvas.bind("<Button-1>",self.seek_event);self.canvas.bind("<B1-Motion>",self.seek_event)
        self.canvas.bind("<Button-3>",self.graph_context)
        self.canvas.bind("<Shift-F10>",lambda e:self.open_graph_picker())
        self.canvas.bind("<MouseWheel>",self.wheel)
        self.canvas.bind("<Button-4>",lambda e:self.zoom(.8,self.time_at(e.x)))
        self.canvas.bind("<Button-5>",lambda e:self.zoom(1.25,self.time_at(e.x)))
        self.overview=tk.Canvas(center,bg=PANEL,highlightthickness=0,bd=0,height=62,cursor="hand2")
        self.overview.pack(fill="x",padx=6,pady=4)
        self.overview.bind("<Configure>",lambda e:self.mark_draw())
        self.overview.bind("<Button-1>",self.pan_event);self.overview.bind("<B1-Motion>",self.pan_event)
        self.card_row=frame(self.win,BG);self.card_row.pack(fill="x",padx=12,pady=(8,4))
        self.notice=text(self.win,"",9,MUTED,BG,anchor="w");self.notice.pack(fill="x",padx=16,pady=(0,8))
        self.canvas.bind("<space>",lambda e:self.key(e,self.toggle_play))
        self.canvas.bind("<Left>",lambda e:self.key(e,lambda:self.step(-1)))
        self.canvas.bind("<Right>",lambda e:self.key(e,lambda:self.step(1)))
        self.canvas.bind("<Home>",lambda e:self.key(e,lambda:self.seek(0)))
        self.canvas.bind("<End>",lambda e:self.key(e,lambda:self.seek(self.data.duration)))
    def key(self,e,fn):
        if isinstance(e.widget,(tk.Entry,ttk.Combobox,tk.Text,ttk.Entry)):return
        fn();return "break"
    def show(self):
        self.visible=True;self.win.place(relwidth=1,relheight=1);self.win.lift();self.mark_draw();self.canvas.focus_set()
    def hide(self):
        self.visible=False;self.stop_play();self.win.place_forget()
    def close(self,navigate=True):
        if self.closed:return
        self.closed=True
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

    def open_csv(self):
        if self.import_busy:return
        path=filedialog.askopenfilename(parent=self.win,initialdir=str(log_dir()) if log_dir().is_dir() else "",filetypes=[("Datalog CSV","*.csv"),("All files","*.*")])
        if not path:return
        self.import_busy=True;self.notice.config(text="Reading CSV…")
        self.follow.set(False);self.stop_play()
        def work():
            try:self.imports.put((True,LogData.from_csv(path)))
            except (ValueError,OSError,csv.Error) as exc:self.imports.put((False,str(exc)))
            except Exception as exc:self.imports.put((False,str(exc)))
        threading.Thread(target=work,daemon=True).start()

    def load_current(self):
        if self.import_busy:return
        self.stop_play();self.current=True;self.record_ref=self.app.log
        self.data=LogData.from_records(self.app.log)
        self.follow_btn.config(state="normal");self.follow.set(True)
        self.new_dataset()
    def new_dataset(self):
        self.cursor=self.data.duration if self.current and self.follow.get() else 0.
        self.start,self.end=view_range(self.data.duration,0,max(.001,self.data.duration))
        self.rebuild_channels();self.draw()
    def refresh_current(self):
        if not self.current or not self.follow.get() or self.import_busy:return
        if self.record_ref is not self.app.log or len(self.app.log)<self.data.count:
            self.load_current();return
        if len(self.app.log)==self.data.count:return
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
    def parameter_scroll(self,e):
        delta=getattr(e,"delta",0)
        self.choice_canvas.yview_scroll(-1 if delta>0 or getattr(e,"num",0)==4 else 1,"units")
        return "break"
    def bind_parameter_context(self,w,key=None):
        w.bind("<Button-3>",lambda e,k=key:self.post_parameter_menu(e,k))
        w.bind("<MouseWheel>",self.parameter_scroll)
        w.bind("<Button-4>",self.parameter_scroll)
        w.bind("<Button-5>",self.parameter_scroll)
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
        key=None
        if self.plot_rect and self.selected:
            total=self.plot_rect[2];lane=total/len(self.selected)
            idx=int(self.canvas.canvasy(e.y)//max(1,lane))
            if 0<=idx<len(self.selected):key=self.selected[idx]
        return self.post_parameter_menu(e,key)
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
    def rebuild_channels(self):
        available=tuple(k for k in self.data.channels if k in self.data.columns)
        ordered=tuple(dict.fromkeys(k for k in (*PREFERRED,*available) if k in available))
        if ordered==self.choice_signature:return
        old=set(self.selected);self.selected=[k for k in ordered if k in old]
        if not self.selected and not self.selection_explicit:self.selected=list(ordered[:6])
        self.choice_signature=ordered;self.choices={};self.parameter_labels={};self.parameter_rows={}
        for child in self.choice_body.winfo_children():child.destroy()
        if not ordered:text(self.choice_body,"No recorded channels",9,MUTED).pack(anchor="w",padx=5,pady=10)
        for i,k in enumerate(ordered):
            ch=self.data.channels[k]
            # Variables are internal graph selection state only: not visible controls.
            self.choices[k]=tk.BooleanVar(master=self.win,value=k in self.selected)
            row_bg=PANEL if i%2==0 else blend_color(PANEL,CARD,.38)
            hover_bg=blend_color(row_bg,FG,.08)
            row=frame(self.choice_body,row_bg);row.pack(fill="x",padx=2,pady=1)
            val=text(row,"—",10,ch.color,row_bg,anchor="e");val.config(font=table_spec(12));val.pack(side="right",padx=(3,7),pady=6);self.parameter_labels[k]=val
            name=text(row,ch.label,11,ch.color,row_bg,anchor="w",justify="left",wraplength=156);name.pack(side="left",fill="x",expand=True,padx=(7,2),pady=6)
            self.parameter_rows[k]=row
            for widget in (row,name,val):
                self.bind_parameter_context(widget,k)
                widget.bind("<Enter>",lambda e,r=row,n=name,v=val,b=hover_bg:[x.configure(bg=b) for x in (r,n,v)])
                widget.bind("<Leave>",lambda e,r=row,n=name,v=val,b=row_bg:[x.configure(bg=b) for x in (r,n,v)])
        self.rebuild_cards()
        if self.dialog_refresh:self.dialog_refresh()
    def choose(self):
        self.selection_explicit=True
        self.selected=[k for k,v in self.choices.items() if v.get()]
        self.rebuild_cards();self.draw()
    def rebuild_cards(self):
        for child in self.card_row.winfo_children():child.destroy()
        self.cards={}
        for key in self.selected[:5]:
            ch=self.data.channels[key];card=frame(self.card_row,CARD);card.pack(side="left",fill="both",expand=True,padx=(0,6),ipady=2)
            tk.Frame(card,bg=ch.color,height=3).pack(fill="x")
            text(card,ch.label,11,MUTED,CARD).pack(anchor="w",padx=10,pady=(5,0))
            val=text(card,"— "+ch.unit,18,ch.color,CARD);val.config(font=title_font(FONT,20));val.pack(anchor="w",padx=10,pady=(0,6));self.cards[key]=val
    def mark_draw(self):
        if self.render_job is None and not self.closed:self.render_job=self.win.after_idle(self.draw)
    def draw(self):
        self.render_job=None
        if self.closed or not self.visible:return
        c=self.canvas;c.delete("all");self.cursor_labels={};self.plot_rect=None
        n=len(self.selected);w=c.winfo_width();h=c.winfo_height()
        if w<100 or h<50:return
        self.source.config(text=f"{self.data.source if self.data.count else 'No samples'}  ·  {self.data.name[:52]}")
        self.range_label.config(text=f"{self.data.count:,} samples  ·  Duration {clock(self.data.duration)}  /  View {clock(self.start)} – {clock(self.end)}")
        if not n or not self.data.count:
            c.configure(scrollregion=(0,0,w,h))
            c.create_text(w/2,h/2,text="No recorded samples yet\nPress R to start recording or choose Open CSV." if not self.data.count else "Right-click to choose graph channels.",fill=MUTED,font=font_spec(13),justify="center",width=w-35)
            self.draw_overview();self.update_cursor();return
        lane=max(98,(h-4)//n);left=70;right=w-96;total=lane*n
        if right<=left+50:return
        self.plot_rect=(left,right,total);c.configure(scrollregion=(0,0,w,total))
        for row,key in enumerate(self.selected):
            ch=self.data.channels[key];y0=row*lane;yt=y0+35;yb=y0+lane-11
            c.create_rectangle(0,y0,w,y0+lane-1,outline=GRID,fill=PANEL if row%2 else BG)
            c.create_text(11,y0+8,text=ch.label+f"  [{ch.unit}]",anchor="nw",fill=ch.color,font=title_font(FONT,11))
            stats=self.data.stats(key,self.start,self.end)
            if stats is None:
                c.create_text(left+5,(yt+yb)/2,text="No samples in view",fill=MUTED,anchor="w",font=font_spec(9))
                lo,hi=0.,1.
            else:
                lo,hi,avg=stats
                c.create_text(right,y0+9,text=f"MIN {fmt(lo,ch.dp)}    MAX {fmt(hi,ch.dp)}    AVG {fmt(avg,ch.dp)}",anchor="ne",fill=MUTED,font=font_spec(9))
                if hi==lo:
                    pad=max(abs(lo)*.05,0.1 if ch.dp else 1.)
                else:pad=(hi-lo)*.05
                lo-=pad;hi+=pad
            for j in range(3):
                f=j/2;y=yb-f*(yb-yt)
                c.create_line(left,y,right,y,fill=GRID)
                c.create_text(left-5,y,text=fmt(lo+f*(hi-lo),ch.dp),anchor="e",fill=MUTED,font=font_spec(8))
            for j in range(9):
                x=left+(right-left)*j/8;c.create_line(x,yt,x,yb,fill=GRID,dash=(2,4))
            if stats is not None:
                for run in pixel_runs(self.data.times,self.data.columns[key],self.start,self.end,(left,yt,right,yb),low=lo,high=hi):
                    if len(run)>1:c.create_line(*[v for pt in run for v in pt],fill=ch.color,width=1.5,tags="recorded_trace")
                    else:
                        x,y=run[0];c.create_oval(x-1.8,y-1.8,x+1.8,y+1.8,fill=ch.color,outline="",tags="recorded_trace")
            self.cursor_labels[key]=c.create_text(right+8,(yt+yb)/2,text="—",anchor="w",fill=ch.color,font=font_spec(12))
        self.cursor_line=c.create_line(left,0,left,total,fill=ACCENT,width=2,tags="cursor")
        self.draw_overview();self.update_cursor()
    def draw_overview(self):
        c=self.overview;c.delete("all");w=c.winfo_width();h=c.winfo_height();left=70;right=w-96
        self.overview_rect=(left,max(left+1,right))
        if right<=left:return
        c.create_rectangle(left,7,right,h-22,outline=GRID,fill=BG)
        total=max(.001,self.data.duration)
        key="rpm" if "rpm" in self.data.columns else next(iter(self.data.columns),None)
        if key:
            stats=self.data.stats(key,0,total)
            if stats:
                lo,hi,_=stats
                for run in pixel_runs(self.data.times,self.data.columns[key],0,total,(left,8,right,h-24),low=lo,high=max(lo+.001,hi)):
                    if len(run)>1:c.create_line(*[v for pt in run for v in pt],fill=self.data.channels[key].color,width=1)
        x0=left+self.start/total*(right-left);x1=left+min(1,self.end/total)*(right-left)
        c.create_rectangle(x0,6,x1,h-21,outline=ACCENT,width=2)
        for i in range(5):
            x=left+(right-left)*i/4;c.create_text(x,h-10,text=clock(total*i/4)[:-4],fill=MUTED,font=font_spec(9))
        self.overview_cursor=c.create_line(left,6,left,h-21,fill="#ffffff",width=2)
    def update_cursor(self):
        i=self.data.nearest(self.cursor);t=self.data.times[i] if i is not None else None
        self.cursor_time.config(text=f"Cursor {clock(t)}" if t is not None else "Cursor —")
        for key,val in self.parameter_labels.items():
            ch=self.data.channels[key];v=self.data.columns[key][i] if i is not None else None;val.config(text=f"{fmt(v,ch.dp)} {ch.unit}")
        for key,card in self.cards.items():
            ch=self.data.channels[key];v=self.data.columns[key][i] if i is not None else None
            card.config(text=f"{fmt(v,ch.dp)} {ch.unit}")
        if self.plot_rect and i is not None:
            left,right,total=self.plot_rect
            for key,item in self.cursor_labels.items():
                ch=self.data.channels[key];v=self.data.columns[key][i]
                self.canvas.itemconfigure(item,text=fmt(v,ch.dp))
            x=left+(t-self.start)/(self.end-self.start)*(right-left)
            self.canvas.coords(self.cursor_line,x,0,x,total)
            self.canvas.itemconfigure(self.cursor_line,state="normal" if left<=x<=right else "hidden")
        if hasattr(self,"overview_cursor") and getattr(self,"overview_rect",None) and i is not None:
            left,right=self.overview_rect;x=left+t/max(.001,self.data.duration)*(right-left)
            self.overview.coords(self.overview_cursor,x,6,x,self.overview.winfo_height()-21)
    def time_at(self,x):
        if not self.plot_rect:return self.cursor
        left,right,_=self.plot_rect
        return self.start+max(0,min(1,(x-left)/(right-left)))*(self.end-self.start)
    def seek_event(self,e):
        self.canvas.focus_set();self.seek(self.time_at(e.x));return "break"
    def seek(self,t):
        self.follow.set(False);self.stop_play()
        self.cursor=max(0.,min(self.data.duration,t));self.update_cursor()
    def step(self,direction):
        i=self.data.nearest(self.cursor)
        if i is None:return
        t=self.data.times[max(0,min(self.data.count-1,i+direction))]
        self.seek(t)
        if t<self.start or t>self.end:
            self.start,self.end=view_range(self.data.duration,t-(self.end-self.start)/2,self.end-self.start);self.draw()
    def fit(self):
        self.start,self.end=view_range(self.data.duration,0,max(.001,self.data.duration));self.draw()
    def zoom(self,factor,anchor=None):
        if not self.data.count:return
        self.follow.set(False);span=self.end-self.start;anchor=self.cursor if anchor is None else anchor
        fraction=max(0.,min(1.,(anchor-self.start)/span));new_span=span*factor
        self.start,self.end=view_range(self.data.duration,anchor-fraction*new_span,new_span);self.draw()
    def wheel(self,e):
        if e.state&1:self.canvas.yview_scroll(-int(e.delta/120),"units")
        else:self.zoom(.8**(e.delta/120),self.time_at(e.x))
        return "break"
    def pan_event(self,e):
        if not self.data.count:return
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
            self.import_busy=False
            if ok:
                self.data=value;self.current=False;self.record_ref=None;self.follow.set(False);self.follow_btn.config(state="disabled")
                self.new_dataset()
            else:messagebox.showerror("Log import",value,parent=self.win)
        if self.visible and now-self.last_sync>=1:
            self.last_sync=now;self.refresh_current()
            status="RECORDING" if self.app.recording else "STOPPED"
            if not self.import_busy:self.notice.config(text=f"Current logger: {status}  ·  Right-click parameters or graph to choose channels  ·  Click / drag cursor  ·  Wheel zoom  ·  Shift+wheel scroll  ·  Drag overview to pan")
        if self.playing:
            factor=float(self.speed.get().rstrip("×"))
            self.play_time=min(self.data.duration,self.play_time+(now-self.play_clock)*factor);self.play_clock=now;self.cursor=self.play_time
            if self.cursor<self.start or self.cursor>self.end:
                self.start,self.end=view_range(self.data.duration,self.cursor-(self.end-self.start)*.2,self.end-self.start);self.draw()
            else:self.update_cursor()
            if self.play_time>=self.data.duration:self.stop_play()
        self.timer=self.win.after(100,self.tick)

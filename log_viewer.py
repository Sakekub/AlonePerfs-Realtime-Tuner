"""Non-modal desktop log analysis. Reads only captured data and CSV files."""
import csv, queue, threading, time
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
from log_model import LogData,PREFERRED,view_range,pixel_runs
from modern_ui import FlatButton

BG="#0b1421";PANEL="#132133";CARD="#1b2e42";GRID="#293c53";FG="#edf4fb";MUTED="#91a6bd";ACCENT="#45d5bc"
FONT="Segoe UI";MONO="Consolas"

def text(parent,value="",size=10,color=FG,bg=PANEL,**kw):
    return tk.Label(parent,text=value,fg=color,bg=bg,font=(FONT,size),**kw)
def frame(parent,bg=PANEL,**kw):return tk.Frame(parent,bg=bg,**kw)
def button(parent,name,fn,primary=False):
    return FlatButton(parent,name,fn,ACCENT if primary else CARD,"#102235" if primary else FG,GRID,MUTED,FONT,10,primary)
def fmt(value,dp=1):return "—" if value is None else f"{value:.{dp}f}"
def clock(sec):
    sec=max(0.,sec)
    return f"{int(sec//60):02d}:{sec%60:06.3f}"

class LogViewer:
    """Review an independent snapshot or follow the recorded list. No live ECU commands."""
    def __init__(self,app):
        self.app=app;self.win=tk.Toplevel(app.root);self.win.title("AlonePerfs  /  Log Analysis")
        self.win.geometry("1460x870");self.win.minsize(1050,650);self.win.configure(bg=BG)
        self.win.protocol("WM_DELETE_WINDOW",self.close)
        self.data=LogData();self.record_ref=None;self.current=True;self.imports=queue.Queue();self.import_busy=False
        self.follow=tk.BooleanVar(master=self.win,value=True);self.playing=False;self.play_time=0.;self.play_clock=0.
        self.start=0.;self.end=1.;self.cursor=0.;self.selected=[];self.choices={};self.choice_signature=()
        self.cards={};self.cursor_labels={};self.plot_rect=None;self.render_job=None;self.timer=None;self.closed=False;self.last_sync=0.
        self.speed=tk.StringVar(master=self.win,value="1×");self._widgets()
        self.load_current();self.timer=self.win.after(100,self.tick)

    def _widgets(self):
        mast=frame(self.win,BG);mast.pack(fill="x",padx=18,pady=(14,6))
        brand=text(mast,"ALONEPERFS  /  LOG ANALYSIS",16,FG,BG);brand.config(font=(FONT,16,"bold"));brand.pack(side="left")
        self.source=text(mast,"Recorded data",10,ACCENT,BG);self.source.pack(side="right")
        tools=frame(self.win);tools.pack(fill="x",padx=12,pady=(0,8))
        for name,fn,primary in (("Current log",self.load_current,True),("Open CSV",self.open_csv,False),
                                ("Fit",self.fit,False),("Zoom +",lambda:self.zoom(.5),False),("Zoom −",lambda:self.zoom(2.),False)):
            button(tools,name,fn,primary).pack(side="left",padx=3,pady=6)
        self.play_btn=button(tools,"Play  Space",self.toggle_play);self.play_btn.pack(side="left",padx=(10,3),pady=6)
        speeds=ttk.Combobox(tools,textvariable=self.speed,values=("0.25×","0.5×","1×","2×","4×"),state="readonly",width=6)
        speeds.pack(side="left",padx=4)
        self.follow_btn=tk.Checkbutton(tools,text="Follow recording",variable=self.follow,command=self.change_follow,bg=PANEL,fg=FG,activebackground=PANEL,activeforeground=FG,selectcolor=CARD,highlightthickness=0)
        self.follow_btn.pack(side="right",padx=10)
        content=frame(self.win,BG);content.pack(fill="both",expand=True,padx=12)
        sidebar=frame(content);sidebar.pack(side="left",fill="y",padx=(0,8));sidebar.config(width=184);sidebar.pack_propagate(False)
        text(sidebar,"CHANNELS",11,ACCENT).pack(anchor="w",padx=12,pady=(12,5))
        self.choice_canvas=tk.Canvas(sidebar,bg=PANEL,bd=0,highlightthickness=0,width=164)
        self.choice_canvas.pack(side="left",fill="both",expand=True,padx=(5,0))
        side_scroll=ttk.Scrollbar(sidebar,orient="vertical",command=self.choice_canvas.yview);side_scroll.pack(side="right",fill="y")
        self.choice_canvas.config(yscrollcommand=side_scroll.set)
        self.choice_body=frame(self.choice_canvas);self.choice_inner=self.choice_canvas.create_window(0,0,anchor="nw",window=self.choice_body)
        self.choice_body.bind("<Configure>",lambda e:self.choice_canvas.configure(scrollregion=self.choice_canvas.bbox("all")))
        self.choice_canvas.bind("<Configure>",lambda e:self.choice_canvas.itemconfigure(self.choice_inner,width=e.width))
        center=frame(content);center.pack(side="left",fill="both",expand=True)
        bar=frame(center);bar.pack(fill="x")
        self.range_label=text(bar,"No samples",10,MUTED);self.range_label.pack(side="left",padx=10,pady=8)
        self.cursor_time=text(bar,"Cursor —",11,ACCENT);self.cursor_time.pack(side="right",padx=12)
        chart=frame(center);chart.pack(fill="both",expand=True)
        self.canvas=tk.Canvas(chart,bg=BG,highlightthickness=0,bd=0,cursor="crosshair",takefocus=True)
        sy=ttk.Scrollbar(chart,orient="vertical",command=self.canvas.yview);sy.pack(side="right",fill="y")
        self.canvas.configure(yscrollcommand=sy.set);self.canvas.pack(side="left",fill="both",expand=True)
        self.canvas.bind("<Configure>",lambda e:self.mark_draw())
        self.canvas.bind("<Button-1>",self.seek_event);self.canvas.bind("<B1-Motion>",self.seek_event)
        self.canvas.bind("<MouseWheel>",self.wheel)
        self.canvas.bind("<Button-4>",lambda e:self.zoom(.8,self.time_at(e.x)))
        self.canvas.bind("<Button-5>",lambda e:self.zoom(1.25,self.time_at(e.x)))
        self.overview=tk.Canvas(center,bg=PANEL,highlightthickness=0,bd=0,height=62,cursor="hand2")
        self.overview.pack(fill="x",padx=6,pady=4)
        self.overview.bind("<Configure>",lambda e:self.mark_draw())
        self.overview.bind("<Button-1>",self.pan_event);self.overview.bind("<B1-Motion>",self.pan_event)
        self.card_row=frame(self.win,BG);self.card_row.pack(fill="x",padx=12,pady=(8,4))
        self.notice=text(self.win,"",9,MUTED,BG,anchor="w");self.notice.pack(fill="x",padx=16,pady=(0,8))
        self.win.bind("<space>",lambda e:self.key(e,self.toggle_play))
        self.win.bind("<Left>",lambda e:self.key(e,lambda:self.step(-1)))
        self.win.bind("<Right>",lambda e:self.key(e,lambda:self.step(1)))
        self.win.bind("<Home>",lambda e:self.key(e,lambda:self.seek(0)))
        self.win.bind("<End>",lambda e:self.key(e,lambda:self.seek(self.data.duration)))
    def key(self,e,fn):
        if isinstance(e.widget,(tk.Entry,ttk.Combobox,tk.Text,ttk.Entry)):return
        fn();return "break"
    def close(self):
        if self.closed:return
        self.closed=True
        for job in (self.timer,self.render_job):
            if job is not None:
                try:self.win.after_cancel(job)
                except tk.TclError:pass
        if getattr(self.app,"log_viewer",None) is self:self.app.log_viewer=None
        self.win.destroy()

    def open_csv(self):
        if self.import_busy:return
        path=filedialog.askopenfilename(parent=self.win,filetypes=[("Datalog CSV","*.csv"),("All files","*.*")])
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
    def change_follow(self):
        if self.follow.get():
            self.stop_play();self.refresh_current()
    def rebuild_channels(self):
        available=tuple(k for k in self.data.channels if k in self.data.columns)
        ordered=tuple(dict.fromkeys(k for k in (*PREFERRED,*available) if k in available))
        if ordered==self.choice_signature:return
        old=set(self.selected);self.selected=[k for k in ordered if k in old]
        if not self.selected:self.selected=list(ordered[:6])
        self.choice_signature=ordered;self.choices={}
        for child in self.choice_body.winfo_children():child.destroy()
        if not ordered:text(self.choice_body,"No recorded channels",9,MUTED).pack(anchor="w",padx=5,pady=10)
        for k in ordered:
            ch=self.data.channels[k];var=tk.BooleanVar(master=self.win,value=k in self.selected);self.choices[k]=var
            tk.Checkbutton(self.choice_body,text=ch.label,variable=var,command=self.choose,bg=PANEL,fg=ch.color,activebackground=PANEL,activeforeground=ch.color,selectcolor=CARD,anchor="w",font=(FONT,9)).pack(fill="x",padx=2,pady=2)
        self.rebuild_cards()
    def choose(self):
        self.selected=[k for k,v in self.choices.items() if v.get()]
        self.rebuild_cards();self.draw()
    def rebuild_cards(self):
        for child in self.card_row.winfo_children():child.destroy()
        self.cards={}
        for key in self.selected[:5]:
            ch=self.data.channels[key];card=frame(self.card_row,CARD);card.pack(side="left",fill="both",expand=True,padx=(0,6),ipady=2)
            tk.Frame(card,bg=ch.color,height=3).pack(fill="x")
            text(card,ch.label,9,MUTED,CARD).pack(anchor="w",padx=10,pady=(5,0))
            val=text(card,"— "+ch.unit,18,ch.color,CARD);val.config(font=(FONT,18,"bold"));val.pack(anchor="w",padx=10,pady=(0,6));self.cards[key]=val
    def mark_draw(self):
        if self.render_job is None and not self.closed:self.render_job=self.win.after_idle(self.draw)
    def draw(self):
        self.render_job=None
        if self.closed:return
        c=self.canvas;c.delete("all");self.cursor_labels={};self.plot_rect=None
        n=len(self.selected);w=c.winfo_width();h=c.winfo_height()
        if w<100 or h<50:return
        self.source.config(text=f"{self.data.source if self.data.count else 'No samples'}  ·  {self.data.name[:52]}")
        self.range_label.config(text=f"{self.data.count:,} samples  ·  Duration {clock(self.data.duration)}  /  View {clock(self.start)} – {clock(self.end)}")
        if not n or not self.data.count:
            c.configure(scrollregion=(0,0,w,h))
            c.create_text(w/2,h/2,text="No recorded samples yet\nPress LOG Start / Stop in the tuner, or open a recorded CSV." if not self.data.count else "Select channels to display.",fill=MUTED,font=(FONT,13),justify="center",width=w-35)
            self.draw_overview();self.update_cursor();return
        lane=max(86,(h-4)//n);left=70;right=w-96;total=lane*n
        if right<=left+50:return
        self.plot_rect=(left,right,total);c.configure(scrollregion=(0,0,w,total))
        for row,key in enumerate(self.selected):
            ch=self.data.channels[key];y0=row*lane;yt=y0+26;yb=y0+lane-11
            c.create_rectangle(0,y0,w,y0+lane-1,outline=GRID,fill=PANEL if row%2 else BG)
            c.create_text(11,y0+8,text=ch.label+f"  [{ch.unit}]",anchor="nw",fill=ch.color,font=(FONT,10,"bold"))
            stats=self.data.stats(key,self.start,self.end)
            if stats is None:
                c.create_text(left+5,(yt+yb)/2,text="No samples in view",fill=MUTED,anchor="w",font=(FONT,9))
                lo,hi=0.,1.
            else:
                lo,hi,avg=stats
                c.create_text(right,y0+9,text=f"MIN {fmt(lo,ch.dp)}    MAX {fmt(hi,ch.dp)}    AVG {fmt(avg,ch.dp)}",anchor="ne",fill=MUTED,font=(MONO,9))
                if hi==lo:
                    pad=max(abs(lo)*.05,0.1 if ch.dp else 1.)
                else:pad=(hi-lo)*.05
                lo-=pad;hi+=pad
            for j in range(3):
                f=j/2;y=yb-f*(yb-yt)
                c.create_line(left,y,right,y,fill=GRID)
                c.create_text(left-5,y,text=fmt(lo+f*(hi-lo),ch.dp),anchor="e",fill=MUTED,font=(MONO,8))
            for j in range(9):
                x=left+(right-left)*j/8;c.create_line(x,yt,x,yb,fill=GRID,dash=(2,4))
            if stats is not None:
                for run in pixel_runs(self.data.times,self.data.columns[key],self.start,self.end,(left,yt,right,yb),low=lo,high=hi):
                    if len(run)>1:c.create_line(*[v for pt in run for v in pt],fill=ch.color,width=1.5,tags="recorded_trace")
                    else:
                        x,y=run[0];c.create_oval(x-1.8,y-1.8,x+1.8,y+1.8,fill=ch.color,outline="",tags="recorded_trace")
            self.cursor_labels[key]=c.create_text(right+8,(yt+yb)/2,text="—",anchor="w",fill=ch.color,font=(MONO,12,"bold"))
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
            x=left+(right-left)*i/4;c.create_text(x,h-10,text=clock(total*i/4)[:-4],fill=MUTED,font=(MONO,9))
        self.overview_cursor=c.create_line(left,6,left,h-21,fill="#ffffff",width=2)
    def update_cursor(self):
        i=self.data.nearest(self.cursor);t=self.data.times[i] if i is not None else None
        self.cursor_time.config(text=f"Cursor {clock(t)}" if t is not None else "Cursor —")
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
        if now-self.last_sync>=1:
            self.last_sync=now;self.refresh_current()
            status="RECORDING" if self.app.recording else "STOPPED"
            if not self.import_busy:self.notice.config(text=f"Current logger: {status}  ·  Click / drag cursor  ·  Wheel zoom  ·  Shift+wheel scroll  ·  Drag overview to pan")
        if self.playing:
            factor=float(self.speed.get().rstrip("×"))
            self.play_time=min(self.data.duration,self.play_time+(now-self.play_clock)*factor);self.play_clock=now;self.cursor=self.play_time
            if self.cursor<self.start or self.cursor>self.end:
                self.start,self.end=view_range(self.data.duration,self.cursor-(self.end-self.start)*.2,self.end-self.start);self.draw()
            else:self.update_cursor()
            if self.play_time>=self.data.duration:self.stop_play()
        self.timer=self.win.after(100,self.tick)

"""Time-linked calibration views. The trace is independent of the edit selection."""
import studio_colors as theme_ui
from pathlib import Path
import json
import time
import tkinter as tk
from tkinter import filedialog, messagebox

from axis_model import Binding
from display_config import TRACE_WIDTH
from font_style import font_spec, table_spec
from log_model import CHANNELS, LogData, numeric, view_range, reveal_time, time_jump
from log_viewer import LogViewer, clock
from modern_ui import FlatButton
from timeplot import padded
from tuning_channels import SOURCES,channel_key

# Linked map panels use the studio theme independently of recorded Logging.
MAP_LOG_COLORS={"map": theme_ui.PLOT[1], "afr": theme_ui.PLOT[1]}
CHANNEL_SETS={"Fuel Log":("rpm","map","lambda","afr"),"Ignition Log":("rpm","map","ign")}
LABELS={"rpm":"RPM","map":"MAP","ign":"IGNITION","lambda":"LAMBDA","afr":"AFR"}
ALTERNATES={k:SOURCES[k] for k in ("lambda","afr")}

def sample_at(data,t):
    """Do not extrapolate across an interruption or before live data starts."""
    i=data.nearest(t)
    if i is None:return None
    dt=t-data.times[i]
    if abs(dt)<=.125:return i
    other=i+(1 if dt>0 else -1)
    if 0<=other<data.count and abs(data.times[other]-data.times[i])<=3.5:return i
    return None

def trace_axes(ws):
    m=ws.active
    if m is None:return None
    if getattr(m,"j040",False):return m.log_axes
    if ws.sha is None:return m.x,m.y
    return getattr(m,"log_axes",None)

def trace_cell(axes,rpm,pressure):
    """Nearest real breakpoints on each axis. Never clamp out-of-range readings."""
    if axes is None or rpm is None or pressure is None:return None
    x,y=axes
    if not (x[0]<=rpm<=x[-1] and y[0]<=pressure<=y[-1]):return None
    return (min(range(len(y)),key=lambda i:abs(y[i]-pressure)),
            min(range(len(x)),key=lambda i:abs(x[i]-rpm)))

def checked_axes(raw,m,definition):
    if definition.get("map_id",m.id)!=m.id:raise ValueError("The definition belongs to a different map.")
    axes=Binding(raw,definition).current()
    if len(axes["rpm"])!=m.cols or len(axes["map"])!=m.rows:
        raise ValueError("RPM and MAP dimensions must match the current table.")
    return axes["rpm"],axes["map"]

def live_window(history,end,seconds):
    """Build only the five visible columns, keeping them on the same sample clock."""
    data=LogData("Live")
    rows=[]
    for row in reversed(history):
        if row["_t"]<end-seconds:break
        rows.append(row)
    rows.reverse()
    if not rows:return data
    data.origin=end-seconds
    data.times=[row["_t"]-data.origin for row in rows]
    keys=set(LABELS)
    for candidates in ALTERNATES.values():keys.update(candidates)
    for key in keys:
        if not any(key in row for row in rows):continue
        data.columns[key]=[numeric(r.get(key)) for r in rows]
        data.channels[key]=CHANNELS[key]
    return data


def review_window(history, visible):
    """Prepend retained history once, preserving exactly the frozen frame and timestamp."""
    if not visible.count or visible.origin is None or not history or history[0]["_t"]>=visible.origin:
        return visible
    older=[row for row in history if row["_t"]<visible.origin]
    delta=visible.origin-older[0]["_t"]
    data=live_window(older,visible.origin,delta)
    if not data.count:return visible
    offset=visible.origin-data.origin
    for name in data.columns.keys() | visible.columns.keys():
        values=data.columns.setdefault(name,[None]*data.count)
        values.extend(visible.columns[name] if name in visible.columns else [None]*visible.count)
    data.times.extend(t+offset for t in visible.times)
    data.channels.update(visible.channels)
    return data


class MapLog(tk.Frame):
    """One shared playhead for the Fuel Log and Ignition Log workspaces."""
    def __init__(self,parent,app,palette):
        bg,panel,card,line,fg,muted,accent,teal,red=palette
        super().__init__(parent,bg=panel)
        self.app=app
        self.page=None;self.source="live";self.data=LogData();self.index=None
        self.start=0.;self.end=1.;self.next_frame=0.;self.live_sample=None
        self.pending_import=None;self.from_logging=False;self.has_log=None
        self.signature=None;self.redraw_job=None;self.rect=None;self.scrub_job=None
        self.trace_color=app.prefs["trace_color"]
        self.bar=bar=tk.Frame(self,bg=panel);bar.pack(fill="x",padx=10,pady=5)
        def label(txt,color):
            item=tk.Label(bar,text=txt,font=font_spec(11),bg=panel,fg=color)
            item.pack(side="left",padx=(0,12));return item
        def button(txt,fn,side="right"):
            b=FlatButton(bar,txt,fn,card,fg,line,muted,size=10)
            b.pack(side=side,padx=2)
            return b
        label("DATALOG",teal)
        self.live_btn=button("Live",self.live,"left")
        self.record_btn=button("Recording",self.recorded,"left")
        button("Open CSV",self.open_csv,"left")
        self.source_label=label("",muted)
        self.position=label("",fg)
        self.trace_label=label("",teal)
        button("Collapse",lambda:app.toggle_panel("graph"))
        button("Logging",app.open_log_viewer)
        button("Fit",self.fit)
        button("+",lambda:self.zoom(.65))
        button("−",lambda:self.zoom(1.55))
        self.bind_btn=button("Link axes",self.link_axes)
        self.bind_btn.pack_forget()
        self.canvas=c=tk.Canvas(self,bg="#000000",bd=0,highlightthickness=0,cursor="crosshair",takefocus=True)
        c.pack(fill="both",expand=True,padx=8,pady=(0,3))
        c.bind("<Configure>",lambda e:self.schedule())
        c.bind("<Motion>",self.hover)
        c.bind("<Leave>",lambda e:self.live() if self.hovering and not self.dragging else None)
        c.bind("<Button-1>",self.press)
        c.bind("<B1-Motion>",self.drag)
        c.bind("<ButtonRelease-1>",self.release)
        c.bind("<Double-Button-1>",lambda e:self.fit())
        c.bind("<MouseWheel>",self.wheel)
        for key,delta in (("Left",-1),("Right",1),("Home",-10**9),("End",10**9)):
            c.bind("<"+key+">",lambda e,d=delta:self.step(d))
        for n,d in ((4,-1),(5,1)):
            c.bind(f"<Button-{n}>",lambda e,d=d:self.step(d))
        for key,d in (("Left",-1),("Right",1)):
            c.bind("<Shift-"+key+">",lambda e,d=d:self.jump(d))
        c.bind("<Up>",lambda e:self.zoom(.8))
        c.bind("<Down>",lambda e:self.zoom(1.25))
        c.bind("<space>",lambda e:self.pause())
        c.bind("<Button-3>",self.color_menu)
        self.dragging=False;self.hovering=False;self.pinned=False

    def display(self,page):
        page=page if page in CHANNEL_SETS else None
        if page==self.page:return
        self.page=page
        self.cancel_scrub()
        if not page:
            if self.focus_get() is self.canvas:self.app.canvas.focus_set()
            self.place_forget();self.dragging=False
            self.from_logging=self.app.prefs["active_page"]=="Logging"
            return
        self.place(x=0,y=0,relwidth=1,relheight=1);self.lift()
        self.signature=None
        self.rect=None
        viewer=self.app.log_viewer
        if self.from_logging and viewer and viewer.data.count:
            self.use_viewer(viewer)
        elif self.source=="live":self.live()
        else:self.schedule()
        self.from_logging=False

    def schedule(self):
        if self.page and self.redraw_job is None:self.redraw_job=self.after_idle(self.draw)

    def reset_live(self):
        if self.source in ("live","paused"):
            self.cancel_scrub()
            self.pinned=False;self.dragging=False
            self.live_sample=None;self.data=LogData();self.index=None
            self.source="live";self.next_frame=0.;self.schedule()

    def live(self):
        self.cancel_scrub()
        self.pinned=False;self.dragging=False
        self.source="live";self.live_sample=None;self.next_frame=0.;self.signature=None
        self.tick(time.monotonic())

    def recorded(self):
        if not self.app.log:return
        v=self.viewer()
        if v.import_busy:return
        if not v.current or v.record_ref is not self.app.log or v.data.count!=len(self.app.log):
            v.load_current()
        v.follow.set(False)
        v.cursor=0.
        v.start,v.end=view_range(v.data.duration,0.,v.data.duration)
        self.use_viewer(v)

    def set_data(self,data,source,cursor=None):
        self.cancel_scrub()
        self.pinned=False
        self.source=source;self.data=data
        self.start,self.end=0.,max(.001,data.duration)
        self.index=data.nearest(cursor if cursor is not None else 0.)
        self.schedule()

    def use_viewer(self,v):
        self.set_data(v.data,"recording" if v.current else "file",v.cursor)
        if v.start<=v.cursor<=v.end:self.start,self.end=v.start,v.end

    def viewer(self):
        if not self.app.log_viewer:
            self.app.log_viewer=LogViewer(self.app)
            self.app.log_viewer.hide()
        return self.app.log_viewer

    def open_csv(self):
        v=self.viewer()
        if v.import_busy:return
        v.open_csv()
        if v.import_busy:
            self.pending_import=v.data
            self.source_label.configure(text="Reading CSV…")

    def tick(self,now):
        if not self.page:return
        if self.has_log!=bool(self.app.log):self.sync_header()
        v=self.app.log_viewer
        if self.pending_import is not None and v and not v.import_busy:
            previous=self.pending_import;self.pending_import=None
            if v.data is not previous:self.use_viewer(v)
            else:self.schedule()
        if self.source!="live" or self.hovering or now<self.next_frame:return
        self.next_frame=now+1/30
        rows=self.app.history
        last=rows[-1]["_t"] if rows else None
        if self.live_sample==last and self.signature is not None and not self.data.count:return
        self.live_sample=last
        seconds=self.app.prefs["plot_window_s"]
        self.data=live_window(rows,max(now,last or now),seconds)
        self.start,self.end=0.,seconds
        self.index=self.data.count-1 if last is not None and self.data.count and now-last<=.25 else None
        self.schedule()

    def link_axes(self):
        a=self.app;m=a.ws.active
        if getattr(m,"j040",False) or getattr(m,"bin_axes",False):
            messagebox.showinfo("Axes","RPM and MAP axes are already linked to this table." if trace_axes(a.ws) else "Invalid BIN axes. Using row and column numbers only.",parent=a.root)
            return
        if not m or a.ws.raw is None:return
        path=filedialog.askopenfilename(parent=a.root,title="Reviewed RPM / MAP definition for "+m.name,filetypes=[("Axis definition","*.json")])
        if not path:return
        try:
            if Path(path).stat().st_size>65536:raise ValueError("Definition too large.")
            definition=json.loads(Path(path).read_text(encoding="utf-8-sig"))
            x,y=checked_axes(a.ws.raw,m,definition)
        except (ValueError,TypeError,AttributeError,OSError,OverflowError) as exc:
            messagebox.showerror("Link axes",str(exc),parent=a.root);return
        if not messagebox.askyesno("Link axes",f"Use these display axes for {m.name} only?\n{x[0]:g} – {x[-1]:g} rpm   /   {y[0]:g} – {y[-1]:g} kPa\nConfirm this definition belongs to the selected table. No BIN changes.",parent=a.root):return
        if m is a.ws.active:
            m.log_axes=(x,y);a.draw_map();self.schedule()

    def value(self,key):
        if self.index is None:return None
        field=channel_key(self.data.columns,key)
        return self.data.columns[field][self.index] if field else None

    def cell(self):
        if not self.page or not self.app.prefs["trace_enabled"]:return None
        return trace_cell(trace_axes(self.app.ws),self.value("rpm"),self.value("map"))

    def color(self,k):
        field=channel_key(self.data.columns,k) or k
        colors=self.app.prefs["channel_colors"]
        return colors.get(field) or colors.get(k) or MAP_LOG_COLORS.get(k,theme_ui.WHITE)

    def color_menu(self,e):
        if self.page and self.rect:
            keys=CHANNEL_SETS[self.page]
            i=min(len(keys)-1,max(0,int(e.y/self.lane)))
            self.app.open_channel_colors(channel_key(self.data.columns,keys[i]) or keys[i])
        return "break"

    def draw(self):
        self.redraw_job=None
        if not self.page:return
        c=self.canvas
        w,h=c.winfo_width(),c.winfo_height()
        if w<140 or h<65:return
        keys=CHANNEL_SETS[self.page]
        left=min(195,max(142,w//7));right=w-7
        self.lane=(h-21)/len(keys);self.rect=left,right
        colors=tuple(self.color(k) for k in keys)
        signature=(self.page,w,h,colors,self.trace_color)
        if self.signature!=signature:
            c.delete("all")
            self.signature=signature;self.items={};self.pool={};self.ticks=[]
            c.create_rectangle(0,0,left,h-20,outline="",fill=theme_ui.PANEL)
            for j in range(11):
                x=left+(right-left)*j/10
                c.create_line(x,0,x,h-20,fill=theme_ui.EDGE)
                self.ticks.append(c.create_text(x,h-10,anchor="w" if not j else "e" if j==10 else "center",font=table_spec(9),fill=theme_ui.MUTED))
            for j,k in enumerate(keys):
                y=j*self.lane;mid=y+self.lane/2
                c.create_line(0,y,right,y,fill=theme_ui.EDGE)
                c.create_line(left,mid,right,mid,fill=theme_ui.CARD,dash=(2,5))
                c.create_text(11,mid,text=LABELS[k],anchor="w",font=font_spec(max(8,min(11,int(self.lane*.24)))),fill=theme_ui.MUTED)
                value=c.create_text(left-10,mid,anchor="e",font=font_spec(max(9,min(22,int(self.lane*.42),int(left/8)))),fill=colors[j])
                self.items[k]=value
                self.pool[k]=[]
            c.create_line(0,h-20,right,h-20,fill=theme_ui.EDGE)
            self.line=c.create_line(0,0,0,h-20,fill=self.trace_color,width=1)
            self.dots={k:c.create_oval(0,0,0,0,fill=self.color(k),outline=theme_ui.BLACK,width=2) for k in keys}
        self.scales={}
        for j,item in enumerate(self.ticks):
            c.itemconfigure(item,text=clock(self.start+(self.end-self.start)*j/10)[:-2])
        for j,k in enumerate(keys):
            field=channel_key(self.data.columns,k)
            stats=self.data.stats(field,self.start,self.end) if field else None
            runs=[]
            if stats:
                lo,hi=padded(stats,CHANNELS[k].dp)
                top=j*self.lane+4;bottom=(j+1)*self.lane-4
                self.scales[k]=(lo,hi,top,bottom)
                runs=self.data.plot_runs(field,self.start,self.end,(left,top,right,bottom),lo,hi)
            pool=self.pool[k]
            for n,run in enumerate(runs):
                coords=tuple(v for point in run for v in point)
                if len(coords)==2:coords=(*coords,coords[0]+1,coords[1])
                if n>=len(pool):
                    item=c.create_line(*coords,fill=colors[j],width=TRACE_WIDTH)
                    c.tag_lower(item,self.line);pool.append(item)
                else:c.tk.call(c._w,"coords",pool[n],*coords)
            while len(pool)>len(runs):c.delete(pool.pop())
        self.sync_header()
        self.paint_cursor()

    def sync_header(self):
        label={"live":"Inspect" if self.hovering else "Live","paused":"Paused  [P]","recording":"Recorded","file":self.data.name[:30]}[self.source]
        if self.pending_import is not None:label="Reading CSV…"
        if self.source_label.cget("text")!=label:self.source_label.configure(text=label)
        self.has_log=bool(self.app.log)
        state="normal" if self.has_log else "disabled"
        if self.record_btn.cget("state")!=state:self.record_btn.config(state=state)
        if self.app.ws.sha is not None and not getattr(self.app.ws.active,"bin_axes",False):
            if not self.bind_btn.winfo_manager():self.bind_btn.pack(side="right",padx=2)
        else:self.bind_btn.pack_forget()

    def paint_cursor(self):
        if not self.page or not self.rect or not self.signature or self.signature[0]!=self.page:return
        c=self.canvas
        left,right=self.rect
        t=self.data.times[self.index] if self.index is not None else None
        x=left+(t-self.start)*(right-left)/max(.001,self.end-self.start) if t is not None else None
        if x is not None:c.coords(self.line,x,0,x,c.winfo_height()-20)
        c.itemconfigure(self.line,state="normal" if x is not None else "hidden")
        self.position.config(text=clock(t) if t is not None else "—")
        for k,item in self.items.items():
            v=self.value(k);channel=CHANNELS[k]
            unit=channel.unit if k not in ("rpm","afr") else ""
            text=f"{v:.{channel.dp}f} {unit}".rstrip() if v is not None else "—"
            c.itemconfigure(item,text=text)
            dot=self.dots[k]
            if v is not None and k in self.scales:
                lo,hi,top,bottom=self.scales[k]
                y=bottom-(v-lo)*(bottom-top)/(hi-lo)
                c.coords(dot,x-4,y-4,x+4,y+4);c.itemconfigure(dot,state="normal")
            else:c.itemconfigure(dot,state="hidden")
        self.app.update_map_cursor()

    def set_status(self,caption):
        if self.trace_label.cget("text")!=caption:self.trace_label.configure(text=caption)

    def pin(self):
        """Lock an inspection to this snapshot without stopping the logger."""
        self.canvas.focus_set()
        pending=self.pending_x if self.scrub_job is not None else None
        self.cancel_scrub()
        self.dragging=False
        self.pinned=True
        if pending is not None:self.at(pending)
        if self.source=="live":
            frame=self.data
            self.data=review_window(self.app.history,frame)
            if self.data is not frame:
                shift=frame.origin-self.data.origin
                self.start+=shift
                self.end+=shift
                if self.index is not None:self.index+=self.data.count-frame.count
                self.schedule()
            self.source="paused"
            self.sync_header()

    def pause(self):
        if self.source=="paused":
            self.live()
        elif self.source in ("file","recording") and self.pinned and self.focus_get() is self.canvas:
            self.pinned=False
        else:
            self.pin()
        return "break"

    def fit(self):
        if self.source=="live":return
        self.pinned=False
        self.start=0.;self.end=max(.001,self.data.duration)
        self.sync_viewer()
        self.schedule()
        return "break"

    def zoom(self,factor):
        if not self.data.count:return "break"
        self.pin()
        i=self.index if self.index is not None else self.data.count-1
        self.index=i
        t=self.data.times[i];span=(self.end-self.start)*factor
        self.start,self.end=view_range(self.data.duration,t-span/2,span)
        self.sync_viewer()
        self.schedule()
        return "break"

    def at(self,x):
        if not self.rect or not self.data.count:return
        left,right=self.rect
        t=self.start+(self.end-self.start)*max(0,min(1,(x-left)/(right-left)))
        i=sample_at(self.data,t)
        if i is None:
            self.index=None
            self.paint_cursor()
        else:self.select(i)

    def select(self,i):
        if i is None:return
        i=min(self.data.count-1,max(0,i))
        t=self.data.times[i]
        self.index=i
        if not self.start<=t<=self.end:
            self.start,self.end=reveal_time(self.data.duration,self.start,self.end,t)
            self.schedule()
        else:self.paint_cursor()
        self.sync_viewer()

    def sync_viewer(self):
        v=self.app.log_viewer
        if v and v.data is self.data and not v.visible:
            if v.follow.get():v.follow.set(False)
            if self.index is not None:v.cursor=self.data.times[self.index]
            v.start,v.end=self.start,self.end

    def step(self,delta):
        if self.data.count:
            self.pin()
            self.select((self.index if self.index is not None else self.data.count-1)+delta)
        return "break"

    def jump(self,direction):
        if self.data.count:
            self.pin()
            self.select(time_jump(self.data,self.index,self.end-self.start,direction))
        return "break"

    def wheel(self,e):
        if e.state&4:return self.zoom(.8 if e.delta>0 else 1.25)
        return self.step((-1 if e.delta>0 else 1)*max(1,abs(e.delta)//120))

    def press(self,e):
        if not self.rect or e.x<self.rect[0]:return
        self.pin()
        self.dragging=True
        self.at(e.x)

    def hover(self,e):
        if not self.rect or e.x<self.rect[0] or not self.data.count:return
        if self.source=="live" and not self.hovering:
            self.hovering=True
            self.sync_header()
        if not self.pinned and (self.hovering or self.source in ("file","recording")):self.drag(e)

    def drag(self,e):
        if not self.rect:return
        if not self.dragging and not self.hovering and (self.pinned or e.x<self.rect[0]):return
        self.pending_x=e.x
        if self.scrub_job is None:self.scrub_job=self.after_idle(self.scrub)

    def scrub(self):
        self.scrub_job=None
        self.at(self.pending_x)

    def cancel_scrub(self):
        if self.scrub_job is not None:self.after_cancel(self.scrub_job)
        self.scrub_job=None;self.hovering=False

    def release(self,e):
        if self.dragging:
            self.dragging=False;self.cancel_scrub();self.at(e.x)

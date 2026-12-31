"""Private native design study for the tuning workspaces."""
import tkinter as tk
import math
from modern_ui import RuntimeBoard, blend_color
from display_precision import axis_text
from font_style import font_spec,table_spec
from display_config import SERIES_BY_KEY,channel_color,limits
import workspace_layout as layout

class PageStrip(tk.Frame):
    def __init__(self,parent,app,colors):
        self.bg,self.fg,self.muted,self.line,self.accent=colors
        super().__init__(parent,bg=self.bg)
        self.app=app
        self.state=None
        self.sync()

    def sync(self):
        names=layout.page_names(self.app.prefs)
        active=self.app.prefs["active_page"]
        keys=[n for n in layout.TABS if n in names]
        state=(tuple(keys),active)
        if state==self.state:return
        self.state=state
        for w in self.winfo_children():w.destroy()
        for name in keys:
            color=self.accent if active==name else self.muted
            fill=blend_color(self.bg,self.accent,.105) if active==name else self.bg
            tile=tk.Frame(self,bg=fill,takefocus=True,cursor="hand2")
            tile.pack(side="left",fill="y",padx=1)
            bar=tk.Frame(tile,bg=color if active==name else fill,height=3)
            bar.pack(side="bottom",fill="x")
            label=tk.Label(tile,text=name.upper(),font=font_spec(11 if len(keys)>4 else 12),bg=fill,fg=color,bd=0,padx=7 if len(keys)>4 else 15,pady=8)
            label.pack(fill="both",expand=True)
            def open_page(e,page=name):
                if self.app.prefs["active_page"]!=page:self.app.switch_workspace(page)
                return "break"
            for w in (tile,bar,label):
                w.bind("<Button-1>",open_page)
                w.bind("<Return>",open_page)
                w.bind("<space>",open_page)
                w.bind("<Enter>",lambda e,t=label:t.config(fg=self.fg))
                w.bind("<Leave>",lambda e,t=label,k=color:t.config(fg=k))
            tile.bind("<FocusIn>",lambda e,t=label:t.config(fg=self.fg))
            tile.bind("<FocusOut>",lambda e,t=label,k=color:t.config(fg=k))

class Instruments(RuntimeBoard):
    """Display live values without recreating text or marker items for each sample."""
    def paint(self):
        c=self.canvas;w=c.winfo_width();h=c.winfo_height()
        self.strips={}
        if self.style!="Hybrid" or w<400 or h<73 or not self.signals:
            return super().paint()
        self.rects={};self.items.clear();self.bars.clear();self.custom_items.clear()
        c.delete("all")
        n=len(self.signals)
        cols=min(n,max(1,int(w/(108*self.scale))))
        rows=math.ceil(n/cols)
        cols=math.ceil(n/rows)
        rh=max(78*self.scale,h/rows)
        total=round(rh*rows)
        last=n-(rows-1)*cols
        for i,(key,name,unit,dp) in enumerate(self.signals):
            row,col=divmod(i,cols)
            count=last if row==rows-1 else cols
            x,y=round(w*col/count),round(rh*row)
            ww=round(w*(col+1)/count)-x
            hh=round(rh*(row+1))-y
            self.rects[key]=(x,y,ww,hh)
            color=channel_color(self.colors,key)
            if col:c.create_line(x,y+7,x,y+hh-7,fill=self.line)
            if row:c.create_line(x+10,y,x+ww-10,y,fill=self.line)
            mid=x+ww*.5
            head=self.fit_font(name.upper(),ww-28,10,7)
            c.create_text(mid,y+hh*.18,text=name.upper(),font=head,fill=color,anchor="center",tags=("metric_label",key))
            val=c.create_text(mid,y+hh*.54,text="",anchor="center",tags=("metric_value",key))
            uid=c.create_text(mid,y+hh*.65,text=unit,anchor="w",font=table_spec(10),fill=color,tags=("metric_unit",key))
            a=x+15;b=x+ww-15;z=y+hh-10
            c.create_line(a,z,b,z,fill=self.line,width=4)
            line=c.create_line(a,z,a,z,fill=color,width=4)
            if key=="rpm":
                for t in range(1,21):
                    xx=a+(b-a)*t/21
                    c.create_line(xx,z-3,xx,z+3,fill=self.panel,width=2)
            # Fit the live number below its caption even at compact row heights.
            limit=max(14,min(34,int(.31*hh/self.scale)))
            room=.72*hh-head.metrics("linespace")-4
            while limit>9 and self._face(limit).metrics("linespace")>room:
                limit-=1
            self.strips[key]=(val,uid,unit,line,a,b,z,limit)
            self.update_value(key)
        c.configure(scrollregion=(0,0,w,total))
        if total>h:self.scrollbar.place(relx=1,x=-9,rely=0,relheight=1,width=9)
        else:self.scrollbar.place_forget();c.yview_moveto(0)

    def update_value(self,key):
        item=getattr(self,"strips",{}).get(key)
        if not item:return super().update_value(key)
        val,uid,unit,line,a,b,z,limit=item
        c=self.canvas;view=self.views[key];text=view.text
        x,y,ww,hh=self.rects[key]
        extent=self._face(10).measure(unit)+6 if unit else 0
        font=self.fit_font(text,ww-extent-25,limit,9)
        center=x+ww/2-extent/2
        c.itemconfigure(val,text=text,fill=view.fg,font=font)
        c.coords(val,center,y+hh*.54)
        c.coords(uid,center+font.measure(text)*.5+5,y+hh*.62)
        try:
            lo,hi=limits(key) or (0,1)
            f=max(0,min(1,(float(text)-lo)/(hi-lo)))
        except (ValueError,TypeError):f=1 if text=="CLOSED" else 0
        c.coords(line,a,z,a+(b-a)*f,z)

def map_ramp(name):
    if name=="Cool":
        return ((14,23,37),(18,43,65),(18,68,87),(16,94,108),(11,129,135))
    if name=="Warm":
        return ((246,239,180),(244,219,133),(247,187,105),(240,143,90),(221,106,99))
    return ((118,149,245),(88,209,230),(114,223,173),(248,224,117),(255,134,93))

def sections(c,m,sel):
    """Show the selected row / column next to a wide 3D view, retaining line items."""
    w,h=c.winfo_width(),c.winfo_height()
    if w<950 or h<240 or not c.surface_points:return
    edge=min(x for x,y,z in c.surface_points.values())
    room=min(232,int(edge-92),int(w-max(x for x,y,z in c.surface_points.values())-92))
    # A rotation can change the free space at both sides while the graph is retained.
    layout=(room if room>=145 else 0,sel[-2:])
    if hasattr(c,"cuts") and getattr(c,"section_layout",None)==layout:return
    c.section_layout=layout
    if room<145:
        if hasattr(c,"cuts"):
            for bundle in c.cuts:
                for item in bundle:c.itemconfigure(item,state="hidden")
        return
    r,k=sel[-2:]
    if not hasattr(c,"cuts"):
        c.cuts=[]
        for n,color in enumerate(("#53dec7","#b59cff")):
            x=22 if n==0 else w-22-room
            y=h*.5-31
            items=[c.create_text(x,y-36,anchor="w",fill=color,font=font_spec(11)),
                c.create_text(x,y-13,anchor="w",fill="#f2f8fc",font=font_spec(15)),
                c.create_text(x+room,y-12,anchor="e",fill="#b3c5d4",font=table_spec(11)),
                c.create_text(x,y+104,anchor="w",fill="#b3c5d4",font=table_spec(10)),
                c.create_text(x+room,y+104,anchor="e",fill="#b3c5d4",font=table_spec(10))]
            for j in range(3):
                items.append(c.create_line(x,y+8+40*j,x+room,y+8+40*j,fill="#233242"))
            items.extend([c.create_line(0,0,0,0,fill=color,width=2),
                         c.create_line(0,0,0,0,fill=color,dash=(2,3)),
                         c.create_oval(0,0,0,0,fill=color,outline="#ffffff",width=2)])
            c.cuts.append(items)
    for n,items in enumerate(c.cuts):
        x=22 if n==0 else w-22-room
        y=h*.5-31
        for item,(dx,dy) in zip(items,((0,-36),(0,-13),(room,-12),(0,104),(room,104))):
            c.coords(item,x+dx,y+dy)
        for j in range(3):c.coords(items[5+j],x,y+8+40*j,x+room,y+8+40*j)
        values=m.cells[r*m.cols:(r+1)*m.cols] if n==0 else m.cells[k::m.cols]
        axis=m.x if n==0 else m.y
        fixed=f"{m.y[r]} kPa" if n==0 else f"{m.x[k]} rpm"
        if any(v is None for v in values) or len(values)<2 or not axis[-1]>axis[0]:
            for item in items:c.itemconfigure(item,state="hidden")
            continue
        for item in items:c.itemconfigure(item,state="normal")
        lo,hi=min(values),max(values)
        current=values[k if n==0 else r]
        labels=["RPM SLICE" if n==0 else "MAP SLICE",fixed,f"{current:.{m.display_dp}f} {m.unit}",axis[0],axis[-1]]
        if hasattr(m,"kp_axes"):
            fixed_value=m.y[r] if n==0 else m.x[k]
            labels=[f"{m.kp_axes[n]} SLICE",f"{axis_text(m,1-n,fixed_value)} {m.kp_axes[1-n]}",
                    labels[2],axis_text(m,n,axis[0]),axis_text(m,n,axis[-1])]
        for item,text in zip(items,labels):c.itemconfigure(item,text=text)
        pts=[(x+room*(tick-axis[0])/(axis[-1]-axis[0]),y+88-80*((v-lo)/(hi-lo) if hi!=lo else .5)) for tick,v in zip(axis,values)]
        c.coords(items[-3],*[v for point in pts for v in point])
        a,b=pts[k if n==0 else r]
        c.coords(items[-2],a,y+8,a,y+88)
        c.coords(items[-1],a-4,b-4,a+4,b+4)

"""Time-based plotting and retained canvas items. Input samples are never modified."""
from display_config import TRACE_WIDTH
from font_style import font_spec
from math import floor, isfinite, ceil
from display_config import channel_color, native_group, limits, scale_label, METRIC_BY_KEY, SERIES_BY_KEY

def next_deadline(previous, now, interval):
    """Advance periodic clock without accumulating callback/render time or replaying missed frames."""
    if previous <= 0 or now < previous:
        return now + interval
    return previous + (floor((now-previous)/interval)+1)*interval

def window_samples(samples, end_time, seconds, end_index=None):
    """Copy only samples in the visible time window + one left-boundary neighbour."""
    cutoff=end_time-seconds
    if end_index is None:
        iterator=reversed(samples)
    else:
        # Paused reviews are lists. Avoid scanning/copying samples after the seek cursor.
        iterator=(samples[i] for i in range(min(len(samples),end_index)-1,-1,-1))
    out=[]
    for row in iterator:
        t=row["_t"]
        if t>end_time:continue
        out.append(row)
        if t<cutoff:break
    out.reverse()
    return out

def _envelope(points, width):
    """Keep chronological first/last and min/max in dense screen-pixel buckets."""
    if len(points)<=max(32,int(width)*2):return points
    out=[];bucket=[];last=None
    def flush():
        if not bucket:return
        indices={0,len(bucket)-1,min(range(len(bucket)),key=lambda i:bucket[i][1]),
                 max(range(len(bucket)),key=lambda i:bucket[i][1])}
        out.extend(bucket[i] for i in sorted(indices))
    for point in points:
        column=int(point[0]/2)
        if last is not None and column!=last:flush();bucket=[]
        bucket.append(point);last=column
    flush()
    return out

def series_paths(rows,series,end_time,seconds,rect):
    """Project timestamped samples onto a constant-width time axis (no forward extrapolation).
    Invalid/missing values and stale intervals break the trace. Only display points may be thinned.
    """
    left,top,right,bottom=rect
    width=right-left;height=bottom-top;start=end_time-seconds
    projected=[(row,(row["_t"]-start)*width/seconds+left) for row in rows]
    paths={}
    for key,_,scale,color in series:
        segments=[];points=[];previous=None
        low,high=limits(key) or (0,scale)
        def flush():
            if len(points)>=2:
                segments.append(tuple(v for p in _envelope(points,width) for v in p))
        for row,x in projected:
            t=row["_t"];v=row.get(key)
            if not isinstance(v,(int,float)) or isinstance(v,bool) or not isfinite(v):
                flush();points=[];previous=None;continue
            frac=(v-low)/(high-low)
            y=bottom-max(0,min(1,frac))*height
            if previous is not None and (t-previous[2]>3.5 or t<previous[2]):
                flush();points=[];previous=None
            if x>=left and x<=right+1e-6:
                # Clip the line connecting actual neighbouring samples to the visible left edge.
                if not points and previous is not None and previous[0]<left<x:
                    px,py,_=previous
                    points.append((left,py+(y-py)*(left-px)/(x-px)))
                points.append((min(right,x),y))
            previous=(x,y,t)
        flush()
        paths[key]=segments
    return paths

def group_layout(width,height,groups):
    """Shared time axis, variable legend rows, minimum readable lane heights."""
    columns=max(1,min(3,(max(160,width)-55)//205))
    minima=[max(108,43+16*ceil(len(g["channels"])/columns)+55) for g in groups]
    logical=max(height,sum(minima)+24);extra=max(0,logical-24-sum(minima))
    result=[];y=5
    for i,(g,minimum) in enumerate(zip(groups,minima)):
        h=minimum+round(extra*(i+1)/len(groups))-round(extra*i/len(groups))
        legend_rows=ceil(len(g["channels"])/columns)
        result.append((y,y+29+16*legend_rows,y+h-9,columns));y+=h
    return logical,result

class RetainedPlot:
    """Reuse line items and axes; no delete/recreate per frame."""
    def __init__(self,canvas,line_color,muted,font,colors=None):
        self.colors=colors or {}
        self.line_colors={}
        self.canvas=canvas;self.line_color=line_color;self.muted=muted;self.font=font
        self.size=None;self.rect=None;self.pool={};self.visible={};self.caption=None;self.caption_text=None
        self.axis_rebuilds=0;self.created_lines=0;self.grouped=False;self.group_rects=[]
    def set_colors(self,colors):
        if self.colors!=colors:
            self.colors=colors
            self.size=None
    def prepare(self,w,h,series=(),stacked=False):
        if w<60 or h<40:return False
        self.grouped=False
        # Avoid overlapping labels on cramped layouts. Overlay remains available.
        self.stacked=bool(stacked and series and h>=len(series)*55+22 and w>=160)
        key=(w,h,tuple(series) if self.stacked else None)
        if self.size==key:return True
        self.size=key;left=43 if self.stacked else 33;right=w-8;top=9;bottom=h-21
        self.rect=(left,top,right,bottom);self.lane_rects={}
        self.readouts={};self.values={};self.cursor_lines=[]
        c=self.canvas;c.delete("plot_axes");self.axis_rebuilds+=1
        if self.stacked:
            units={key:v[2] for key,v in METRIC_BY_KEY.items()}
            lane=(bottom-top)/len(series)
            for j,(key,name,scale,color) in enumerate(series):
                low,scale=limits(key) or (0,scale)
                a=top+j*lane;room=lane>=98 and w>=270;lt=a+(34 if room else 19);lb=a+lane-8
                self.lane_rects[key]=(left,lt,right,lb)
                label=METRIC_BY_KEY[key][1] if room else name
                if room:
                    max_chars=max(8,(w-left-143)//9)
                    if len(label)>max_chars:label=label[:max_chars-1]+"…"
                    item=c.create_text(right,a+10,text="—",anchor="e",fill=color,font=font_spec(13),tags=("plot_axes",))
                    self.readouts[key]=item
                    c.create_line(left,a+5,left,a+16,width=3,capstyle="round",fill=color,tags=("plot_axes",))
                else:label+=f"  ·  {units.get(key,'')}"
                c.create_text(left+(8 if room else 0),a+10 if room else a,text=label,anchor="w" if room else "nw",fill=color,font=font_spec(12) if room else self.font,tags=("plot_axes",))
                for i in range(3):
                    y=lt+(lb-lt)*i/2
                    c.create_line(left,y,right,y,fill=self.line_color,tags=("plot_axes",))
                    c.create_text(left-4,y,text=f"{scale-(scale-low)*i/2:g}",anchor="e",fill=self.muted,font=self.font,tags=("plot_axes",))
                for i in range(5):
                    x=left+(right-left)*i/4
                    c.create_line(x,lt,x,lb,dash=(2,4),fill=self.line_color,tags=("plot_axes",))
                if room:
                    item=c.create_line(left,lt,left,lb,fill=self.muted,dash=(5,3),state="hidden",tags=("plot_axes",))
                    self.cursor_lines.append((item,lt,lb))
        else:
            for i in range(5):
                y=top+(bottom-top)*i/4
                c.create_line(left,y,right,y,fill=self.line_color,tags=("plot_axes",))
                c.create_text(left-4,y,text=str(100-i*25),anchor="e",fill=self.muted,font=self.font,tags=("plot_axes",))
                x=left+(right-left)*i/4
                c.create_line(x,top,x,bottom,fill=self.line_color,tags=("plot_axes",))
        self.caption=c.create_text(right,bottom+10,text="",anchor="e",fill=self.muted,font=self.font,tags=("plot_axes",))
        self.caption_text=None;c.tag_lower("plot_axes")
        return True
    def read_sample(self,rows,end,seconds,x=None):
        """Show only real samples near the cursor. Never fill gaps from adjacent frames."""
        if not self.stacked or not self.readouts:return ""
        left,_,right,_=self.rect
        hovering=x is not None and left<=x<=right
        target=end-(right-x)*seconds/(right-left) if hovering else end
        row=None
        if rows:
            row=min(rows,key=lambda r:abs(r["_t"]-target)) if hovering else rows[-1]
            if row["_t"]<end-seconds or abs(row["_t"]-target)>.25:row=None
        if hovering and row:x=right-(end-row["_t"])*(right-left)/seconds
        if hovering or self.values.get("_hover"):
            for item,top,bottom in self.cursor_lines:
                if hovering:self.canvas.coords(item,x,top,x,bottom)
                if hovering!=self.values.get("_hover"):
                    self.canvas.itemconfigure(item,state="normal" if hovering else "hidden")
        self.values["_hover"]=hovering
        for key,item in self.readouts.items():
            value=row.get(key) if row else None
            unit,dp=METRIC_BY_KEY[key][2:]
            valid=type(value) in (float,int) and isfinite(value)
            label=f"{value:.{dp}f} {unit}".rstrip() if valid else "—"
            if label!=self.values.get(key):
                self.canvas.itemconfigure(item,text=label)
                self.values[key]=label
        if not hovering:return ""
        return f"Cursor  −{end-row['_t']:.2f} s" if row else "Cursor  ·  No sample"

    def prepare_groups(self,w,h,groups):
        if w<120 or h<40 or not groups:return False
        logical,bands=group_layout(w,h,groups)
        self.grouped=True;self.stacked=False
        signature=(w,logical,"groups",tuple((g["name"],tuple(g["channels"])) for g in groups))
        self.logical_height=logical
        if self.size==signature:return True
        self.size=signature;self.axis_rebuilds+=1
        c=self.canvas;c.delete("plot_axes");left=43;right=w-8;self.rect=(left,5,right,logical-19)
        self.group_rects=[];self.lane_rects={};self.group_labels={}
        for j,(g,(y,top,bottom,cols)) in enumerate(zip(groups,bands)):
            native=native_group(g["channels"]);first=g["channels"][0]
            title=g["name"]
            if len(title)>max(10,(w-70)//7):title=title[:max(9,(w-70)//7-1)]+"…"
            unit=METRIC_BY_KEY[first][2] if native else "normalized %"
            c.create_text(left,y+3,text=title.upper()+("     /     %" if not native else ""),anchor="nw",fill="#e0ecf6",font=font_spec(12),tags=("plot_axes",))
            for i,k in enumerate(g["channels"]):
                name=SERIES_BY_KEY[k][1];color=channel_color(self.colors,k)
                x=left+(i%cols)*(right-left)/cols
                self.group_labels[(j,k)]=c.create_text(x,y+21+(i//cols)*16,text=name,anchor="nw",fill=color,font=font_spec(11),tags=("plot_axes",))
            low,high=limits(first) if native else (0,100)
            for i in range(3):
                yy=top+(bottom-top)*i/2
                c.create_line(left,yy,right,yy,fill=self.line_color,tags=("plot_axes",))
                c.create_text(left-4,yy,text=f"{high-(high-low)*i/2:g}",anchor="e",fill=self.muted,font=self.font,tags=("plot_axes",))
            for i in range(5):
                xx=left+(right-left)*i/4;c.create_line(xx,top,xx,bottom,dash=(2,4),fill=self.line_color,tags=("plot_axes",))
            self.group_rects.append((left,top,right,bottom,tuple(g["channels"])))
        self.caption=c.create_text(right,logical-9,text="",anchor="e",fill=self.muted,font=self.font,tags=("plot_axes",))
        self.caption_text=None;c.tag_lower("plot_axes")
        return True
    def channel_at(self,x,y):
        if self.grouped:
            for (_,key),item in self.group_labels.items():
                box=self.canvas.bbox(item)
                if box and box[0]<=x<=box[2] and box[1]<=y<=box[3]:return key
            for left,top,right,bottom,keys in self.group_rects:
                if len(keys)==1 and top<=y<=bottom:return keys[0]
        elif getattr(self,"stacked",False):
            for key,(_,top,_,bottom) in self.lane_rects.items():
                if top-20<=y<=bottom:return key
        # In overlay mode the line identifies the channel, not the common axis.
        for item in reversed(self.canvas.find_overlapping(x-4,y-4,x+4,y+4)):
            tags=self.canvas.gettags(item)
            if "plot_trace" in tags and self.canvas.itemcget(item,"state")!="hidden":
                return tags[1].split(":",1)[-1]
        return None
    def project_groups(self,rows,end,seconds,visible=None):
        """Project unique channels once; repeated channels use distinct retained items."""
        selected=[(i,r) for i,r in enumerate(self.group_rects) if visible is None or r[3]>=visible[0]-20 and r[1]<=visible[1]+20]
        unique=dict.fromkeys(k for _,r in selected for k in r[4])
        left,_,right,_=self.rect
        base=series_paths(rows,[SERIES_BY_KEY[k] for k in unique],end,seconds,(left,0,right,1))
        paths={};colors={}
        for j,(_,top,_,bottom,keys) in selected:
            span=bottom-top
            for k in keys:
                v=rows[-1].get(k) if rows else None
                label=SERIES_BY_KEY[k][1];unit=METRIC_BY_KEY[k][2]
                disp=f"{v:.{METRIC_BY_KEY[k][3]}f} {unit}" if isinstance(v,(int,float)) else "—"
                self.canvas.itemconfigure(self.group_labels[j,k],text=label+"   "+disp)
            for k in keys:
                token=f"g{j}:{k}";colors[token]=channel_color(self.colors,k)
                paths[token]=[tuple(v if i%2==0 else top+v*span for i,v in enumerate(run)) for run in base[k]]
        return paths,colors
    def project(self,rows,series,end,seconds):
        if not self.stacked:return series_paths(rows,series,end,seconds,self.rect)
        paths={}
        for signal in series:paths.update(series_paths(rows,[signal],end,seconds,self.lane_rects[signal[0]]))
        return paths
    def render(self,paths,colors,caption):
        c=self.canvas
        for key in set(self.pool)|set(paths):
            runs=paths.get(key,())
            items=self.pool.setdefault(key,[])
            # Recolor retained items, including hidden runs that may be reused later.
            if runs and self.line_colors.get(key)!=colors[key]:
                for item in items:c.itemconfigure(item,fill=colors[key])
                self.line_colors[key]=colors[key]
            before=self.visible.get(key,0)
            for i,coords in enumerate(runs):
                if i>=len(items):
                    items.append(c.create_line(*coords,fill=colors[key],width=TRACE_WIDTH,tags=("plot_trace",key)))
                    self.created_lines+=1
                else:
                    c.coords(items[i],*coords)
                    if i>=before:c.itemconfigure(items[i],state="normal")
            for i in range(len(runs),before):c.itemconfigure(items[i],state="hidden")
            self.visible[key]=len(runs)
            # Do not allow intermittent-fault fragments to grow the pool forever.
            if len(items)>max(64,len(runs)*2):
                for item in items[len(runs):]:c.delete(item)
                del items[len(runs):]
        if caption!=self.caption_text:
            c.itemconfigure(self.caption,text=caption);self.caption_text=caption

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
    """Flat coordinates. Preserve extrema and chronological endpoints per two pixels."""
    if len(points)<=max(64,int(width)*4):return tuple(points)
    out=[];i=0;n=len(points)
    while i<n:
        col=int(points[i]*.5);j=i+2;lowest=highest=i
        while j<n and int(points[j]*.5)==col:
            y=points[j+1]
            if y<points[lowest+1]:lowest=j
            elif y>points[highest+1]:highest=j
            j+=2
        if j-i<=8:out.extend(points[i:j])
        else:
            for pos in sorted({i,lowest,highest,j-2}):
                out.extend((points[pos],points[pos+1]))
        i=j
    return tuple(out)

def series_paths(rows,series,end_time,seconds,rect,lanes=None):
    """Share timestamp projection across all lanes. Keep gaps and real left-edge clipping."""
    left,_,right,_=rect
    width=right-left;start=end_time-seconds;sx=width/seconds
    projected=[(row,row["_t"],(row["_t"]-start)*sx+left) for row in rows]
    paths={}
    for key,_,scale,color in series:
        _,top,_,bottom=lanes[key] if lanes else rect
        low,high=limits(key) or (0,scale)
        sy=(bottom-top)/(high-low)
        segments=[];points=[];prev_t=None
        for row,t,x in projected:
            v=row.get(key)
            valid=type(v) in (int,float) and isfinite(v)
            if not valid or (prev_t is not None and (t-prev_t>3.5 or t<prev_t)):
                if len(points)>=4:segments.append(_envelope(points,width))
                points=[];prev_t=None
                if not valid:continue
            y=bottom if v<=low else top if v>=high else bottom-(v-low)*sy
            if left<=x<=right+1e-6:
                if not points and prev_t is not None and px<left<x:
                    points.extend((left,py+(y-py)*(left-px)/(x-px)))
                points.append(x if x<right else right);points.append(y)
            px,py,prev_t=x,y,t
        if len(points)>=4:segments.append(_envelope(points,width))
        paths[key]=segments
    return paths

def group_layout(width,height,groups):
    """Shared time axis, variable legend rows, minimum readable lane heights."""
    columns=max(1,min(4,(width-45)//125))
    minima=[104 if len(g["channels"])==1 and width>=235 else 86+47*ceil(len(g["channels"])/columns) for g in groups]
    logical=max(height,sum(minima)+24);extra=max(0,logical-24-sum(minima))
    result=[];y=5
    for i,(g,minimum) in enumerate(zip(groups,minima)):
        h=minimum+round(extra*(i+1)/len(groups))-round(extra*i/len(groups))
        legend_rows=ceil(len(g["channels"])/columns)
        top=y+(44 if len(g["channels"])==1 and width>=235 else 23+47*legend_rows)
        result.append((y,top,y+h-9,columns));y+=h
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
        key=(w,h,tuple(series),self.stacked)
        if self.size==key:return True
        self.size=key;left=43 if self.stacked else 33;right=w-8;top=9;bottom=h-21
        self.rect=(left,top,right,bottom);self.lane_rects={}
        self.readouts={};self.values={};self.cursor_lines=[];self.value_hits={}
        c=self.canvas;c.delete("plot_axes");self.axis_rebuilds+=1
        if self.stacked:
            lane=(bottom-top)/len(series)
            for j,(key,name,scale,color) in enumerate(series):
                low,scale=limits(key) or (0,scale)
                a=top+j*lane;room=lane>=85 and w>=230;lt=a+(39 if room else 23);lb=a+lane-8
                self.lane_rects[key]=(left,lt,right,lb)
                label=METRIC_BY_KEY[key][1] if room else name
                if room:
                    max_chars=max(8,(w-left-143)//9)
                    if len(label)>max_chars:label=label[:max_chars-1]+"…"
                    item=c.create_text(right,a+15,text="—",anchor="e",fill=color,font=font_spec(21),tags=("plot_axes",))
                    self.readouts[key]=[item];self.value_hits[item]=key
                    c.create_line(left,a+5,left,a+16,width=3,capstyle="round",fill=color,tags=("plot_axes",))
                else:
                    item=c.create_text(right,a+9,text="—",anchor="e",fill=color,font=font_spec(12),tags=("plot_axes",))
                    self.readouts[key]=[item];self.value_hits[item]=key
                c.create_text(left+(8 if room else 0),a+13 if room else a,text=label,anchor="w" if room else "nw",fill=color,font=font_spec(12) if room else self.font,tags=("plot_axes",))
                for i in range(3):
                    y=lt+(lb-lt)*i/2
                    c.create_line(left,y,right,y,fill=self.line_color,tags=("plot_axes",))
                    c.create_text(left-4,y,text=f"{scale-(scale-low)*i/2:g}",anchor="e",fill=self.muted,font=self.font,tags=("plot_axes",))
                for i in range(5):
                    x=left+(right-left)*i/4
                    c.create_line(x,lt,x,lb,dash=(2,4),fill=self.line_color,tags=("plot_axes",))
                item=c.create_line(left,lt,left,lb,fill=self.muted,dash=(5,3),state="hidden",tags=("plot_axes",))
                self.cursor_lines.append((item,lt,lb))
        else:
            if series and w>=160 and h>=112:
                cols=min(len(series),max(1,(right-left)//116))
                lines=ceil(len(series)/cols)
                stride=min(46,(h-75)//lines)
                if stride>=31:
                    for j,(key,name,_,color) in enumerate(series):
                        x=left+(j%cols)*(right-left)/cols
                        self.add_value(key,name,x,top+(j//cols)*stride,color,stride)
                    top+=stride*lines
                    self.rect=(left,top,right,bottom)
                    item=c.create_line(left,top,left,bottom,fill=self.muted,dash=(5,3),state="hidden",tags=("plot_axes",))
                    self.cursor_lines.append((item,top,bottom))
            for i in range(5):
                y=top+(bottom-top)*i/4
                c.create_line(left,y,right,y,fill=self.line_color,tags=("plot_axes",))
                c.create_text(left-4,y,text=str(100-i*25),anchor="e",fill=self.muted,font=self.font,tags=("plot_axes",))
                x=left+(right-left)*i/4
                c.create_line(x,top,x,bottom,fill=self.line_color,tags=("plot_axes",))
        self.caption=c.create_text(right,bottom+10,text="",anchor="e",fill=self.muted,font=self.font,tags=("plot_axes",))
        self.caption_text=None;c.tag_lower("plot_axes")
        return True
    def add_value(self,key,name,x,y,color,stride=47):
        c=self.canvas
        title=c.create_text(x,y,text=name,anchor="nw",fill=color,font=font_spec(9),tags=("plot_axes",))
        item=c.create_text(x,y+12,text="—",anchor="nw",fill=color,font=font_spec(min(20,(stride-12)*3//5)),tags=("plot_axes",))
        self.readouts.setdefault(key,[]).append(item)
        self.value_hits[item]=key;self.value_hits[title]=key
        return title
    def read_sample(self,rows,end,seconds,x=None):
        """Show only real samples near the cursor. Never fill gaps from adjacent frames."""
        if not self.readouts:return ""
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
        for key,items in self.readouts.items():
            value=row.get(key) if row else None
            unit,dp=METRIC_BY_KEY[key][2:]
            valid=type(value) in (float,int) and isfinite(value)
            label=f"{value:.{dp}f} {unit}".rstrip() if valid else "—"
            if label!=self.values.get(key):
                for item in items:self.canvas.itemconfigure(item,text=label)
                self.values[key]=label
        if not hovering:return ""
        return f"Cursor  −{end-row['_t']:.2f} s" if row else "Cursor  ·  No sample"

    def prepare_groups(self,w,h,groups):
        if w<120 or h<40 or not groups:return False
        self.grouped=True;self.stacked=False
        signature=(w,h,"groups",tuple((g["name"],tuple(g["channels"])) for g in groups))
        if self.size==signature:return True
        logical,bands=group_layout(w,h,groups)
        self.logical_height=logical
        self.size=signature;self.axis_rebuilds+=1
        c=self.canvas;c.delete("plot_axes");left=43;right=w-8;self.rect=(left,5,right,logical-19)
        self.group_rects=[];self.lane_rects={};self.group_labels={}
        self.readouts={};self.values={};self.cursor_lines=[];self.value_hits={}
        for j,(g,(y,top,bottom,cols)) in enumerate(zip(groups,bands)):
            native=native_group(g["channels"]);first=g["channels"][0]
            single=len(g["channels"])==1 and w>=235
            max_chars=max(6,(w-(174 if single else 70))//8)
            title=g["name"].upper()
            if len(title)>max_chars:title=title[:max_chars-1]+"…"
            if single:
                color=channel_color(self.colors,first)
                self.group_labels[j,first]=c.create_text(left,y+20,text=title,anchor="w",fill=color,font=font_spec(11),tags=("plot_axes",))
                item=c.create_text(right,y+19,text="—",anchor="e",fill=color,font=font_spec(23 if w>=300 else 18),tags=("plot_axes",))
                self.readouts.setdefault(first,[]).append(item);self.value_hits[item]=first
            else:
                c.create_text(left,y+1,text=title+("    /    %" if not native else ""),anchor="nw",fill="#e0ecf6",font=font_spec(11),tags=("plot_axes",))
                cols=min(cols,len(g["channels"]))
                for i,k in enumerate(g["channels"]):
                    x=left+(i%cols)*(right-left)/cols
                    self.group_labels[j,k]=self.add_value(k,SERIES_BY_KEY[k][1],x,y+21+(i//cols)*47,channel_color(self.colors,k))
            cursor=c.create_line(left,top,left,bottom,fill=self.muted,dash=(5,3),state="hidden",tags=("plot_axes",))
            self.cursor_lines.append((cursor,top,bottom))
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
        for item,key in getattr(self,"value_hits",{}).items():
            box=self.canvas.bbox(item)
            if box and box[0]<=x<=box[2] and box[1]<=y<=box[3]:return key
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
        lanes={}
        for _,r in selected:
            for k in r[4]:lanes.setdefault(k,r[:4])
        base=series_paths(rows,[SERIES_BY_KEY[k] for k in lanes],end,seconds,self.rect,lanes)
        paths={};colors={}
        for j,(_,top,_,bottom,keys) in selected:
            for k in keys:
                token=f"g{j}:{k}";colors[token]=channel_color(self.colors,k)
                _,a,_,b=lanes[k]
                if a==top and b==bottom:paths[token]=base[k]
                else:
                    ratio=(bottom-top)/(b-a)
                    paths[token]=[]
                    for run in base[k]:
                        new=list(run)
                        new[1::2]=[top+(y-a)*ratio for y in run[1::2]]
                        paths[token].append(tuple(new))
        return paths,colors
    def project(self,rows,series,end,seconds):
        return series_paths(rows,series,end,seconds,self.rect,self.lane_rects if self.stacked else None)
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
                    if hasattr(c,"tk"):c.tk.call(c._w,"coords",items[i],*coords)
                    else:c.coords(items[i],*coords)
                    if i>=before:c.itemconfigure(items[i],state="normal")
            for i in range(len(runs),before):c.itemconfigure(items[i],state="hidden")
            self.visible[key]=len(runs)
            # Do not allow intermittent-fault fragments to grow the pool forever.
            if len(items)>max(64,len(runs)*2):
                for item in items[len(runs):]:c.delete(item)
                del items[len(runs):]
        if caption!=self.caption_text:
            c.itemconfigure(self.caption,text=caption);self.caption_text=caption

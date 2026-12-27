"""Time-based plotting and retained canvas items. Input samples are never modified."""
from math import floor, isfinite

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
        signed=key in ("stft","ltft","ign")
        def flush():
            if len(points)>=2:
                segments.append(tuple(v for p in _envelope(points,width) for v in p))
        for row,x in projected:
            t=row["_t"];v=row.get(key)
            if not isinstance(v,(int,float)) or isinstance(v,bool) or not isfinite(v):
                flush();points=[];previous=None;continue
            frac=(v+scale)/(2*scale) if signed else v/scale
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

class RetainedPlot:
    """Reuse line items and axes; no delete/recreate per frame."""
    def __init__(self,canvas,line_color,muted,font):
        self.canvas=canvas;self.line_color=line_color;self.muted=muted;self.font=font
        self.size=None;self.rect=None;self.pool={};self.visible={};self.caption=None;self.caption_text=None
        self.axis_rebuilds=0;self.created_lines=0
    def prepare(self,w,h):
        if w<60 or h<40:return False
        if self.size==(w,h):return True
        self.size=(w,h);left=33;right=w-8;top=9;bottom=h-18
        self.rect=(left,top,right,bottom)
        c=self.canvas;c.delete("plot_axes");self.axis_rebuilds+=1
        for i in range(5):
            y=top+(bottom-top)*i/4
            c.create_line(left,y,right,y,fill=self.line_color,tags=("plot_axes",))
            c.create_text(left-4,y,text=str(100-i*25),anchor="e",fill=self.muted,font=self.font,tags=("plot_axes",))
            x=left+(right-left)*i/4
            c.create_line(x,top,x,bottom,fill=self.line_color,tags=("plot_axes",))
        self.caption=c.create_text(right,bottom+10,text="",anchor="e",fill=self.muted,font=self.font,tags=("plot_axes",))
        self.caption_text=None;c.tag_lower("plot_axes")
        return True
    def render(self,paths,colors,caption):
        c=self.canvas
        for key in set(self.pool)|set(paths):
            runs=paths.get(key,())
            items=self.pool.setdefault(key,[])
            before=self.visible.get(key,0)
            for i,coords in enumerate(runs):
                if i>=len(items):
                    items.append(c.create_line(*coords,fill=colors[key],width=2,tags=("plot_trace",key)))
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

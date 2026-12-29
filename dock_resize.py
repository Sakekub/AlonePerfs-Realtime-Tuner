"""Mouse resizing at a common map and graph edge. Pixel layout stays off the preset grid."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Split:
    axis:int
    pos:int
    gap:int
    start:int
    span:int
    before:tuple
    after:tuple
    lo:int
    hi:int

    def clamp(self,pos):
        return min(self.hi,max(self.lo,pos))

    def resize(self,rects,pos):
        result=dict(rects)
        delta=self.clamp(pos)-self.pos
        for key in self.before+self.after:
            r=list(rects[key])
            if key in self.before:r[self.axis+2]+=delta
            else:
                r[self.axis]+=delta
                r[self.axis+2]-=delta
            result[key]=tuple(r)
        return result

    def ratio(self,rects,pos,total):
        return self.resize(rects,pos)["graph"][self.axis+2]/max(1,total)

    def restore(self,rects,ratio,total):
        diff=round(total*ratio)-rects["graph"][self.axis+2]
        return self.resize(rects,self.pos+(diff if "graph" in self.before else -diff))

def divider(rects):
    a,b=rects["map"],rects["graph"]
    if not a or not b:return None
    for axis in (0,1):
        cross=1-axis
        first,last=sorted((a,b),key=lambda r:r[axis])
        pos=first[axis]+first[axis+2]
        gap=last[axis]-pos
        if not 1<=gap<=9:continue
        def crosses(r,t):
            return max(r[cross],t[cross])<min(r[cross]+r[cross+2],t[cross]+t[cross+2])
        if not crosses(first,last):continue
        before=tuple(k for k,r in rects.items() if r and r[axis]+r[axis+2]==pos and crosses(r,last))
        after=tuple(k for k,r in rects.items() if r and r[axis]==last[axis] and crosses(r,first))
        start=max(min(rects[k][cross] for k in side) for side in (before,after))
        end=min(max(rects[k][cross]+rects[k][cross+2] for k in side) for side in (before,after))
        minimum={"graph":(315,145),"map":(490,235),"telemetry":(230,140),"explorer":(170,200)}
        def room(side):
            return max(0,min(rects[k][axis+2]-minimum[k][axis] for k in side))
        lo=pos-room(before);hi=pos+room(after)
        # Custom layouts can have additional panes in the path of an expanding edge.
        for key,r in rects.items():
            if not r or key in before+after:continue
            if r[axis]>=pos and any(crosses(r,rects[k]) for k in before):
                hi=min(hi,r[axis]-gap)
            if r[axis]+r[axis+2]<=pos+gap and any(crosses(r,rects[k]) for k in after):
                lo=max(lo,r[axis]+r[axis+2])
        if lo<=pos<=hi and hi>lo:
            return Split(axis,pos,gap,start,end-start,before,after,lo,hi)

def preference_key(prefs,axis):
    page=prefs.get("active_page","Tuning")
    if page in ("Fuel","Ignition","Lambda"):page="Family"
    return ("width/" if axis==0 else "height/")+page

def resized(rects,prefs,width,height):
    split=divider(rects)
    if split:
        ratio=prefs.get("graph_splits",{}).get(preference_key(prefs,split.axis))
        if ratio is not None:return split.restore(rects,ratio,(width,height)[split.axis])
    return rects

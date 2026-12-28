"""Native map surface geometry; no GUI or ECU dependencies."""
import math

def highlight_color(base,accent,weight):
    a=bytes.fromhex(base[1:]);b=bytes.fromhex(accent[1:])
    rgb=tuple(round(x+(y-x)*weight) for x,y in zip(a,b))
    fill="#"+"".join(f"{v:02x}" for v in rgb)
    lin=lambda v:(v/255/12.92 if v/255<=.04045 else ((v/255+.055)/1.055)**2.4)
    luminance=sum(k*lin(v) for k,v in zip((.2126,.7152,.0722),rgb))
    return fill,"#000000" if luminance>.179 else "#ffffff"

def project_surface(cells,rows,cols,width,height,yaw=36,elevation=32,zoom=1,xaxis=None,yaxis=None):
    """Orthographic depth-sorted surface with demo-axis spacing. Invalid samples leave holes."""
    valid=[v for v in cells if v is not None and math.isfinite(v)]
    lo=min(valid,default=0);hi=max(valid,default=0)
    def axis(vals,n,span):
        if vals is not None and len(vals)==n and max(vals)>min(vals) and all(math.isfinite(v) for v in vals):
            mn,mx=min(vals),max(vals)
            return [span*((v-mn)/(mx-mn)-.5) for v in vals]
        return [span*(i/max(1,n-1)-.5) for i in range(n)]
    xs=axis(xaxis,cols,1.5);ys=axis(yaxis,rows,1)
    yaw=math.radians(yaw);el=math.radians(elevation)
    ca,sa=math.cos(yaw),math.sin(yaw);ce,se=math.cos(el),math.sin(el)
    def raw(x,y,z):
        u=x*ca-y*sa;v=x*sa+y*ca
        return u,v*se-z*ce,v*ce+z*se
    bounds=[raw(x,y,z) for x in (-.75,.75) for y in (-.5,.5) for z in (0,.85)]
    xmin=min(p[0] for p in bounds);xmax=max(p[0] for p in bounds);ymin=min(p[1] for p in bounds);ymax=max(p[1] for p in bounds)
    scale=max(1,min(max(1,width-76)/(xmax-xmin),max(1,height-65)/(ymax-ymin)))*zoom
    span_x=min(1.65,max(1.,(width-100)/(scale/zoom*(xmax-xmin)))) if zoom>0 else 1.
    def pt(x,y,z):
        u,v,d=raw(x,y,z)
        return width/2+(u-(xmin+xmax)/2)*scale*span_x,height/2+12+(v-(ymin+ymax)/2)*scale,d
    def line(a,b):return (*pt(*a)[:2],*pt(*b)[:2])
    grid=[line((x,min(ys),0),(x,max(ys),0)) for x in xs[::max(1,cols//6)]]
    grid.extend(line((min(xs),y,0),(max(xs),y,0)) for y in ys[::max(1,rows//6)])
    p0=(min(xs),min(ys),0)
    axes=[line(p0,(max(xs),min(ys),0)),line(p0,(min(xs),max(ys),0)),line(p0,(min(xs),min(ys),.85))]
    def label(a,b):
        x,y,_=pt(*a);u,v,_=pt(*b)
        return (min(width-30,max(30,x+(x-u)*.07)),min(height-10,max(25,y+(y-v)*.07+10)))
    labels=[label((max(xs),min(ys),0),p0),label((min(xs),max(ys),0),p0)]
    points={}
    for r,y in enumerate(ys):
        for k,x in enumerate(xs):
            v=cells[r*cols+k]
            if v is not None and math.isfinite(v):
                z=.08+.77*(v-lo)/(hi-lo) if hi>lo else .08
                points[(r,k)]=pt(x,y,z)
    faces=[]
    for r in range(rows-1):
        for k in range(cols-1):
            indices=[(r,k),(r,k+1),(r+1,k+1),(r+1,k)]
            if not all(i in points for i in indices):continue
            p=[points[i] for i in indices]
            faces.append((sum(v[2] for v in p)/4,tuple(z for v in p for z in v[:2]),sum(cells[i*cols+j] for i,j in indices)/4))
    faces.sort(key=lambda f:f[0])
    return {"points":points,"grid":grid,"axes":axes,"labels":labels,"faces":[(p,v) for _,p,v in faces]}

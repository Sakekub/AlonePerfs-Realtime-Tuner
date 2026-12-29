"""Native map surface geometry; no GUI or ECU dependencies."""
import math
from bisect import bisect_left

def screen_step(yaw,dr,dc):
    """Map a screen arrow to the closest axis on the rotated RPM/MAP plane.

    Use the plane, not the local Z gradient: a peak must never reverse navigation.
    Each sector uses a fixed pair of opposite steps, even at an exact diagonal.
    """
    turn=int(((yaw+45)%360)//90)
    return ((dr,dc),(-dc,dr),(-dr,-dc),(dc,-dr))[turn]


def highlight_color(base,accent,weight):
    a=bytes.fromhex(base[1:]);b=bytes.fromhex(accent[1:])
    rgb=tuple(round(x+(y-x)*weight) for x,y in zip(a,b))
    fill="#"+"".join(f"{v:02x}" for v in rgb)
    lin=lambda v:(v/255/12.92 if v/255<=.04045 else ((v/255+.055)/1.055)**2.4)
    luminance=sum(k*lin(v) for k,v in zip((.2126,.7152,.0722),rgb))
    return fill,"#000000" if luminance>.179 else "#ffffff"

def _axis(vals,n,span):
    if vals is not None and len(vals)==n and max(vals)>min(vals) and all(math.isfinite(v) for v in vals):
        mn,mx=min(vals),max(vals)
        return [span*((v-mn)/(mx-mn)-.5) for v in vals]
    return [span*(i/max(1,n-1)-.5) for i in range(n)]


class SurfaceMesh:
    """Build the stationary vertices, face identities and cell averages once per map."""
    def __init__(self,cells,rows,cols,xaxis=None,yaxis=None):
        valid=[v for v in cells if v is not None and math.isfinite(v)]
        lo=min(valid,default=0);hi=max(valid,default=0)
        self.limits=(lo,hi)
        self.span=hi-lo
        xs=_axis(xaxis,cols,1.5)
        ys=_axis(yaxis,rows,1)
        self.vertices={}
        for r,y in enumerate(ys):
            for k,x in enumerate(xs):
                v=cells[r*cols+k]
                if v is not None and math.isfinite(v):
                    z=.08+.77*(v-lo)/(hi-lo) if hi>lo else .08
                    self.vertices[r,k]=(x,y,z)
        self.faces=[]
        for r in range(rows-1):
            for k in range(cols-1):
                corners=((r,k),(r,k+1),(r+1,k+1),(r+1,k))
                if all(i in self.vertices for i in corners):
                    value=sum(cells[i*cols+j] for i,j in corners)/4
                    self.faces.append((corners,value))
        left,right=min(xs),max(xs)
        back,front=min(ys),max(ys)
        self.grid=[((x,back,0),(x,front,0)) for x in xs[::max(1,cols//6)]]
        self.grid.extend(((left,y,0),(right,y,0)) for y in ys[::max(1,rows//6)])
        origin=(left,back,0)
        self.axes=[(origin,end) for end in ((right,back,0),(left,front,0),(left,back,.85))]

    def project(self,width,height,yaw=36,elevation=32,zoom=1,*,retain=False):
        angle=math.radians(yaw);el=math.radians(elevation)
        ca,sa=math.cos(angle),math.sin(angle);ce,se=math.cos(el),math.sin(el)
        # Fit the bounding box of the rotated unit surface. This also centres flat tables.
        size_x=1.5*abs(ca)+abs(sa)
        size_y=(1.5*abs(sa)+abs(ca))*abs(se)+.85*abs(ce)
        fit=max(1,min(max(1,width-76)/size_x,max(1,height-65)/size_y))
        scale=fit*zoom
        sx=scale*min(1.65,max(1.,(width-100)/(fit*size_x))) if zoom>0 else scale
        cx,cy=width/2,height/2+12+.425*ce*scale
        def pt(x,y,z):
            u=x*ca-y*sa;v=x*sa+y*ca
            return cx+u*sx,cy+(v*se-z*ce)*scale,v*ce+z*se
        def line(a,b):
            return (*pt(*a)[:2],*pt(*b)[:2])
        axes=[line(a,b) for a,b in self.axes]
        labels=[(min(width-30,max(30,x+(x-u)*.07)),min(height-10,max(25,y+(y-v)*.07+10)))
                for u,v,x,y in axes[:2]]
        points={key:pt(*vertex) for key,vertex in self.vertices.items()}
        depth=[]
        faces=[]
        for corners,value in self.faces:
            a,b,c,d=corners
            a,b,c,d=points[a],points[b],points[c],points[d]
            depth.append(a[2]+b[2]+c[2]+d[2])
            faces.append(((a[0],a[1],b[0],b[1],c[0],c[1],d[0],d[1]),value))
        order=sorted(range(len(faces)),key=depth.__getitem__)
        frame=dict(points=points,grid=[line(a,b) for a,b in self.grid],axes=axes,labels=labels,
                    order=order,faces=[faces[i] for i in order])
        if retain:frame.update(project_point=pt,depth=depth)
        return frame


def project_surface(cells,rows,cols,width,height,yaw=36,elevation=32,zoom=1,xaxis=None,yaxis=None):
    """One-shot projection for callers without a retained mesh."""
    return SurfaceMesh(cells,rows,cols,xaxis,yaxis).project(width,height,yaw,elevation,zoom)


def stationary_faces(previous, target):
    """Longest in-order subsequence of the old depth order within the new one."""
    positions={face:i for i,face in enumerate(previous)}
    ends=[];chain=[];parents={}
    for face in target:
        old=positions[face]
        slot=bisect_left(ends,old)
        parents[face]=chain[slot-1] if slot else None
        if slot==len(ends):ends.append(old);chain.append(face)
        else:ends[slot]=old;chain[slot]=face
    stationary=set()
    face=chain[-1] if chain else None
    while face is not None:
        stationary.add(face);face=parents[face]
    return stationary


class SurfaceLayer:
    """Retain one Tk polygon per face. Moving the camera never recreates canvas items."""
    def __init__(self,canvas,mesh,w,h,camera,colors,labels,font,tint):
        self.mesh=mesh
        self.size=(w,h)
        self.camera=camera
        line,outline,muted,fg=colors
        frame=mesh.project(w,h,*camera,retain=True)
        self.project_point=frame["project_point"]
        self.depth=frame["depth"]
        self.grid=[canvas.create_line(*p,fill=line) for p in frame["grid"]]
        self.faces=[None]*len(mesh.faces)
        self.fills=[None]*len(mesh.faces)
        self.adjacent={}
        for i,(corners,_) in enumerate(mesh.faces):
            for key in corners:self.adjacent.setdefault(key,[]).append(i)
        self.order=frame["order"]
        for index,(points,value) in zip(self.order,frame["faces"]):
            self.fills[index]=tint(value)
            self.faces[index]=canvas.create_polygon(*points,fill=self.fills[index],outline=outline,
                                                    width=1,tags="surface")
        self.face_ids=set(self.faces)
        self.axes=[canvas.create_line(*p,fill=muted,width=1) for p in frame["axes"]]
        self.labels=[canvas.create_text(*p,text=name,fill=fg,font=font,anchor="center")
                     for p,name in zip(frame["labels"],labels)]
        canvas.surface_points=frame["points"] if self.faces else {}

    def pick(self,canvas,x,y,radius=8):
        # Resolve close hits in screen space and skip points behind a fold.
        candidates=[]
        for key,(px,py,depth) in canvas.surface_points.items():
            d=(px-x)**2+(py-y)**2
            if d<=radius**2 and key in self.adjacent:
                candidates.append((d,-depth,key,px,py))
        for _,_,key,px,py in sorted(candidates):
            hits=canvas.find_overlapping(px-.25,py-.25,px+.25,py+.25)
            top=next((item for item in reversed(hits) if item in self.face_ids),None)
            if top is None or any(self.faces[i]==top for i in self.adjacent[key]):
                return key
        return None

    def height_pixels(self,canvas):
        # The vertical axis represents .85 units, while data spans .77 units.
        _,y,_,top=canvas.coords(self.axes[2])
        return max(1,(y-top)*.77/.85)

    def preview(self,canvas,key,py):
        """Update only incident faces, leaving the authoritative mesh untouched."""
        px,_,depth=canvas.surface_points[key]
        canvas.surface_points[key]=(px,py,depth)
        for i in self.adjacent[key]:
            corners,_=self.mesh.faces[i]
            canvas.coords(self.faces[i],*(pos for corner in corners for pos in canvas.surface_points[corner][:2]))

    def update_values(self,canvas,table,changed,limits,tint,translated=False):
        """Keep the camera and topology. Reproject only vertices whose height changed."""
        mesh=self.mesh
        cells,cols=table.cells,table.cols
        lo,hi=limits
        rescale=limits!=mesh.limits
        shift=lo-mesh.limits[0]
        mesh.limits=limits
        mesh.span=hi-lo
        if translated:
            # A uniform offset affects the legend and values but not the normalized shape.
            mesh.faces=[(corners,value+shift) for corners,value in mesh.faces]
            return
        keys=mesh.vertices if rescale else (divmod(i,cols) for i in changed)
        dirty=set()
        moved=set()
        points=canvas.surface_points
        for key in keys:
            x,y,old=mesh.vertices[key]
            v=cells[key[0]*cols+key[1]]
            z=.08+.77*(v-lo)/mesh.span if mesh.span else .08
            neighbors=self.adjacent.get(key,())
            dirty.update(neighbors)
            if abs(old-z)>1.e-12:
                mesh.vertices[key]=(x,y,z)
                points[key]=self.project_point(x,y,z)
                moved.update(neighbors)
        call,path=canvas.tk.call,canvas._w
        for index in dirty:
            corners,old=mesh.faces[index]
            a,b,c,d=corners
            value=(cells[a[0]*cols+a[1]]+cells[b[0]*cols+b[1]]+
                   cells[c[0]*cols+c[1]]+cells[d[0]*cols+d[1]])/4
            mesh.faces[index]=(corners,value)
            item=self.faces[index]
            fill=tint(value)
            if fill!=self.fills[index]:
                call(path,"itemconfigure",item,"-fill",fill)
                self.fills[index]=fill
            if index in moved:
                a,b,c,d=points[a],points[b],points[c],points[d]
                self.depth[index]=a[2]+b[2]+c[2]+d[2]
                call(path,"coords",item,a[0],a[1],b[0],b[1],c[0],c[1],d[0],d[1])
        if moved:
            order=sorted(range(len(self.faces)),key=self.depth.__getitem__)
            if self.order!=order:
                # For a bulk edit, reinsert just the faces that changed depth order.
                if len(moved)>32:moved=set(order)-stationary_faces(self.order,order)
                previous=self.grid[-1]
                for i in order:
                    if i in moved:call(path,"raise",self.faces[i],previous)
                    previous=self.faces[i]
                self.order=order

    def move(self,canvas,camera):
        if camera==self.camera:return False
        frame=self.mesh.project(*self.size,*camera,retain=True)
        self.project_point=frame["project_point"]
        self.depth=frame["depth"]
        # coords() also converts a Tcl result back to a Python list. These are writes only.
        call=canvas.tk.call
        path=canvas._w
        for item,p in zip(self.grid,frame["grid"]):
            call(path,"coords",item,*p)
        stationary=stationary_faces(self.order,frame["order"]) if self.order!=frame["order"] else None
        previous=self.grid[-1]
        for index,(p,_) in zip(frame["order"],frame["faces"]):
            item=self.faces[index]
            call(path,"coords",item,*p)
            # Keep the mesh between the grid and all overlays, even from behind.
            if stationary is not None and index not in stationary:call(path,"raise",item,previous)
            previous=item
        for items,coords in ((self.axes,frame["axes"]),(self.labels,frame["labels"])):
            for item,p in zip(items,coords):call(path,"coords",item,*p)
        canvas.surface_points=frame["points"] if self.faces else {}
        self.camera=camera
        self.order=frame["order"]
        return True

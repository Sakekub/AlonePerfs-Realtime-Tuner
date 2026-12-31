"""Interaction for the retained 3D surface, shared by all map layouts."""
from dataclasses import dataclass
from display_precision import axis_text
from font_style import font_spec, table_spec


@dataclass
class PointGesture:
    canvas: object
    layer: object
    table: object
    key: tuple
    start_y: float
    vertex_y: float
    old: float
    current: float
    browse: bool
    pixels: float
    span: float

    def value_at(self,y):
        delta=self.start_y-y
        if abs(delta)<3:return self.old
        value=self.old+delta*self.span/self.pixels
        return round(max(self.table.lo,min(self.table.hi,value)),self.table.dp)


class SurfaceEditor:
    def __init__(self,app):
        self.app=app
        self.drag=None

    def canvas(self):
        a=self.app
        if a.view=="3D":return a.canvas
        if a.view in ("Split","Stack"):return a.preview

    def hover(self,event):
        c=event.widget
        if c is not self.canvas() or self.drag:return
        layer=getattr(c,"surface_layer",None)
        if not layer:return
        key=layer.pick(c,c.canvasx(event.x),c.canvasy(event.y))
        if getattr(c,"hover_key",None)==key:return
        c.hover_key=key
        c.delete("vertex_hover")
        if key is not None:
            x,y,_=c.surface_points[key]
            c.create_oval(x-5,y-5,x+5,y+5,fill="#122130",outline="#7fe8ff",width=2,tags="vertex_hover")

    def clear(self,c):
        c.hover_key=None
        c.delete("vertex_hover","point_tip")
        c.point_tip=None

    def label(self,c,key,value,original=None):
        a=self.app
        m=a.ws.active
        r,k=key
        if key not in c.surface_points:return
        x,y,_=c.surface_points[key]
        title=(f"{m.x[k]} rpm   /   {m.y[r]} kPa" if a.ws.sha is None or (getattr(m,"j040",False) and getattr(m,"log_axes",None) is not None) or getattr(m,"bin_axes",False) else f"Row {r+1}   /   Column {k+1}")
        if hasattr(m,"kp_axes"):
            title=f"X  {axis_text(m,0,m.x[k])} {m.kp_axes[0]}   /   Y  {axis_text(m,1,m.y[r])} {m.kp_axes[1]}"
        text=f"{value:.{m.display_dp}f} {m.unit}"
        if original is not None and original!=value:
            text=f"{original:.{m.display_dp}f}  →  {text}"
        elif not a.can_edit_values():text+="   ·   Locked"
        if not getattr(c,"point_tip",None):
            c.point_tip=(
                c.create_rectangle(0,0,1,1,fill="#0c1924",outline="#5bdde8",tags="point_tip"),
                c.create_text(0,0,anchor="nw",font=table_spec(9),fill="#b9cfdd",tags="point_tip"),
                c.create_text(0,0,anchor="nw",font=font_spec(12),fill="#74ffe4",tags="point_tip"))
        box,head,body=c.point_tip
        c.itemconfigure(head,text=title)
        c.itemconfigure(body,text=text)
        b1,b2=c.bbox(head),c.bbox(body)
        w=max(b1[2]-b1[0],b2[2]-b2[0])+20
        h1=b1[3]-b1[1]
        h=h1+b2[3]-b2[1]+13
        cw,ch=c.surface_layer.size
        left=x+15 if x+15+w<cw-5 else x-15-w
        left=max(4,min(left,cw-w-4))
        top=max(4,min(y-h-12 if y>=h+16 else y+12,ch-h-4))
        c.coords(box,left,top,left+w,top+h)
        c.coords(head,left+9,top+5)
        c.coords(body,left+9,top+h1+6)
        c.tag_raise("point_tip")

    def selected_label(self,original=None):
        c=self.canvas()
        a=self.app
        if c is None or not a.ws.active or getattr(c,"surface_map",None) is not a.ws.active:return
        r,k=a.ws.sel[2:]
        value=a.ws.active.cells[r*a.ws.active.cols+k]
        if value is not None:self.label(c,(r,k),value,original)

    def select(self,c,key):
        a=self.app
        if a.view=="3D":
            a.ws.select(*key,*key)
            a.move_point(c,a.ws.sel)
            a.inspector.show(a.ws.active,a.ws.sel,a.ws.sha is not None)
        else:
            a.selection_changed((*key,*key))
            a.reveal_cell(*key)
        self.selected_label()

    def begin(self,c,e):
        a=self.app
        a.flush_values()
        c.focus_set()
        self.clear(c)
        layer=getattr(c,"surface_layer",None)
        m=a.ws.active
        if layer is None or not m or c.surface_map is not m:return False
        if a.surface_job is not None:a.flush_surface()
        key=layer.pick(c,c.canvasx(e.x),c.canvasy(e.y))
        if key is None:return False
        self.select(c,key)
        value=m.cells[key[0]*m.cols+key[1]]
        span=layer.mesh.span or max(1.,100*10**(-m.dp))
        self.drag=PointGesture(c,layer,m,key,e.y,c.surface_points[key][1],value,value,
                               bool(getattr(e,"state",0)&1) or not a.can_edit_values(),
                               layer.height_pixels(c),span)
        return True

    def valid(self,g):
        a=self.app
        return (g.table is a.ws.active and g.canvas is self.canvas() and g.canvas.surface_layer is g.layer
                and a.ws.sel==(*g.key,*g.key) and a.can_edit_values()
                and g.table.cells[g.key[0]*g.table.cols+g.key[1]]==g.old)

    def motion(self,e):
        g=self.drag
        if not g:return
        a=self.app
        c=g.canvas
        if g.browse:
            key=g.layer.pick(c,c.canvasx(e.x),c.canvasy(e.y),radius=18)
            if key is not None and key!=g.key:
                self.select(c,key)
                g.key=key
            return
        if not self.valid(g):return self.cancel()
        value=g.value_at(e.y)
        if value==g.current:return
        g.current=value
        g.layer.preview(c,g.key,g.vertex_y-(value-g.old)*g.pixels/g.span)
        a.move_point(c,a.ws.sel)
        self.label(c,g.key,value,g.old)
        if a.map_geom:
            i=g.key[0]*g.table.cols+g.key[1]
            a.canvas.itemconfigure(f"cell_{i}",text=f"{value:.{g.table.display_dp}f}")

    def finish(self,e):
        if e is None:return self.cancel()
        self.motion(e)
        g=self.drag
        self.drag=None
        if not g or g.browse or g.current==g.old:return "break"
        if self.valid(g):
            a=self.app
            # At an extremum normalization can leave this vertex exactly where it started.
            g.layer.preview(g.canvas,g.key,g.vertex_y)
            try:changed=a.ws.edit("set",g.current,a.mode,a.phase)
            except ValueError as exc:
                from tkinter import messagebox
                a.draw_map()
                messagebox.showwarning("Edit",str(exc),parent=a.root)
                return "break"
            if not changed and hasattr(g.table,"kp_number"):
                a.draw_map()
                return "break"
            a.request_values()
            a.flush_values()
        else:self.app.draw_map()
        return "break"

    def cancel(self,event=None):
        g=self.drag
        if g:
            self.drag=None
            self.clear(g.canvas)
            if not g.browse and g.current!=g.old:self.app.draw_map()
            return "break"
        c=self.canvas()
        if event is not None and c is not None and getattr(c,"point_tip",None):
            self.clear(c)
            return "break"

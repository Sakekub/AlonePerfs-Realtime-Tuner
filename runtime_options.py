"""Native Runtime control and transient menu, shared by Options and right-click."""
import studio_colors as theme_ui
import tkinter as tk
from font_style import new_font
from modern_ui import FlatButton, RuntimeBoard, blend_color, rounded


def scale_for(widget):
    return max(1., min(2.5, widget.winfo_fpixels("1p") / (96 / 72)))


def icon(c, kind, x, y, scale, color, surface):
    """Small line icons on a 24-unit grid, independent of installed symbol fonts."""
    def pt(a, b):
        return x + (a-12)*scale, y + (b-12)*scale

    def line(*points):
        c.create_line(*(pt(a,b) for a,b in points), fill=color, width=max(1,1.65*scale),
                      capstyle="round", joinstyle="round")

    if kind == "sliders":
        for v, u in ((6,8),(12,16),(18,10)):
            line((2,v),(22,v))
            c.create_oval(*pt(u-2,v-2),*pt(u+2,v+2),fill=surface,outline=color,width=1.5*scale)
    elif kind == "color":
        c.create_oval(*pt(4,4),*pt(20,20),outline=color,width=1.6*scale)
        c.create_oval(*pt(7,7),*pt(17,17),fill=color,outline="")
    elif kind == "designer":
        line((13,4),(4,4),(4,20),(20,20),(20,13))
        line((9,15),(10,11),(19,2),(22,5),(13,14),(9,15))
        line((17,4),(20,7))
    elif kind == "collapse":
        line((3,6),(12,14),(21,6))
        line((3,19),(21,19))
    elif kind == "wave":
        line((1,13),(6,13),(10,3),(14,21),(18,10),(20,13),(23,13))
    elif kind == "right":
        line((10,7),(15,12),(10,17))
    elif kind == "up":
        line((7,14),(12,9),(17,14))
    else:
        line((7,10),(12,15),(17,10))


class RuntimeButton(FlatButton):
    """Retain the toolbar's button semantics, including its drag exclusions."""
    def __init__(self, parent, command, palette, collapse=False):
        self.collapse = collapse
        self.icon_only = False
        self.posted = False
        self.scale = scale_for(parent)
        self.gold = theme_ui.PALE if int(palette[0][1:3],16) < 144 else "#855919"
        _, _, card, border, fg, muted, *_ = palette
        super().__init__(parent,"Collapse" if collapse else "Options",command,card,fg,border,muted,size=13)
        self.configure(width=round((32 if collapse else 120)*self.scale),
                       height=round(33*self.scale))
        if not collapse:
            self.bind("<Down>", self.invoke_event)

    def set_compact(self, compact):
        if compact != self.icon_only:
            self.icon_only = compact
            self.configure(width=round((36 if compact else 120)*self.scale))

    def paint(self):
        if not self.winfo_exists():return
        w,h = self.winfo_width(),self.winfo_height()
        if w<5 or h<5:return
        s = self.scale
        self.delete("all")
        hot = self._inside or self._focus or self.posted
        tint = self.gold if hot or not self.collapse else self._disabled
        bg = blend_color(self.master.cget("bg"),tint,.13 if hot else .055)
        edge = tint if hot else blend_color(bg,tint,.42 if not self.collapse else .17)
        rounded(self,1,1,w-1,h-1,8*s,fill=bg,outline=edge,width=1)
        if self.collapse:
            icon(self,"collapse",w/2,h/2,.84*s,tint,bg)
        elif self.icon_only:
            icon(self,"sliders",w/2,h/2,.92*s,tint,bg)
        else:
            icon(self,"sliders",18*s,h/2,.84*s,tint,bg)
            self.create_text(w/2+2*s,h/2,text=self._text,font=self._font,fill=tint if hot else self._fg)
            icon(self,"up" if self.posted else "down",w-16*s,h/2,.89*s,tint,bg)


class RuntimeOptions:
    """One local grab. Release before launching an editor with its own grab."""
    def __init__(self, app, event=None, widget_key=None):
        self.app = app
        self.button = app.runtime_options
        self.root = app.root
        self.previous = self.root.focus_get()
        self.style = app.prefs["runtime_style"]
        self.current = RuntimeBoard.STYLES.index(self.style)
        self.hover = None
        self.keyboard = None if event or self.previous != self.button else self.current
        self.actions = []
        self.color_key = widget_key
        if widget_key is not None and self.style=="Custom":
            self.actions.append(("sliders","Customize this widget",lambda:app.open_runtime_designer(widget_key)))
        if self.style != "Custom":
            self.actions.append(("sliders","Select runtime values",app.runtime_select))
        self.actions += [("designer","Runtime designer",app.open_runtime_designer),
                         ("color","Channel colors",lambda:app.open_channel_colors(widget_key)),
                         ("collapse","Collapse panel",lambda:app.toggle_panel("telemetry"))]
        self.panel = tk.Toplevel(self.root)
        p = self.panel
        p.withdraw()
        p.transient(self.root)
        p.overrideredirect(True)
        self.s = self.button.scale
        _,base,card,edge,self.ink,self.muted,*_ = app.runtime_board_palette
        self.bg = blend_color(base,card,.18)
        self.tile = blend_color(self.bg,card,.75)
        self.rule = blend_color(edge,self.muted,.14)
        self.gold = self.button.gold
        self.width = 388
        self.height = 155 + len(self.actions)*48 + 18
        self.fonts = {n:new_font(n,p) for n in (11,12,14,18)}
        w,h = round(self.width*self.s),round(self.height*self.s)
        self.canvas = tk.Canvas(p,bg=self.bg,bd=0,highlightthickness=0,width=w,height=h)
        self.canvas.pack(fill="both",expand=True)
        self.draw()
        # Keep the originating button and the bottom edge of the screen clear.
        gap = round(6*self.s)
        if event:
            x,top,bottom = event.x_root,event.y_root,event.y_root
        else:
            top = self.button.winfo_rooty()
            bottom = top+self.button.winfo_height()
            x = self.button.winfo_rootx()+self.button.winfo_width()-w
        sw,sh = p.winfo_screenwidth(),p.winfo_screenheight()
        y = bottom+gap if bottom+gap+h <= sh-gap else top-h-gap
        x = max(gap,min(x,sw-w-gap))
        y = max(gap,min(y,sh-h-gap))
        p.geometry(f"{w}x{h}+{x}+{y}")
        p.bind("<Motion>",self.motion)
        p.bind("<Leave>",lambda e:self.highlight(None))
        p.bind("<ButtonPress>",self.click)
        p.bind("<KeyPress>",self.key)
        p.bind("<FocusOut>",lambda e:self.close(restore=False))
        self.button.posted = True
        self.button.paint()
        app.runtime_popup = self
        p.deiconify()
        p.lift()
        if not p.winfo_viewable():p.wait_visibility()
        p.grab_set()
        p.focus_force()

    def box(self,x,y,w,h,color,border=None,r=8):
        s = self.s
        rounded(self.canvas,x*s,y*s,(x+w)*s,(y+h)*s,r*s,fill=color,outline=border or color,width=1)

    def label(self,x,y,text,size,color,anchor="w"):
        self.canvas.create_text(x*self.s,y*self.s,text=text,anchor=anchor,
                                font=self.fonts[size],fill=color)

    def glyph(self,kind,x,y,color,bg,factor=1):
        icon(self.canvas,kind,x*self.s,y*self.s,self.s*factor,color,bg)

    def miniature(self,n,x,y,color,bg):
        # Miniature previews use the actual row, bar and widget arrangements.
        dim = blend_color(bg,color,.33)
        if n==0:
            for i,length in enumerate((12,20,16)):
                self.box(x-22,y-10+i*9,length,2.5,dim,r=1)
                self.box(x+9,y-10+i*9,13,2.5,color,r=1)
        elif n==1:
            for i,height in enumerate((14,21,10)):
                left = x-22+i*16
                self.box(left,y-11,11,22,dim,r=2)
                self.box(left,y+11-height,11,height,color,r=2)
        else:
            for a,b,w,h,fill in ((-21,-11,17,22,color),(-1,-11,22,9,dim),(-1,1,22,10,color)):
                self.box(x+a,y+b,w,h,fill,r=2)

    def draw(self):
        c,s = self.canvas,self.s
        c.delete("all")
        w,h = self.width,self.height
        self.box(1,1,w-2,h-2,self.bg,blend_color(self.rule,self.gold,.30),r=12)
        self.glyph("wave",32,30,self.gold,self.bg)
        self.label(53,29,"Runtime display",18,self.ink)
        count = len(self.app.runtime_signals())
        unit = "channel" if count==1 else "channels"
        self.label(w-21,30,f"{count} {unit}",12,self.muted,"e")
        focus = self.hover if self.hover is not None else self.keyboard
        self.targets = []
        for i,name in enumerate(RuntimeBoard.STYLES):
            x = 16+i*121
            selected,hot = i==self.current,i==focus
            tint = self.gold if selected else self.muted
            fill = blend_color(self.tile,tint,.14 if selected else .085 if hot else 0)
            line = self.gold if selected else self.muted if hot else self.rule
            self.box(x,58,114,80,fill,line)
            self.miniature(i,x+57,85,tint,fill)
            self.label(x+57,116,name,12,self.gold if selected else self.ink,"center")
            if selected:self.box(x+41,135,32,3,self.gold,r=1)
            self.targets.append((x,58,x+114,138))
        for j,(kind,name,_) in enumerate(self.actions):
            last = j==len(self.actions)-1
            y = 178+j*48+(7 if last else 0)
            hot = focus == j+3
            if last:c.create_line(20*s,(y-28)*s,(w-20)*s,(y-28)*s,fill=self.rule)
            fill = blend_color(self.bg,self.gold,.11) if hot else self.bg
            if hot:self.box(12,y-21,w-24,42,fill)
            tint = self.muted if last and not hot else self.gold
            if kind=="color":tint=self.app.channel_color(self.color_key)
            self.glyph(kind,35,y,tint,fill,.94)
            self.label(61,y,name,14,self.gold if hot else self.muted if last else self.ink)
            if not last:self.glyph("right",w-34,y,self.gold if hot else self.muted,fill,.88)
            self.targets.append((12,y-21,w-12,y+21))
        if self.keyboard is not None and self.hover is None:
            a,b,d,e = self.targets[self.keyboard]
            rounded(c,(a-2)*s,(b-2)*s,(d+2)*s,(e+2)*s,10*s,
                    fill="",outline=self.gold,dash=(3,3))

    def hit(self,e):
        x = (e.x_root-self.panel.winfo_rootx())/self.s
        y = (e.y_root-self.panel.winfo_rooty())/self.s
        if not (0<=x<self.width and 0<=y<self.height):return -1
        return next((i for i,(a,b,d,f) in enumerate(self.targets) if a<=x<d and b<=y<f),None)

    def highlight(self,i):
        if i==self.hover or self.app.runtime_popup is not self:return
        self.hover = i
        self.canvas.configure(cursor="hand2" if i is not None else "arrow")
        self.draw()

    def motion(self,e):
        i = self.hit(e)
        self.highlight(None if i==-1 else i)

    def click(self,e):
        i = self.hit(e)
        if i==-1 or e.num==3:self.close()
        elif e.num==1 and i is not None:self.choose(i)
        return "break"

    def key(self,e):
        k = e.keysym
        i = self.keyboard if self.keyboard is not None else self.current
        if k=="Escape":self.close()
        elif k in ("Return","KP_Enter","space"):self.choose(i)
        else:
            if k in ("Left","Right"):i=((i if i<3 else self.current)+(1 if k=="Right" else -1))%3
            elif k=="Down":i=3 if i<3 else self.current if i==len(self.targets)-1 else i+1
            elif k=="Up":i=len(self.targets)-1 if i<3 else self.current if i==3 else i-1
            elif k in ("Tab","ISO_Left_Tab"):i=(i+(-1 if e.state&1 or k=="ISO_Left_Tab" else 1))%len(self.targets)
            else:return "break"
            self.keyboard,self.hover = i,None
            self.draw()
        return "break"

    def choose(self,i):
        self.close()
        if i>=3:self.actions[i-3][2]()
        elif i!=self.current:self.app.configure_runtime(self.app.prefs["telemetry_signals"],RuntimeBoard.STYLES[i])

    def close(self,restore=True):
        if self.app.runtime_popup is not self:return
        self.app.runtime_popup = None
        self.panel.grab_release()
        self.panel.destroy()
        self.button.posted = False
        self.button.paint()
        if restore:
            target = self.previous if self.previous and self.previous.winfo_ismapped() else self.button
            target.focus_set()

"""Native Datalog splitter with release-time persistence."""
import tkinter as tk
from dock_resize import divider,preference_key
from font_style import font_spec

class DockHandle(tk.Frame):
    def __init__(self,app,base,muted,accent):
        super().__init__(app.body,bg=base,bd=0,highlightthickness=0)
        self.app=app;self.base=base;self.accent=accent;self.muted=muted
        self.mark=tk.Frame(self,bg=muted)
        self.badge=tk.Label(app.body,font=font_spec(10),padx=10,pady=4,bg="#132435",fg="#ecf8ff")
        self.drag=None;self.pending=None;self.split=None
        for widget in (self,self.mark):
            widget.bind("<Enter>",lambda e:self.highlight(True))
            widget.bind("<Leave>",lambda e:self.highlight(bool(self.drag)))
            widget.bind("<Button-1>",self.begin)
            widget.bind("<B1-Motion>",self.move)
            widget.bind("<ButtonRelease-1>",self.finish)
            widget.bind("<Double-Button-1>",self.reset)
        self.bind("<Escape>",self.cancel)
        self.bind("<Destroy>",lambda e:self.clear_pending())

    def highlight(self,on):
        self.mark.config(bg=self.accent if on else self.muted)

    def arrange(self,rects):
        self.rects=rects
        self.split=split=divider(rects)
        if not split:
            self.place_forget()
            return
        horizontal=split.axis==1
        cursor="sb_v_double_arrow" if horizontal else "sb_h_double_arrow"
        self.config(cursor=cursor);self.mark.config(cursor=cursor)
        if horizontal:
            self.place(x=split.start,y=split.pos,width=split.span,height=split.gap)
        else:self.place(x=split.pos,y=split.start,width=split.gap,height=split.span)
        self.mark.place(relx=.5,rely=.5,anchor="center",width=44 if horizontal else 3,height=3 if horizontal else 44)
        self.lift()
        if self.drag:
            a=split.axis+2
            self.badge.config(text=f'Map   {rects["map"][a]} px     /     Datalog   {rects["graph"][a]} px')
            self.badge.place(relx=.5,y=8,anchor="n")
            self.badge.lift()

    def usable(self):
        return self.split and self.app.can_switch_workspace() and not self.app.map_focus and self.app.prefs["active_page"]!="Logging"

    def begin(self,event):
        if not self.usable():return
        self.app.end_map_drag()
        s=self.split
        self.drag=(s,self.rects,(event.x_root,event.y_root)[s.axis],
                   (self.app.body.winfo_width(),self.app.body.winfo_height())[s.axis],
                   dict(self.app.prefs["graph_splits"]))
        self.target=s.pos
        self.focus_set();self.grab_set()
        self.highlight(True)
        return "break"

    def move(self,event):
        if not self.drag:return
        s,_,start,_,_=self.drag
        self.target=s.clamp(s.pos+(event.x_root,event.y_root)[s.axis]-start)
        if self.pending is None:self.pending=self.after(15,self.apply)
        return "break"

    def apply(self):
        self.pending=None
        if not self.drag:return
        s,rects,_,total,original=self.drag
        prefs=self.app.prefs
        values=dict(original)
        if self.target!=s.pos:values[preference_key(prefs,s.axis)]=s.ratio(rects,self.target,total)
        prefs["graph_splits"]=values
        self.app.place_workspace()

    def clear_pending(self):
        if self.pending is not None:
            self.after_cancel(self.pending);self.pending=None

    def finish(self,event=None):
        if not self.drag:return
        if event:self.move(event)
        self.clear_pending()
        self.apply()
        changed=self.app.prefs["graph_splits"]!=self.drag[-1]
        self.drag=None
        self.grab_release();self.badge.place_forget();self.highlight(False)
        self.app.canvas.focus_set()
        self.app.place_workspace()
        self.app.redraw_after_resize()
        if changed:self.app.save_display_preferences()
        return "break"

    def cancel(self,event=None):
        if self.drag:
            self.target=self.drag[0].pos
            return self.finish()

    def reset(self,event=None):
        if self.drag:self.cancel()
        if not self.usable():return
        prefs=self.app.prefs
        values=dict(prefs["graph_splits"])
        values.pop(preference_key(prefs,self.split.axis),None)
        prefs["graph_splits"]=values
        self.app.place_workspace();self.app.save_display_preferences()
        self.app.canvas.focus_set()
        return "break"

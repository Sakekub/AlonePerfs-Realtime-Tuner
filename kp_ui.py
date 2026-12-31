"""Session-only KP browser. It never installs external definitions as writable maps."""
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from pathlib import Path

import kp_import as kp
from display_precision import axis_places,compact
import kp_editor
from font_style import font_spec


def choose(app, ui, previous=None):
    parent = previous.win if previous else app.root
    path = filedialog.askopenfilename(parent=parent, title="Import WinOLS MapPack",
                                      filetypes=[("WinOLS MapPack", "*.kp")])
    if not path:
        return
    try:
        pack = kp.load(path)
        name = Path(path).name
        if app.ws.raw is not None:
            identified = kp.check_project(pack, name, app.ws.name)
            if not identified and not messagebox.askyesno("MapPack",
                    f"No exact software number in this KP. Open a local draft with {app.ws.name}?\n"
                    "Check that the layout matches before using these values.", parent=parent):
                return
        binding = kp_editor.attach(app.ws,pack)
    except (OSError, ValueError) as exc:
        messagebox.showerror("Import MapPack", str(exc), parent=parent)
        return
    if previous:
        previous.win.destroy()
    app.ws.kp_session = (app.ws.sha, name, pack)
    app.filter_maps()
    if binding is not None:
        selected = app.ws.active
        choices = [i for group in pack.groups() for i in group.indices if i in binding.targets]
        first = next((i for i in choices if selected is not None and
                      (pack.maps[i].address,pack.maps[i].cols,pack.maps[i].rows)==
                      (selected.offset,selected.cols,selected.rows)),choices[0])
        app.open_kp_table(first)
        return
    return Browser(app, ui, name, pack)


def current(ws):
    session = getattr(ws, "kp_session", None)
    return session if isinstance(session, tuple) and session[0] == ws.sha else None


def populate(tree, parent, pack, groups, expanded=()):
    """Use original map numbers for navigation, independent of the displayed order."""
    for group in groups:
        folder = f"kp_folder_{group.key}"
        title = group.name if parent else f"{group.name}    ·    {len(group.indices)}"
        tree.insert(parent, "end", iid=folder, text=title,
                    values=(str(len(group.indices)) if parent else "",), open=group.key in expanded, tags=("group",))
        for i in group.indices:
            m = pack.maps[i]
            size = f"{m.cols}×{m.rows}"
            bits = f"{m.width*8}-bit"
            name = f"{i+1:03}  {m.name}"
            tree.insert(folder, "end", iid=f"kp{i}", text=name if parent else f"{name}   ·   {bits}",
                        values=(bits if parent else size,))


def map_index(item):
    return int(item[2:]) if item.startswith("kp") and item[2:].isdigit() else None


class Browser:
    def __init__(self, app, ui, filename, pack, index=None):
        self.app, self.ui, self.pack = app, ui, pack
        self.source = app.ws
        self.sha = app.ws.sha
        if index is None:
            index = pack.groups()[0].indices[0]
        self.current = index
        self.expanded = {pack.maps[index].group_id}
        self.filtering = False
        self.shown = None
        self.raw = False
        self.link = None
        win = self.win = tk.Toplevel(app.root)
        win.withdraw()
        win.transient(app.root)
        win.title("DidisTuningSuite  /  MapPack  ·  " + filename)
        win.configure(bg=ui.BG)
        w = min(1350, win.winfo_screenwidth()-48)
        h = min(800, win.winfo_screenheight()-100)
        win.geometry(f"{w}x{h}+{max(0,(win.winfo_screenwidth()-w)//2)}+{max(0,(win.winfo_screenheight()-h)//2)}")
        win.minsize(min(w,850), min(h,480))
        head = ui.frame(win, ui.PANEL)
        head.pack(fill="x")
        ui.label(head,"MAP PACK",15,ui.TEAL,ui.PANEL).pack(side="left",padx=14,pady=10)
        ui.button(head,"Close",win.destroy).pack(side="right",padx=10)
        ui.button(head,"Import .kp…",lambda: choose(app,ui,self)).pack(side="right")
        sw = app.ws.name if app.ws.raw is not None else "Catalog only"
        ui.label(head,f"{sw}    /    KP {pack.version}    /    {filename}",10,ui.FG,ui.PANEL,
                 anchor="w").pack(side="left",fill="x",expand=True)
        body = ui.frame(win,ui.BG)
        body.pack(fill="both",expand=True,padx=10,pady=10)
        left = ui.frame(body,ui.PANEL)
        left.config(width=min(390,max(280,w//4)))
        left.pack_propagate(False)
        left.pack(side="left",fill="y",padx=(0,10))
        self.query = tk.StringVar(win)
        self.count = ui.label(left,"",10,ui.TEAL,ui.PANEL,anchor="w")
        self.count.pack(fill="x",padx=9,pady=7)
        search = tk.Entry(left,textvariable=self.query,bg=ui.CARD,fg=ui.FG,insertbackground=ui.TEAL,
                          relief="flat",font=font_spec(11))
        search.pack(fill="x",padx=8,ipady=5,pady=(0,8))
        actions = ui.frame(left,ui.PANEL)
        actions.pack(fill="x",padx=8,pady=(0,6))
        ui.button(actions,"Expand all",lambda:self.expand(True)).pack(side="left")
        ui.button(actions,"Collapse all",lambda:self.expand(False)).pack(side="right")
        xbar = ttk.Scrollbar(left,orient="horizontal")
        xbar.pack(side="bottom",fill="x")
        sb = ttk.Scrollbar(left)
        sb.pack(side="right",fill="y")
        self.listing = ttk.Treeview(left,columns=("size",),show="tree",selectmode="browse",
                                    yscrollcommand=sb.set,xscrollcommand=xbar.set)
        self.listing.column("#0",width=min(290,max(190,w//5)),minwidth=145)
        self.listing.column("size",width=58,minwidth=52,stretch=False,anchor="center")
        self.listing.tag_configure("group",foreground=ui.TEAL,font=font_spec(11))
        self.listing.pack(side="left",fill="both",expand=True)
        sb.config(command=self.listing.yview)
        xbar.config(command=self.listing.xview)
        # Long folder names and DTC descriptions can scroll without widening the panel.
        from tkinter.font import Font
        self.tree_font = Font(root=win,font=font_spec(11))
        width = max(self.tree_font.measure(g.name) + 32 for g in pack.groups())
        width = max(width, max(self.tree_font.measure(m.name[:256]+"   ·   32-bit") + 94 for m in pack.maps))
        self.listing.column("#0",width=min(width,1200),minwidth=min(width,1200))
        self.listing.bind("<Shift-MouseWheel>",lambda e:self.listing.xview_scroll(-1 if e.delta>0 else 1,"units"))
        main = ui.frame(body,ui.BG)
        main.pack(side="left",fill="both",expand=True)
        bar = ui.frame(main,ui.BG)
        bar.pack(fill="x")
        self.jump = ui.button(bar,"Open in editor",self.open_editor,True)
        self.jump.pack(side="right",padx=(6,0))
        self.toggle = ui.button(bar,"Show raw",self.toggle_raw)
        self.toggle.pack(side="right")
        self.title = ui.label(bar,"",14,ui.FG,ui.BG,anchor="w")
        self.title.pack(side="left",fill="x",expand=True)
        self.location = ui.label(main,"",10,ui.TEAL,ui.BG,anchor="w")
        self.location.pack(fill="x",pady=(5,0))
        self.meta = ui.label(main,"",10,ui.MUTED,ui.BG,anchor="w")
        self.meta.pack(fill="x",pady=(6,10))
        self.footer = ui.label(main,"",10,ui.TEAL,ui.BG,anchor="w")
        self.footer.pack(side="bottom",fill="x",pady=(9,0))
        grid = ui.frame(main,ui.BG)
        grid.pack(fill="both",expand=True)
        grid.columnconfigure(0,weight=1)
        grid.rowconfigure(0,weight=1)
        self.canvas = c = tk.Canvas(grid,bg=ui.PANEL,highlightthickness=0,width=1,height=1)
        xs = ttk.Scrollbar(grid,orient="horizontal",command=c.xview)
        ys = ttk.Scrollbar(grid,command=c.yview)
        c.configure(xscrollcommand=xs.set,yscrollcommand=ys.set)
        c.grid(row=0,column=0,sticky="nsew")
        xs.grid(row=1,column=0,sticky="ew")
        ys.grid(row=0,column=1,sticky="ns")
        c.bind("<MouseWheel>",lambda e:c.yview_scroll(-1 if e.delta>0 else 1,"units"))
        c.bind("<Shift-MouseWheel>",lambda e:c.xview_scroll(-1 if e.delta>0 else 1,"units"))
        c.bind("<Button-1>",self.inspect)
        self.listing.bind("<<TreeviewSelect>>",self.select)
        self.query.trace_add("write",self.filter)
        win.bind("<Escape>",lambda e:win.destroy())
        win.bind("<Control-f>",lambda e:search.focus_set())
        search.bind("<Down>",lambda e:self.listing.focus_set())
        self.filter()
        ui.titlebar_theme(win,app.prefs)
        win.deiconify()
        win.grab_set()
        search.focus_set()

    def expand(self, opened):
        for folder in self.listing.get_children():
            self.listing.item(folder,open=opened)
        if not opened:
            self.listing.yview_moveto(0)

    def filter(self,*_):
        tree = self.listing
        query = self.query.get().strip()
        old = tree.get_children()
        if old and not self.filtering:
            self.expanded = {int(node.rsplit("_",1)[1]) for node in old if tree.item(node,"open")}
        self.filtering = bool(query)
        groups = self.pack.groups(query)
        self.indices = [i for g in groups for i in g.indices]
        self.count.config(text=f"Search    /    {len(groups)} groups    ·    {len(self.indices)}/{len(self.pack.maps)} maps")
        self.shown = None
        tree.delete(*old)
        opened = {g.key for g in groups} if query else self.expanded
        populate(tree,"",self.pack,groups,opened)
        if self.indices:
            index = self.current if self.current in self.indices else self.indices[0]
            item = f"kp{index}"
            tree.selection_set(item)
            tree.focus(item)
            tree.see(item)
        self.select()

    def select(self,event=None):
        selected = self.listing.selection()
        chosen = map_index(selected[0]) if selected else None
        if self.indices and (chosen is None or chosen == self.shown):
            return
        self.shown = chosen
        self.link = self.view = None
        self.jump.config(state="disabled")
        self.toggle.config(state="disabled")
        self.canvas.delete("all")
        self.canvas.configure(scrollregion=(0,0,1,1))
        self.meta.config(text="")
        self.footer.config(text="Read only    /    BIN snapshot    /    Draft edits are separate")
        if chosen is None:
            self.location.config(text="")
            self.title.config(text="No maps found")
            return
        self.current = chosen
        folder = self.listing.parent(selected[0])
        group_name = self.listing.item(folder,"text").rsplit("    ·    ",1)[0]
        self.location.config(text=f"{group_name}    /    #{chosen+1:03}")
        m = self.pack.maps[self.current]
        self.title.config(text=m.name)
        encoding = ("S" if m.signed else "U")+str(m.width*8)
        if m.width>1:
            encoding += " LE" if m.order in (3,5) else " BE"
        formula = f"{m.factor:g} ÷ raw" if m.inverse else f"raw × {m.factor:g}"
        if m.offset:
            formula += f" {m.offset:+g}"
        if "ignition" in m.name.casefold() and m.factor==0.1 and not m.unit:
            formula += " °"
        self.meta.config(text=f"{m.cols} × {m.rows}    /    {encoding}    /    {formula}    {m.unit}")
        if self.source is not self.app.ws or self.source.sha != self.sha:
            self.footer.config(text="BIN changed · reopen the MapPack")
            return
        try:
            view = self.view = kp.preview(self.app.ws,m)
        except ValueError as exc:
            self.canvas.create_text(18,25,text=str(exc),fill=self.ui.MUTED,anchor="nw",font=font_spec(11),width=410)
            return
        binding = getattr(self.source,"kp_binding",None)
        self.link = binding.targets.get(self.current) if binding else view.match
        if self.link is not None:
            self.jump.config(state="normal")
        self.toggle.config(state="normal")
        self.draw()

    def toggle_raw(self):
        self.raw = not self.raw
        self.toggle.config(text="Show scaled" if self.raw else "Show raw")
        self.draw()

    def draw(self):
        if self.view is None:
            return
        c,ui,v = self.canvas,self.ui,self.view
        c.delete("all")
        m = self.pack.maps[self.current]
        data = v.raw if self.raw else v.values
        numbers = [n for n in data if n is not None]
        lo,hi = min(numbers,default=0),max(numbers,default=0)
        decimals = 0 if self.raw else kp.display_places(m,v.values)
        texts = [kp.display(x,decimals) for x in data]
        xp,yp=axis_places(v.x_unit,v.x),axis_places(v.y_unit,v.y)
        xlabels,ylabels = [compact(n,xp) for n in v.x],[compact(n,yp) for n in v.y]
        from tkinter.font import Font
        font = Font(root=self.win,font=font_spec(10))
        cw = max(48,max(font.measure(t) for t in set(texts+xlabels))+14)
        side = max(76,max(font.measure(t) for t in set(ylabels))+16)
        ch = max(29,font.metrics("linespace")+10)
        self.geometry = side,cw,ch
        def cell(x,y,width,text,fill,ink):
            c.create_rectangle(x,y,x+width,y+ch,fill=fill,outline=ui.LINE)
            c.create_text(x+width/2,y+ch/2,text=text,font=font_spec(10),fill=ink)
        cell(0,0,side,"Y / X",ui.CARD,ui.TEAL)
        for j,t in enumerate(xlabels):
            cell(side+j*cw,0,cw,t,ui.CARD,ui.FG)
        for row,t in enumerate(ylabels):
            cell(0,(row+1)*ch,side,t,ui.CARD,ui.FG)
        for k,val in enumerate(data):
            r,j = divmod(k,m.cols)
            cell(side+j*cw,(r+1)*ch,cw,texts[k],ui.heat_fill(val,lo,hi,ui.CARD),
                 ui.heat_ink() if val is not None else ui.MUTED)
        c.configure(scrollregion=(0,0,side+m.cols*cw,(m.rows+1)*ch))
        c.xview_moveto(0)
        c.yview_moveto(0)
        status = "Model · Bench only" if self.source.sd_model else "BIN snapshot"
        self.footer.config(text=f"Read only    /    X · {v.x_unit}    /    Y · {v.y_unit}    /    {status}    /    Click a cell to compare")

    def inspect(self,event):
        v = self.view
        if v is None:
            return
        side,cw,ch = self.geometry
        c = self.canvas
        x = int((c.canvasx(event.x)-side)//cw)
        y = int(c.canvasy(event.y)//ch)-1
        if not (0 <= x < len(v.x) and 0 <= y < len(v.y)):
            return
        i = y*len(v.x)+x
        c.delete("cursor")
        c.create_rectangle(side+x*cw,(y+1)*ch,side+(x+1)*cw,(y+2)*ch,outline="white",width=2,tags="cursor")
        m = self.pack.maps[self.current]
        self.footer.config(text=f"X  {compact(v.x[x],axis_places(v.x_unit,v.x))} {v.x_unit}    /    Y  {compact(v.y[y],axis_places(v.y_unit,v.y))} {v.y_unit}    /    Raw  {v.raw[i]}    /    Scaled  {kp.display(v.values[i],kp.display_places(m,v.values))} {m.unit}")

    def open_editor(self):
        if self.link is None or self.source is not self.app.ws or self.source.sha != self.sha:
            return
        self.win.destroy()
        self.app.open_kp_table(self.current)

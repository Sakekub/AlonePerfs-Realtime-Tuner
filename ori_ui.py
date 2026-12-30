"""Read-only ORI comparison. Only an explicit source choice changes the open project."""
import studio_colors as theme_ui
import passthru
from rna_signals import RNA_NAMES
import json
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import filedialog

from font_style import font_spec,table_spec
from modern_ui import FlatButton
from scan_ui import ask_dark, bind_f3, modal
from programming_ui import read_job
from logger_session import Session
from honda_scan import PATH_LABELS
import ori_library as lib
from feature_ui import feature_list
import flash_preflight as f

BG, CARD, LINE = theme_ui.BLACK, theme_ui.PANEL, theme_ui.EDGE
FG, MUTED, GOLD, MINT, RED = theme_ui.WHITE, theme_ui.MUTED, theme_ui.BLUE, theme_ui.PALE, theme_ui.ALERT


def label(parent, text, size=11, color=FG, thin=False, **opts):
    return tk.Label(parent, text=text, font=(table_spec if thin else font_spec)(size),
                    fg=color, bg=parent["bg"], anchor="w", **opts)


def action(parent, text, command, primary=False):
    return FlatButton(parent, text, command, theme_ui.PRIMARY if primary else theme_ui.CARD,
                      FG, theme_ui.HOVER if primary else theme_ui.HOT,
                      theme_ui.DIM, size=11)


class OriWindow:
    def __init__(self,app):
        self.app = app
        self.running = False
        self.id_session = None
        self.pending = None
        self.events = queue.Queue()
        self.stop = threading.Event()
        w = self.win = tk.Toplevel(app.root)
        w.withdraw()
        w.configure(bg=BG)
        w.title("DidisTuningSuite   /   ORI & Compare")
        w.transient(app.root)
        w.resizable(False,False)
        w.protocol("WM_DELETE_WINDOW", self.close)
        w.bind("<Escape>",lambda e:self.close())
        w.bind("<F1>",self.open_tips)
        bind_f3(w,self.disconnect)
        self.picker=None
        self.details=tk.Frame(w,bg=BG)
        self.details.pack(fill="both",expand=True)
        header = self.row()
        label(header,"ORI   /   Compare",23).pack(side="left")
        self.id_button=action(header,"Read Software ID",self.identify,True)
        self.id_button.pack(side="right")
        self.import_button=action(header,"Import ORI",self.import_files)
        self.import_button.pack(side="right",padx=8)
        label(header,"HONDA    /    READ ONLY",10,GOLD).pack(side="right",padx=16)
        self.identity = label(self.details,"",12,MUTED)
        self.identity.pack(fill="x",padx=22,pady=(5,0))
        self.sources = label(self.details,"",11,MUTED,True)
        self.sources.pack(fill="x",padx=22,pady=(1,0))
        strip = self.row()
        self.choices = {}
        for name in lib.APPLICATION_IDS:
            item = action(strip, name[6:],lambda n=name:self.select(n))
            item.pack(side="left",padx=2,expand=True,fill="x")
            self.choices[name] = item
        cards = self.row()
        self.ori = self.card(cards,"01     /     LOCAL ORI",MINT)
        tk.Frame(cards,bg=BG,width=10).pack(side="left")
        self.ecu = self.card(cards,"02     /     COMPARISON FILE",GOLD)
        panel = self.row(CARD)
        self.verdict = label(panel,"",17)
        self.verdict.pack(anchor="w",padx=14,pady=(10,1))
        self.info = label(panel,"",11,MUTED,True)
        self.info.pack(anchor="w",padx=14)
        self.plot = tk.Canvas(panel,width=748,height=41,bg=CARD,highlightthickness=0)
        self.plot.pack(fill="x",padx=16,pady=(9,1))
        self.plot.bind("<Configure>",lambda _:self.paint())
        scale=tk.Frame(panel,bg=CARD)
        scale.pack(fill="x",padx=14,pady=(0,10))
        label(scale,"0x000000",9,MUTED).pack(side="left")
        label(scale,"0x0FFFFF",9,MUTED).pack(side="right")
        label(scale,"64 file blocks    /    16 KiB each",9,MUTED).pack()
        controls = self.row()
        self.commands = {}
        for key,title,fn in (("read","Read ECU ×2",self.read),("load","Open BIN / variant",self.load),
                             ("copy","Save ORI copy",self.copy),("report","Export JSON",self.export),
                             ("tune","Choose source",self.offer_tune)):
            b=action(controls,title,fn,key=="read")
            b.pack(side="left",padx=(0,7))
            self.commands[key]=b
        self.commands["tune"].config(bg=MINT,fg=BG)
        self.done=action(controls,"Close",self.close)
        self.done.pack(side="right")
        self.note=label(self.details,"",11,MUTED,True,wraplength=760,justify="left",height=2)
        self.note.pack(fill="x",padx=22,pady=(7,11))
        self.refresh()
        modal(w,app.root)
        w.deiconify()
        w.grab_set()
        w.focus_set()
        self.phase = app.phase
        self.timer = w.after(120,self.tick)

    def row(self,bg=BG):
        row=tk.Frame(self.details,bg=bg)
        row.pack(fill="x",padx=20,pady=(14,0))
        return row

    def card(self,parent,title,accent):
        box=tk.Frame(parent,bg=CARD)
        box.pack(side="left",fill="both",expand=True)
        tk.Frame(box,bg=accent,height=2).pack(fill="x")
        label(box,title,10,accent).pack(anchor="w",padx=14,pady=(10,1))
        val=label(box,"",18,width=23)
        val.pack(anchor="w",padx=14)
        detail=label(box,"",11,MUTED,True)
        detail.pack(anchor="w",padx=14,pady=(1,3))
        available=label(box,"",11,GOLD)
        available.pack(anchor="w",padx=14,pady=(0,10))
        return val,detail,available

    @property
    def busy(self):
        return self.app.phase in ("live","connecting","stopping")

    def refresh(self,note="",bad=False):
        r=self.app.ori
        rep=r.report
        scan=r.scan
        route="ID scan" if scan.get("id_only") else ("F3" if self.busy else "Last F3")
        transport=PATH_LABELS.get(self.app.transport.get(),"Auto scan")
        if scan:
            detail="   /   ".join(x for x in (route,scan.get("tx"),scan.get("identity_source"),
                scan.get("identity_error"),"Gear hint differs" if scan.get("mismatch") else "") if x)
            cal=", ".join(scan.get("calids",())[:2]) or "—"
            sources=f'CALID     {cal}          Software ID     {scan.get("application_id") or "—"}'
        else:
            detail="Local library   /   "+transport
            sources="Read the ECU identifiers once, without starting the datalogger."
        self.identity.config(text=detail,fg=RED if scan.get("identity_error") else GOLD if scan.get("mismatch") else MINT)
        self.sources.config(text=sources)
        for name,b in self.choices.items():
            b.config(bg=MINT if name==r.name else theme_ui.CARD,fg=BG if name==r.name else FG,
                     state="disabled" if self.running or self.pending or self.busy else "normal")
        has=r.reference is not None
        ori,ecu=r.features(),r.features(True)
        for widgets,features in ((self.ori,ori),(self.ecu,ecu)):
            names={"lambda":"Lambda","ignition":"Ignition","speed_density_direct_pw":"Direct PW","dtc_off":"DTC review"}
            summary="    ·    ".join(names[key] for key in features.keys)
            widgets[2].config(text=summary or ("No features confirmed" if features.source else "—"),
                              fg=GOLD if summary else MUTED)
        self.ori[0].config(text=r.name or "No ORI selected")
        self.ori[1].config(text="1 MiB    /    SHA-256   "+lib.CATALOG[r.name][:20]+"…" if has else r.status)
        self.ecu[0].config(text=("Bench read    ×2" if rep["source"]=="BENCH_TWO_READS" else "Workshop variant" if ecu.source=="FILE PROFILE" else "Imported BIN") if rep else "No readback")
        self.ecu[1].config(text="1 MiB    /    SHA-256   "+rep["comparison_sha256"][:20]+"…" if rep else "Waiting for a separate file")
        if rep:
            equal=rep["identical"]
            self.verdict.config(text="Identical    /    1,048,576 bytes" if equal else "1 byte differs" if rep["changed_bytes"]==1 else f'{rep["changed_bytes"]:,} bytes differ',fg=MINT if equal else GOLD)
            self.info.config(text="Full files match byte for byte." if equal else
                             f'First   0x{rep["first_offset"]:06X}       Last   0x{rep["last_offset"]:06X}       Changed blocks   {sum(bool(x) for x in rep["changed_by_block"])} / 64')
        else:
            self.verdict.config(text=("ORI match    /    "+r.name if scan else "Ready to compare") if has else r.status,fg=FG)
            self.info.config(text="Only a full readback can confirm whether the ECU contents match the local ORI.")
        fault=getattr(self.app,"programming_hardware_fault",False)
        id_ready = not (self.busy or self.running or self.pending or fault)
        self.id_button.config(state="normal" if id_ready else "disabled",bg=GOLD if id_ready else LINE)
        self.import_button.config(state="disabled" if self.running or self.pending else "normal")
        self.commands["report"].config(text="Export JSON" if rep else "Save ID JSON")
        for k,b in self.commands.items():
            available={"tune":has, "load":has, "copy":has, "report":bool(rep or scan),
                       "read":(self.app.phase=="live" or (r.bench and not fault and self.app.phase=="idle"))}[k]
            b.config(state="normal" if available and not self.running and self.pending is None else "disabled")
        self.commands["read"].config(text="Disconnect   F3" if self.busy else "Read ECU ×2",
                                     bg=GOLD if self.commands["read"].cget("state")=="normal" else LINE)
        self.done.config(text="Cancel scan" if self.id_session else "Cancel read" if self.running else "Retry save" if self.pending else "Close")
        if not note:
            if r.read_error:note=r.read_error;bad=True
            elif self.busy:note="Press F3 to disconnect the logger before a separate bench read."
            elif fault:note="Adapter close failed. Restart required before a bench read."
            elif r.saved:note="Saved    /    "+str(r.saved)
            elif scan.get("identity_error"):note="No automatic selection. Check the reported IDs or save the ID report."
            elif not has:note="Import the ORI ZIP once. Use Read Software ID or press F3 in the main window."
            elif rep:note="Select Choose source to inspect the features of each file."
            elif not r.bench:note="File comparison only for this calibration. Select Open BIN / variant to compare."
            else:note="Experimental read on an isolated bench only. No erase, write or unlock."
        self.note.config(text=note,fg=RED if bad else MUTED)
        self.paint()

    def paint(self):
        c=self.plot
        c.delete("all")
        report=self.app.ori.report
        width=c.winfo_width()/64
        for i in range(64):
            color=LINE if not report else GOLD if report["changed_by_block"][i] else MINT
            c.create_rectangle(i*width,3,(i+1)*width-2,38,fill=color,outline="")

    def select(self,name):
        if self.busy or self.running or self.pending:return
        try:
            self.app.ori=lib.Review.manual(self.app.ori_root,name)
            self.refresh()
        except lib.ERRORS as e:self.refresh(str(e),True)

    def import_files(self):
        if self.running or self.pending:return
        p=filedialog.askopenfilename(parent=self.win,filetypes=[("ORI library","*.zip *.bin")])
        if not p:return
        try:
            if Path(p).suffix.lower()==".bin" and not self.busy:
                variant=lib.Review.variant(self.app.ori_root,f.read_bin(p),Path(p).name)
                if variant is not None:
                    variant.save_variant(self.app.ori_root)
                    self.app.ori=variant
                    self.refresh("Workshop variant loaded separately. The original is unchanged.")
                    self.offer_tune()
                    return
            names=lib.import_originals(self.app.ori_root,p)
            r=self.app.ori
            if r.scan and not r.reference:self.app.ori=lib.Review.scanned(self.app.ori_root,r.scan)
            elif not self.busy and not r.reference:self.app.ori=lib.Review.manual(self.app.ori_root,names[0])
            self.refresh(f"{len(names)} verified in the local ORI library.   /   "+", ".join(n[-4:] for n in names))
            if r.scan and not r.reference:self.offer_tune()
        except lib.ERRORS as e:self.refresh(str(e),True)

    def compare_page(self):
        if self.picker:
            self.picker.destroy()
            self.picker=None
        self.details.pack(fill="both",expand=True)
        self.win.title("DidisTuningSuite   /   ORI & Compare")
        modal(self.win,self.app.root)
        self.win.focus_set()

    def pick_variant(self,version):
        if self.running or self.pending or self.app.ori is not self.source_owner:return
        try:
            review=self.source_owner.open_variant(self.app.ori_root,version) if version else self.source_owner
            self.offer_tune(review)
        except lib.ERRORS as e:
            self.source_note.config(text=str(e),fg=RED)

    def variant_menu(self,anchor,items):
        if hasattr(anchor,"popup"):anchor.popup.destroy()
        menu=anchor.popup=tk.Menu(anchor,tearoff=False,bg=CARD,fg=FG,activebackground=theme_ui.PRIMARY,
                     activeforeground=FG,font=font_spec(12),relief="flat",bd=0)
        menu.add_command(label="Current comparison file" if self.source_owner.readback else "Open another BIN…",
                         command=lambda:self.pick_variant(None) if self.source_owner.readback else self.load())
        menu.add_separator()
        for row in items:
            menu.add_command(label=row["name"]+"    /    "+row["sha"][:10],
                             command=lambda version=row["id"]:self.pick_variant(version))
        menu.tk_popup(anchor.winfo_rootx(),anchor.winfo_rooty()+anchor.winfo_height())

    def offer_tune(self,other=None):
        r=other or self.app.ori
        if self.running or self.pending or not r.reference:return
        self.source_owner=self.app.ori
        self.source_review=r
        try:variants=r.saved_variants(self.app.ori_root)
        except lib.ERRORS:variants=[]
        self.details.pack_forget()
        if self.picker:self.picker.destroy()
        self.win.title("DidisTuningSuite   /   Tuning source")
        frame=self.picker=tk.Frame(self.win,bg=BG,highlightbackground=LINE,highlightthickness=1)
        frame.pack(fill="both",expand=True)
        top=tk.Frame(frame,bg=BG)
        top.pack(fill="x",padx=23,pady=(19,1))
        label(top,"HONDA     /     "+("ID MATCHED" if r.scan else "LOCAL REFERENCE"),11,MINT).pack(side="left")
        label(top,r.name,13).pack(side="right")
        titlebar=tk.Frame(frame,bg=BG)
        titlebar.pack(fill="x",padx=22,pady=(1,13))
        label(titlebar,"Choose tuning source",26).pack(side="left")
        if variants:
            self.variants_button=menu=action(titlebar,f"Variants   {len(variants)}   ▾",lambda:self.variant_menu(menu,variants))
            menu.pack(side="right")
        cards=tk.Frame(frame,bg=BG)
        cards.pack(fill="x",padx=23)
        cards.grid_columnconfigure((0,1),weight=1,uniform="sources",minsize=round(208*float(self.win.tk.call("tk","scaling"))))
        features=(r.features(),r.features(True))
        shared=set(features[0].keys).intersection(features[1].keys)
        variant=features[1].source=="FILE PROFILE" and r.report["source"]=="IMPORTED_BIN"
        def card(i,color,tag,title,body,extra,cta,fn):
            group=tk.Frame(cards,bg=CARD)
            group.grid(row=0,column=i,padx=(0,6) if not i else (6,0),sticky="nsew")
            tk.Frame(group,height=3,bg=color).pack(fill="x")
            label(group,tag,10,color).pack(anchor="w",padx=17,pady=(14,2))
            label(group,title,20).pack(anchor="w",padx=16)
            label(group,body,12,theme_ui.MUTED,True,justify="left").pack(anchor="w",padx=17,pady=(4,13))
            label(group,extra,10,MUTED).pack(anchor="w",padx=17,pady=(0,10))
            feature_list(group,features[i],shared,lambda i=i:self.open_dtc(i))
            btn=FlatButton(group,cta,fn,color,BG,theme_ui.WHITE if i else theme_ui.WHITE,LINE,size=13)
            btn.pack(side="bottom",fill="x",padx=16,pady=(0,17),ipady=4)
            return btn
        self.fresh=card(0,MINT,"01      /      LOCAL LIBRARY","Fresh ORI",
            "Start from the original in your library.\nPrevious ECU edits are not included.",
            "Verified ORI     ·     1 MiB","Start from ORI",lambda:self.start_tune(r,False))
        if r.readback is None:
            self.current=card(1,GOLD,"02      /      COMPARISON","ECU file or variant",
                "Open a readback or workshop variant.\nCompare it with the ORI before tuning.",
                "No comparison file loaded","Open BIN / variant…",self.load)
        else:
            bench=r.report["source"]=="BENCH_TWO_READS"
            diff=r.report["changed_bytes"]
            change="1 byte differs from ORI" if diff==1 else f"{diff:,} bytes differ from ORI" if diff else "Identical to the ORI"
            tag="TWO READS MATCH" if bench else "FILE PROFILE" if variant else "IMPORTED FILE"
            detail="Both reads returned the same data." if bench else "Features declared by the workshop." if variant else "File origin not verified."
            title="Speed Density · Direct PW" if "speed_density_direct_pw" in features[1].keys else "Workshop variant"
            self.current=card(1,GOLD,"02      /      "+tag,title if variant else "ECU file",
                change+"\n"+detail, "SHA-256     "+r.report["comparison_sha256"][:18]+"…",
                "Use variant" if variant else "Use ECU BIN",lambda:self.start_tune(r,True))
        row=tk.Frame(frame,bg=BG)
        row.pack(fill="x",padx=23,pady=(13,12))
        if r.read_error:
            if "ECU rejected read service" in r.read_error:
                code=r.read_error.partition("NRC ")[2].partition(".")[0]
                text="ECU rejected the read"+("  /  NRC "+code if code else "")+"\nNo BIN retrieved. Start from ORI or open an earlier BIN."
            else:
                text="Read incomplete. Use ORI or open an earlier BIN.\n"+r.read_error
        elif r.readback is not None:
            text="Selected file     /     "+r.read_label
        else:
            text="Read protected?  You can start from ORI without reading the ECU."
        self.source_note=label(row,text,12,RED if r.read_error else FG,True,wraplength=round(375*float(self.win.tk.call("tk","scaling"))),justify="left")
        self.source_note.pack(anchor="w")
        _,ign,lam=lib.DEFS[lib.CATALOG[r.name]]
        note="Ignition in 0.1° steps. Lambda in raw counts. Verify indexed axes and file layout." if ign or lam is not None else "No table definitions for this ID. The workspace opens for reference only."
        if r.name=="37805-RNA-J040":note="J040 original ignition drafts in degrees. Live grids and lambda references are read only. RAM and flash off."
        if r.readback and r.readback[:f.APPLICATION_START]!=r.reference[:f.APPLICATION_START]:
            note="ECU boot area differs. The ECU file opens for reference only."
        label(row,note,11,MUTED,True).pack(anchor="w",pady=(2,0))
        if r.name in RNA_NAMES:
            label(row,"ECU > DTC compares four RNA groups offline. No ECU writes.",11,MUTED,True).pack(anchor="w")
        elif "dtc_off" in shared:
            label(row,"Select DTC OFF to preview individual codes for ORI and the comparison file.",11,MUTED,True).pack(anchor="w")
        elif any("speed_density_direct_pw" in item.keys or "dtc_off" in item.keys for item in features):
            label(row,"Available features describe this file. No ECU settings have been changed.",11,MUTED,True).pack(anchor="w")
        tk.Frame(frame,height=1,bg=LINE).pack(fill="x")
        footer=tk.Frame(frame,bg=BG)
        footer.pack(fill="x",padx=23,pady=14)
        label(footer,"LOCAL DRAFT     /     NO ECU WRITES",10,MUTED).pack(side="left",padx=(0,35))
        action(footer,"   Cancel   ",self.close).pack(side="right")
        self.compare_button=action(footer,"   Read / Compare   ",self.compare_page)
        self.compare_button.pack(side="right",padx=8)
        modal(self.win,self.app.root)
        self.win.focus_set()

    def open_tips(self,event=None):
        if not self.running and not self.pending:
            from tips_ui import show_child
            show_child(self,"ori")
        return "break"

    def open_dtc(self,index=0):
        if self.running or self.pending or self.app.ori is not self.source_owner:return
        child=getattr(self,"dtc_window",None)
        if child and child.win.winfo_exists():
            child.win.lift()
            return
        from dtc_ui import DtcPage
        from dtc_preview import for_review
        try:
            review=self.source_review
            if review.name in RNA_NAMES:
                from rna_main_ui import MainReview
                images=(review.reference,review.readback)
                self.dtc_window=MainReview(self.win,images[index],other=images[1-index])
            else:
                sources=for_review(review)
                self.dtc_window=DtcPage(self.win,sources)
        except (ValueError,OSError,RecursionError) as exc:
            self.source_note.config(text=str(exc),fg=RED)

    def start_tune(self,review,use_ecu):
        if (self.app.ori is not self.source_owner or review is not self.source_review
                or self.running or self.pending):return
        try:
            workspace=review.tune_workspace(use_ecu)
        except lib.ERRORS as e:
            self.source_note.config(text=str(e),fg=RED)
            return
        if self.app.ws.unsaved() or self.app.inline:
            replace=ask_dark(self.win,"Replace unsaved edits?",
                "Opening this source will discard your unsaved edits. Cancel to return and save them first.",
                "Replace edits",workspace.name+"    /    "+(workspace.tune_source or "Local reference"),caption="TUNING    /    LOCAL DRAFT")
            self.win.grab_set()
            if not replace:return
        self.close()
        self.app.enter_tuning(workspace,review)

    def load(self):
        r=self.app.ori
        p=filedialog.askopenfilename(parent=self.win,filetypes=[("Readback","*.bin")])
        if not p:return
        try:
            r.import_readback(p)
            self.refresh("Imported    /    "+Path(p).name+"    /    File source unverified")
            self.offer_tune()
        except lib.ERRORS as e:
            self.refresh(str(e),True)
            if self.picker:
                self.offer_tune()
                self.source_note.config(text=str(e),fg=RED)

    def save(self,suffix,raw):
        p=filedialog.asksaveasfilename(parent=self.win,initialfile=self.app.ori.name+suffix,defaultextension=Path(suffix).suffix)
        if p:
            try:
                f.write_new(p,raw)
                self.refresh("Saved    /    "+p)
            except lib.ERRORS as e:self.refresh(str(e),True)

    def copy(self):self.save("_ORI.bin",self.app.ori.reference)
    def export(self):
        r=self.app.ori
        if r.report:self.save("_COMPARE.json",json.dumps(r.report,indent=2).encode())
        elif r.scan:
            data=dict(scan=r.scan,local_ori=r.name if r.reference else None,
                      local_sha256=lib.CATALOG[r.name] if r.reference else None,
                      status=r.status,ecu_bin_read=False)
            self.save("_SOFTWARE_ID.json",json.dumps(data,indent=2).encode())

    def identify(self):
        if self.running or self.pending or self.busy or getattr(self.app,"programming_hardware_fault",False):return
        logger=self.app.session
        if logger.snapshot().get("close_failed") or (logger.worker and logger.worker.is_alive()):
            self.refresh("The logger has not released the adapter.",True)
            return
        self.app.ori=lib.Review(status="Reading Software ID…")
        self.id_session=Session()
        try:
            self.id_session.start(self.app.transport.get(),id_only=True)
        except (OSError,ValueError,RuntimeError) as e:
            self.id_session=None
            self.app.ori=lib.Review()
            self.refresh(str(e),True)
            return
        self.running=True
        self.refresh("Opening "+passthru.driver_label()+"…")

    def poll_identity(self):
        probe=self.id_session
        if probe.worker.is_alive():
            self.note.config(text=probe.snapshot()["message"])
            return
        result=probe.snapshot()
        self.id_session=None
        self.running=False
        if result.get("close_failed"):self.app.programming_hardware_fault=True
        if result["phase"]=="error" or probe.stop.is_set() or not result["scan"]:
            self.app.ori=lib.Review(status="No ORI selected")
            self.refresh(result["message"] if result["phase"]=="error" else "Scan cancelled.",True)
            return
        self.app.ori=lib.Review.scanned(self.app.ori_root,result["scan"])
        self.refresh()
        self.offer_tune()

    def disconnect(self):
        if self.app.phase=="live" and not self.running:
            self.app.disconnect()
            self.refresh()

    def read(self):
        if self.busy:return self.disconnect()
        if (self.running or self.pending or not self.app.ori.bench or self.app.phase!="idle"
            or getattr(self.app,"programming_hardware_fault",False)
            or self.app.session.snapshot().get("close_failed")
            or self.app.session.worker and self.app.session.worker.is_alive()):
            self.refresh("Wait for the adapter to close before reading.",True)
            return
        if not ask_dark(self.win,"Read ECU twice?",
                        "Isolated ECU on a stable bench supply only. No engine or actuators. Close other J2534 tools. The separate 11-bit reader rechecks the calibration, RPM and speed.",
                        "Read twice",self.app.ori.name+"   /   Experimental   /   No writes"):return
        self.stop.clear()
        self.running=True
        self.app.ori.clear_readback()
        self.refresh("Opening "+passthru.driver_label()+"…")
        threading.Thread(target=read_job,args=(self.app.ori.reference,True,self.stop,self.events),daemon=True).start()

    def store(self,directory):
        try:
            self.app.ori.save_readback(directory,*self.pending)
            self.pending=None
            self.refresh()
            self.offer_tune()
        except lib.ERRORS as e:
            self.refresh(str(e)+"   /   Read held in memory. Choose Retry save.",True)

    def tick(self):
        if self.phase!=self.app.phase:
            self.phase=self.app.phase
            self.refresh()
        if self.id_session:self.poll_identity()
        while self.running and not self.id_session:
            try:kind,data=self.events.get_nowait()
            except queue.Empty:break
            if kind=="progress":
                stage,n,total=data
                self.note.config(text=f"{stage}    /    {n:,} of {total:,} bytes")
            elif kind=="done":
                self.running=False
                raw,evidence=data
                error=evidence.get("error")
                if error and "J2534 CLOSE FAILED" in error:self.app.programming_hardware_fault=True
                if error or self.stop.is_set() or raw is None or not evidence["channel_closed"]:
                    self.app.ori.clear_readback(error or "Read stopped. No backup saved.")
                    self.refresh()
                    if not self.stop.is_set():self.offer_tune()
                else:
                    self.pending=(raw,evidence)
                    self.store(self.app.ori_root/"Readbacks")
        self.timer=self.win.after(120,self.tick)

    def close(self):
        if getattr(self,"tips",None):self.tips.close()
        child=getattr(self,"dtc_window",None)
        if child and child.win.winfo_exists():
            child.close()
            if child.win.winfo_exists():return
        if self.running:
            if self.id_session:
                self.id_session.stop.set()
                self.id_session.disconnect()
            else:self.stop.set()
            self.note.config(text="Cancelling…")
            return
        if self.pending:
            path=filedialog.askdirectory(parent=self.win)
            if path:
                self.store(path)
                return
            if not ask_dark(self.win,"Discard unsaved readback?","The readback has not been saved.","Discard"):return
        self.win.after_cancel(self.timer)
        self.win.grab_release()
        self.win.destroy()
        self.app.programming=None
        self.app.refresh_controls()

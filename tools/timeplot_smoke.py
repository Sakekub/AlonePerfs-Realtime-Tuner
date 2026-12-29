"""Native Timeplot checks against synthetic CSVs only. Optional local screenshots."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import math,os,time,random,tempfile,tkinter as tk,traceback,csv
from unittest.mock import patch
from types import SimpleNamespace as E
from zipfile import ZipFile
from desktop import Desktop
from log_model import LogData
import appearance,record_store
from copy import deepcopy
random.seed(11)
def sample(i):
    t=i*.1
    tr=t%55
    a=(math.sin(t*.47)+math.sin(t*.19)+math.cos(t*1.1)*.32+math.sin(t*.038)*.3)*.5
    throttle=max(.02,min(1,.74+a*.84)) if tr<48 else .02
    f=throttle
    rpm=1050+f*4150+max(0,math.sin(t*.27))*620+380*math.sin(t*1.15)+random.random()*155
    mp=max(18,25+f*73+math.sin(t*2)*4+random.random()*3)
    target=1-.15*(f>.66)
    return dict(_t=t,source="simulation",rpm=round(rpm),map=mp,tps=round(f*100,2),ign=37-f*21+a*4+math.sin(t*2.4)*3+random.random()*2,
        speed=rpm*(.016+.005*(i//80%3)),iat=round(41+2*math.sin(t*.088)-tr*.17),ect=round(82+3*math.cos(t*.047)),
        maf_voltage=1.3+f*1.9+a*.48+math.sin(t*4)*.06+random.random()*.1, lambda_target=target,
        injector_duty=f*62,injector_pw=1.4+f*9+math.cos(t*2)*f+.42*random.random(),load=mp*.87,battery_v=14.05+.08*math.cos(t),
        stft=math.sin(t*.77)*5,ltft=1.7,maf=f*84,afr=target*14.7+random.random()*.3,
        **{"lambda":target+math.sin(t*2)*.019+random.random()*.022})
def pump(t=.21,condition=lambda:True):
    start=time.monotonic()
    while time.monotonic()-start<t or not condition():
        root.update()
        assert not errors,errors
        assert time.monotonic()-start<9
        time.sleep(.003)
def snap(w,title):
    if not os.environ.get("DTS_PREVIEWS"):return
    from PIL import ImageGrab
    pump()
    x,y=w.winfo_rootx(),w.winfo_rooty()
    ImageGrab.grab(bbox=(x,y,x+w.winfo_width(),y+w.winfo_height()),xdisplay=os.environ["DISPLAY"]).save(Path(os.environ["DTS_PREVIEWS"])/(title+".png"))
with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{'LOCALAPPDATA':tmp}):
    root=tk.Tk()
    root.tk.call("tk","scaling",96/72)
    errors=[]
    def err(exc,reason,tb):errors.append(str(reason));traceback.print_exception(exc,reason,tb)
    root.report_callback_exception=err
    app=Desktop(root,preferences=appearance.track_studio(),auto_updates=False)
    root.geometry(os.getenv("GEO","1350x928+0+0"))
    try:
        pump()
        values=[sample(i) for i in range(4200)]
        folder=record_store.log_dir()
        for car in ('RNA-Y330 Demo','RB7-Z530 Demo'):
            base=folder/car;base.mkdir(parents=True)
            for n in range(1,7):
                keys=list(values[0])
                with (base/f"Run {n:02}   ·   Simulation.csv").open("w",newline='') as out:
                    wr=csv.writer(out);wr.writerow(["time",*keys[1:]])
                    for row in values[:n*700]:wr.writerow([round(row[k],4) if isinstance(row[k],float) else row[k] for k in keys])
        if os.environ.get("DTS_PREVIEWS"):
            (Path(os.environ["DTS_PREVIEWS"])/"Demo_Timeplot_Simulation.csv").write_bytes((base/"Run 06   ·   Simulation.csv").read_bytes())
        app.open_log_viewer()
        v=app.log_viewer
        pump()
        v.import_file(base/'Run 06   ·   Simulation.csv',None);pump(.35,lambda:not v.import_busy)
        v.fit();v.seek(188.8);pump(.4)
        print("layout",v.canvas.winfo_width(),v.canvas.winfo_height(),v.groups)
        assert len(v.lanes)==6 and len(v.selected)==9
        assert {float(v.canvas.itemcget(i,"width")) for i in v.canvas.find_withtag("recorded_trace") if v.canvas.type(i)=="line"}=={1.0}
        snap(root,"Didis_Logging_078")
        v.canvas.event_generate("<ButtonPress-3>",x=60,y=27)
        v.canvas.event_generate("<ButtonRelease-3>",x=60,y=27)
        pump()
        g=v.properties;assert g
        snap(g.win,"Didis_Graph_Properties_078")
        prev=deepcopy(v.groups)
        from settings_ui import Slider
        slider=next(x for x in g.rows[0].winfo_children() if isinstance(x,Slider))
        slider.set(175)
        assert g.groups[0]["size"]==1.75
        g.move(0,2);g.remove_group(1);g.add_group();g.add_value(g.groups[-1],"speed")
        g.close();pump();assert v.groups==prev
        v.show_properties();pump()
        g=v.properties;g.add_group();g.add_value(g.groups[-1],"speed");g.move(6,-1)
        g.groups[0]["size"]=1.85;g.groups[0]["ranges"]["rpm"]=[0,8000]
        g.ok.invoke();pump()
        assert v.groups[-2]['keys']==['speed'] and len(v.groups)==7 and v.layout=="Layout 1"
        assert v.lanes[0][1]>v.lanes[1][1]-v.lanes[1][0]
        v.toggle_chips();v.toggle_files();pump();v.toggle_chips();v.toggle_files();pump()
        v.pick_layout("Auto");pump()
        left,right,total=v.plot_rect
        assert v.value_canvas.winfo_width()==left
        assert abs(v.value_canvas.canvasy(0)-v.canvas.canvasy(0))<=1
        v.begin_plot(E(x=left+80,y=20,state=0,num=1))
        v.motion_plot(E(x=left+480,y=20));v.end_plot(E(x=left+480,y=20));pump()
        assert 0<v.start<v.end<v.data.duration
        at=v.start
        v.begin_plot(E(x=left+80,y=20,state=0,num=3));v.motion_plot(E(x=left+60,y=20));v.end_plot(E(x=left+60,y=20));pump()
        assert v.start>at and not v.properties
        v.reset_plot(None);pump()
        assert v.end==v.data.duration
        v.pick_layout("Layout 1");pump()
        dest=Path(tmp)/'report.csv'
        with patch('log_viewer.filedialog.asksaveasfilename',return_value=str(dest)):v.report()
        assert dest.exists() and len(dest.read_text().splitlines())==11
        arc=Path(tmp)/"logs.zip"
        with ZipFile(arc,"w") as z:z.write(base/'Run 06   ·   Simulation.csv',"run/test.csv")
        with patch("log_viewer.filedialog.askopenfilename",return_value=str(arc)):v.open_zip()
        pump(.2,lambda:not v.import_busy);assert v.data.count==4200 and v.data.name=="test.csv"
        v.pick_layout("Auto")
        root.geometry("1150x690+0+0");pump()
        v.show_properties();pump();g=v.properties
        assert g.win.winfo_width()>400
        g.close()
        app.back_to_tune();pump()
        assert not v.visible
        print('PASS native logging, chips, both sidebars, multiple overlays, manual scale, graph order, cancel/apply, drag zoom, pan, fit, report, ZIP and return to tune')
    finally:
        root.destroy()

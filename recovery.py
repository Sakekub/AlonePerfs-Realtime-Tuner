"""Local recovery copies for Close BIN and update handoffs. Never write a BIN."""
from datetime import datetime
import json
import math
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import appearance
from axis_model import strictly_ascending
from desktop_model import Workspace


def folder():
    return appearance.user_data_dir() / "Recovery"


def backup(ws):
    if not ws.unsaved():
        return None
    if ws.tune_source:
        doc=ws.draft()
        suffix=".dts.json"
    elif ws.raw is None and ws.demo_profile:
        doc={"format":"DidisTuningSuite.demo.v1","profile":ws.demo_profile,
             "selected":ws.index,"maps":[{"id":m.id,"x":m.x,"y":m.y,"cells":m.cells} for m in ws.maps]}
        suffix=".demo.json"
    else:
        raise ValueError("This workspace cannot be backed up automatically.")
    data=json.dumps(doc,ensure_ascii=False,allow_nan=False).encode("utf-8")
    if len(data)>(32 if getattr(ws,"kp_binding",None) else 1)*1024*1024:
        raise ValueError("The backup exceeds the supported draft size.")
    dest=folder()
    dest.mkdir(parents=True,exist_ok=True)
    prefix=datetime.now().strftime("%Y%m%d_%H%M%S_")
    # A unique name prevents overwriting an earlier session or a user file.
    with NamedTemporaryFile(dir=dest,prefix=prefix,suffix=".part",delete=False) as stream:
        temp=Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        except OSError:
            stream.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        if temp.read_bytes()!=data:
            raise OSError("Could not verify the recovery copy.")
        out=temp.with_suffix(suffix)
        if out.exists():raise FileExistsError(str(out))
        temp.rename(out)
        return out
    finally:
        temp.unlink(missing_ok=True)


def read_demo(path):
    # Rebuild only a built-in simulation. No raw source or address is imported.
    if path.stat().st_size>1024*1024:raise ValueError("Demo backup is too large.")
    doc=json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc,dict) or doc.get("format")!="DidisTuningSuite.demo.v1" or not isinstance(doc.get("profile"),str):
        raise ValueError("Invalid demo backup.")
    ws=Workspace()
    ws.demo(doc["profile"])
    items=doc.get("maps")
    if not isinstance(items,list) or len(items)!=len(ws.maps) or type(doc.get("selected")) is not int:
        raise ValueError("Invalid demo table list.")
    for m,item in zip(ws.maps,items):
        if not isinstance(item,dict) or item.get("id")!=m.id:
            raise ValueError("Unexpected demo table.")
        values=item.get("cells")
        if not isinstance(values,list) or len(values)!=len(m.cells) or any(
                type(v) not in (int,float) or not m.lo<=v<=m.hi or not math.isfinite(v)
                or round(v,m.dp)!=v for v in values):
            raise ValueError("Invalid demo values.")
        m.cells=values
        for key,n in (("x",m.cols),("y",m.rows)):
            axis=item.get(key)
            if not isinstance(axis,list) or any(type(v) not in (int,float) for v in axis):
                raise ValueError("Invalid demo axis.")
            setattr(m,key,strictly_ascending(axis,n))
    ws.choose(doc["selected"])
    ws.saved_edits=ws.changes()
    return ws

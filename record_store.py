"""Local datalog CSVs shared by R/stop and manual export."""
import csv
import os
from datetime import datetime
from tempfile import NamedTemporaryFile
from pathlib import Path
from appearance import settings_path
from display_config import METRICS

def log_dir():
    return settings_path().parent / "Logs"

def rows(records):
    keys=["stamp","source","rpm","map","map_raw","tps","ign","stft","ltft","ect","iat","maf","speed","load","loop"]
    observed={k for row in records for k in row}
    keys.extend(k for k,_,_,_ in METRICS if k not in keys and k in observed)
    keys.extend(k for k in ("lambda","afr") if k in observed and k not in keys)
    keys.extend(k for k in ("sample_request","sample_fields","response_raw") if k in observed)
    origin=records[0]["_t"]
    yield keys+["elapsed_s"]
    for item in records:
        yield [item.get(k,"") for k in keys]+[f"{item['_t']-origin:.6f}"]

def save(records):
    folder=log_dir()
    folder.mkdir(parents=True,exist_ok=True)
    kind="Honda" if records[0]["source"]=="ecu_obd" else "Simulation"
    prefix=datetime.now().strftime("%Y%m%d_%H%M%S_")+kind+"_"
    temp=NamedTemporaryFile(mode="w",dir=folder,prefix=prefix,suffix=".part",
                            encoding="utf-8-sig",newline="",delete=False)
    path=Path(temp.name)
    try:
        with temp:
            csv.writer(temp).writerows(rows(records))
            temp.flush()
            os.fsync(temp.fileno())
        final=path.with_suffix(".csv")
        if final.exists():raise FileExistsError(str(final))
        path.rename(final)
        return final
    finally:
        path.unlink(missing_ok=True)

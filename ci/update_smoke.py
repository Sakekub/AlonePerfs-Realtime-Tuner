"""Exercise the packaged update helper on Windows, with a real installed app and setup."""
from pathlib import Path
import hashlib, json, shutil, subprocess, sys, tempfile, time
installer=Path(sys.argv[1]).resolve();appdir=Path(sys.argv[2]).resolve()
with tempfile.TemporaryDirectory(prefix="AlonePerfs update test ") as d:
    root=Path(d);helper=root/"AlonePerfs_UpdateHelper.exe";setup=root/installer.name
    shutil.copy2(appdir/helper.name,helper);shutil.copy2(installer,setup)
    with setup.open("rb") as f:digest=hashlib.file_digest(f,"sha256").hexdigest()
    # Seed both files only in the disposable test installation. Neither may be replaced.
    folder=appdir/"Settings"
    folder.mkdir(exist_ok=True)
    adapter=folder/"J2534.json"
    if not adapter.exists():
        adapter.write_text(json.dumps({"adapter":"sm2"}),encoding="utf-8")
    samples={adapter:adapter.read_bytes()}
    for name in ("settings.json","settings.backup.json","DTC_Preview/Demo/check.json","ORI_Profiles/check.json","ORI_Profiles/DTC/check.json"):
        config=folder/name
        config.parent.mkdir(exist_ok=True,parents=True)
        if not config.exists():
            with config.open("x",encoding="utf-8") as f:
                json.dump({"theme":"Track Hybrid","plot_signals":["rpm","map","ign"],"test":name},f)
        samples[config]=config.read_bytes()
    # Parent surrogate holds a process alive briefly. Setup must wait for it.
    for sha,expected in [("0"*64,False),(digest,True)]:
        # Stand-in for an installed client with a lingering background thread.
        task="import time;time.sleep(2)"
        if expected:
            task=("import updater,threading,time; threading.Thread(target=time.sleep,args=(60,)).start(); "
                  "time.sleep(2); updater.exit_for_update(); raise SystemExit(1)")
        parent=subprocess.Popen([sys.executable,"-c",task])
        begin=time.monotonic()
        result=subprocess.run([str(helper),"--parent",str(parent.pid),"--installer",str(setup),"--sha256",sha,
            "--appdir",str(appdir),"--no-relaunch"],timeout=150)
        assert parent.wait(timeout=10)==0
        assert time.monotonic()-begin>=1.5
        report=json.loads((root/"update-result.json").read_text(encoding="utf-8"))
        print("Update helper result",report)
        assert report["ok"] is expected and (result.returncode==0)==expected
        assert (appdir/"AlonePerfs_Realtime_Tuner.exe").is_file()
        assert all(config.read_bytes()==before for config,before in samples.items()),"Settings changed during update"
    print("PASS app-local settings retained")
    print("PASS real silent setup, forced client exit with lingering thread, updater waits for parent and rejects tampered installer")

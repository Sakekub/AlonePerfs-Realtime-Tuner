"""Native update discovery via the user's authenticated GitHub CLI. No embedded token."""
import hashlib, json, os, re, shutil, subprocess, tempfile
from pathlib import Path
from build_info import VERSION, BUILD, ATTEMPT
REPO="Sakekub/AlonePerfs-Realtime-Tuner"
RELEASES="https://github.com/"+REPO+"/releases"

def version_key(tag):
    m=re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)-build\.(\d+)\.(\d+)",tag)
    return tuple(map(int,m.groups())) if m else None

def current_key():return (*map(int,VERSION.split('.')),BUILD,ATTEMPT)

def gh(*args,timeout=40):
    exe=shutil.which("gh")
    if not exe:raise RuntimeError("GitHub CLI is not installed. Use the private Releases page to download manually.")
    opts={"creationflags":getattr(subprocess,"CREATE_NO_WINDOW",0)} if os.name=="nt" else {}
    p=subprocess.run([exe,*args],capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=timeout,**opts)
    if p.returncode:raise RuntimeError("GitHub CLI could not access the private repository. Sign in with gh auth login, or use Releases.\n"+p.stderr[:300])
    return p.stdout

def find_update():
    releases=json.loads(gh("api",f"repos/{REPO}/releases?per_page=30"))
    candidates=[]
    for r in releases:
        key=version_key(r.get("tag_name",""))
        if not key or key<=current_key() or r.get("draft"):continue
        assets={a['name']:a for a in r.get('assets',[])}
        exe=f"AlonePerfs_Realtime_Tuner_v{key[0]}.{key[1]}_Setup_x86.exe"
        if exe in assets and "SHA256SUMS.txt" in assets:candidates.append((key,r['tag_name'],exe))
    return max(candidates)[1:] if candidates else None

def verify_download(installer,manifest):
    lines=manifest.read_text(encoding="ascii").splitlines()
    expected=[]
    for line in lines:
        parts=line.split(maxsplit=1)
        if len(parts)==2 and parts[1].lstrip('* ')==installer.name and re.fullmatch(r"[0-9a-fA-F]{64}",parts[0]):expected.append(parts[0].lower())
    if len(expected)!=1 or hashlib.sha256(installer.read_bytes()).hexdigest()!=expected[0]:raise ValueError("Installer SHA-256 mismatch. Do not run.")
    return expected[0]

def download(tag,filename):
    key=version_key(tag)
    if not key or key<=current_key() or filename!=f"AlonePerfs_Realtime_Tuner_v{key[0]}.{key[1]}_Setup_x86.exe":raise ValueError("Unexpected or non-newer release")
    dest=Path(tempfile.mkdtemp(prefix="AlonePerfs-update-"))
    try:
        gh("release","download",tag,"--repo",REPO,"--pattern",filename,"--pattern","SHA256SUMS.txt","--dir",str(dest),timeout=180)
        verify_download(dest/filename,dest/"SHA256SUMS.txt")
        return dest/filename
    except Exception:
        shutil.rmtree(dest,ignore_errors=True);raise

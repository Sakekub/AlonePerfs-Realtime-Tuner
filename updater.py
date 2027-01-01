"""Public repository updater; HTTPS, fixed repository, and manifest verification."""
import hashlib, json, os, re, shutil, subprocess, tempfile, sys
from pathlib import Path
from urllib import request, error, parse
from build_info import VERSION, BUILD, ATTEMPT
REPO="Sakekub/AlonePerfs-Realtime-Tuner"
RELEASES="https://github.com/"+REPO+"/releases"
API="https://api.github.com/repos/"+REPO
EXE="AlonePerfs_Realtime_Tuner.exe"
HELPER="AlonePerfs_UpdateHelper.exe"
LIMIT=128*1024*1024

def version_key(tag):
    m=re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)-build\.(\d+)\.(\d+)",tag)
    return tuple(map(int,m.groups())) if m else None

def current_key():return (*map(int,VERSION.split('.')),BUILD,ATTEMPT)
def installer_name(key):return f"AlonePerfs_Realtime_Tuner_v{key[0]}.{key[1]}_Setup_x86.exe"
class AssetRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        url=parse.urlsplit(newurl)
        host=url.hostname or ""
        if url.scheme!="https" or url.username or url.password or url.port not in (None,443) or (host not in ("api.github.com","github.com") and not host.endswith(".githubusercontent.com")):
            raise RuntimeError("Rejected unexpected release download redirect.")
        new=super().redirect_request(req,fp,code,msg,headers,newurl)
        if new:
            new.remove_header("Authorization")
        return new

def _open(url,accept="application/vnd.github+json"):
    req=request.Request(url,headers={"Accept":accept,"User-Agent":"AlonePerfs-Realtime-Tuner","X-GitHub-Api-Version":"2022-11-28"})
    try:return request.build_opener(AssetRedirect()).open(req,timeout=12)
    except error.HTTPError as e:raise RuntimeError(f"GitHub update access failed (HTTP {e.code}). Check release availability or rate limit.") from None
    except (error.URLError,OSError):raise RuntimeError("GitHub update connection failed. Check internet and try again.") from None

def _json(path):
    with _open(API+path) as response:
        data=response.read(4*1024*1024+1)
    if len(data)>4*1024*1024:raise ValueError("Release metadata too large.")
    return json.loads(data)

def find_update():
    releases=_json("/releases?per_page=30")
    candidates=[]
    for r in releases:
        key=version_key(r.get("tag_name",""))
        if not key or key<=current_key() or r.get("draft"):continue
        assets={a['name']:a for a in r.get('assets',[])}
        exe=installer_name(key)
        if exe in assets and "SHA256SUMS.txt" in assets:candidates.append((key,r['tag_name'],exe))
    return max(candidates)[1:] if candidates else None

def sha256_file(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def verify_download(installer,manifest):
    if manifest.stat().st_size>32768 or installer.stat().st_size>LIMIT:raise ValueError("Invalid update size.")
    expected=[]
    for line in manifest.read_text(encoding="ascii").splitlines():
        parts=line.split(maxsplit=1)
        if len(parts)==2 and parts[1].lstrip('* ')==installer.name and re.fullmatch(r"[0-9a-fA-F]{64}",parts[0]):expected.append(parts[0].lower())
    if len(expected)!=1 or sha256_file(installer)!=expected[0]:raise ValueError("Installer SHA-256 mismatch. Do not run.")
    return expected[0]

def _asset(asset,tag,target,limit,progress=None):
    aid=asset.get("id");size=asset.get("size")
    if type(aid) is not int or type(size) is not int or not 0<size<=limit:raise ValueError("Invalid release asset.")
    url=RELEASES+"/download/"+parse.quote(tag,safe="")+"/"+parse.quote(target.name,safe="")
    with _open(url,"application/octet-stream") as resp,target.open("xb") as out:
        n=0
        while block:=resp.read(65536):
            n+=len(block)
            if n>size:raise ValueError("Release asset size mismatch.")
            out.write(block)
            if progress:progress(n,size)
        if n!=size:raise ValueError("Incomplete release asset.")

def download(tag,filename,progress=None):
    key=version_key(tag)
    if not key or key<=current_key() or filename!=installer_name(key):raise ValueError("Unexpected or non-newer release")
    dest=Path(tempfile.mkdtemp(prefix="AlonePerfs-update-"))
    try:
        r=_json("/releases/tags/"+parse.quote(tag,safe=""))
        if r.get("draft") or r.get("tag_name")!=tag:raise ValueError("Unexpected release.")
        assets={a["name"]:a for a in r["assets"]}
        _asset(assets["SHA256SUMS.txt"],tag,dest/"SHA256SUMS.txt",32768)
        _asset(assets[filename],tag,dest/filename,LIMIT,progress)
        verify_download(dest/filename,dest/"SHA256SUMS.txt")
        return dest/filename
    except Exception:
        shutil.rmtree(dest,ignore_errors=True);raise

def installed_app():
    exe=Path(sys.executable).resolve()
    return os.name=="nt" and getattr(sys,"frozen",False) and exe.name==EXE and (exe.parent/"Uninstall.exe").is_file() and (exe.parent/HELPER).is_file()

def exit_for_update():
    """Called only after local saves and successful launch of the external helper."""
    # End this process alone. No process search or name-based termination.
    os._exit(0)

def launch_install(installer):
    if not installed_app():raise RuntimeError("Auto-install requires the installed Windows version.")
    digest=verify_download(installer,installer.parent/"SHA256SUMS.txt")
    exe=Path(sys.executable).resolve()
    helper=installer.parent/HELPER
    shutil.copy2(exe.parent/HELPER,helper)
    # Helper must run outside the installed directory so setup can replace all binaries.
    subprocess.Popen([str(helper),"--parent",str(os.getpid()),"--installer",str(installer),
                      "--sha256",digest,"--appdir",str(exe.parent)],cwd=installer.parent,
                      creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),env={**os.environ,"PYINSTALLER_RESET_ENVIRONMENT":"1"})

# Preview 23 uses a separate installer. Never feed its x64 package to the v1 helper.
PREVIEW_TAG = "didis-v2.0.0-preview.23"
PREVIEW_FILE = "DidisTuningSuite_2.0.0-preview.23_Setup_x64.exe"
PREVIEW_SHA = "1c7309cf27c0becc7a512d0b06085429da44efefbd5c1ae222085af6330c871b"

def preview_supported():
    arch = os.environ.get("PROCESSOR_ARCHITEW6432") or os.environ.get("PROCESSOR_ARCHITECTURE", "")
    return os.name == "nt" and arch.upper() == "AMD64" and sys.getwindowsversion().major >= 10

def download_preview(progress=None):
    release = _json("/releases/tags/" + PREVIEW_TAG)
    assets = [a for a in release.get("assets", []) if a.get("name") == PREVIEW_FILE]
    if (release.get("draft") is not False or release.get("prerelease") is not True or
        release.get("tag_name") != PREVIEW_TAG or len(assets) != 1 or
        assets[0].get("state") != "uploaded" or assets[0].get("digest") != "sha256:" + PREVIEW_SHA):
        raise ValueError("Preview 23 is unavailable or its SHA-256 has changed.")
    folder = Path(tempfile.mkdtemp(prefix="Didis-preview23-"))
    try:
        target = folder / PREVIEW_FILE
        _asset(assets[0], PREVIEW_TAG, target, LIMIT, progress)
        if sha256_file(target) != PREVIEW_SHA:
            raise ValueError("Preview 23 checksum mismatch.")
        return target
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise

def launch_preview(target):
    if not preview_supported() or target.name != PREVIEW_FILE or sha256_file(target) != PREVIEW_SHA:
        raise ValueError("Preview 23 needs Windows x64 and the original verified installer.")
    # Use the interactive installer. Keep v1 untouched and isolated from v2.
    return subprocess.Popen([str(target)], cwd=target.parent,
                            env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT":"1"})

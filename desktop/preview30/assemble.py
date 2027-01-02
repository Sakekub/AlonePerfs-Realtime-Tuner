"""Reassemble the public x64 distribution using verified runtime packs only."""
import hashlib, os, shutil, subprocess, sys, zipfile
from pathlib import Path
here = Path(__file__).resolve().parent
work = Path(sys.argv[1]).resolve()
work.mkdir(parents=True, exist_ok=True)
target = work/'publish'
target.mkdir()
nsis = work/'nsis'
def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()

def get(url, expected):
    f = work/url.split('/')[-1]
    if not f.exists():
        subprocess.run(['curl','-fsSL','--retry','3','--proto','=https','-o',str(f),url],check=True)
    if digest(f) != expected:
        raise ValueError('Dependency checksum mismatch: '+f.name)
    return f

for file,sha in [
    ('nsis-common_3.11-1_all.deb','103a3284c1a5356efa0aba90fdfc391c3cde8e7df8726377cef0f98471584047'),
    ('nsis_3.11-1_amd64.deb','e6eb6ffb70f0df09e95dedb2d2cf55ad3c2679f7c2ae357d0c00cc4c83178690')]:
    deb = get('https://deb.debian.org/debian/pool/main/n/nsis/'+file,sha)
    subprocess.run(['dpkg-deb','-x',str(deb),str(nsis)],check=True)

expected = {name:sha for sha,name in (line.split('  ',1) for line in (here/'payload.sha256').read_text().splitlines())}
for pack,sha in [
    ('netcore','d94ce14ef10caa1adfbdeb0426493486685de9c4cc8debeff36d38d9b08318a1'),
    ('windowsdesktop','58da08d83e919c7205a282621783ee28df45b47e3fec8a83ad18c9fcc3077224')]:
    pkg = f'microsoft.{pack}.app.runtime.win-x64'
    file = get(f'https://api.nuget.org/v3-flatcontainer/{pkg}/10.0.0/{pkg}.10.0.0.nupkg',sha)
    with zipfile.ZipFile(file) as z:
        for path in z.namelist():
            for prefix in ('runtimes/win-x64/native/','runtimes/win-x64/lib/net10.0/'):
                if not path.startswith(prefix):
                    continue
                name = path[len(prefix):]
                if name in expected:
                    data = z.read(path)
                    if hashlib.sha256(data).hexdigest()==expected[name]:
                        (target/name).parent.mkdir(exist_ok=True,parents=True)
                        (target/name).write_bytes(data)
py = get('https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-win32.zip',
         '084b9eb24cb848605c895d05b738fbc2572efc8b4c18c415a824065864a2b853')
with zipfile.ZipFile(py) as z:
    z.extractall(target/'Bridge')
# Reuse the already published app host and bridge. Verify the complete final file list below.
for bundle in (here.parent/'preview24'/'desktop.zip',here/'desktop.zip'):
    with zipfile.ZipFile(bundle) as z:
        z.extractall(target)
actual = {p.relative_to(target).as_posix():digest(p) for p in target.rglob('*') if p.is_file()}
if actual != expected:
    raise ValueError('Public payload mismatch: '+str([k for k in set(actual)|set(expected) if actual.get(k)!=expected.get(k)]))
print('Verified',len(actual),'public payload files')
os.environ['NSISDIR'] = str(nsis/'usr/share/nsis')
subprocess.run([sys.executable,str(here/'Installer/build.py'),str(target),str(work/'release'),
                '--compiler',str(nsis/'usr/bin/makensis')],check=True)

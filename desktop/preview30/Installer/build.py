"""Build a per-user x64 installer from a clean, self-contained publish folder."""
import argparse, hashlib, os, re, shutil, subprocess, tempfile
from pathlib import Path
from xml.etree import ElementTree as ET
root=Path(__file__).resolve().parents[1]
args=argparse.ArgumentParser()
args.add_argument("publish", type=Path)
args.add_argument("output", type=Path)
args.add_argument("--compiler",default="makensis")
a=args.parse_args()
version=ET.parse(root/"Directory.Build.props").findtext(".//Version")
m=re.fullmatch(r"2\.(\d+)\.(\d+)(?:-preview\.(\d+))?",version)
if not m:raise ValueError("Unsupported version")
major,minor,seq=map(int,(m[1],m[2],m[3] or "65535"))
if max(major,minor,seq)>65535:raise ValueError("Version component too large")
numeric=f"2.{major}.{minor}.{seq}"
name=f"DidisTuningSuite_{version}_Setup_x64.exe"
a.output.mkdir(parents=True,exist_ok=True)
src=a.publish.resolve()
if not all((src/file).is_file() for file in ("DidisTuningSuite.exe","DidisTuningSuite.dll","Core.dll","coreclr.dll","Bridge/python.exe","Bridge/worker.py","README_TH.txt")):raise ValueError("Incomplete publish")
with tempfile.TemporaryDirectory(prefix="didisbuild-") as work:
 d=Path(work)
 for f in ["Setup.nsi","Wizard.bmp"]:shutil.copy2(root/"Installer"/f,d/f)
 shutil.copy2(root/"assets/branding/DidisTuningSuite.ico",d/"Didis.ico")
 files=[]; dirs=set()
 for f in sorted(src.rglob("*")):
  rel=f.relative_to(src)
  if f.is_symlink(): raise ValueError("Symlink "+str(rel))
  if not f.is_file() or f.suffix.lower() in (".pdb",".pyc") or "__pycache__" in rel.parts: continue
  if f.name.lower().startswith("didisservicekeygen") or f.suffix.lower() in (".dtskey",".key",".dpapi",".sdenc",".orienc",".pfx",".pem") or any(part.lower() in ("garage","settings","logs","private") for part in rel.parts) or f.suffix.lower() in (".kp",".bin",".mod",".ori",".dbin",".log",".csv",".dtsdraft") or any(c in str(rel) for c in '$"\n\r'):
   raise ValueError("Unexpected file "+str(rel))
  target=d/"payload"/rel
  target.parent.mkdir(parents=True,exist_ok=True)
  shutil.copy2(f,target)
  files.append(str(rel).replace("/","\\"))
  dirs.update(str(folder).replace("/","\\") for folder in rel.parents if folder!=Path("."))
 lines=[f'!define VER "{version}"',f'!define NUM "{numeric}"',f'!define EXE "{name}"','!macro CleanOwned base']
 lines+=[r'Delete "$'+'{base}\\'+f+'"' for f in files+["Uninstall.exe"]]
 lines+=[r'RMDir "$'+'{base}\\'+folder+'"' for folder in sorted(dirs,key=len,reverse=True)]
 lines+=['RMDir "$'+'{base}"','!macroend']
 (d/"generated.nsh").write_text('\n'.join(lines)+'\n',encoding='utf-8-sig')
 subprocess.run([a.compiler,"-V3" if os.name!="nt" else "/V3","Setup.nsi"],cwd=d,check=True)
 target=a.output/name
 shutil.copy2(d/name,target)
 sha=hashlib.sha256(target.read_bytes()).hexdigest()
 (target.parent/(name+".sha256")).write_text(f"{sha}  {name}\n",encoding="ascii")
 print(f"{len(files)} payload files. Tag didis-v{version}. SHA256 {sha}")

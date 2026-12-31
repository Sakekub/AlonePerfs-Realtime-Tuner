"""One authenticated resource containing the private calibration collection."""
from pathlib import Path
from zipfile import ZipFile, ZIP_STORED
import os,sys,struct,zlib
from hashlib import sha256
from windows_access import dpapi,save_blob

RESOURCE="470447194c5a9d08a8.rsc"
SETUP="4dde83976d6156729d.rsc"
PROFILE="62cee066d028f210.rsc"
PROFILE_MEMBER="Source/assets/profiles/rna_phase5.json"
PROFILE_LIMIT=2*1024*1024
VERSION=b"DTSR03"
PORTABLE=b"P"
LOCAL=b"W"
SIZE=1<<20
LIMIT=16*SIZE
LEGACY_ORI=("Y330","Y730","Y750","Y830")
ORI=("J040","Y330","Y710","Y730","Y750","Y820","Y830","Y840")
SD=("J040","Y330","Y710","Y730","Y750","Y820","Y830","Y840")
INDEX=tuple((kind,cal) for kind,ids in (("ORI",ORI),("SD",SD)) for cal in ids)
LEGACY_INDEX=tuple((kind,cal) for kind,ids in (("ORI",LEGACY_ORI),("SD",SD)) for cal in ids)
PAYLOAD_HEADER=b"DTSIDX4\0"

def index_for(payload):
    return INDEX if payload.startswith(PAYLOAD_HEADER) else LEGACY_INDEX


def backend():
    if sys.platform=="win32" and not getattr(sys,"frozen",False) and sys.version_info[:2]==(3,12):
        arch="win32" if sys.maxsize<2**32 else "win_amd64"
        folder=Path(__file__).resolve().parent/"_runtime"/arch
        if folder.is_dir() and str(folder) not in sys.path:sys.path.insert(0,str(folder))
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.exceptions import InvalidTag
    except (ImportError,OSError) as exc:
        raise ValueError("Protected BIN support requires Python 3.12 and the supplied Windows runtime.") from exc
    return AESGCM,InvalidTag


def _seal(data,key,state,wrapped=b""):
    AESGCM,_=backend()
    nonce=os.urandom(12)
    aad=VERSION+state+struct.pack(">H",len(wrapped))+wrapped
    return aad+nonce+AESGCM(key).encrypt(nonce,data,aad)


def _open(content,transform,ticket=None):
    AESGCM,InvalidTag=backend()
    if len(content)<37 or len(content)>LIMIT or content[:6]!=VERSION:
        raise ValueError("Unsupported application resource.")
    state=content[6:7]
    size=int.from_bytes(content[7:9],"big")
    end=9+size
    if size>16384 or len(content)<end+28:raise ValueError("Incomplete resource header.")
    if state==PORTABLE and not size and ticket is not None and len(ticket)==32:
        key=ticket
    elif state==LOCAL and size:
        try:key=transform(content[9:end],decrypt=True)
        except (ValueError,OSError) as exc:
            raise ValueError("This collection belongs to another Windows account or is damaged.") from exc
    else:
        raise ValueError("Incomplete installation. Extract the original private ZIP into a new folder.")
    if len(key)!=32:raise ValueError("Invalid resource access.")
    try:return AESGCM(key).decrypt(content[end:end+12],content[end+12:],content[:end])
    except InvalidTag as exc:raise ValueError("The resource failed authentication.") from exc


def _record(payload,index):
    kind,cal=INDEX[index]
    layout=index_for(payload)
    if (kind,cal) not in layout:
        raise ValueError("This calibration requires the expanded private library ZIP.")
    pos=layout.index((kind,cal))
    base=len(PAYLOAD_HEADER) if layout is INDEX else 0
    start=base+4*len(layout)
    if len(payload)<start:raise ValueError("Incomplete calibration index.")
    lengths=struct.unpack_from(">"+str(len(layout))+"I",payload,base)
    if min(lengths)<1 or sum(lengths)+start>len(payload):raise ValueError("Invalid calibration index.")
    start+=sum(lengths[:pos])
    index=pos
    inflater=zlib.decompressobj()
    try:data=inflater.decompress(payload[start:start+lengths[index]],SIZE+1)
    except zlib.error as exc:raise ValueError("Invalid calibration data.") from exc
    if len(data)!=SIZE or not inflater.eof or inflater.unused_data:raise ValueError("Incomplete calibration.")
    from ori_library import CATALOG,application_sw
    from speed_density import DIGESTS
    name="37805-RNA-"+cal
    catalog=CATALOG if kind=="ORI" else DIGESTS
    if application_sw(data)!=name or sha256(data).hexdigest()!=catalog[name]:
        raise ValueError("Resource does not match the selected calibration.")
    return data


def _read(path,limit):
    with path.open("rb") as f:data=f.read(limit+1)
    if len(data)>limit:raise ValueError("Unexpected resource size.")
    return data


class Collection:
    def __init__(self,directory,transform=dpapi):
        self.path=Path(directory)/"assets"/RESOURCE
        self.setup=self.path.with_name(SETUP)
        self.profile=self.path.with_name(PROFILE)
        self.transform=transform

    def _provision(self,content,ticket):
        if content[6:7]!=PORTABLE:
            raise ValueError("Use the original private library ZIP.")
        payload=_open(content,self.transform,ticket)
        # Verify every entry before changing the supplied package.
        for item in index_for(payload):_record(payload,INDEX.index(item))
        key=backend()[0].generate_key(bit_length=256)
        wrapped=self.transform(key,decrypt=False)
        if not 1<=len(wrapped)<=16384 or wrapped==key:raise ValueError("Cannot protect local resource key.")
        protected=_seal(payload,key,LOCAL,wrapped)
        if _open(protected,self.transform)!=payload:raise ValueError("Local verification failed.")
        return payload,protected

    def read_profile(self):
        from rna_phase5 import validate_catalog
        data=_open(_read(self.profile,PROFILE_LIMIT+32768),self.transform)
        validate_catalog(data)
        return data

    def _seal_profile(self,data):
        from rna_phase5 import validate_catalog
        validate_catalog(data)
        key=backend()[0].generate_key(bit_length=256)
        wrapped=self.transform(key,decrypt=False)
        if not 1<=len(wrapped)<=16384 or wrapped==key:raise ValueError("Cannot protect local MapPack key.")
        sealed=_seal(data,key,LOCAL,wrapped)
        if _open(sealed,self.transform)!=data:raise ValueError("Local MapPack verification failed.")
        return sealed

    def import_zip(self,path):
        # Read exact data entries only. No ZIP code or executable is extracted.
        if Path(path).stat().st_size>64*SIZE:
            raise ValueError("Select the original private resource ZIP.")
        with ZipFile(path) as archive:
            def member(name,limit,*,optional=False,stored=True):
                matches=[i for i in archive.infolist() if i.filename==name]
                if optional and not matches:return None
                if len(matches)!=1:
                    raise ValueError("Select the original private resource ZIP.")
                info=matches[0]
                if (info.flag_bits&1 or not 0<info.file_size<=limit or
                        (stored and (info.compress_type!=ZIP_STORED or info.file_size!=info.compress_size))):
                    raise ValueError("Invalid library entry.")
                return archive.read(info)
            content=member("Source/assets/"+RESOURCE,LIMIT)
            ticket=member("Source/assets/"+SETUP,32)
            profile=member(PROFILE_MEMBER,PROFILE_LIMIT,optional=True,stored=False)
        payload,protected=self._provision(content,ticket)
        # Validate the catalog and all firmware before changing any installed files.
        profile_sealed=None if profile is None else self._seal_profile(profile)
        install=True
        if self.path.exists() or self.setup.exists():
            if not self.path.is_file() or self.setup.exists():
                raise ValueError("A different library is already present. No files were replaced.")
            existing=_open(_read(self.path,LIMIT),self.transform)
            if existing==payload:
                install=False
            elif index_for(existing)==LEGACY_INDEX and index_for(payload)==INDEX:
                # Permit only a strict, verified superset of the existing 12 factory/model records.
                if any(_record(existing,INDEX.index(item))!=_record(payload,INDEX.index(item)) for item in LEGACY_INDEX):
                    raise ValueError("Existing library differs. No files were replaced.")
            elif index_for(existing)==INDEX and index_for(payload)==INDEX and all(
                    _record(existing,i)==_record(payload,i) for i in range(len(INDEX))):
                # Same 16 records with regenerated padding; preserve existing local resource.
                install=False
            else:
                raise ValueError("A different library is already present. No files were replaced.")
        if profile is not None and self.profile.is_file():
            if self.read_profile()!=profile:
                raise ValueError("Existing MapPack differs. No files were replaced.")
            profile_sealed=None
        # Atomic replacements. The only permitted library upgrade preserves all old records.
        if install:
            save_blob(self.path,protected)
            if _open(_read(self.path,LIMIT),self.transform)!=payload:raise ValueError("Local resource check failed.")
        if profile_sealed is not None:
            save_blob(self.profile,profile_sealed)
            if self.read_profile()!=profile:raise ValueError("Local MapPack check failed.")
            from rna_phase5 import catalog
            catalog.cache_clear()
        return install or profile_sealed is not None

    def _prepare(self):
        content=_read(self.path,LIMIT)
        if content[6:7]==LOCAL:
            return _open(content,self.transform)
        ticket=_read(self.setup,32)
        payload,protected=self._provision(content,ticket)
        # Temporary file contains authenticated ciphertext only, in the app directory.
        if _read(self.path,LIMIT)!=content:raise ValueError("Collection changed during startup. Reopen the app.")
        save_blob(self.path,protected)
        if _open(_read(self.path,LIMIT),self.transform)!=payload:raise ValueError("Local resource check failed.")
        # Retire only our verified, one-time provisioning file.
        if self.setup.exists() and _read(self.setup,32)==ticket:self.setup.unlink()
        return payload

    def prepare(self):
        if self.path.is_file() and self.setup.is_file():self._prepare()

    def available(self,kind):
        return tuple(cal for k,cal in index_for(self._prepare()) if k==kind)

    def read(self,kind,cal):
        index=INDEX.index((kind,cal))
        return _record(self._prepare(),index)

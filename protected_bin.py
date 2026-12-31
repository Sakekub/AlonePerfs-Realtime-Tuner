"""One authenticated resource containing the private calibration collection."""
from pathlib import Path
from zipfile import ZipFile, ZIP_STORED
import os,sys,struct,zlib
from hashlib import sha256
from windows_access import dpapi,save_blob

RESOURCE="470447194c5a9d08a8.rsc"
SETUP="4dde83976d6156729d.rsc"
VERSION=b"DTSR03"
PORTABLE=b"P"
LOCAL=b"W"
SIZE=1<<20
LIMIT=16*SIZE
ORI=("Y330","Y730","Y750","Y830")
SD=("J040","Y330","Y710","Y730","Y750","Y820","Y830","Y840")
INDEX=tuple((kind,cal) for kind,ids in (("ORI",ORI),("SD",SD)) for cal in ids)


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
    start=4*len(INDEX)
    if len(payload)<start:raise ValueError("Incomplete calibration index.")
    lengths=struct.unpack_from(">"+str(len(INDEX))+"I",payload)
    if min(lengths)<1 or sum(lengths)+start>len(payload):raise ValueError("Invalid calibration index.")
    start+=sum(lengths[:index])
    inflater=zlib.decompressobj()
    try:data=inflater.decompress(payload[start:start+lengths[index]],SIZE+1)
    except zlib.error as exc:raise ValueError("Invalid calibration data.") from exc
    if len(data)!=SIZE or not inflater.eof or inflater.unused_data:raise ValueError("Incomplete calibration.")
    from ori_library import CATALOG,application_sw
    from speed_density import DIGESTS
    kind,cal=INDEX[index]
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
        self.transform=transform

    def _provision(self,content,ticket):
        if content[6:7]!=PORTABLE:
            raise ValueError("Use the original private library ZIP.")
        payload=_open(content,self.transform,ticket)
        # Verify every entry before changing the supplied package.
        for i in range(len(INDEX)):_record(payload,i)
        key=backend()[0].generate_key(bit_length=256)
        wrapped=self.transform(key,decrypt=False)
        if not 1<=len(wrapped)<=16384 or wrapped==key:raise ValueError("Cannot protect local resource key.")
        protected=_seal(payload,key,LOCAL,wrapped)
        if _open(protected,self.transform)!=payload:raise ValueError("Local verification failed.")
        return payload,protected

    def import_zip(self,path):
        # Only read the two stored resources. Never extract or load ZIP code.
        if Path(path).stat().st_size>64*SIZE:
            raise ValueError("Select the original private resource ZIP.")
        with ZipFile(path) as archive:
            def member(name,limit):
                matches=[i for i in archive.infolist() if i.filename=="Source/assets/"+name]
                if len(matches)!=1:
                    raise ValueError("Select the original private resource ZIP.")
                info=matches[0]
                if (info.compress_type!=ZIP_STORED or info.flag_bits&1 or
                        info.file_size!=info.compress_size or not 0<info.file_size<=limit):
                    raise ValueError("Invalid library entry.")
                return archive.read(info)
            content=member(RESOURCE,LIMIT)
            ticket=member(SETUP,32)
        payload,protected=self._provision(content,ticket)
        if self.path.exists() or self.setup.exists():
            if self.path.is_file() and not self.setup.exists() and _open(_read(self.path,LIMIT),self.transform)==payload:
                return False
            raise ValueError("A different library is already present. No files were replaced.")
        save_blob(self.path,protected)
        if _open(_read(self.path,LIMIT),self.transform)!=payload:raise ValueError("Local resource check failed.")
        return True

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

    def read(self,kind,cal):
        index=INDEX.index((kind,cal))
        return _record(self._prepare(),index)

"""Reuse verified Windows runtime and sample candles from the 1.5.24 release."""
from pathlib import Path
import zipfile,hashlib,io,sys
source=Path(sys.argv[1]);base=Path(sys.argv[2]).read_bytes()
assert hashlib.sha256(base).hexdigest()=='7b98b6d2bd5e3675b5afe3c6e203c447484e7d619aeb3f24ff5fa223c823c891'
files=sorted(list(source.glob('*.py'))+[source/'사용설명서.txt',source/'PUSH-LICENSES.txt'])
assert 'maker.py' in [p.name for p in files]
out=Path(sys.argv[3])
with zipfile.ZipFile(io.BytesIO(base)) as old,zipfile.ZipFile(out,'w') as new:
    # Keep Windows binaries byte-identical without recompressing.
    names={p.name for p in files}
    entries=old.infolist()
    for i,entry in enumerate(entries):
        if entry.filename in names:continue
        end=entries[i+1].header_offset if i+1<len(entries) else old.start_dir
        data=base[entry.header_offset:end]
        entry.header_offset=new.fp.tell()
        new.fp.write(data);new.filelist.append(entry);new.NameToInfo[entry.filename]=entry
    new.start_dir=new.fp.tell()
    for p in files:
        zi=zipfile.ZipInfo(p.name,(2026,12,25,0,0,0))
        zi.create_system=3;zi.external_attr=0o100644<<16
        new.writestr(zi,p.read_bytes())
with zipfile.ZipFile(out) as z:
    assert z.testzip() is None
    assert all(z.read(p.name)==p.read_bytes() for p in files)
print(hashlib.sha256(out.read_bytes()).hexdigest())


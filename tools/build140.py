"""Reuse verified Windows runtime and sample candles from the original 1.1 release."""
from pathlib import Path
import zipfile,hashlib,io,sys
source=Path(sys.argv[1]);base=Path(sys.argv[2]).read_bytes()
assert hashlib.sha256(base).hexdigest()=='4fc5578c9fb31cfff6266ea6cb7772798c30e856704312ba8aa85a06f756dc61'
files=sorted(list(source.glob('*.py'))+[source/'사용설명서.txt',source/'notify.exe',source/'PUSH-LICENSES.txt'])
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

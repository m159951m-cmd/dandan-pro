import sys,tempfile
from pathlib import Path
sys.path.insert(0,'versions/1.5.13')
import updates
with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
    d=Path(tmp).resolve()
    def make(name):
        root=d/name
        (root/'runtime').mkdir(parents=True)
        for n in ('runtime/pythonw.exe','gui.py','Dandan.exe'):
            (root/n).touch()
        return root
    first=make('old app')
    second=make('단단 & new')
    link=d/'단단 PRO.lnk'
    print(updates.desktop_link(first,'1.5.13',d))
    assert link.is_file()
    print(updates.desktop_link(second,'v1.5.14',d))
    assert len(list(d.glob('*.lnk')))==1
    assert '최신' in updates.desktop_link(first,'1.5.13',d)
    link.unlink()
    link.write_bytes(b'other')
    try:updates.desktop_link(first,'1.5.13',d)
    except RuntimeError:pass
    assert link.read_bytes()==b'other'

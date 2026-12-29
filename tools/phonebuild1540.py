import sys,zipfile,hashlib
from pathlib import Path
source=Path(sys.argv[1])
out=Path(sys.argv[2])
with zipfile.ZipFile(out,'w') as z:
    for name in 'phone_runner phone_update galaxy_home bot core maker mobile closed livefees equity transfer patrick rules'.split():
        code=(source/(name+'.py')).read_text()
        if name=='core':
            code=code.replace('from PySide6.QtCore import QObject,Signal','''class LocalEvents:
    def connect(self,callback):
        self.emit=callback
''').replace('class Worker(QObject):','class Worker:').replace('    posted=Signal(object)','').replace('super().__init__();self.mode=mode','self.posted=LocalEvents();self.mode=mode')
            code=code.replace("                self.command(*cmd)","""                try:
                    self.command(*cmd)
                finally:
                    if cmd[0] in ('start','stop','manage'):self.posted.emit(('handled',))""")
        target='__main__.py' if name=='phone_runner' else name+'.py'
        compile(code,target,'exec')
        z.writestr(zipfile.ZipInfo(target),code.encode())
    import base64
    z.writestr(zipfile.ZipInfo('dandan.png'),base64.b64decode((source/'dandan.b64').read_bytes()))
print(hashlib.sha256(out.read_bytes()).hexdigest())

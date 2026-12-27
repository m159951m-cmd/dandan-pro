from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from hashlib import sha256
import sys

def digest(z):
    return sha256(''.join(n+' '+sha256(z.read(n)).hexdigest()+'\n' for n in sorted(z.namelist())).encode()).hexdigest()

if __name__=='__main__':
    folder,base,out=map(Path,sys.argv[1:])
    if sha256(base.read_bytes()).hexdigest()!='13cb60cd7cac0ec1b1b010b6a91d0c72be63390549ee60df9ec225181c342808':
        raise ValueError('Unexpected v1.5.9 archive')
    with ZipFile(base) as old, ZipFile(out,'w',ZIP_DEFLATED) as new:
        for item in old.infolist():
            path=folder/item.filename
            new.writestr(item,path.read_bytes() if '/' not in item.filename and path.is_file() else old.read(item))
        new.write(folder/'test_rsi.py','test_rsi.py')
    with ZipFile(out) as archive:
        if archive.testzip() or digest(archive)!='7c920adf0cfd8dc4154e7514f11bacc33a6d0268d3f5b519f1f4e8cf97603139':
            raise ValueError('Release contents differ from tested files')
    print(sha256(out.read_bytes()).hexdigest())

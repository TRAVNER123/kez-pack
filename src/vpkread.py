"""Чтение VPK v2 (каталог + куски) без внешних зависимостей."""
import struct, os
class VPK:
    def __init__(self, dirpath):
        self.dirpath=dirpath; self.base=dirpath[:-len("_dir.vpk")]
        with open(dirpath,"rb") as f: self.d=f.read()
        sig,ver,tree=struct.unpack_from("<III",self.d,0)
        assert sig==0x55AA1234,"не VPK"
        self.ver=ver; self.hdr=28 if ver==2 else 12; self.tree=tree
        self.files={}; p=self.hdr; d=self.d
        def s(p):
            e=d.index(b"\0",p); return d[p:e].decode("utf-8","replace"),e+1
        while True:
            ext,p=s(p)
            if not ext: break
            while True:
                path,p=s(p)
                if not path: break
                while True:
                    name,p=s(p)
                    if not name: break
                    crc,pre,arc,off,ln,term=struct.unpack_from("<IHHIIH",d,p); p+=18
                    full=("" if path==" " else path+"/")+name+("" if ext==" " else "."+ext)
                    self.files[full]=(crc,pre,arc,off,ln,p); p+=pre
    def read(self,name):
        crc,pre,arc,off,ln,pp=self.files[name]
        b=self.d[pp:pp+pre]
        if ln:
            if arc==0x7FFF: b+=self.d[self.hdr+self.tree+off:self.hdr+self.tree+off+ln]
            else:
                with open(f"{self.base}_{arc:03d}.vpk","rb") as f:
                    f.seek(off); b+=f.read(ln)
        return b

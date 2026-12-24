import unittest
import struct
import zlib
from frame049 import png_info
from frame049_patch import CLIENT,ENGINE,SHOT,CHAT,patch_client,patch_engine,patch_screen

def chunk(tag,raw):
    return struct.pack('>I',len(raw))+tag+raw+struct.pack('>I',zlib.crc32(tag+raw))
def png():
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',1,1,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(b'\0\0\0\0'))+chunk(b'IEND',b'')

class Tests(unittest.TestCase):
    def test_patch(self):
        for src,fn in [(CLIENT,patch_client),(ENGINE,patch_engine),(SHOT+'\n'+CHAT,patch_screen)]:
            out=fn(src)
            self.assertIn('VCMI_FRAME049_DIR',out)
            for bad in ('',out):
                with self.assertRaises(ValueError):fn(bad)
    def test_capture_before_replay(self):
        out=patch_client(CLIENT)
        self.assertLess(out.index('stackActivated'),out.index('"/request"'))
        self.assertLess(out.index('049 render capture timeout'),out.index(CLIENT))
    def test_png(self):
        self.assertEqual(png_info(png()),(1,1))
        for bad in (b'',png()[:-1],png()[:-5]+b'x'+png()[-4:]):
            with self.assertRaises(ValueError):png_info(bad)
if __name__=='__main__':unittest.main()

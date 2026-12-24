import unittest
from scrubpresent049_patch import patch_engine,patch_client,OLD,PRESENT,REDRAW,TEXTURE
from scrubpresent049 import audit_frames
import struct
import zlib
import tempfile
from pathlib import Path
def png(value):
    def chunk(tag,raw):
        return struct.pack('>I',len(raw))+tag+raw+struct.pack('>I',zlib.crc32(tag+raw))
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',1,1,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(bytes([0,value,0,0])))+chunk(b'IEND',b'')
class Tests(unittest.TestCase):
    def test_present_boundary(self):
        src=PRESENT+'\n'+REDRAW+'\n'+TEXTURE+'\n'+OLD
        out=patch_engine(src)
        self.assertNotIn(OLD,out)
        self.assertLess(out.index(PRESENT),out.index('std::ofstream done'))
        self.assertLess(out.index('windows().totalRedraw();'),out.index(REDRAW))
        self.assertLess(out.index(TEXTURE),out.index('screenHandlerInstance->screenShot()'))
        with self.assertRaises(ValueError):patch_engine(out)
        s=patch_client('\t\t\t\t\t\trender(serial);\n\t\t\t\t\t\tverify(wanted);\nSCRUB049_READY: 19 positions. Wheel down = older; up = newer. Return to position 19 to resume.')
        self.assertIn('milliseconds(1200)',s)
    def test_audit_frames(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            for name in ('drawn','done'):(p/name).write_text('2\n')
            (p/'frame-1.png').write_bytes(png(10))
            (p/'frame-2.png').write_bytes(png(20))
            rows=[dict(new=1),dict(new=19)]
            frames,samples=audit_frames(p,rows)
            self.assertEqual(samples,['frame-1.png','frame-2.png'])
            self.assertEqual(len(frames),2)
            (p/'frame-2.png').write_bytes(png(10))
            with self.assertRaises(ValueError):audit_frames(p,rows)
            (p/'frame-2.png').write_bytes(png(20))
            (p/'done').write_text('1\n')
            with self.assertRaises(ValueError):audit_frames(p,rows)
if __name__=='__main__':unittest.main()

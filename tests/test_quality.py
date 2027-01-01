import tempfile
import unittest
from pathlib import Path
import struct
import quality

TETRA=[((0,0,0),(0,1,0),(1,0,0)),((0,0,0),(1,0,0),(0,0,1)),((0,0,0),(0,0,1),(0,1,0)),((1,0,0),(0,1,0),(0,0,1))]
def binary(path, tris):
    with path.open('wb') as f:
        f.write(b'X'*80+struct.pack('<I',len(tris)))
        for tri in tris:
            f.write(struct.pack('<12fH',0,0,0,*(x for v in tri for x in v),0))
def ascii_stl(path,tris):
    lines=['solid test']
    for tri in tris:
        lines += ['facet normal 0 0 0','outer loop']+['vertex %s %s %s'%v for v in tri]+['endloop','endfacet']
    path.write_text('\n'.join(lines+['endsolid test']))

class Checks(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
    def test_site_clean(self):
        (self.root/'index.html').write_text('<a href="other.html">OK</a><img src="pic.png" alt="">')
        (self.root/'other.html').write_text('<a href="/">home</a>')
        (self.root/'pic.png').touch()
        self.assertTrue(quality.site(self.root)['passed'])
    def test_site_defects(self):
        (self.root/'index.html').write_text('<img src="lost.png"><a href="../escape">x</a><a href="https://example.com">x</a>')
        self.assertEqual({x['code'] for x in quality.site(self.root)['findings']},{'missing_alt','missing_local_target','outside_root'})
    def test_empty_site(self):
        self.assertFalse(quality.site(self.root)['passed'])
    def test_closed_binary(self):
        file=self.root/'solid.stl'; binary(file,TETRA)
        self.assertTrue(quality.mesh(file)['passed'])
    def test_open_ascii(self):
        file=self.root/'open.stl'; ascii_stl(file,TETRA[:-1])
        self.assertEqual(quality.mesh(file)['boundary_edges'],3)
    def test_below_bed(self):
        file=self.root/'under.stl'; binary(file,[tuple((x,y,z-1) for x,y,z in tri) for tri in TETRA])
        self.assertTrue(quality.mesh(file)['below_z0'])
    def test_bad_winding(self):
        file=self.root/'bad.stl'; binary(file,[TETRA[0][::-1],*TETRA[1:]])
        self.assertEqual(quality.mesh(file)['inconsistent_winding_edges'],3)
    def test_degenerate(self):
        file=self.root/'deg.stl'; binary(file,[*TETRA,((0,0,0),(1,0,0),(2,0,0))])
        self.assertEqual(quality.mesh(file)['degenerate_faces'],1)
    def test_nonmanifold(self):
        file=self.root/'duplicate.stl'; binary(file,[*TETRA,TETRA[0]])
        self.assertEqual(quality.mesh(file)['nonmanifold_edges'],3)
    def test_frames(self):
        from PIL import Image
        a=self.root/'a.png'; b=self.root/'b.png'
        Image.new('RGB',(16,16),'black').save(a); Image.new('RGB',(16,16),'white').save(b)
        self.assertTrue(quality.frames(a,a)['passed'])
        self.assertFalse(quality.frames(a,b)['passed'])
        self.assertAlmostEqual(quality.frames(a,b)['mean_absolute_rgb_difference'],1)
    def test_crop_and_size(self):
        from PIL import Image
        a=self.root/'a.png'; b=self.root/'b.png'
        Image.new('RGBA',(10,10),(0,0,0,0)).save(a); Image.new('RGB',(10,10),'white').save(b)
        self.assertTrue(quality.frames(a,b,crop=(2,2,4,4))['passed'])
        with self.assertRaises(ValueError): quality.frames(a,b,crop=(9,9,3,3))

if __name__=='__main__':
    unittest.main()

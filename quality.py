"""Local quality checks for static sites, STL meshes and aligned image pairs."""
import argparse
import collections
import json
import math
import re
import struct
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.missing_alt = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'img' and 'alt' not in attrs:
            self.missing_alt.append(self.getpos()[0])
        if tag in ('img', 'script', 'iframe', 'source'):
            attr = 'src'
        elif tag in ('a', 'link'):
            attr = 'href'
        else:
            return
        if attrs.get(attr):
            self.links.append((self.getpos()[0], attrs[attr]))

def site(root):
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError('site root must be a directory')
    findings = []
    pages = sorted(root.rglob('*.html'))
    for page in pages:
        if not page.resolve().is_relative_to(root):
            continue
        parser = PageParser()
        parser.feed(page.read_text(encoding='utf-8'))
        relative = page.relative_to(root).as_posix()
        for line in parser.missing_alt:
            findings.append(dict(file=relative,line=line,code='missing_alt'))
        for line, raw in parser.links:
            try:
                url = urlsplit(raw)
            except ValueError:
                findings.append(dict(file=relative,line=line,code='malformed_url',target=raw))
                continue
            if url.scheme or url.netloc or not url.path:
                continue
            path = unquote(url.path)
            target = ((root if path.startswith('/') else page.parent) / path.lstrip('/')).resolve()
            if not target.is_relative_to(root):
                findings.append(dict(file=relative,line=line,code='outside_root',target=raw))
                continue
            if target.is_dir():
                target = target / 'index.html'
            if not target.resolve().is_relative_to(root) or not target.is_file():
                findings.append(dict(file=relative,line=line,code='missing_local_target',target=raw))
    return dict(check='site',pages=len(pages),findings=findings,passed=bool(pages) and not findings)

def stl_triangles(path):
    data = Path(path).read_bytes()
    if len(data) >= 84:
        count = struct.unpack_from('<I',data,80)[0]
        if len(data) == 84 + 50*count:
            for i in range(count):
                v = struct.unpack_from('<12fH',data,84+50*i)[3:12]
                yield tuple(tuple(v[j:j+3]) for j in (0,3,6))
            return
    try:
        s = data.decode('ascii')
    except UnicodeError as exc:
        raise ValueError('Invalid binary or ASCII STL') from exc
    facets = re.findall(r'(?is)\bfacet\b(.*?)\bendfacet\b',s)
    if not facets:
        raise ValueError('No valid STL facets')
    for facet in facets:
        verts = re.findall(r'(?im)^\s*vertex\s+(\S+)\s+(\S+)\s+(\S+)\s*$',facet)
        if len(verts)!=3:
            raise ValueError('Each STL facet must have three vertices')
        yield tuple(tuple(float(x) for x in v) for v in verts)

def mesh(path, tolerance=1e-6):
    if not math.isfinite(tolerance) or tolerance<=0:
        raise ValueError('tolerance must be finite and positive')
    edges = collections.Counter()
    directions = collections.Counter()
    triangles = degenerate = 0
    zmin = math.inf
    zmax = -math.inf
    for tri in stl_triangles(path):
        triangles += 1
        if not all(math.isfinite(x) for v in tri for x in v):
            raise ValueError('Non-finite STL vertex')
        zmin = min(zmin,*(v[2] for v in tri))
        zmax = max(zmax,*(v[2] for v in tri))
        q = tuple(tuple(round(x/tolerance) for x in v) for v in tri)
        a,b,c = tri
        u=tuple(b[i]-a[i] for i in range(3)); v=tuple(c[i]-a[i] for i in range(3))
        cross=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
        if len(set(q))!=3 or math.hypot(*cross)<=tolerance*tolerance:
            degenerate += 1
            continue
        for p,r in zip(q,q[1:]+q[:1]):
            e=tuple(sorted((p,r)))
            edges[e]+=1
            directions[e]+=1 if p<r else -1
    boundary=sum(n==1 for n in edges.values())
    nonmanifold=sum(n>2 for n in edges.values())
    winding=sum(n==2 and directions[e]!=0 for e,n in edges.items())
    below=zmin < -tolerance
    return dict(check='mesh',triangles=triangles,degenerate_faces=degenerate,
                boundary_edges=boundary,nonmanifold_edges=nonmanifold,
                inconsistent_winding_edges=winding,z_min=zmin if triangles else None,
                z_max=zmax if triangles else None,below_z0=below,
                passed=bool(triangles) and not any((degenerate,boundary,nonmanifold,winding,below)))

def frames(reference, candidate, threshold=.1, crop=None):
    if not 0<=threshold<=1:
        raise ValueError('threshold must be within 0..1')
    try:
        from PIL import Image, ImageChops, ImageStat
    except ImportError as exc:
        raise ValueError('Install Pillow to enable image checks') from exc
    with Image.open(reference) as a, Image.open(candidate) as b:
        if a.size!=b.size:
            raise ValueError('Images must have identical dimensions; align them first')
        if crop:
            x,y,w,h=crop
            if min(x,y)<0 or min(w,h)<=0 or x+w>a.width or y+h>a.height:
                raise ValueError('Crop must be inside both images')
            a=a.crop((x,y,x+w,y+h)); b=b.crop((x,y,x+w,y+h))
        # Explicit alpha compositing avoids comparing invisible RGB values.
        def rgb(im):
            rgba=im.convert('RGBA')
            bg=Image.new('RGBA',rgba.size,'white')
            return Image.alpha_composite(bg,rgba).convert('RGB')
        diff=ImageChops.difference(rgb(a),rgb(b))
        score=sum(ImageStat.Stat(diff).mean)/(3*255)
        return dict(check='frames',mean_absolute_rgb_difference=score,threshold=threshold,
                    crop=crop,passed=score<=threshold,
                    limitation='Aligned pixel-change signal only; not an identity or anatomy classifier.')

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    s=sub.add_parser('site'); s.add_argument('root')
    m=sub.add_parser('mesh'); m.add_argument('stl'); m.add_argument('--tolerance',type=float,default=1e-6)
    f=sub.add_parser('frames'); f.add_argument('reference'); f.add_argument('candidate'); f.add_argument('--threshold',type=float,default=.1); f.add_argument('--crop',type=int,nargs=4,metavar=('X','Y','W','H'))
    args=p.parse_args(argv)
    try:
        if args.command=='site': result=site(args.root)
        elif args.command=='mesh': result=mesh(args.stl,args.tolerance)
        else: result=frames(args.reference,args.candidate,args.threshold,args.crop)
        print(json.dumps(result,indent=2,allow_nan=False))
        return 0 if result['passed'] else 1
    except (OSError,ValueError,RuntimeError,OverflowError) as exc:
        print(json.dumps(dict(error=str(exc)),indent=2))
        return 2

if __name__=='__main__':
    raise SystemExit(main())

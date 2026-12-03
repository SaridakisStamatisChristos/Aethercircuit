import copy
from itertools import combinations
import unittest
from pathlib import Path
from aethercircuit.geometry import geometry,auto_layout
from aethercircuit.model import load_project,design_hash
from test_sim import project,inst,net

ROOT=Path(__file__).resolve().parents[1]
def intersects_interior(a,b,box):
    x,y,w,h=box
    if a[1]==b[1]:return y<a[1]<y+h and max(min(a[0],b[0]),x)<min(max(a[0],b[0]),x+w)
    return x<a[0]<x+w and max(min(a[1],b[1]),y)<min(max(a[1],b[1]),y+h)

class GeometryClosure(unittest.TestCase):
    def test_orthogonal_obstacle_and_rotation(self):
        p=project([inst("a","switch"),inst("b","probe"),inst("obstacle","and")],
                  [net("n",("a","out"),("b","in"))])
        p["layout"]["main"]={"positions":{"a":[0,0],"b":[650,0],"obstacle":[300,-20]}}
        g=geometry(p,"main")
        self.assertFalse(g["routes"]["n"]["warnings"])
        for a,b in g["routes"]["n"]["segments"]:
            self.assertTrue(a[0]==b[0] or a[1]==b[1])
            self.assertFalse(intersects_interior(a,b,g["boxes"]["obstacle"]))
        h=design_hash(p);p["layout"]["main"]["rotation"]={"a":90}
        q=geometry(p,"main");pin=next(x for x in q["pins"] if x["instance"]=="a")
        self.assertEqual((pin["dx"],pin["dy"]),(0,1))
        self.assertEqual(design_hash(p),h)
        self.assertNotEqual(q["boxes"]["a"],g["boxes"]["a"])

    def test_crossing_never_creates_electrical_junction(self):
        p=project([inst("a","switch"),inst("b","probe"),inst("c","switch"),inst("d","probe")],
            [net("first",("a","out"),("b","in")),net("second",("c","out"),("d","in"))])
        p["layout"]["main"]={"positions":{"a":[0,150],"b":[650,150],"c":[300,-150],"d":[300,450]}}
        p["layout"]["main"]["rotation"]={"c":90,"d":90}
        g=geometry(p,"main")
        self.assertEqual(g["routes"]["first"]["junctions"],[])
        self.assertEqual(g["routes"]["second"]["junctions"],[])
        self.assertEqual(len(p["modules"][0]["nets"]),2)

    def test_autolayout_and_cpu_boxes_do_not_overlap(self):
        p=load_project(ROOT/"examples/cpu8/cpu8.acircuit.json")
        h=design_hash(p);g=geometry(p,"core")
        self.assertFalse(g["diagnostics"],g["diagnostics"])
        # Independent segment check: distinct nets may cross, but must never
        # share a positive-length collinear segment on the authored CPU layout.
        for (n,u),(m,v) in combinations(g["routes"].items(),2):
            for a,b in u["segments"]:
                for c,d in v["segments"]:
                    for i in (0,1):
                        j=1-i
                        if a[i]==b[i]==c[i]==d[i]:
                            self.assertGreaterEqual(max(min(a[j],b[j]),min(c[j],d[j])),min(max(a[j],b[j]),max(c[j],d[j])),(n,m))
        q=copy.deepcopy(p);q["layout"]["core"]["positions"]=auto_layout(q,"core")
        self.assertEqual(design_hash(q),h)
        self.assertFalse([x for x in geometry(q,"core")["diagnostics"] if x["code"]=="COMPONENT_OVERLAP"])
        self.assertEqual(geometry(p,"core"),g)

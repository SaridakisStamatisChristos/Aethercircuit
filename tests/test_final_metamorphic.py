"""Independent renaming, flattening and visual frame observations."""
import copy
import itertools
import unittest
from aethercircuit import Simulator,compile_design
from aethercircuit.geometry import geometry
from aethercircuit.model import design_hash
from aethercircuit.render import scene,svg,raster
from test_sim import project,inst,net,stim

class FinalMetamorphic(unittest.TestCase):
    def test_flatten_rename_exact_timing(self):
        child={"id":"cell","ports":[{"id":"i","direction":"in","width":1},{"id":"o","direction":"out","width":1}],
            "instances":[inst("g","not",delay=2)],"nets":[net("in",("@","i"),("g","a")),net("out",("@","o"),("g","out"))]}
        hier=project([inst("s","switch"),inst("x","module",module="cell"),inst("y","module",module="cell")],
            [net("a",("s","out"),("x","i")),net("b",("x","o"),("y","i")),net("z",("y","o"))],[child])
        flat=project([inst("source","switch"),inst("first","not",delay=2),inst("second","not",delay=2)],
            [net("input",("source","out"),("first","a")),net("middle",("first","out"),("second","a")),net("result",("second","out"))])
        for a,b,c in itertools.product("01XZ",repeat=3):
            seq=[(5,a),(6,b),(9,c)]
            s=Simulator(compile_design(hier),[stim(t,"s",v) for t,v in seq]).run(15)
            f=Simulator(compile_design(flat),[stim(t,"source",v) for t,v in seq]).run(15)
            for x,y in (("a","input"),("b","middle"),("z","result")):
                sx,fy="main/"+x,"main/"+y
                self.assertEqual([s.value_at(sx,t) for t in range(16)],[f.value_at(fy,t) for t in range(16)])
                self.assertEqual([(v.tick,v.delta,v.old,v.new) for v in s.trace_window(sx,0,15)],[(v.tick,v.delta,v.old,v.new) for v in f.trace_window(fy,0,15)])
            q=copy.deepcopy(hier);q["modules"].reverse()
            for m in q["modules"]:
                m["instances"].reverse();m["nets"].reverse();m["ports"].reverse()
                for n in m["nets"]:n["endpoints"].reverse()
            self.assertEqual(design_hash(q),design_hash(hier))
            self.assertEqual(Simulator(compile_design(q),[stim(t,"s",v) for t,v in reversed(seq)]).run(15).trace_hash(),s.trace_hash())

    def test_portrait_and_camera_safe_areas(self):
        p=project([inst("a","switch"),inst("b","probe")],[net("wide",("a","out"),("b","in"))])
        p["name"]="A long title "*20
        p["layout"]["main"]={"positions":{"a":[0,0],"b":[600,0]}}
        for width,height in ((320,240),(720,1280),(1280,720),(1920,1080)):
            for camera in (None,{"zoom":4,"x":-200,"y":50}):
                s=scene(p,width=width,height=height,camera=camera,caption="An extended caption "*20)
                self.assertEqual(raster(s).size,(width,height))
                self.assertEqual(svg(s),svg(scene(p,width=width,height=height,camera=camera,caption="An extended caption "*20)))
                headers=[v for v in s.items if v[0]=="rect" and v[1]==v[2]==0 and v[3]==width and v[4]==77]
                self.assertEqual(len(headers),1)
                legend=[v for v in s.items if v[0]=="text" and v[3] in ("1 HIGH","0 LOW","X UNKNOWN","Z HIGH-Z")]
                self.assertEqual(len(legend),4)
                from PIL import ImageFont
                boxes=[]
                for _,x,y,t,_,size in legend:
                    w=ImageFont.load_default(size=size).getlength(t);boxes.append((x,y,x+w,y+size))
                    self.assertLessEqual(x+w,width);self.assertLessEqual(y+size,height)
                for a,b in itertools.combinations(boxes,2):
                    self.assertFalse(a[0]<b[2] and b[0]<a[2] and a[1]<b[3] and b[1]<a[3])
        self.assertEqual(geometry(p,"main"),geometry(p,"main"))

    def test_component_headers_have_disjoint_vertical_bounds(self):
        p=project([inst("source","switch"),inst("output","probe")],[net("wire",("source","out"),("output","in"))])
        p["layout"]["main"]={"positions":{"source":[0,0],"output":[250,0]}}
        for width,height in ((640,480),(1280,720),(1920,1080)):
            pic=scene(p,width=width,height=height)
            headers=[]
            for j,item in enumerate(pic.items):
                if item[0]=="rect" and item[5]=="#1B2A38":
                    name,kind=pic.items[j+1:j+3]
                    self.assertEqual((name[0],kind[0]),("text","text"))
                    self.assertLessEqual(name[2]+name[5],kind[2])
                    headers.append(name[3])
            self.assertEqual(set(headers),{"source","output"})

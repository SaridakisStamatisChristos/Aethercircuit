import unittest
from pathlib import Path
import xml.etree.ElementTree as ET
from aethercircuit import Simulator,compile_design
from aethercircuit.model import load_project
from aethercircuit.render import render_frame,svg,raster,waveform
from aethercircuit.presentation import sample,srt,validate_presentation
ROOT=Path(__file__).resolve().parents[1]

class RenderTests(unittest.TestCase):
    def test_shared_scene_and_escape(self):
        p=load_project(ROOT/"examples/arithmetic/half-adder.acircuit.json");p["name"]="<script>alert(1)</script>"
        sim=Simulator(compile_design(p),p["testbenches"][0]["stimuli"]).run(1)
        pic=render_frame(p,sim,1,width=1280,height=720)
        xml=svg(pic);ET.fromstring(xml)
        self.assertNotIn("<script>",xml);self.assertIn("&lt;script&gt;",xml)
        self.assertEqual(raster(pic).size,(1280,720))
        self.assertEqual(svg(render_frame(p,sim,1)),svg(render_frame(p,sim,1)))
        for theme in ("light","cinematic","textbook"):
            self.assertEqual(raster(render_frame(p,sim,1,theme=theme)).size,(1280,720))
        self.assertIn("WAVEFORM",svg(waveform(sim)))

    def test_camera_and_caption_seek(self):
        p={"camera":[{"frame":0,"x":0,"y":0,"zoom":1},{"frame":10,"x":20,"y":-10,"zoom":2}],"captions":[{"start":0,"end":10,"text":"Signal changes"}]}
        validate_presentation(p)
        self.assertEqual(sample(p,5),({"x":10.0,"y":-5.0,"zoom":1.5},"Signal changes"))
        self.assertEqual(sample(p,10),({"x":20.0,"y":-10.0,"zoom":2.0},""))
        self.assertIn("00:00:00,400",srt(p,25))

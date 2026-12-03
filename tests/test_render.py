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

class PresentationClosure(unittest.TestCase):
    def test_seek_tracks_and_endpoints(self):
        from aethercircuit.presentation import sample_tracks,sample_tick,validate_presentation
        p={"highlights":[{"start":2,"end":5,"net":"main/n"}],"labels":[{"frame":1,"net":"main/n","visible":False},{"frame":4,"net":"main/n","visible":True}],"titles":[{"start":0,"end":2,"text":"Lesson"}]}
        validate_presentation(p)
        first=[sample_tracks(p,k) for k in range(6)]
        self.assertEqual(first,[sample_tracks(p,k) for k in reversed(range(6))][::-1])
        self.assertEqual(first[2]["highlights"],["main/n"])
        self.assertFalse(first[3]["labels"]["main/n"]);self.assertTrue(first[4]["labels"]["main/n"])
        self.assertEqual([sample_tick(k,7,10) for k in range(7)],[0,1,3,5,6,8,10])

    def test_rendered_seek_is_history_independent(self):
        from aethercircuit.presentation import sample_tracks,sample_tick
        p=load_project(ROOT/"examples/arithmetic/half-adder.acircuit.json")
        sim=Simulator(compile_design(p),p["testbenches"][0]["stimuli"]).run(1)
        track={"captions":[{"start":0,"end":2,"text":"Input states"}],"camera":[{"frame":0,"x":0,"y":0,"zoom":1},{"frame":4,"x":0,"y":0,"zoom":1.2}]}
        def frame(k):
            camera,caption=sample(track,k)
            return svg(render_frame(p,sim,sample_tick(k,5,1),camera=camera,caption=caption,tracks=sample_tracks(track,k)))
        before=[frame(k) for k in range(5)]
        self.assertEqual([frame(k) for k in (3,1,4,0,2)],[before[k] for k in (3,1,4,0,2)])

import tempfile,unittest,wave
from pathlib import Path
from aethercircuit.story import Story,read_document,save_story
from aethercircuit.story_video import export_assets,verify_assets
from aethercircuit.narration import mix
from aethercircuit.model import design_hash
from aethercircuit.render import svg

ROOT=Path(__file__).resolve().parents[1]/"examples"

class StoryTests(unittest.TestCase):
    def test_seek_all_templates(self):
        for job in read_document(ROOT/"story-batch.json")["jobs"]:
            d=read_document(ROOT/job["story"])
            s=Story(d,ROOT)
            self.assertEqual(s.at(0)[0],0);self.assertEqual(s.at(s.frames-1)[0],1)
            first=svg(s.picture(0));last=svg(s.picture(s.frames-1))
            self.assertEqual(first,svg(s.picture(0)));self.assertNotEqual(first,last)
            for _,p,t in s.scenes:
                if p is not None:self.assertEqual(design_hash(p),t.design.hash)
    def test_assets_reopen_portrait(self):
        d=read_document(ROOT/"stories/gate.story.json");d.update(width=720,height=1280)
        for x in d["scenes"]:x["frames"]=2;x.pop("objects",None)
        s=Story(d,ROOT)
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"test.zip";m=export_assets(s,p);self.assertEqual(verify_assets(p),m)
            f=Path(td)/"lesson.json";self.assertEqual(save_story(f,d,ROOT),s.identity)
            self.assertEqual(Story(read_document(f),ROOT).identity,s.identity)
            with self.assertRaises(FileExistsError):save_story(f,d,ROOT)
    def test_narration_pcm(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            with wave.open(str(root/"voice.wav"),"wb") as f:
                f.setparams((1,2,12000,0,"NONE","none"));f.writeframes(b"\xff\x0f"*1200)
            d={"schema_version":1,"fps":24,"frames":24,"segments":[{"start":0,"end":12,"text":"voice","wav":"voice.wav"}]}
            m=mix(d,root,root/"out.wav");self.assertEqual(m["samples"],24000);self.assertGreater(m["rms"],0)
            with self.assertRaises(FileExistsError):mix(d,root,root/"out.wav")
    def test_reject_inert_boundary(self):
        d=read_document(ROOT/"stories/gate.story.json");d["scenes"][0]["source"]="../secret"
        with self.assertRaises(ValueError):Story(d,ROOT)

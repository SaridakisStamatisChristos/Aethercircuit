"""Actual G–I public commands and visual artifacts; invoked by integration."""
import json
from pathlib import Path
from aethercircuit.analysis_cli import run_file
from aethercircuit.analog_cli import run_file as analog_run
from aethercircuit.hdl import import_verilog,export_verilog
from aethercircuit.render import svg,raster
from aethercircuit.analog_plot import schematic,plot
from aethercircuit.model import load_project,loads
from aethercircuit.storage import save_project
from jsonschema import Draft202012Validator

out=Path("out");out.mkdir(exist_ok=True)
run_file("examples/analysis/expression.json",out/"g-carry.acircuit.json",True)
result=run_file("examples/analysis/minimize.json",out/"g-minimize.json",True)
assert result["optimal"]
source=Path("examples/hdl/carry.v").read_text(encoding="utf-8")
parsed=import_verilog(source);save_project(out/"h-carry.acircuit.json",parsed["project"],overwrite=True)
(out/"h-source-map.json").write_text(json.dumps(parsed["source_map"],indent=2),encoding="utf-8")
exp=export_verilog(parsed["project"])
(out/"h-export.v").write_text(exp["source"],encoding="utf-8")
p=loads(Path("examples/analog/rc.analog.json").read_text(encoding="utf-8"))
schema=loads(Path("schemas/analog-v1.schema.json").read_text(encoding="utf-8"));Draft202012Validator(schema).validate(p)
pic=schematic(p);(out/"i-rc-schematic.svg").write_text(svg(pic),encoding="utf-8");raster(pic).save(out/"i-rc-schematic.png")
trans=analog_run("examples/analog/rc-transient.json",out/"i-transient.json",out/"i-transient.svg","out","voltage",True)
raster(plot(trans,"out")).save(out/"i-transient.png")
freq=analog_run("examples/analog/rc-ac.json",out/"i-ac.json",out/"i-bode.svg",None,"db",True)
raster(plot(freq,quantity="db")).save(out/"i-bode.png")
assert trans["status"]==freq["status"]=="SOLVED"

# J: actual graph construction, independent retirement/cycle report and rubric output.
from aethercircuit.cpu_extended import from_assembly,retirements
from aethercircuit.pipeline import run_pipeline
from aethercircuit.cache import CacheConfig
from aethercircuit.curriculum import run_curriculum
from aethercircuit.story import Story,read_document
from aethercircuit.story_video import render_story,export_assets,verify_assets,batch
from aethercircuit.video import verify_render_manifest
from aethercircuit.narration import mix
from PIL import Image,ImageDraw
import wave
root=Path("examples")
src=(root/"architecture/stack-call.asm").read_text(encoding="utf-8")
for w in (8,16):
    result=from_assembly(src,w);p=result["project"]
    save_project(out/f"j-ac{w}.acircuit.json",p,overwrite=True)
    (out/f"j-ac{w}-retirements.json").write_text(json.dumps(list(retirements(p)),indent=2),encoding="utf-8")
pipeline=from_assembly((root/"architecture/pipeline-hazard.asm").read_text(encoding="utf-8"),16)
report=run_pipeline(pipeline["assembly"]["words"],16,CacheConfig(width=16))
(out/"j-pipeline-cache.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
grades=run_curriculum(root/"curriculum.json");assert all(x["pass"] for x in grades)
(out/"j-curriculum.json").write_text(json.dumps(grades,indent=2),encoding="utf-8")
# K: all eight templates produce real short evidence videos in both orientations.
manifest=read_document(root/"story-batch.json")
land=batch(manifest,root,out)
assert all(j["state"]=="rendered" for j in land["jobs"]),land
again=batch(manifest,root,out,resume=True)
assert all(j["state"]=="reused" for j in again["jobs"]),again
sheet=Image.new("RGB",(1280,720),"#101820");portrait=Image.new("RGB",(960,880),"#101820")
for i,job in enumerate(manifest["jobs"]):
    doc=read_document(root/job["story"]);s=Story(doc,root)
    im=raster(s.picture(s.frames-1));im.thumbnail((320,180));sheet.paste(im,((i%4)*320,(i//4)*360+100))
    doc.update(width=720,height=1280);s=Story(doc,root)
    m=render_story(s,out/f"{job['id']}-portrait.mp4");assert m["frames"]==s.frames
    im=raster(s.picture(s.frames-1));im.thumbnail((240,426));portrait.paste(im,((i%4)*240,(i//4)*440))
    verify_render_manifest(out/f"{job['id']}.mp4");verify_render_manifest(out/f"{job['id']}-portrait.mp4")
sheet.save(out/"k-landscape-contact.png");portrait.save(out/"k-portrait-contact.png")
doc=read_document(root/"stories/gate.story.json")
for sc in doc["scenes"]:sc["frames"]=3;sc.pop("objects",None)
story=Story(doc,root);m=export_assets(story,out/"k-story-assets.zip");assert verify_assets(out/"k-story-assets.zip")==m
with wave.open(str(out/"k-test-tone.wav"),"wb") as w:
    import math,struct
    w.setparams((1,2,12000,0,"NONE","none"));w.writeframes(b"".join(struct.pack("<h",round(2000*math.sin(2*math.pi*220*i/12000))) for i in range(1200)))
audio_doc={"schema_version":1,"fps":24,"frames":24,"segments":[{"start":0,"end":12,"text":"Supplied audio alignment fixture","wav":"k-test-tone.wav"}]}
audio=mix(audio_doc,out,out/"k-mix.wav")
(out/"k-audio-mix.json").write_text(json.dumps(audio,indent=2),encoding="utf-8")
render_story(Story(read_document(root/"stories/gate.story.json"),root),out/"k-audio.mp4",audio=out/"k-mix.wav")

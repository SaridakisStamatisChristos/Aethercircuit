"""Run real examples, render artifacts and verify cancellation/resume."""
import hashlib
import json
import os
from pathlib import Path
from copy import deepcopy
from PIL import Image,ImageDraw
from jsonschema import Draft202012Validator
from aethercircuit import compile_design,load_project,run_testbench
from aethercircuit.render import render_frame,svg,raster,waveform
from aethercircuit.lab import export_trace
from aethercircuit.video import render_video,probe,verify_render_manifest

out=Path("out");out.mkdir(exist_ok=True)
schema=json.loads(Path("schemas/project-v1.schema.json").read_text(encoding="utf-8"))
Draft202012Validator.check_schema(schema);validator=Draft202012Validator(schema)
report=[]
for path in sorted(Path("examples").rglob("*.acircuit.json")):
    p=load_project(path);validator.validate(p);d=compile_design(p)
    for bench in p["testbenches"]:
        sim=run_testbench(d,bench)
        name=p["project_id"]
        module="core" if name=="cpu8" else None
        pic=render_frame(p,sim,sim.tick,module=module,width=1920,height=1080)
        (out/(name+".svg")).write_text(svg(pic),encoding="utf-8")
        raster(pic).save(out/(name+".png"))
        raster(waveform(sim,width=1280,height=720)).save(out/(name+"-waveform.png"))
        (out/(name+".vcd")).write_text(export_trace(sim,"vcd"),encoding="utf-8")
        (out/(name+".trace.json")).write_text(export_trace(sim,"json"),encoding="utf-8")
        if name in ("half-adder-demo","counter","cpu8"):
            frames=48 if name=="counter" else 24
            result=render_video(p,sim,out/(name+".mp4"),frames=frames,module=module,overwrite=True)
            assert int(result["stream"]["nb_read_frames"])==frames
        from aethercircuit.scene_bundle import export_scene_bundle,verify_scene_bundle
        if name=="half-adder-demo":
            bundle=out/"half-adder.scene.zip"
            meta=export_scene_bundle(p,sim,bundle,width=1280,height=720,overwrite=True)
            assert verify_scene_bundle(bundle)==meta
            portrait=render_frame(p,sim,sim.tick,width=720,height=1280,theme="light",caption="A portable portrait lesson")
            raster(portrait).save(out/"half-adder-portrait.png")
        if name=="cpu8":
            from aethercircuit.atlas import export_atlas
            import zipfile
            atlas=out/"cpu8-print-atlas.zip"
            meta=export_atlas(p,atlas,sim=sim,module="core",overwrite=True)
            assert meta["details"] and meta["register_pages"]
            with zipfile.ZipFile(atlas) as z:
                (out/"cpu8-detail-preview.png").write_bytes(z.read("detail-preview.png"))
                (out/"cpu8-register.svg").write_bytes(z.read("register-001.svg"))
        report.append({"project":str(path),"bench":bench["id"],"trace_hash":sim.trace_hash(),"events":sim.events,"transitions":len(sim.trace)})
        if name=="four-state":
            for w,h in ((1280,720),(1920,1080)):
                sheet=Image.new("RGB",(w,h),"#101820")
                for t in range(4):
                    im=raster(render_frame(p,sim,t,width=w,height=h,caption="Stable tick "+str(t)))
                    sheet.paste(im.resize((w//2,h//2),Image.Resampling.LANCZOS),((t%2)*w//2,(t//2)*h//2))
                sheet.save(out/f"four-state-contact-{h}.png")
        if name=="half-adder-demo":
            # 120 completed frames must be retained after cancellation of the next chunk.
            completed=[0]
            def cancel():return completed[0]>=120
            def progress(n,total):completed[0]=n
            target=out/"resume.mp4"
            try:render_video(p,sim,target,frames=121,width=320,height=240,cancel=cancel,progress=progress)
            except RuntimeError as e:assert str(e)=="CANCELLED"
            else:raise AssertionError("cancel did not interrupt")
            assert not target.exists()
            cache=next(x for x in out.glob(".aether-video-*") if (x/"000000.mp4").exists() and int(probe(x/"000000.mp4")["nb_read_frames"])==120)
            chunk=cache/"000000.mp4";original=hashlib.sha256(chunk.read_bytes()).hexdigest()
            result=render_video(p,sim,target,frames=121,width=320,height=240)
            assert int(result["stream"]["nb_read_frames"])==121
            assert hashlib.sha256(chunk.read_bytes()).hexdigest()==original
            assert result["reused_chunks"]==1
            chunk.write_bytes(b"corrupted cached video")
            repaired=render_video(p,sim,out/"repaired.mp4",frames=121,width=320,height=240)
            assert repaired["reused_chunks"]==1 and int(repaired["stream"]["nb_read_frames"])==121
            # A changed project with identical export settings must use a different cache.
            small=out/"cache-original.mp4";changed=out/"cache-changed.mp4"
            render_video(p,sim,small,frames=4,width=320,height=240)
            before=set(out.glob(".aether-video-*"));q=deepcopy(p);q["name"]="Changed presentation"
            render_video(q,sim,changed,frames=4,width=320,height=240)
            assert len(set(out.glob(".aether-video-*"))-before)==1
            import wave,struct
            audio=out/"lesson-audio.wav"
            with wave.open(str(audio),"wb") as w:
                w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000);w.writeframes(struct.pack("<h",0)*1600)
            av=render_video(p,sim,out/"audio-lesson.mp4",frames=12,width=320,height=240,audio=audio)
            assert av["audio_stream"]["codec_name"]=="aac"
for video in out.glob("*.mp4"):verify_render_manifest(video)
(out/"examples.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
print(json.dumps(report,indent=2))

"""Real pinned-model CPU acceptance, no network during synthesis."""
import json,os,subprocess,sys,wave
from pathlib import Path
from unittest.mock import patch
from aethercircuit.kokoro_voice import Voice,capabilities,FORK_URL,FORK_COMMIT,source_provenance
from aethercircuit.narration import mix
from aethercircuit.story import Story,read_document
from aethercircuit.story_video import render_story
from aethercircuit.video import verify_render_manifest

out=Path("out");out.mkdir(exist_ok=True)
assert source_provenance()=={"repository":FORK_URL,"commit":FORK_COMMIT,"record":"PEP 610"}
root=Path("examples")
narration_path=out/"kokoro-narration.wav"
video_path=out/"kokoro-lesson.mp4"
assert narration_path.with_suffix(".srt")!=video_path.with_suffix(".srt")
doc=read_document(root/"stories/kokoro-narration.json")
# Enforce no Python socket use inside synthesis, including phonemizer/model loading.
with patch("socket.socket",side_effect=AssertionError("network forbidden during synthesis")):
    audio=mix(doc,root,narration_path)
    voice=Voice()
    british,meta=voice.synth("Clock edges determine when registers update.","bf_emma",1.1)
assert len(british)>2400 and meta["language"]=="en-gb"
assert audio["samples"]==240000 and audio["rms"]>.005
assert audio["segments"][0]["fingerprint"]["source"]["commit"]==FORK_COMMIT
assert audio["segments"][0]["cache_hit"] is False and audio["segments"][1]["cache_hit"] is True
assert audio["segments"][0]["source_sha256"]==audio["segments"][1]["source_sha256"]
with wave.open(str(narration_path),"rb") as f:assert (f.getframerate(),f.getnframes(),f.getnchannels())==(24000,240000,1)
story=Story(read_document(root/"stories/kokoro-lesson.story.json"),root)
result=render_story(story,video_path,audio=narration_path)
assert result["frames"]==240 and result["audio"]["stream"]["codec_name"]=="aac"
assert verify_render_manifest(video_path)==result
subprocess.run(["ffmpeg","-v","error","-i",str(video_path),"-f","null","-"],check=True,timeout=120)
(out/"kokoro-evidence.json").write_text(json.dumps({"capabilities":capabilities(),"audio":audio,"british":meta,"video":result,"head_sha":os.getenv("GITHUB_SHA")},indent=2),encoding="utf-8")

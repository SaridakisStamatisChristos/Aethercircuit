"""Explicit local-only Kokoro ONNX CPU narration, pinned compatible model assets."""
import math
import json
import os
import re
import hashlib
import tempfile
from pathlib import Path
from importlib.metadata import version,distribution,PackageNotFoundError
from collections import OrderedDict
from .model import digest
from .video import file_hash

MODEL_FILES={
    "kokoro-v1.0.int8.onnx":"6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb",
    "voices-v1.0.bin":"bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}
BASE="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
FORK_URL="https://github.com/SaridakisStamatisChristos/kokoro-onnx.git"
FORK_COMMIT="3596b26764286a7de9d90c363e988d50578918e5"
VOICE_DEFAULT="af_heart"
RATE=24000

def model_dir():
    return Path(os.environ.get("KOKORO_MODEL_DIR","models/kokoro")).expanduser()

def assets(root=None):
    root=Path(root) if root is not None else model_dir()
    paths={k:root/k for k in MODEL_FILES}
    for k,p in paths.items():
        if not p.is_file():raise OSError(f"Kokoro asset missing: {p}; run aethercircuit kokoro-setup explicitly")
        if not 0<p.stat().st_size<=512*1024*1024 or file_hash(p)!=MODEL_FILES[k]:raise ValueError(f"Kokoro asset checksum mismatch: {p}")
    return paths

def setup(root=None):
    """Only explicit setup may use the network. Never overwrite an invalid asset."""
    from urllib.request import urlopen
    root=Path(root) if root is not None else model_dir();root.mkdir(parents=True,exist_ok=True)
    for k,expected in MODEL_FILES.items():
        p=root/k
        if p.exists() or p.is_symlink():
            if not p.is_file() or file_hash(p)!=expected:raise ValueError(f"Existing asset invalid; move it before setup: {p}")
            continue
        fd,tmp=tempfile.mkstemp(prefix=".kokoro-",dir=root)
        try:
            h=hashlib.sha256();n=0
            with os.fdopen(fd,"wb") as f,urlopen(BASE+k,timeout=120) as response:
                while chunk:=response.read(1024*1024):
                    n+=len(chunk)
                    if n>512*1024*1024:raise ValueError("model download cap")
                    h.update(chunk);f.write(chunk)
            if h.hexdigest()!=expected:raise ValueError(f"Downloaded asset checksum mismatch: {k}")
            os.link(tmp,p)
        finally:Path(tmp).unlink(missing_ok=True)
    assets(root)
    return {"model_dir":str(root.resolve()),"sha256":MODEL_FILES}

def voice_options(voice=VOICE_DEFAULT,speed=1.0,language=None):
    if not isinstance(voice,str) or not re.fullmatch(r"[ab][fm]_[a-z0-9_]{1,48}",voice):raise ValueError("Kokoro voice must be an English voice identifier")
    if type(speed) not in (int,float) or not math.isfinite(speed) or not .75<=speed<=1.5:raise ValueError("Kokoro speed must be 0.75–1.5")
    expected="en-gb" if voice.startswith("b") else "en-us"
    if language is not None and language!=expected:raise ValueError("Kokoro English voice/language mismatch")
    return voice,float(speed),expected

def source_provenance():
    """PEP 610 installation record, not a cryptographic attestation of installed code."""
    try:
        raw=distribution("kokoro-onnx").read_text("direct_url.json")
        source=json.loads(raw) if raw else {}
        vcs=source.get("vcs_info",{})
        if source.get("url")!=FORK_URL or vcs.get("vcs")!="git" or vcs.get("commit_id")!=FORK_COMMIT:
            raise ValueError("Kokoro must be installed from the pinned Aether fork; reinstall aethercircuit[kokoro] from this checkout")
    except (AttributeError,TypeError,json.JSONDecodeError) as e:
        raise ValueError("Invalid Kokoro installation provenance") from e
    return {"repository":FORK_URL,"commit":FORK_COMMIT,"record":"PEP 610"}

def capabilities():
    try:
        v=version("kokoro-onnx");ort=version("onnxruntime")
        source=source_provenance()
        assets()
        return {"source":source,"available":True,"backend":"kokoro-onnx","version":v,"onnxruntime":ort,"provider":"CPUExecutionProvider","model_dir":str(model_dir())}
    except (PackageNotFoundError,OSError,ValueError) as e:
        return {"available":False,"backend":"kokoro-onnx","reason":str(e),"model_dir":str(model_dir())}

class Voice:
    """One CPU model/session per narration job; bounded content-addressed phrase cache."""
    def __init__(self,root=None):
        paths=assets(root)
        try:
            source=source_provenance()
            import onnxruntime as ort
            from kokoro_onnx import Kokoro
            import numpy as np
        except ImportError as e:raise OSError("Install aethercircuit[kokoro] for neural narration") from e
        opts=ort.SessionOptions();opts.intra_op_num_threads=min(4,os.cpu_count() or 1);opts.inter_op_num_threads=1
        try:
            session=ort.InferenceSession(str(paths["kokoro-v1.0.int8.onnx"]),sess_options=opts,providers=["CPUExecutionProvider"])
            if session.get_providers()!=["CPUExecutionProvider"]:raise ValueError("CPU-only provider required")
            self.engine=Kokoro.from_session(session,str(paths["voices-v1.0.bin"]))
        except Exception as e:raise OSError(f"Kokoro initialization failed: {e}") from e
        self.np=np;self.cache=OrderedDict();self.cache_bytes=0
        self.fingerprint={"source":source,"model_sha256":MODEL_FILES,"kokoro":version("kokoro-onnx"),"onnxruntime":ort.__version__,"numpy":np.__version__,"phonemizer":version("phonemizer"),"espeakng_loader":version("espeakng-loader"),"provider":"CPUExecutionProvider","processing":"trim-25ms-80ms-level-pcm-v1"}
    def synth(self,text,voice=VOICE_DEFAULT,speed=1.0,language=None):
        voice,speed,language=voice_options(voice,speed,language)
        if not isinstance(text,str) or not text.strip() or len(text)>1000:raise ValueError("Kokoro text length")
        key=digest({"text":text,"voice":voice,"speed":speed,"language":language,"fingerprint":self.fingerprint})
        hit=key in self.cache
        if hit:
            self.cache.move_to_end(key);raw=self.cache[key]
        else:
            np=self.np
            try:
                samples,rate=self.engine.create(text,voice=voice,speed=speed,lang=language)
            except Exception as e:raise ValueError(f"Kokoro synthesis failed: {e}") from e
            samples=np.asarray(samples,dtype=np.float64).reshape(-1)
            if rate!=RATE or not 1<=len(samples)<=RATE*120 or not np.isfinite(samples).all():raise ValueError("invalid Kokoro audio")
            nz=np.flatnonzero(np.abs(samples)>.002)
            if not len(nz):raise ValueError("silent Kokoro audio")
            samples=samples[max(0,int(nz[0])-600):min(len(samples),int(nz[-1])+1921)]
            rms=float(np.sqrt(np.mean(samples*samples)));peak=float(np.max(np.abs(samples)))
            if rms<=.001:raise ValueError("inaudible Kokoro audio")
            samples*=min(.15/rms,.9/peak)
            raw=np.rint(samples*32767).astype("<i2").tobytes()
            while self.cache and self.cache_bytes+len(raw)>16*1024*1024:
                _,v=self.cache.popitem(last=False);self.cache_bytes-=len(v)
            if len(raw)<=16*1024*1024:self.cache[key]=raw;self.cache_bytes+=len(raw)
        data=self.np.frombuffer(raw,dtype="<i2").astype(float)/32768
        return data,{"backend":"kokoro-onnx","voice":voice,"speed":speed,"language":language,"fingerprint":self.fingerprint,"cache_hit":hit,"phrase_key":key,"source_sha256":hashlib.sha256(raw).hexdigest()}

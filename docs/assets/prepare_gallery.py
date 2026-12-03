"""Promote a selected, exact verified evidence archive to README assets.

Usage: python docs/assets/prepare_gallery.py /path/to/extracted-artifact
No network, no Git operations, no execution of artifact contents.
"""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import statistics

SHA="a1f19e103981a73f838c86d3211ed76d35da4096"
MANIFEST_SHA="30bdd18177a09b1ca2fc5cf55ff2228d37f1a427a01f852bb0e0a63c2b67283a"
NAMES=("studio-dark.png","studio-light.png","half-adder-demo.png","four-state-contact-1080.png","adder4.png","counter-waveform.png","cpu8-detail-preview.png","cpu8-waveform.png","i-rc-schematic.png","i-transient.png","i-bode.png","k-portrait-contact.png","k-landscape-contact.png","benchmark.json","expansion-benchmark.json")

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    source=Path(sys.argv[1])
    path=source/"checksums.json"
    assert sha(path)==MANIFEST_SHA,"wrong evidence manifest"
    manifest=json.loads(path.read_text(encoding="utf-8"))
    assert manifest["head_sha"]==SHA
    target=Path(__file__).parent/"evidence"
    target.mkdir(exist_ok=True)
    for n in NAMES:
        p=source/n
        assert p.is_file() and not p.is_symlink() and sha(p)==manifest["files"][n],n
        shutil.copyfile(p,target/n)
        assert sha(target/n)==manifest["files"][n]
    data=json.loads((target/"benchmark.json").read_text())
    expansion=json.loads((target/"expansion-benchmark.json").read_text())
    assert data["sha"]==expansion["head_sha"]==SHA
    assert len(data["workloads"])==2 and [w["gates"] for w in data["workloads"]]==[1000,10000]
    rows=data["workloads"]
    ref=expansion["wide_gate_1000"]["reference"]
    packed=expansion["wide_gate_1000"]["packed"]
    r=statistics.median(ref["raw_seconds"])*1000
    cold=packed["raw_seconds"][0]*1000
    warm=statistics.median(packed["raw_seconds"])*1000
    assert abs(r-56.5140130000259)<1e-6 and abs(cold-35.77012400000967)<1e-6
    svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 480" width="1200" height="480" role="img" aria-label="Measured compile, simulation and packed gate timings">','<rect width="1200" height="480" rx="20" fill="#101d2b"/>','<g font-family="system-ui,Arial,sans-serif" fill="#e1e9f2">','<text x="34" y="46" font-size="25" font-weight="700">Measured CPU performance</text>','<text x="34" y="72" font-size="14" fill="#9bb2c5">Verified Ubuntu runner · lower is better · milliseconds</text>']
    def text(x,y,label,size=14,color="#e1e9f2",weight=400):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}">{label}</text>')
    def bar(x,y,label,v,scale,color,maxwidth):
        text(x,y,label,14)
        svg.append(f'<rect x="{x}" y="{y+10}" width="{maxwidth}" height="20" rx="5" fill="#26394a"/>')
        svg.append(f'<rect x="{x}" y="{y+10}" width="{maxwidth*v/scale:.3f}" height="20" rx="5" fill="{color}"/>')
        text(x+maxwidth+10,y+25,f"{v:.2f}",14,"#dbe9f5",650)
    svg.extend(['<rect x="28" y="98" width="568" height="332" rx="15" fill="#172737" stroke="#30495d"/>','<rect x="610" y="98" width="562" height="332" rx="15" fill="#172737" stroke="#30495d"/>'])
    text(50,130,"Compile and simulate",19,weight=650)
    text(50,153,"Three-run median · separate operations",13,"#a4bbcb")
    for j,w in enumerate(rows):
        bar(50,184+j*112,f'{w["gates"]:,} gates · compile',w["median_compile_seconds"]*1000,400,"#76aaf1",440)
        bar(50,238+j*112,f'{w["gates"]:,} gates · simulate',w["median_simulate_seconds"]*1000,400,"#5bd3bf",440)
    text(632,130,"1,000 pairs × 256-bit AND",19,weight=650)
    text(632,153,"Same vectors and result parity",13,"#a4bbcb")
    for i,(label,v,color) in enumerate((("Reference median",r,"#95a8ba"),("Packed first pass",cold,"#76aaf1"),("Packed warm median",warm,"#5bd3bf"))):
        bar(632,184+i*64,label,v,60,color,425)
    text(632,390,f"{r/warm:.1f}× warm-cache median ratio",17,"#5bd3bf",650)
    text(34,459,"Source: a1f19e1 / run 47131023691. Warm-cache primitive timing is not whole-simulator acceleration.",13,"#9bb2c5")
    svg.append("</g></svg>")
    (target/"performance.svg").write_text("\n".join(svg)+"\n",encoding="utf-8")
    prov={"source_commit":SHA,"run_id":47131023691,"artifact_id":15733334979,"source_manifest_sha256":MANIFEST_SHA,
          "files":{n:manifest["files"][n] for n in NAMES},"derived":{"performance.svg":{"sha256":sha(target/"performance.svg"),"source":["benchmark.json","expansion-benchmark.json"],"method":"bar chart of observed run timings, reference median, first packed pass and warm median"}}}
    (target/"provenance.json").write_text(json.dumps(prov,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    print(f"Verified and copied {len(NAMES)} source assets; generated performance.svg and provenance.json")
if __name__=="__main__":main()

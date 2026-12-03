"""Shared Scene plots for separate analog results."""
import math
from .render import Scene,THEMES

def plot(result,signal=None,*,quantity="voltage",width=1280,height=720,theme="dark"):
    if type(width) is not int or type(height) is not int or not 480<=width<=3840 or not 360<=height<=2160:raise ValueError("plot dimensions")
    if theme not in THEMES:raise ValueError("plot theme")
    bg,panel,ink,hi,lo,xcol,zcol=THEMES[theme]
    s=Scene(width,height,bg,[])
    rows=result.get("samples",[])
    if not rows:raise ValueError("plot requires samples")
    if "frequency_hz" in rows[0]:
        if quantity not in ("db","phase_deg","magnitude"):raise ValueError("AC quantity")
        xs=[math.log10(r["frequency_hz"]) for r in rows]
        vs=[(r["transfer"] if signal is None else r["voltages"][signal]) for r in rows]
        ys=[v.get(quantity) if v else None for v in vs];xlabel="Frequency (log10 Hz)";ylabel=quantity
    else:
        if quantity not in ("voltage","current","energy"):raise ValueError("transient quantity")
        xs=[r["time_s"] for r in rows];ys=[r["energy_j"] if quantity=="energy" else r["voltages" if quantity=="voltage" else "currents"][signal] for r in rows]
        xlabel="Time (s)";ylabel={"voltage":"Voltage (V)","current":"Current (A)","energy":"Energy (J)"}[quantity]
    valid=[v for v in ys if v is not None and math.isfinite(v)]
    if not valid:raise ValueError("no finite plot values (zero magnitude has undefined dB/phase)")
    xmin,xmax=min(xs),max(xs);ymin,ymax=min(valid),max(valid)
    if xmax==xmin:xmax=xmin+1
    if ymax==ymin:ymax=ymin+max(abs(ymin)*.05,1e-12)
    l,r,t,b=105,width-40,90,height-80
    def xy(x,y):return l+(x-xmin)/(xmax-xmin)*(r-l),b-(y-ymin)/(ymax-ymin)*(b-t)
    s.text(30,20,"ANALOG LAB / "+ylabel.upper(),ink,23)
    s.text(30,50,"Sampled numerical model; not a physical safety or SPICE signoff result",hi,13)
    for k in range(6):
        x=xmin+(xmax-xmin)*k/5;y=ymin+(ymax-ymin)*k/5
        px,_=xy(x,ymin);_,py=xy(xmin,y)
        s.line(px,t,px,b,panel);s.line(l,py,r,py,panel)
        s.text(px-15,b+10,f"{x:.3g}",ink,11);s.text(10,py-6,f"{y:.3g}",ink,12)
    previous=None
    for x,y in zip(xs,ys):
        if y is None:previous=None;continue
        point=xy(x,y)
        if previous is not None:s.line(*previous,*point,hi,2)
        previous=point
    s.text(width/2-70,height-35,xlabel,ink,14);s.text(l,t-25,ylabel+(" / "+signal if signal else ""),lo,14)
    return s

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


def schematic(project,*,width=1280,height=720,theme="dark"):
    """Net-labeled branch schematic. Labels, not accidental crossings, define nodes."""
    from .analog import validate
    from .render import fit_text
    validate(project)
    if type(width) is not int or type(height) is not int or not 640<=width<=3840 or not 480<=height<=2160:raise ValueError("schematic dimensions")
    if theme not in THEMES:raise ValueError("theme")
    bg,panel,ink,hi,lo,xcol,zcol=THEMES[theme]
    s=Scene(width,height,bg,[])
    s.text(28,20,fit_text(project["name"],width-56,24),ink,24)
    s.text(28,52,"ANALOG SCHEMATIC / identical terminal labels denote one electrical node",hi,14)
    components=sorted(project["components"],key=lambda c:c["id"])
    if len(components)>24:raise ValueError("schematic page cap; use smaller subnetwork")
    cols=2 if len(components)>8 and width>=1000 else 1
    rows=(len(components)+cols-1)//cols
    rh=(height-110)/max(1,rows);cw=(width-50)/cols
    if rh<48:raise ValueError("increase schematic height for legible rows")
    for j,c in enumerate(components):
        col=j//max(1,rows);row=j%max(1,rows);x=25+col*cw;y=85+row*rh
        s.rect(x,y,cw-12,rh-5,panel,panel,0)
        left=x+100;right=x+cw-112;mid=(left+right)/2;cy=y+rh*.62
        s.text(x+12,y+5,fit_text(c["id"]+"  "+c["kind"]+"  "+format(c.get("value",c.get("dc",c.get("is",0))),".5g"),cw-35,14),ink,14)
        s.text(x+12,cy-7,fit_text(c["p"],82,12),hi,12);s.text(right+12,cy-7,fit_text(c["n"],82,12),hi,12)
        s.circle(left,cy,3,hi);s.circle(right,cy,3,hi)
        s.line(left,cy,mid-30,cy,lo,2);s.line(mid+30,cy,right,cy,lo,2)
        k=c["kind"]
        if k=="R":
            pts=[(mid-30,cy)]+[(mid-24+i*8,cy+(7 if i%2 else -7)) for i in range(7)]+[(mid+30,cy)]
            for a,b in zip(pts,pts[1:]):s.line(*a,*b,ink,2)
        elif k=="C":
            s.line(mid-30,cy,mid-6,cy,ink);s.line(mid+6,cy,mid+30,cy,ink)
            s.line(mid-6,cy-12,mid-6,cy+12,ink,2);s.line(mid+6,cy-12,mid+6,cy+12,ink,2)
        elif k=="L":
            for j in range(4):
                pts=[(mid-30+j*15+7.5*(1-math.cos(a*math.pi/8)),cy-10*math.sin(a*math.pi/8)) for a in range(9)]
                for a,b in zip(pts,pts[1:]):s.line(*a,*b,ink,2)
        elif k in ("V","I"):
            s.line(mid-30,cy,mid-15,cy,ink);s.line(mid+15,cy,mid+30,cy,ink);s.ring(mid,cy,15,ink)
            if k=="V":s.text(mid-10,cy-9,"+",ink,13);s.text(mid+4,cy-9,"-",ink,13)
            else:
                s.line(mid-8,cy,mid+8,cy,ink);s.line(mid+8,cy,mid+3,cy-4,ink);s.line(mid+8,cy,mid+3,cy+4,ink)
        elif k=="D":
            s.line(mid-30,cy,mid-10,cy,ink);s.line(mid+10,cy,mid+30,cy,ink)
            s.line(mid-10,cy-10,mid+10,cy,ink);s.line(mid+10,cy,mid-10,cy+10,ink)
            s.line(mid-10,cy-10,mid-10,cy+10,ink);s.line(mid+10,cy-12,mid+10,cy+12,ink,2)
    s.text(28,height-18,"SI units / p-to-n current convention / ground node 0",ink,11)
    return s

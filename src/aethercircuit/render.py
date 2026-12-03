"""Shared deterministic vector scene with SVG/Pillow backends."""
from dataclasses import dataclass
from html import escape
import math
from .components import ports,Port
from .model import indexed

THEMES={
    "dark":("#101820","#1B2A38","#E6F0F6","#39D6BA","#6995CC","#FFBC62","#C7A1FF"),
    "light":("#F2F5F7","#FFFFFF","#183347","#007E72","#34649C","#965100","#7246A5"),
    "textbook":("#FFFFFF","#FFFFFF","#161616","#101010","#656565","#101010","#656565"),
    "cinematic":("#0B101B","#15253B","#E3F3FF","#64FFD8","#6686B5","#FFC36B","#C6A7FF"),
}

@dataclass
class Scene:
    width:int
    height:int
    background:str
    items:list
    def line(self,x,y,x2,y2,stroke,width=2,dash=False):
        self.items.append(("line",x,y,x2,y2,stroke,width,dash))
    def rect(self,x,y,w,h,fill,stroke,width=1):
        self.items.append(("rect",x,y,w,h,fill,stroke,width))
    def text(self,x,y,text,fill,size=14):
        clean="".join(c if c in "\t\n\r" or 32<=ord(c)<=0xD7FF or 0xE000<=ord(c)<=0xFFFD or 0x10000<=ord(c)<=0x10FFFF else "\ufffd" for c in str(text))
        self.items.append(("text",x,y,clean,fill,size))
    def circle(self,x,y,r,fill):
        self.items.append(("circle",x,y,r,fill))
    def ring(self,x,y,r,stroke):
        self.items.append(("ring",x,y,r,stroke))

from .geometry import geometry,pin_layout,instance_paths

def scene(project,values=None,module=None,theme="dark",width=1280,height=720,caption="",camera=None,instance_path=None,tracks=None,viewport=None):
    if theme not in THEMES:raise ValueError("unknown theme")
    if type(width) is not int or type(height) is not int or not 320<=width<=3840 or not 240<=height<=2160:raise ValueError("invalid render dimensions")
    bg,panel,ink,hi,lo,xcol,zcol=THEMES[theme];values=values or {}
    module=module or project["top_module"]
    m=indexed(project["modules"])[module]
    g=geometry(project,module);instances=indexed(m['instances'])
    boxes={i:(*b,instances[i]) for i,b in g['boxes'].items()}
    anchors={(p['instance'],p['pin']):(p['x'],p['y'],p['width'],int(p['direction']=='out')) for p in g['pins']}
    s=Scene(width,height,bg,[])
    tracks=tracks or {}

    # Reserve bottom margin for legend/captions. Common coordinates are used for both backends.
    if boxes or anchors:
        route_points=[pt for r in g["routes"].values() for seg in r["segments"] for pt in seg]
        x0=min([b[0] for b in boxes.values()]+[a[0] for a in anchors.values()]+[p[0] for p in route_points])-45;y0=min([b[1] for b in boxes.values()]+[a[1] for a in anchors.values()]+[p[1] for p in route_points])-30
        x1=max([b[0]+b[2] for b in boxes.values()]+[a[0] for a in anchors.values()]+[p[0] for p in route_points])+45;y1=max([b[1]+b[3] for b in boxes.values()]+[a[1] for a in anchors.values()]+[p[1] for p in route_points])+30
    else:x0=y0=0;x1=y1=100
    if viewport is not None:
        if camera is not None or len(viewport)!=4 or any(type(v) not in (int,float) or not math.isfinite(v) for v in viewport):
            raise ValueError("invalid explicit world viewport")
        x0,y0,vw,vh=viewport
        if vw<=0 or vh<=0:raise ValueError("invalid viewport extent")
        x1=x0+vw;y1=y0+vh
    # Center the fitted schematic; narrow/portrait canvases no longer leave
    # a large unused lower half. Camera offsets remain in world units.
    bottom=100 if width<520 else 76
    usable_w=width-60;usable_h=height-85-bottom
    scale=min(usable_w/(x1-x0),usable_h/(y1-y0),2.0)
    center_x=(x0+x1)/2;center_y=(y0+y1)/2
    if camera:
        scale*=camera.get("zoom",1);center_x+=camera.get("x",0);center_y+=camera.get("y",0)
    def xy(x,y):return round(width/2+(x-center_x)*scale,3),round(85+usable_h/2+(y-center_y)*scale,3)
    def line(a,b,col,w=2,dash=False):
        s.line(*xy(*a),*xy(*b),col,max(1,w*scale),dash)
    def label(x,y,t,col=ink,size=12):s.text(*xy(x,y),t,col,max(7,size*scale))
    paths=instance_paths(project,module) if values or instance_path else []
    if instance_path is not None and instance_path not in paths:raise ValueError("invalid module instance context")
    prefix=instance_path or (paths[0] if len(paths)==1 else None)
    for n in sorted(m["nets"],key=lambda x:x["id"]):
        value=values.get(prefix+"/"+n["id"],"Z"*n["width"]) if prefix else "Z"*n["width"]
        color=xcol if "X" in value else zcol if "Z" in value else hi if "1" in value else lo
        route=g["routes"][n["id"]];dash="X" in value or "Z" in value or bool(route["warnings"])
        highlight=module+"/"+n["id"] in tracks.get("highlights",[])
        for a,b in route["segments"]:
            if highlight:line(a,b,ink,8)
            line(a,b,color,3 if n["width"]>1 else 2,dash)
        for pt in route["junctions"]:s.circle(*xy(*pt),max(2,3*scale),color)
        if route["label"] and tracks.get("labels",{}).get(module+"/"+n["id"],True):
            label(*route["label"],n["id"]+" "+(value if len(value)<=16 else value[:8]+"..."),color,10)
    z=project["layout"].get(module,{}).get("z_order",[])
    for iid in sorted(boxes,key=lambda k:(z.index(k)+1 if k in z else 0,k)):
        x,y,w,h,inst=boxes[iid]
        px,py=xy(x,y);s.rect(px,py,w*scale,h*scale,panel,ink,max(1,1.4*scale))
        # Fit long identifiers into their component box, including rotation.
        available=max(1,(w-18)*scale)
        name_size=max(7,min(15*scale,available/max(1,len(iid)*.64)))
        kind_name=inst["kind"].upper()
        kind_size=max(7,min(11*scale,available/max(1,len(kind_name)*.64)))
        name_y=py+8*scale
        kind_y=max(py+25*scale,name_y+name_size+1)
        s.text(px+9*scale,name_y,fit_text(iid,available,name_size),ink,name_size)
        s.text(px+9*scale,kind_y,fit_text(kind_name,available,kind_size),hi,kind_size)
        for path in g["symbols"][iid]["paths"]:
            for a,b in zip(path,path[1:]):line(a,b,hi,1.5)
        for ax,ay,r in g["symbols"][iid]["rings"]:s.ring(*xy(ax,ay),max(2,r*scale),hi)
        for p in g["pins"]:
            if p["instance"]!=iid:continue
            ax,ay,pw,dx,dy=p["x"],p["y"],p["width"],p["dx"],p["dy"]
            s.circle(*xy(ax,ay),max(2,3*scale),ink)
            txt=p["pin"]+(f"[{pw}]" if pw>1 else "")
            lx=ax-len(txt)*6-8 if dx==1 else ax+8 if dx==-1 else ax-len(txt)*3
            ly=ay-8 if dy==0 else ay-17 if dy==1 else ay+8
            label(lx,ly,txt,ink,10)
    for (iid,pin),(ax,ay,pw,side) in anchors.items():
        if iid=="@":
            s.circle(*xy(ax,ay),max(3,5*scale),hi)
            label(ax-12 if side else ax+8,ay-18,pin+" ["+str(pw)+"]",ink,11)
    # Opaque safe areas prevent a camera zoom from drawing wires over captions
    # or header. Narrow images use a two-column legend rather than overlap.
    s.rect(0,0,width,77,bg,bg,0)
    s.rect(0,height-bottom,width,bottom,bg,bg,0)
    s.text(30,24,fit_text(project["name"],width-60,24),ink,24)
    heading="DIGITAL LAB / "+module.upper()
    if g["diagnostics"]:heading+=" / "+str(len(g["diagnostics"]))+" ROUTING WARNINGS"
    s.text(30,55,fit_text(heading,width-60,13),xcol if g["diagnostics"] else hi,13)
    legend=[("1 HIGH",hi),("0 LOW",lo),("X UNKNOWN",xcol),("Z HIGH-Z",zcol)]
    cols=2 if width<520 else 4
    for j,(t,c) in enumerate(legend):s.text(30+(j%cols)*(width-60)/cols,height-38-(1-j//cols)*19 if cols==2 else height-38,t,c,13)
    if caption:s.text(30,height-bottom+8,fit_text(caption,width-60,15),ink,15)
    card=tracks.get("title")
    if card:
        s.rect(20,height*.30,width-40,height*.40,bg,hi,2)
        s.text(35,height*.39,fit_text(card["text"],width-70,28),ink,28)
        s.text(35,height*.53,fit_text(card.get("subtitle",""),width-70,16),hi,16)
    return s

def svg(scene):
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{scene.width}" height="{scene.height}" viewBox="0 0 {scene.width} {scene.height}">',
         f'<rect width="100%" height="100%" fill="{scene.background}"/>']
    for item in scene.items:
        kind,*v=item
        if kind=="line":
            x,y,x2,y2,col,w,dash=v
            out.append(f'<line x1="{x}" y1="{y}" x2="{x2}" y2="{y2}" stroke="{col}" stroke-width="{w}"'+(' stroke-dasharray="5 4"' if dash else '')+'/>')
        elif kind=="rect":
            x,y,w,h,fill,stroke,sw=v
            out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="5" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
        elif kind=="circle":
            x,y,r,fill=v;out.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}"/>')
        elif kind=="ring":
            x,y,r,col=v;out.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="none" stroke="{col}" stroke-width="1.5"/>')
        elif kind=="text":
            x,y,t,col,size=v
            out.append(f'<text x="{x}" y="{y+size}" fill="{col}" font-family="sans-serif" font-size="{size}">{escape(t)}</text>')
    return "\n".join(out)+"\n</svg>\n"

def raster(scene):
    from PIL import Image,ImageDraw,ImageFont
    im=Image.new("RGB",(scene.width,scene.height),scene.background);d=ImageDraw.Draw(im)
    fonts={}
    for item in scene.items:
        kind,*v=item
        if kind=="line":
            x,y,x2,y2,col,w,dash=v;w=max(1,round(w))
            if dash:
                length=math.hypot(x2-x,y2-y)
                if length:
                    for k in range(0,math.ceil(length),9):
                        a=k/length;b=min(k+5,length)/length
                        d.line((x+(x2-x)*a,y+(y2-y)*a,x+(x2-x)*b,y+(y2-y)*b),fill=col,width=w)
            else:d.line((x,y,x2,y2),fill=col,width=w)
        elif kind=="rect":
            x,y,w,h,fill,stroke,sw=v;d.rounded_rectangle((x,y,x+w,y+h),radius=5,fill=fill,outline=stroke,width=max(1,round(sw)))
        elif kind=="circle":
            x,y,r,fill=v;d.ellipse((x-r,y-r,x+r,y+r),fill=fill)
        elif kind=="ring":
            x,y,r,col=v;d.ellipse((x-r,y-r,x+r,y+r),outline=col,width=2)
        elif kind=="text":
            x,y,t,col,size=v;size=max(7,round(size))
            if size not in fonts:fonts[size]=ImageFont.load_default(size=size)
            d.text((x,y),t,fill=col,font=fonts[size])
    return im

def waveform(sim,signals=None,width=1280,height=720,theme="dark",start=0,end=None,cursor=None):
    bg,panel,ink,hi,lo,xcol,zcol=THEMES[theme]
    end=sim.last_settled_tick if end is None else end
    if type(start) is not int or type(end) is not int or not 0<=start<=end<=sim.last_settled_tick:raise ValueError("invalid trace window")
    if type(width) is not int or type(height) is not int or not 320<=width<=3840 or not 240<=height<=2160:raise ValueError("invalid render dimensions")
    signals=signals or sorted(sim.design.aliases)[:12]
    if len(signals)>32:raise ValueError("maximum 32 displayed traces")
    s=Scene(width,height,bg,[]);s.text(25,20,"WAVEFORM  /  "+sim.design.config.get("tick_unit","ns"),ink,22)
    s.text(25,height-20,"Dense pixels show transition activity; use cursor/zoom for exact values.",ink,10)
    x0=min(240,width//3);x1=width-35;row=(height-110)/max(1,len(signals))
    def xp(t):return x0+(x1-x0)*(t-start)/max(1,end-start)
    for k in range(6):
        t=start+(end-start)*k//5;x=xp(t);s.line(x,60,x,height-35,panel);s.text(x,42,str(t),ink,11)
    for j,signal in enumerate(signals):
        y=75+j*row;s.text(20,y,signal[-30:],ink,12)
        base,bit=(signal.rsplit("[",1)[0],int(signal.rsplit("[",1)[1][:-1])) if signal.endswith("]") else (signal,None)
        net=sim.design.aliases[base]
        if bit is not None and not 0<=bit<sim.design.widths[net]:raise ValueError("bit outside signal")
        select=lambda v:v if bit is None else v[-1-bit]
        v=select(sim.value_at(base,start));last=start
        def segment(t1,t2,val):
            col=xcol if "X" in val else zcol if "Z" in val else hi if "1" in val else lo
            yy=y+5 if val=="1" else y+row*.65 if val=="0" else y+row*.35
            s.line(xp(t1),yy,xp(t2),yy,col,2,"X" in val or "Z" in val)
            if len(val)>1 or val in ("X","Z"):
                if xp(t2)-xp(t1)>18:s.text(xp(t1)+3,yy-14,val[:20],col,10)
            return yy
        # One bounded visual bin per horizontal pixel. The underlying trace
        # and cursor queries stay exact; multi-transition bins are marked.
        bins={}
        for c in sim.trace_window(base,start,end):
            if c.tick<=start:continue
            new=select(c.new);old=select(c.old)
            if new==old:continue
            pixel=int(xp(c.tick))
            if pixel not in bins:bins[pixel]=[c.tick,new,1,"X" in new,"Z" in new]
            else:
                rec=bins[pixel];rec[0]=c.tick;rec[1]=new;rec[2]+=1;rec[3]|="X" in new;rec[4]|="Z" in new
        for pixel,(tick,new,count,unknown,floating) in bins.items():
            if new!=v:
                a=segment(last,tick,v);b=y+5 if new=="1" else y+row*.65 if new=="0" else y+row*.35
                s.line(xp(tick),a,xp(tick),b,ink,1);last=tick;v=new
            if count>1:
                s.line(pixel,y,pixel,y+row*.78,xcol if unknown else zcol if floating else hi,2,True)
        segment(last,end,v)
    if cursor is not None and type(cursor) is int and start<=cursor<=end:
        x=xp(cursor);s.line(x,57,x,height-35,hi,2,True);s.text(min(x+5,width-100),height-31,f"t={cursor}",hi,12)
    return s

def render_frame(project,sim,tick,**kwargs):
    if not 0<=tick<=sim.tick:raise ValueError("frame outside trace")
    values={s:sim.value_at(s,tick) for s in sim.design.aliases}
    return scene(project,values,**kwargs)


def fit_text(text,width,size):
    from PIL import ImageFont
    font=ImageFont.load_default(size=size)
    text=str(text).replace("\n"," ").replace("\r"," ").translate(str.maketrans({"—":"-","–":"-","’":"\'","“":"\"","”":"\""}))
    if font.getlength(text)<=width:return text
    lo,hi=0,len(text)
    while lo<hi:
        mid=(lo+hi+1)//2
        if font.getlength(text[:mid]+"...")<=width:lo=mid
        else:hi=mid-1
    return text[:lo]+"..."

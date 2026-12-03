"""Actual Chromium editor workflow; run explicitly in full CI."""
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import json
from playwright.sync_api import sync_playwright,expect
from aethercircuit.studio import make_server
from aethercircuit.model import design_hash

def main():
    out=Path("out");out.mkdir(exist_ok=True)
    with TemporaryDirectory() as tmp:
        server,state=make_server(tmp,0)
        t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(headless=True)
                page=browser.new_page(viewport={"width":1500,"height":980})
                errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
                external=[]
                def route_request(route):
                    if route.request.url.startswith(f"http://127.0.0.1:{server.server_port}/"):route.continue_()
                    else:external.append(route.request.url);route.abort()
                page.route("**/*",route_request)
                page.goto(f"http://127.0.0.1:{server.server_port}")
                page.get_by_text("Ready — local session").wait_for()
                def place(kind,x,y):
                    n=page.locator("g[data-node]").count()+1
                    page.locator(f'button[data-kind="{kind}"]').click()
                    point=page.locator("#canvas").evaluate("(svg,p)=>{const v=svg.createSVGPoint();v.x=p[0];v.y=p[1];const t=v.matrixTransform(svg.getScreenCTM());return [t.x,t.y]}",[x,y])
                    page.mouse.click(*point)
                    expect(page.locator("g[data-node]")).to_have_count(n)
                place("switch",100,80);place("switch",100,250);place("xor",450,80);place("and",450,250)
                ids={k:[i["id"] for i in state.project["modules"][0]["instances"] if i["kind"]==k] for k in ("switch","xor","and")}
                a,b=ids["switch"];xor=ids["xor"][0];and_=ids["and"][0]
                def wire(a,ap,b,bp):
                    revision=state.revision
                    page.locator(f'[data-instance="{a}"][data-pin="{ap}"]').click()
                    page.locator(f'[data-instance="{b}"][data-pin="{bp}"]').click()
                    expect(page.locator("#revision")).to_have_text("rev "+str(revision+1))
                    page.get_by_text("Edited revision "+str(revision+1),exact=True).wait_for()
                wire(a,"out",xor,"a");wire(a,"out",and_,"a");wire(b,"out",xor,"b");wire(b,"out",and_,"b")
                place("probe",760,80);place("probe",760,250)
                probes=[i["id"] for i in state.project["modules"][0]["instances"] if i["kind"]=="probe"]
                wire(xor,"out",probes[0],"in");wire(and_,"out",probes[1],"in")
                expect(page.locator("g[data-net]")).to_have_count(4)
                # Rectangle selection and layout-only edits must preserve the design.
                before=design_hash(state.project);page.locator("#fit").click()
                boxes=state.geometry("main")["boxes"]
                selected_boxes=[boxes[a],boxes[b]]
                def screen(x,y):
                    return page.locator("#canvas").evaluate("(svg,p)=>{const v=svg.createSVGPoint();v.x=p[0];v.y=p[1];const t=v.matrixTransform(svg.getScreenCTM());return [t.x,t.y]}",[x,y])
                page.locator("#select-mode").click()
                page.mouse.move(*screen(min(q[0] for q in selected_boxes)-15,min(q[1] for q in selected_boxes)-15))
                page.mouse.down()
                page.mouse.move(*screen(max(q[0]+q[2] for q in selected_boxes)+15,max(q[1]+q[3] for q in selected_boxes)+15),steps=8)
                page.mouse.up()
                expect(page.locator("#selection")).to_have_text("2 components selected")
                page.locator("#select-mode").click()
                x,y,w,h=boxes[a];rev=state.revision
                page.mouse.move(*screen(x+w/2,y+h/2));page.mouse.down()
                page.mouse.move(*screen(x+w/2+40,y+h/2+20),steps=8);page.mouse.up()
                expect(page.locator("#status")).to_contain_text("Edited revision "+str(rev+1))
                for iid in (a,b):
                    selfpos=state.project["layout"]["main"]["positions"][iid]
                    assert selfpos==[boxes[iid][0]+40,boxes[iid][1]+20],(iid,selfpos,boxes[iid])
                assert design_hash(state.project)==before
                page.locator("#rotate").click()
                expect(page.locator("#status")).to_contain_text("Edited revision "+str(rev+2))
                assert all(state.project["layout"]["main"]["rotation"][iid]==90 for iid in (a,b))
                assert design_hash(state.project)==before
                page.locator("#undo").click();expect(page.locator("#revision")).to_have_text("rev "+str(rev+3))
                page.locator("#undo").click();expect(page.locator("#revision")).to_have_text("rev "+str(rev+4))
                assert design_hash(state.project)==before
                # A focused pin/node must survive a redraw for keyboard users.
                node=page.locator(f'g[data-node="{a}"]')
                node.focus();node.press("Enter");expect(node).to_be_focused()
                page.keyboard.press("Tab")
                expect(page.locator(f'[data-instance="{a}"][data-pin="out"]')).to_be_focused()
                page.keyboard.press("Escape")
                m=state.project["modules"][0]
                sum_net=next(n["id"] for n in m["nets"] if [xor,"out"] in n["endpoints"])
                carry_net=next(n["id"] for n in m["nets"] if [and_,"out"] in n["endpoints"])
                page.locator("#stimuli").fill(json.dumps([{"tick":1,"driver":"main/"+a,"value":"1"},{"tick":1,"driver":"main/"+b,"value":"1"}]))
                page.locator("#expect").fill(json.dumps([{"tick":1,"signal":"main/"+sum_net,"value":"0"},{"tick":1,"signal":"main/"+carry_net,"value":"1"}]))
                page.locator("#until").fill("1");revision=state.revision;page.locator("#save-bench").click();page.get_by_text("Edited revision "+str(revision+1),exact=True).wait_for()
                page.locator("#test-bench").click();page.get_by_text("Testbench passed").wait_for()
                page.locator("#run").click();expect(page.locator("#status")).to_contain_text("done ·")
                page.locator("#wave-image").wait_for(state="visible")
                assert state.job["sim"].snapshot()["main/"+carry_net]=="1"
                page.screenshot(path=str(out/"studio-dark.png"))
                page.locator("#theme").select_option("light")
                page.screenshot(path=str(out/"studio-light.png"))
                # Failure must navigate to an actual retained observation.
                page.locator("#expect").fill(json.dumps([{"tick":1,"signal":"main/"+carry_net,"value":"0"}]))
                revision=state.revision;page.locator("#save-bench").click();expect(page.locator("#revision")).to_have_text("rev "+str(revision+1))
                expect(page.locator("#status")).to_contain_text("Edited revision "+str(revision+1))
                page.locator("#test-bench").click();expect(page.locator("#status")).to_contain_text("failed")
                expect(page.locator("#cursor")).to_have_value("1")
                # Load the packaged counter and export a real PNG via the worker.
                def dialog_handler(d):d.accept("counter-closure.acircuit.json") if d.type=="prompt" else d.accept()
                def reject_dialog(d):d.dismiss()
                page.on("dialog",dialog_handler)
                options=page.locator("#examples option").all()
                counter=next(o.get_attribute("value") for o in options if "counter" in o.get_attribute("value"))
                page.locator("#examples").select_option(counter);page.locator("#load-example").click();expect(page.locator("#status")).to_contain_text("Loaded example")
                page.locator("#reset").click();expect(page.locator("#status")).to_contain_text("paused")
                page.locator("#clock-step").click();expect(page.locator("#logical-time")).to_have_text("t = 2 ns")
                assert state.job["sim"].value_at("main/count",2)=="0001"
                page.locator("#clock-step").click();expect(page.locator("#logical-time")).to_have_text("t = 4 ns")
                page.locator("#clock-step").click();expect(page.locator("#logical-time")).to_have_text("t = 6 ns")
                assert state.job["sim"].value_at("main/count",6)=="0010"
                page.locator("#media-format").select_option("png");page.locator("#media-name").fill("counter.png")
                page.locator("#export-start").click();expect(page.locator("#export-status")).to_contain_text("done",timeout=30000)
                assert (Path(tmp)/"counter.png").read_bytes().startswith(b"\x89PNG")
                # Keyboard selection, parameter validation, undo and persistence.
                page.locator('g[data-node="display"]').press("Enter")
                expect(page.locator("#selection")).to_contain_text("display")
                revision=state.revision
                page.locator("#params").fill(json.dumps({"width":3}))
                page.locator("#apply-params").click()
                expect(page.locator("#status")).to_contain_text("Edited revision "+str(revision+1))
                expect(page.locator('g[data-node="display"] rect.invalid')).to_have_count(1)
                assert len(state.project["modules"][0]["nets"])==4
                page.locator("#undo").click()
                expect(page.locator("#revision")).to_have_text("rev "+str(revision+2))
                page.locator("#save").click();expect(page.locator("#status")).to_contain_text("Saved counter-closure.acircuit.json")
                page.locator("#open").click();expect(page.locator("#revision")).to_have_text("rev "+str(revision+3))
                assert state.project["project_id"]=="counter"
                assert (Path(tmp)/"counter-closure.acircuit.json").is_file()
                # Selected-signal download is a real browser action.
                page.locator("#run").click();expect(page.locator("#status")).to_contain_text("done ·")
                page.get_by_text("Signals & bus bits",exact=True).click()
                expect(page.locator("#wave-signals")).to_be_visible()
                page.locator("#wave-signals").select_option("main/count")
                page.locator("#trace-format").select_option("json")
                with page.expect_download() as downloaded:page.locator("#export-trace").click()
                trace=json.loads(Path(downloaded.value.path()).read_text(encoding="utf-8"))
                assert set(trace["aliases"])=={"main/count"}
                # A cancelled explicit net join changes nothing; an accepted join
                # changes connectivity (not geometry). Use the packaged half adder.
                half=next(o.get_attribute("value") for o in page.locator("#examples option").all() if "half-adder" in o.get_attribute("value"))
                page.locator("#examples").select_option(half);page.locator("#load-example").click();expect(page.locator("#status")).to_contain_text("Loaded example")
                page.remove_listener("dialog",dialog_handler)
                page.on("dialog",reject_dialog)
                rev=state.revision
                page.locator('[data-instance="a"][data-pin="out"]').click();page.locator('[data-instance="b"][data-pin="out"]').click()
                expect(page.locator("#status")).to_have_text("Net join cancelled")
                assert state.revision==rev and len(state.project["modules"][0]["nets"])==4
                # Replace dismissal handler with approval for the next join.
                page.remove_listener("dialog",reject_dialog)
                page.on("dialog",dialog_handler)
                page.locator('[data-instance="a"][data-pin="out"]').click();page.locator('[data-instance="b"][data-pin="out"]').click()
                expect(page.locator("#status")).to_contain_text("Edited revision "+str(rev+1))
                assert len(state.project["modules"][0]["nets"])==3
                # Import an actual structural module, synthesize, and undo.
                page.get_by_text("HDL & synthesis",exact=True).click()
                page.locator("#hdl-source").fill("module top(input a,output y); assign y=~a; endmodule")
                revision=state.revision;page.locator("#hdl-import").click();expect(page.locator("#status")).to_contain_text("Edited revision "+str(revision+1))
                assert state.project["top_module"]=="top"
                expect(page.locator("#hdl-result")).to_contain_text("column")
                page.locator("#hdl-export").click();expect(page.locator("#hdl-result")).to_contain_text("settled values")
                page.locator("#expression-build").click();expect(page.locator("#status")).to_contain_text("Edited revision "+str(revision+2))
                assert state.project["project_id"]=="expression"
                page.locator("#undo").click();expect(page.locator("#revision")).to_have_text("rev "+str(revision+3))
                assert state.project["top_module"]=="top"
                page.get_by_text("Analog laboratory",exact=True).click()
                page.locator("#analog-example").click();revision=state.revision
                page.locator("#analog-run").click();expect(page.locator("#analog-result")).to_contain_text("SOLVED")
                expect(page.locator("#analog-plot")).to_be_visible();expect(page.locator("#analog-diagram")).to_be_visible()
                assert state.revision==revision
                # Timeline editing against a previously saved trace source; no graph mutation.
                page.get_by_text("Lesson timeline",exact=True).click()
                doc={"schema_version":1,"title":"Counter lesson","fps":24,"width":640,"height":480,"scenes":[{"kind":"circuit","source":"counter-closure.acircuit.json","bench":"count","frames":2},{"kind":"circuit","source":"counter-closure.acircuit.json","bench":"count","frames":3,"caption":"Replay"}]}
                page.locator("#story-document").fill(json.dumps(doc));page.locator("#story-save").click();expect(page.locator("#story-result")).to_contain_text("Saved ")
                page.locator("#story-last").click();expect(page.locator("#story-result")).to_contain_text("Scene 2")
                page.locator("#story-open").click();expect(page.locator("#story-result")).to_contain_text("Scene 1")
                assert state.revision==revision
                assert not errors,errors
                assert not external,external
                browser.close()
        finally:server.shutdown();server.server_close();t.join()

if __name__=="__main__":main()

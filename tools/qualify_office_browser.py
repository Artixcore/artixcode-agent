"""Offline browser qualification. Synthetic fixtures only; no production API calls.

Install Playwright separately in a QA environment, then install Chromium or supply
--browser-path for an existing Chromium-compatible browser.
"""
import argparse
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import platform
from threading import Thread

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser-path", help="Optional Chromium or Edge executable")
    parser.add_argument("--strict-performance", action="store_true", help="Fail if balanced p95 frame interval exceeds 50 ms")
    args = parser.parse_args()
    dist=ROOT/"studio-ui"/"dist"
    if not (dist/"index.html").is_file():
        raise SystemExit("Run npm ci and npm run build in studio-ui first")
    server=ThreadingHTTPServer(("127.0.0.1",0),partial(QuietHandler,directory=str(dist)))
    Thread(target=server.serve_forever,daemon=True).start()
    url=f"http://127.0.0.1:{server.server_port}"
    online=True
    state={"history":[],"repos":["D:/synthetic"],"jobs":[],"usage":[],"office":{"stream":"fixture","latest":0,"events":[]}}

    def route_request(route):
        request_url=route.request.url
        if not request_url.startswith(url+"/"):
            return route.abort()
        if "/api/" not in request_url:
            return route.continue_()
        if request_url.endswith("/api/state"):
            return route.fulfill(json=state) if online else route.fulfill(status=403,json={"detail":"Forbidden"})
        return route.fulfill(json={"providers":[],"routes":[],"usage":[],"conversations":[]})

    def event(kind,role=None,previous=None):
        journal=state["office"]
        journal["latest"]+=1
        journal["events"].append({"seq":journal["latest"],"at":datetime.now(timezone.utc).isoformat(),
                                  "kind":kind,"role":role,"from_role":previous,"mode":"team","job":"synthetic1"})
        journal["events"]=journal["events"][-256:]

    # Actual frame intervals, not a GPU or process-memory benchmark.
    sample_frames="""() => new Promise(resolve => {
      const values=[]; let last;
      function frame(t){if(last!==undefined)values.push(t-last);last=t;
        if(values.length<90)requestAnimationFrame(frame);
        else {values.sort((a,b)=>a-b);resolve({frames:values.length,p50_ms:+values[44].toFixed(2),
          p95_ms:+values[Math.ceil(values.length*.95)-1].toFixed(2),max_ms:+values.at(-1).toFixed(2),
          js_heap_bytes:performance.memory?.usedJSHeapSize??null});}}
      requestAnimationFrame(frame);
    })"""
    report={"platform":platform.platform(),"fixture":"synthetic; local only","graphics":{}}
    try:
        with sync_playwright() as p:
            options={"headless":True}
            if args.browser_path: options["executable_path"]=args.browser_path
            browser=p.chromium.launch(**options)
            try:
                page=browser.new_page(viewport={"width":1440,"height":1000},device_scale_factor=1)
                page.route("**/*",route_request)
                errors=[]
                page.on("pageerror",lambda e:errors.append(str(e)))
                page.goto(url+"/#session="+"a"*43)
                expect(page.get_by_role("button",name="Connected")).to_be_visible()
                page.get_by_role("button",name="Office",exact=True).click()
                expect(page.get_by_role("button",name="Command center, Idle")).to_be_visible()
                assert page.locator(".office-room").count()==8
                page.get_by_role("button",name="Inspect Security workstation").click()
                expect(page.locator(".office-inspect h2")).to_have_text("Security")
                expect(page.locator(".office-inspect-title small")).to_have_text("Selected workstation")
                page.get_by_label("Graphics quality").select_option("balanced")
                state["jobs"]=[{"id":"synthetic1","role":"executive","status":"running","mode":"team","log":""}]
                event("started");event("assigned","executive")
                expect(page.get_by_role("button",name="Command center, Assigned")).to_be_visible()
                assert page.locator("[data-handoff]").count()==0
                state["jobs"][0]["role"]="security"
                event("handoff","security","executive")
                expect(page.locator('[data-handoff="executive-security"]')).to_be_visible(timeout=5000)
                expect(page.locator(".office-timeline")).to_contain_text("Role handoff")
                expect(page.locator(".office-timeline")).to_contain_text("Command center → Security")
                expect(page.locator(".office-inspect li")).to_contain_text("Running")
                expect(page.locator("[data-handoff]")).to_have_count(0,timeout=5000)
                # Polling the same journal repeatedly cannot replay the pulse.
                page.wait_for_timeout(1400)
                assert page.locator("[data-handoff]").count()==0
                state["jobs"][0]["approval"]={"id":"fake","prompt":"Synthetic test only"}
                event("approval_requested","security")
                expect(page.get_by_role("button",name="Security, Awaiting approval")).to_be_visible()
                expect(page.locator(".office-timeline")).to_contain_text("Approval requested")
                page.get_by_label("Timeline scope").select_option("department")
                expect(page.locator(".office-timeline li")).to_have_count(2)
                page.locator(".office-actions").get_by_role("button",name="Mission control").click()
                expect(page.get_by_role("button",name="Approve / continue").last).to_be_visible()
                page.locator(".toolbar-actions").get_by_role("button",name="Mission control").click()
                online=False
                expect(page.get_by_role("button",name="Security, Unavailable")).to_be_visible(timeout=5000)
                expect(page.locator(".office-timeline li")).to_have_count(0)
                expect(page.locator(".office-actions").get_by_role("button",name="New task")).to_be_disabled()
                online=True
                state["jobs"][0]["role"]="executive"
                state["jobs"][0].pop("approval")
                event("handoff","executive","security")
                expect(page.get_by_role("button",name="Command center, Assigned")).to_be_visible(timeout=5000)
                assert page.locator("[data-handoff]").count()==0
                # Stress the retained journal with the bounded capacity.
                for i in range(256): event("assigned","executive")
                page.get_by_label("Timeline scope").select_option("all")
                expect(page.locator(".office-timeline li")).to_have_count(30)
                for quality in ("low","balanced","high"):
                    page.get_by_label("Graphics quality").select_option(quality)
                    expect(page.locator(".virtual-office")).to_have_attribute("data-quality",quality)
                    previous=state["jobs"][0]["role"]
                    target="backend" if previous=="executive" else "executive"
                    state["jobs"][0]["role"]=target
                    event("handoff",target,previous)
                    expect(page.locator(f'[data-handoff="{previous}-{target}"]')).to_be_visible(timeout=5000)
                    if quality=="low": assert page.locator(".path-pulse").count()==0
                    else: expect(page.locator(".path-pulse")).to_be_visible()
                    report["graphics"][quality]=page.evaluate(sample_frames)
                assert page.locator(".office-timeline li").count()==30
                page.get_by_label("Graphics quality").select_option("high")
                page.emulate_media(reduced_motion="reduce")
                expect(page.locator(".virtual-office")).to_have_attribute("data-quality","low")
                page.emulate_media(reduced_motion="no-preference")
                page.get_by_label("Graphics quality").select_option("auto")
                state["jobs"]=[]
                event("finished","executive")
                expect(page.get_by_role("button",name="Security, Idle")).to_be_visible()
                page.locator(".office-actions").get_by_role("button",name="New task").click()
                expect(page.get_by_role("dialog",name="New task")).to_be_visible()
                expect(page.get_by_role("dialog",name="New task").locator("select").nth(1)).to_have_value("security")
                page.get_by_role("button",name="Close new task").click()
                page.get_by_role("button",name="Office",exact=True).click()
                page.set_viewport_size({"width":390,"height":844})
                expect(page.get_by_role("button",name="Command center, Idle")).to_be_visible()
                expect(page.locator(".virtual-office")).to_have_attribute("data-quality","low")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "horizontal overflow"
                assert page.evaluate("""() => {
                  const campus=document.querySelector('.office-campus').getBoundingClientRect();
                  const rooms=[...document.querySelectorAll('.office-room')].map(e=>e.getBoundingClientRect());
                  return rooms.every(r=>r.left>=campus.left-1&&r.right<=campus.right+1) &&
                    rooms.every((a,i)=>rooms.slice(i+1).every(b=>a.right<=b.left+1||b.right<=a.left+1||a.bottom<=b.top+1||b.bottom<=a.top+1));
                }"""), "room overlap or clipping"
                page.get_by_role("button",name="Studio mode").click()
                expect(page.get_by_text("Agent topology")).to_be_visible()
                assert not errors, errors
                report["browser_checks"]="passed"
                report["balanced_p95_budget_ms"]=50
                report["balanced_frame_budget_passed"]=report["graphics"]["balanced"]["p95_ms"]<=50
            finally:
                browser.close()
    finally:
        server.shutdown();server.server_close()
    print(json.dumps(report,indent=2))
    if args.strict_performance and not report["balanced_frame_budget_passed"]:
        raise SystemExit("Balanced frame interval exceeded qualification budget")


if __name__=="__main__":
    main()

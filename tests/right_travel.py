"""Hold the successor camera request while scrolling with the 12 cm control engaged."""
import json
import math
import os
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

from travel_prow import SCROLL


# Read the position the terrain shader actually receives on its next draw.
EYE = """() => new Promise((resolve,reject) => {
    const api = WebGL2RenderingContext.prototype, draw = api.drawElements;
    const timeout = setTimeout(() => {api.drawElements=draw;reject(Error('No plate draw'));},4000);
    api.drawElements = function(...args) {
        const program = this.getParameter(this.CURRENT_PROGRAM);
        if (program && this.getUniformLocation(program,'tPlate')) {
            const pos = this.getUniformLocation(program,'cameraPosition');
            if (pos) {
                const value = Array.from(this.getUniform(program,pos));
                api.drawElements=draw; clearTimeout(timeout); resolve(value);
            }
        }
        return draw.apply(this,args);
    };
})"""
SETTLED = """name => {const i=__canal.info(); return i.displayStation===name &&
    (i.blend < .005 || i.blend > .995) && __canal.light.resolution==='full';}"""
URL = os.environ.get('SITE_URL','http://127.0.0.1:8769')
BASELINE = os.environ.get('MEASURE_BASELINE') == '1'
OUT = Path(os.environ['RIGHT_TRAVEL_OUT']) if os.environ.get('RIGHT_TRAVEL_OUT') else None


def inspect(browser, engine, dev):
    mobile = dev == 'm390'
    page = browser.new_page(viewport={'width':390 if mobile else 1024,'height':844 if mobile else 640},has_touch=mobile)
    page.set_default_timeout(45000)
    errors, held, requests, warnings = [], [], [], []
    page.on('console',lambda m:warnings.append(m.text) if m.type in ('error','warning') else None)
    page.on('requestfailed',lambda r:warnings.append((r.url,r.failure)))
    page.on('pageerror',lambda e: errors.append(str(e)))
    page.on('request',lambda r: requests.append(r.url))
    start, end = ('b2','b3') if mobile else ('hero','a0')
    page.route(f'**/{dev}-{end}-right12-m.png',lambda route: held.append(route))
    page.goto(URL)
    try:
        page.wait_for_function("window.__canal?.light.resolution==='full'")
    except Exception:
        print(engine,dev,'startup',page.evaluate("()=>[window.__canal?.info(),window.__canal?.light,typeof window.__canal,document.documentElement.className,document.readyState,document.visibilityState]"),errors,warnings[-12:],requests[-8:],flush=True)
        raise
    rows=page.evaluate("async d=>(await(await fetch('assets/plates/plates-'+d+'.json')).json()).stations",dev)
    page.locator('#lab-btn').click()
    page.evaluate(SCROLL,[rows[start]['pos'][2],mobile])
    page.wait_for_function(SETTLED,arg=start)
    assert not any('right12' in r or f'right-{dev}.json' in r for r in requests)
    shift = page.locator('#lab-shift')
    shift.click()
    page.wait_for_function('__canal.info().rightCamera')
    page.evaluate("""() => {window.samples=[];const sample=()=>{
        const i=__canal.info();samples.push([i.displayStation,i.rightPending,i.rightCamera,i.blend,!!i.rightMixed]);
        if(window.tracing) requestAnimationFrame(sample);};window.tracing=true;sample();}""")
    page.evaluate(SCROLL,[rows[end]['pos'][2],mobile])
    page.wait_for_function(SETTLED,arg=end)
    page.wait_for_timeout(1200)
    assert held, f'{dev} did not request {end}'
    waiting=page.evaluate('__canal.info()')
    eye=page.evaluate(EYE)
    if OUT:
        OUT.mkdir(exist_ok=True,parents=True)
        page.screenshot(path=OUT/f'{engine}-{dev}-waiting.png',scale='css')
    assert shift.get_attribute('aria-pressed')=='true'
    assert not waiting['rightCamera']
    held.pop().continue_()
    page.wait_for_function('__canal.info().rightCamera')
    real=page.evaluate(EYE)
    trace=page.evaluate('()=>{window.tracing=false;return samples;}')
    shift.click()
    page.wait_for_function('!__canal.info().rightCamera')
    center=page.evaluate(EYE)
    x,_,z=rows[end]['pos']
    tx,_,tz=rows[end]['tgt']
    span=math.hypot(z-tz,tx-x)
    def offset(point):
        return round(((point[0]-center[0])*(z-tz)+(point[2]-center[2])*(tx-x))/span,4)
    data=dict(engine=engine,device=dev,fromCamera=start,toCamera=end,pendingFrames=sum(x[1] for x in trace),
              traceFrames=len(trace),mixedFrames=sum(x[4] for x in trace),waitingOffset=offset(eye),physicalOffset=offset(real),errors=errors)
    print(json.dumps(data),flush=True)
    if OUT:
        (OUT/f'{engine}-{dev}.json').write_text(json.dumps(dict(**data,frames=trace),indent=2))
    assert not errors,errors
    assert .116 <= data['physicalOffset'] <= .124, (eye,real,center)
    if BASELINE:
        assert data['pendingFrames'] and abs(data['waitingOffset']) < .003
    else:
        assert not data['pendingFrames'] and .116 <= data['waitingOffset'] <= .124
        if mobile:
            assert data['mixedFrames']>0
    page.close()


def cancel_and_reverse(browser, engine):
    page=browser.new_page(viewport={'width':390,'height':844},has_touch=True)
    page.set_default_timeout(45000)
    held={}
    def arm(name):
        def hold(route):
            if name in held:
                route.continue_()
            else:
                held[name]=route
        page.route(f'**/m390-{name}-right12-m.png',hold)
    def wait_for_request(name):
        deadline=time.monotonic()+30
        while name not in held and time.monotonic()<deadline:
            page.wait_for_timeout(50)
        assert name in held,name
    for name in ('b2','b3'):
        arm(name)
    page.goto(URL)
    page.wait_for_function("window.__canal?.light.resolution==='full'")
    page.locator('#lab-btn').click()
    rows=page.evaluate("async ()=>(await(await fetch('assets/plates/plates-m390.json')).json()).stations")
    def go(name):
        page.evaluate(SCROLL,[rows[name]['pos'][2],True])
        page.wait_for_function(SETTLED,arg=name)
    go('b2')
    page.wait_for_timeout(2100)
    center=page.evaluate(EYE)
    button=page.locator('#lab-shift')
    button.click()
    page.wait_for_function('__canal.info().rightPending')
    wait_for_request('b2')
    assert math.dist(center,page.evaluate(EYE))<.01
    button.click()
    held['b2'].continue_()
    page.wait_for_timeout(400)
    assert button.get_attribute('aria-pressed')=='false'
    assert not page.evaluate('__canal.info().rightPending || __canal.info().rightCamera')
    button.click()
    page.wait_for_function('__canal.info().rightCamera')
    go('b3')
    wait_for_request('b3')
    assert not page.evaluate('__canal.info().rightPending || __canal.info().rightCamera')
    go('b2')
    page.wait_for_function('__canal.info().rightCamera')
    held['b3'].continue_()
    page.wait_for_timeout(500)
    assert page.evaluate("__canal.info().displayStation==='b2' && __canal.info().rightCamera")
    go('b3')
    page.wait_for_function('__canal.info().rightCamera')
    button.click()
    page.wait_for_function('!__canal.info().rightCamera && !__canal.info().rightPending')
    print(engine,'initial hold, cancellation, reversal with a delayed partner, and revisit passed',flush=True)
    page.close()


if __name__=='__main__':
    with sync_playwright() as pw:
        for engine in (pw.chromium,pw.webkit):
            if os.environ.get('RIGHT_TRAVEL_ENGINE') not in (None,engine.name):
                continue
            browser=engine.launch(channel='chrome',args=['--use-angle=metal']) if engine.name=='chromium' else engine.launch()
            for dev in ('m390','desk'):
                inspect(browser,engine.name,dev)
            if not BASELINE:
                cancel_and_reverse(browser,engine.name)
            browser.close()

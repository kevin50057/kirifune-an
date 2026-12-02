"""Observe the native AudioContext behind the sound button on each engine."""
import json
import os
from playwright.sync_api import sync_playwright

URL = os.getenv('SITE_URL', 'http://127.0.0.1:8769')
VERIFY = os.getenv('EXPECT_SUSPEND', '1') == '1'
PROBE = """
const Base = window.AudioContext || window.webkitAudioContext;
window.audioInstances = [];
window.AudioContext = new Proxy(Base, {construct(Target, args) {
  const ctx = new Target(...args);
  window.audioInstances.push(ctx);
  return ctx;
}});
const originalConnect = AudioNode.prototype.connect;
AudioNode.prototype.connect = function(...args) {
  if (args[0] === this.context.destination && this instanceof GainNode) {
    window.masterMeter = this.context.createAnalyser();
    originalConnect.call(this, masterMeter);
  }
  return originalConnect.apply(this, args);
};
window.readSound = () => {
  const ctx = audioInstances[0];
  const snapshot = {instances: audioInstances.length, state: ctx?.state || 'unused',
    time: ctx?.currentTime || 0, pressed: document.querySelector('#sound').getAttribute('aria-pressed')};
  if (window.masterMeter) {
    const data = new Float32Array(masterMeter.fftSize);
    masterMeter.getFloatTimeDomainData(data);
    snapshot.rms = Math.sqrt(data.reduce((sum,n)=>sum+n*n,0)/data.length);
  }
  return snapshot;
};
"""
def visit(engine):
    browser = engine.launch(channel='chrome', args=['--use-angle=metal']) if engine.name == 'chromium' else engine.launch()
    try:
        page = browser.new_page(viewport={'width':390,'height':844}, reduced_motion='reduce')
        page.add_init_script(PROBE)
        errors=[]
        page.on('pageerror',lambda error: errors.append(str(error)))
        page.goto(URL)
        button = page.locator('#sound')
        button.wait_for()
        page.wait_for_function("!document.querySelector('#sound').disabled")
        read = lambda: page.evaluate('readSound()')
        rows={'initial':read()}
        assert rows['initial']['state']=='unused'
        button.click()
        page.wait_for_function("readSound().state === 'running' && readSound().rms > .0001")
        rows['playing']=read()
        button.click()
        page.wait_for_timeout(2000)
        rows['muted']=read()
        page.wait_for_timeout(300)
        rows['held']=read()
        button.click()
        page.wait_for_function("readSound().state === 'running' && readSound().rms > .0001")
        button.click()
        page.wait_for_timeout(110)
        button.click()
        page.wait_for_timeout(1900)
        rows['quickReturn']=read()
        for hidden in (True,False):
            page.evaluate("""hidden=>{Object.defineProperty(document,'hidden',{configurable:true,get:()=>hidden});document.dispatchEvent(new Event('visibilitychange'));}""",hidden)
            expected = 'suspended' if hidden else 'running'
            page.wait_for_function("state=>readSound().state===state",arg=expected)
            rows['hidden' if hidden else 'visible']=read()
        button.click()
        page.wait_for_timeout(2000)
        rows['final']=read()
        print(engine.name,json.dumps(rows),flush=True)
        assert not errors,errors
        assert rows['quickReturn']['rms']>.0001 and rows['quickReturn']['pressed']=='true'
        assert all(v['instances']==1 for k,v in rows.items() if k!='initial')
        if VERIFY:
            assert rows['muted']['state']==rows['held']['state']==rows['final']['state']=='suspended'
            assert rows['held']['time']==rows['muted']['time']
    finally:
        browser.close()
with sync_playwright() as pw:
    for engine in (pw.chromium,pw.webkit):visit(engine)

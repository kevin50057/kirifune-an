"""Exercise the moving bow, stationary fallback and a failed optional texture through normal scroll."""
import os

from playwright.sync_api import sync_playwright


URL = os.environ.get('SITE_URL', 'http://127.0.0.1:8769')
SCROLL = """([target,portrait])=>{
    const j=document.querySelector('#journey'), v=document.querySelector('#reserve'), h=innerHeight;
    const jy=j.getBoundingClientRect().top+scrollY,jh=j.offsetHeight,vy=v.getBoundingClientRect().top+scrollY;
    const cap=t=>Math.max(0,Math.min(1,t)),ease=t=>t*t*(3-2*t),start=portrait?5.2:5.3;
    const z=y=>start-(start-1.2)*ease(cap(y/(.9*h)))-9.5*cap((h+y-jy)/(jh+h))
        -(portrait?10:4.5)*ease(cap((h+y-vy)/h));
    let lo=0,hi=document.documentElement.scrollHeight-h;
    for(let i=0;i<28;i++){const mid=(lo+hi)/2;if(z(mid)>target)lo=mid;else hi=mid;}
    scrollTo({top:hi,behavior:'instant'});
}"""


def check(browser, engine, dev, mode):
    portrait = dev == 'm390'
    page = browser.new_page(viewport={'width': 390 if portrait else 1024, 'height': 844 if portrait else 640},
                            device_scale_factor=2 if portrait else 1, has_touch=portrait)
    page.set_default_timeout(45000)
    errors, resources = [], []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('request', lambda r: resources.append(r.url.rsplit('/', 1)[-1]))
    if mode in ('saver','3g'):
        prop = "{saveData:true,effectiveType:'4g'}" if mode=='saver' else "{saveData:false,effectiveType:'3g'}"
        page.add_init_script(f"Object.defineProperty(navigator,'connection',{{configurable:true,value:{prop}}})")
    elif mode == 'failed':
        page.route('**/*-prow-travel-*.webp', lambda route: route.fulfill(status=503))
    page.goto(URL)
    page.wait_for_function("window.__canal?.light.resolution==='full'")
    assert not any('-prow-travel-' in f or '-prow-lights-' in f for f in resources)
    page.locator('#lab-btn').click()
    data = page.evaluate("async d=>(await(await fetch('assets/plates/plates-'+d+'.json')).json())", dev)
    assert len(data['prowLight']['travel']['positions'])==5
    names = ['b3','b4','b6','c1','c2','c4'] if portrait else ['b3','b4','b6','c1','c2']
    samples = []
    for name in names if mode=='normal' else names[-1:]:
        z = data['stations'][name]['pos'][2]
        page.evaluate(SCROLL,[z,portrait])
        page.wait_for_function("""n=>__canal.info().displayStation===n && __canal.light.resolution==='full'
                              && __canal.info().prowLighting==='layered'""",arg=name)
        if mode=='normal':
            points = data['prowLight']['travel']['positions']
            i = next((i for i in range(4) if points[i+1]<=z),3)
            expected = i + min(1,max(0,(points[i]-z)/(points[i]-points[i+1])))
            page.wait_for_function("v=>__canal.info().prowSample!==null && Math.abs(__canal.info().prowSample-v)<.012",arg=expected)
            samples.append(page.evaluate('__canal.info().prowSample'))
    travel = sum('-prow-travel-' in f for f in resources)
    base = sum('-prow-lights-' in f for f in resources)
    assert (travel,base) == {'normal':(1,0),'failed':(1,1),'saver':(0,1),'3g':(0,1)}[mode], (travel,base,resources)
    if mode=='normal':
        assert any(.05 < pos % 1 < .95 for pos in samples),samples
        for g in ('sky','sun','lan','win'):
            page.locator(f'#lab [data-solo="{g}"]').click()
            page.wait_for_function("g=>__canal.light.solo===g && __canal.info().prowSample>3.99",arg=g)
    else:
        assert page.evaluate('__canal.info().prowSample===null')
    assert not errors,errors
    page.close()
    print(engine,dev,mode,'travel/base downloads',travel,base,'measured positions',samples,flush=True)


if __name__=='__main__':
    with sync_playwright() as pw:
        for engine in (pw.chromium,pw.webkit):
            browser = engine.launch(channel='chrome',args=['--use-angle=metal']) if engine.name=='chromium' else engine.launch()
            for dev in ['m390','desk']:
                for mode in ['normal','saver','3g','failed']:
                    check(browser,engine.name,dev,mode)
            browser.close()

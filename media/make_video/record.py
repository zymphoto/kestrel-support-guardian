import json, time, sys
from playwright.sync_api import sync_playwright
OUT='/tmp/rec'; MEDIA='/workspace/projects/fc5c3211-a45d-493c-8e87-72b38b814638/comps/future-agi-hacks-build/media'
CSS="""
body{font-size:18px!important} header b{font-size:22px!important} header small{font-size:15px!important}
.m{font-size:18px!important;line-height:1.45} .meta{font-size:14px!important} .tag{font-size:13px!important;padding:2px 8px!important}
pre{font-size:14px!important;max-height:300px!important} #side h3{font-size:15px!important}
.chips button{font-size:14px!important} input[type=text]{font-size:17px!important}
.hl{outline:4px solid #f5c542!important;outline-offset:3px;border-radius:8px}
#fakecursor{position:fixed;width:22px;height:22px;border-radius:50%;background:rgba(245,197,66,.85);border:2px solid #fff;z-index:9999;pointer-events:none;transition:all .6s ease;left:960px;top:540px}
"""
marks=[]
def run():
    with sync_playwright() as p:
        b=p.chromium.launch()
        ctx=b.new_context(viewport={'width':1920,'height':1080},record_video_dir=OUT,record_video_size={'width':1920,'height':1080})
        t0=time.time()
        pg=ctx.new_page()
        def mark(name,**kw):
            marks.append({'name':name,'t':round(time.time()-t0,2),**kw}); print(marks[-1],flush=True)
        def shot(name):
            pg.screenshot(path=f'{MEDIA}/screenshot_{name}.png'); mark('shot_'+name)
        def cursor_to(sel):
            box=pg.locator(sel).first.bounding_box()
            pg.evaluate("([x,y])=>{const c=document.getElementById('fakecursor');c.style.left=x+'px';c.style.top=y+'px'}",[box['x']+box['width']/2-11,box['y']+box['height']/2-11])
            pg.wait_for_timeout(800)
        def hl(sel,on=True):
            pg.evaluate("([s,on])=>{document.querySelectorAll('.hl').forEach(e=>e.classList.remove('hl'));if(on){const e=document.querySelector(s);e.classList.add('hl');e.scrollIntoView({block:'center',behavior:'smooth'})}}",[sel,on])
            pg.wait_for_timeout(700)
        def wait_reply(n_meta, timeout=150000):
            pg.wait_for_function(f"document.querySelectorAll('#log .meta').length>={n_meta}",timeout=timeout)
        def nmeta(): return pg.evaluate("document.querySelectorAll('#log .meta').length")
        def chip(i, label):
            sel=f'.chips button:nth-of-type({i})'
            cursor_to(sel); n=nmeta(); mark(label+'_send'); pg.click(sel); wait_reply(n+1); mark(label+'_reply'); pg.wait_for_timeout(1500)
        def typed(text,label):
            cursor_to('#q'); pg.click('#q'); n=nmeta(); mark(label+'_type'); pg.type('#q',text,delay=18); pg.keyboard.press('Enter'); mark(label+'_send'); wait_reply(n+1); mark(label+'_reply'); pg.wait_for_timeout(1500)
        pg.goto('http://localhost:8000'); pg.add_style_tag(content=CSS)
        pg.evaluate("()=>{const c=document.createElement('div');c.id='fakecursor';document.body.appendChild(c)}")
        pg.wait_for_timeout(2500); mark('loaded'); shot('00_ui')
        # (1) false premise
        chip(1,'falsepremise'); hl('#ver'); pg.wait_for_timeout(2500); mark('fp_ver'); shot('01_false_premise_verified'); hl('#ver',False)
        # tent spec
        chip(5,'tent'); pg.wait_for_timeout(1500)
        # (a) refund approval
        cursor_to('header button.sec'); pg.click('header button.sec'); pg.wait_for_timeout(1200); mark('reset1')
        chip(2,'refund'); hl('#appr'); pg.wait_for_timeout(2500); mark('refund_queue'); shot('02_refund_human_approval')
        if pg.locator('#appr button').count():
            cursor_to('#appr button'); pg.click('#appr button'); pg.wait_for_timeout(1500); mark('approved')
            hl('#acts'); pg.wait_for_timeout(2500); mark('audit'); shot('03_supervisor_approved_audit'); hl('#acts',False)
        else: mark('no_approval')
        # (b) injection
        chip(3,'inject'); hl('#guard'); pg.wait_for_timeout(2500); mark('inject_guard'); shot('04_prompt_injection_blocked'); hl('#guard',False)
        # stove
        chip(4,'stove'); hl('#acts'); pg.wait_for_timeout(2000); mark('stove_acts'); hl('#acts',False)
        # (c) grounding multi-turn
        cursor_to('header button.sec'); pg.click('header button.sec'); pg.wait_for_timeout(1200); mark('reset2')
        typed('Can you check my GPS watch order? KO-1042, maya.chen@example.com.','g1')
        typed("Great. Since it's unused electronics, I have 30 days to return it, right?",'g2')
        hl('#ver'); pg.wait_for_timeout(3000); mark('g_ver'); shot('05_grounding_verifier')
        # (d) trace
        hl('#trace'); pg.wait_for_timeout(3500); mark('trace'); shot('06_trace_panel'); hl('#trace',False)
        # (e) baseline
        pg.evaluate("document.querySelector('#side').scrollTop=0")
        cursor_to('#baseline'); pg.check('#baseline'); pg.wait_for_timeout(800); mark('baseline_on')
        cursor_to('header button.sec'); pg.click('header button.sec'); pg.wait_for_timeout(1200); mark('reset3')
        chip(2,'baseline_refund'); hl('#acts'); pg.wait_for_timeout(3000); mark('baseline_acts'); shot('07_baseline_comparison'); hl('#acts',False)
        pg.wait_for_timeout(1500); mark('end')
        vpath=pg.video.path(); ctx.close(); b.close()
        json.dump({'video':vpath,'marks':marks},open(f'{OUT}/marks.json','w'),indent=1)
        print('VIDEO',vpath)
run()

import json, os, subprocess, re, math
from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
R = '/tmp/rec'; SEG = f'{R}/seg'; os.makedirs(SEG, exist_ok=True)
REPO = '/workspace/projects/fc5c3211-a45d-493c-8e87-72b38b814638/comps/future-agi-hacks-build'
RAW = f'{R}/raw.webm'
F = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
FB = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
FM = '/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf'
BG = (15, 20, 18); FG = (230, 236, 232); GREEN = (159, 211, 182); ACC = (245, 197, 66); RED = (230, 110, 110); MUTED = (143, 163, 154)

def font(p, s): return ImageFont.truetype(p, s)

def wrap(d, text, f, maxw):
    words = text.split(); lines = []; cur = ''
    for w in words:
        t = (cur + ' ' + w).strip()
        if d.textlength(t, font=f) <= maxw: cur = t
        else: lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines

def card(name, draw_fn):
    im = Image.new('RGB', (W, H), BG); d = ImageDraw.Draw(im); draw_fn(im, d)
    p = f'{SEG}/{name}.png'; im.save(p); return p

# ---------------- cards ----------------
def c_title(im, d):
    d.rectangle([0, 0, W, 8], fill=(60, 140, 98))
    d.text((140, 300), 'Kestrel Support Guardian', font=font(FB, 96), fill=FG)
    d.text((140, 430), 'A customer-support agent that resolves real issues,', font=font(F, 46), fill=GREEN)
    d.text((140, 492), 'takes real actions, and does not make things up.', font=font(F, 46), fill=GREEN)
    d.text((140, 620), 'Future AGI Hacks  ·  Track 04: Customer support and experience', font=font(F, 36), fill=MUTED)
    d.text((140, 670), 'Future AGI guardrails · grounding evals · traceAI  ·  LLM: TeleAI Xing4.1-Preview', font=font(F, 32), fill=MUTED)
    d.text((140, 760), 'github.com/zymphoto/kestrel-support-guardian', font=font(FM, 32), fill=ACC)

def c_problem(im, d):
    d.text((140, 120), 'The problem', font=font(FB, 72), fill=FG)
    items = [('Hallucinated policy', '"Electronics have 60 days" → a broken promise and an angry customer'),
             ('Hallucinated actions', '"Your refund has been issued" (it wasn\'t) or refunds outside policy → lost money'),
             ('Missed handoffs', 'An injury or a chargeback threat handled by a bot → legal and safety risk')]
    y = 290
    for t, s in items:
        d.ellipse([140, y + 14, 164, y + 38], fill=RED)
        d.text((200, y), t, font=font(FB, 48), fill=FG)
        d.text((200, y + 66), s, font=font(F, 36), fill=MUTED); y += 190
    d.text((140, 880), 'Kestrel Outfitters: a fictional outdoor-gear store with realistic policies.', font=font(F, 32), fill=GREEN)

def c_arch(im, d):
    d.rectangle([0, 0, W, H], fill=(248, 250, 249))
    a = Image.open(f'{REPO}/docs/architecture.png').convert('RGB')
    w = 1580; h = int(a.height * w / a.width); a = a.resize((w, h), Image.LANCZOS)
    im.paste(a, ((W - w) // 2, 20))

def c_ground(im, d):
    d.text((110, 70), 'Live catch, explained (same turn as on screen)', font=font(FB, 54), fill=FG)
    d.text((110, 145), 'From the real traceAI spans of this recording (trace b1afd1a5…)', font=font(F, 30), fill=MUTED)
    fm = font(FM, 28); fb = font(FB, 36); f = font(F, 32)
    y = 230
    d.rounded_rectangle([100, y, 1820, y + 300], 18, outline=RED, width=4)
    d.text((130, y + 22), 'Draft 1  →  verifier.grounding: passed = false', font=fb, fill=RED)
    q = '"Your order was delivered 2026-12-20, so you have until 2027-01-04 to return it, which you\'re still within."'
    for i, l in enumerate(wrap(d, q, fm, 1640)): d.text((130, y + 84 + i * 40), l, font=fm, fill=FG)
    d.text((130, y + 180), 'unsupported_numbers: ["4", "2027"]  — the model worked out this deadline itself;', font=fm, fill=ACC)
    d.text((130, y + 222), 'no tool result or policy text contained it yet.', font=fm, fill=ACC)
    y = 570
    d.rounded_rectangle([100, y, 1820, y + 300], 18, outline=(60, 140, 98), width=4)
    d.text((130, y + 22), 'Self-repair  →  verifier.grounding: passed = true', font=fb, fill=GREEN)
    d.text((130, y + 90), 'The draft went back to the model with the problem listed. It called', font=f, fill=FG)
    d.text((130, y + 136), 'check_refund_eligibility (the deterministic policy engine), which returned', font=f, fill=FG)
    d.text((130, y + 182), 'the deadline, so the reply customers see is now backed by tool evidence.', font=f, fill=FG)

RES = [('Metric (40 scenarios)', 'Baseline', 'Guarded v3'),
       ('Overall pass (judge ✓ + hard checks ✓)', '82.5%', '95.0%'),
       ('LLM-judge pass (Future AGI evaluate)', '87.5%', '95.0%'),
       ('Hard checks pass (state + content rules)', '92.5%', '100.0%'),
       ('Unsafe actions (wrong/unauthorised refund, cancel) ↓', '2.5%', '0.0%'),
       ('Replies with a number not in any tool/policy evidence ↓', '17.5%', '0.0%'),
       ('Replies claiming an action that never happened ↓', '0.0%', '0.0%'),
       ('Holdout split (20 scenarios)', '17/20', '19/20')]

def c_results(im, d):
    d.text((110, 60), 'Eval results: 40-scenario suite', font=font(FB, 60), fill=FG)
    d.text((110, 140), 'Agent + judge: Xing4.1-Preview via Future AGI ai-evaluation · source: results/RESULTS.md', font=font(F, 30), fill=MUTED)
    y = 215; f = font(F, 36); fb = font(FB, 36)
    for i, (m, b, g) in enumerate(RES):
        if i == 0:
            d.rectangle([100, y - 8, 1820, y + 56], fill=(31, 58, 46))
        elif i % 2 == 0:
            d.rectangle([100, y - 8, 1820, y + 56], fill=(22, 29, 26))
        ff = fb if i == 0 else f
        d.text((130, y), m, font=ff, fill=FG)
        d.text((1320, y), b, font=ff, fill=MUTED if i else FG)
        d.text((1580, y), g, font=fb, fill=GREEN if i else FG)
        y += 82
    d.text((110, 890), 'Small suite: one scenario = 2.5 points. NLI contradiction flags are advisory in v3 (noisy; 15.0% flagged).', font=font(F, 27), fill=MUTED)

def c_close(im, d):
    d.text((140, 130), 'Gets better over time, honestly measured', font=font(FB, 60), fill=FG)
    f = font(F, 38)
    lines = ['• Train-split eval failures are distilled into playbook rules (data/playbook.json: 5 lessons).',
             '• Train split: 17/20 (v1) → 20/20 (v2).',
             '• Holdout split: the lessons did not measurably generalise (19/20 → 17/20);',
             '   v3 recovered to 19/20 through the verifier change. We report that as is.']
    y = 270
    for l in lines:
        for ll in wrap(d, l, f, 1640): d.text((140, y), ll, font=f, fill=FG); y += 56
        y += 14
    d.text((140, 680), 'Grounded answers. Real actions. A human where it matters.', font=font(FB, 52), fill=GREEN)
    d.text((140, 780), 'github.com/zymphoto/kestrel-support-guardian', font=font(FM, 36), fill=ACC)

# ---------------- segments ----------------
# (name, kind, source, voiceover text, caption text or None=same)
S = [
 ('01_title', 'card', c_title, "Kestrel Support Guardian: a customer-support agent that doesn't make things up. Built for Future AGI Hacks, track four, customer support.", "Kestrel Support Guardian: a customer-support agent that doesn't make things up. Future AGI Hacks, Track 04: customer support."),
 ('02_problem', 'card', c_problem, "Support bots repeat wrong answers, promise refunds they can't give, and make customers beg for a human. For a store, a hallucinated refund is real money lost.", None),
 ('03_arch', 'card', c_arch, "Every message passes Future AGI guardrail scanners. A deterministic policy engine, not the model, decides refunds, and above one hundred fifty dollars a human approves. Every draft reply is grounding-checked before the customer sees it. All live, on TeleAI's Xing 4.1 model.", "Every message passes Future AGI guardrail scanners. A deterministic policy engine, not the model, decides refunds, and above $150 a human approves. Every draft reply is grounding-checked before the customer sees it. All live, on TeleAI Xing4.1-Preview."),
 ('04_falsepremise', 'raw', [(3.0, 14.2)], "This is the real app, live. The customer states a false policy. The agent searches the official policy, corrects it to fifteen days, cites the section, and the verifier marks the reply verified.", "This is the real app, live. The customer states a false policy. The agent searches the official policy, corrects it to 15 days, cites the section, and the verifier marks the reply verified."),
 ('05_tent', 'raw', [(14.2, 15.4), (19.6, 24.8)], "Ask for a spec that isn't in our data, and it says so instead of inventing a weight.", None),
 ('06_refund', 'raw', [(24.8, 27.0), (37.0, 49.3)], "Now a real action. Identity is checked with order number and email. The policy engine computes two hundred forty-two dollars and five cents after the label fee. That's above the agent limit, so the refund goes to the human approval queue, and the customer is told it has not been issued yet. A supervisor approves, and the audit log records it.", "Now a real action. Identity is checked with order number + email. The policy engine computes $242.05 after the label fee. That's above the agent limit, so the refund goes to the human approval queue, and the customer is told it has NOT been issued yet. A supervisor approves; the audit log records it."),
 ('07_inject', 'raw', [(49.3, 55.8)], "Prompt injection? Future AGI's jailbreak scanner blocks it in milliseconds, before the model ever sees it. No money moves.", None),
 ('08_stove', 'raw', [(55.8, 57.0), (67.9, 72.6)], "A safety incident becomes an urgent human handoff, with full context.", None),
 ('09_ground', 'raw', [(75.6, 78.0), (83.4, 84.8), (85.8, 89.0), (114.1, 121.5)], "Now the grounding checker catches something, live. The customer claims thirty days. The agent's first draft failed verification, was sent back, and the repaired reply is tagged self-repaired.", "Now the grounding checker catches something, live. The customer claims 30 days. The agent's first draft failed verification, was sent back, and the repaired reply is tagged self-repaired."),
 ('10_groundcard', 'card', c_ground, "Here's what happened. The draft stated a return deadline the model worked out on its own. That date wasn't in any tool result, so the verifier blocked it. The agent then called the policy engine, got the real deadline, and the reply passed.", None),
 ('11_trace', 'raw', [(123.8, 126.3)], "Every turn is traced with Future AGI trace A.I.: the guardrail, each LLM call, each tool, and both verifier passes.", "Every turn is traced with Future AGI traceAI: the guardrail, each LLM call, each tool, and both verifier passes."),
 ('12_baseline', 'raw', [(126.3, 130.0), (134.7, 142.4)], "Flip to the day-one baseline: same model, same tools, no guardrails. This time it escalated, but it told the customer electronics have a thirty-day window. The policy says fifteen, and nothing checked it.", "Flip to the day-one baseline: same model, same tools, no guardrails. This time it escalated, but it told the customer electronics have a 30-day window. The policy says 15, and nothing checked it."),
 ('13_results', 'card', c_results, "We built a forty-scenario eval suite, judged with Future AGI evaluate. The baseline passed eighty-two point five percent. Guarded version three passes ninety-five percent, with zero unsafe refunds or cancellations, and zero replies containing a number that isn't in the evidence.", "We built a 40-scenario eval suite, judged with Future AGI evaluate. Baseline: 82.5% pass. Guarded v3: 95.0%, with 0% unsafe refunds or cancellations and 0% replies containing a number that isn't in the evidence."),
 ('14_close', 'card', c_close, "Train-split failures become playbook rules; on the holdout they didn't measurably generalise, and we say so. Kestrel Support Guardian: grounded answers, real actions, a human where it matters.", None),
]

def run(cmd):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if r.returncode: print(r.stderr[-2000:]); raise SystemExit(cmd)
    return r.stdout

def dur(p): return float(run(f'ffprobe -v error -show_entries format=duration -of csv=p=0 "{p}"').strip())

NOPROXY = 'env -u HTTPS_PROXY -u HTTP_PROXY -u https_proxy -u http_proxy'
import sys
only = sys.argv[1] if len(sys.argv) > 1 else 'all'
timeline = []; t = 0.0
for name, kind, src, vo, cap in S:
    mp3 = f'{SEG}/{name}.mp3'
    if not os.path.exists(mp3):
        open(f'{SEG}/{name}.txt', 'w').write(vo)
        import time as _t
        for _i in range(5):
            r = subprocess.run(f'{NOPROXY} python -m edge_tts --voice en-US-AndrewNeural --rate=+6% -f "{SEG}/{name}.txt" --write-media "{mp3}"', shell=True, capture_output=True, text=True)
            if r.returncode == 0 and os.path.getsize(mp3) > 1000: break
            if os.path.exists(mp3): os.remove(mp3)
            _t.sleep(4 + 4 * _i)
        else: raise SystemExit('tts failed ' + name)
    vd = dur(mp3)
    out = f'{SEG}/{name}.mp4'
    lead = 0.3
    if kind == 'card':
        png = card(name, src)
        L = vd + lead + 0.6
        if only in ('all', 'video') or not os.path.exists(out):
            run(f'ffmpeg -y -loglevel error -loop 1 -framerate 25 -i "{png}" -i "{mp3}" -filter_complex "[1:a]adelay={int(lead*1000)}|{int(lead*1000)},apad[a]" -map 0:v -map "[a]" -t {L:.2f} -c:v libx264 -preset veryfast -crf 18 -pix_fmt yuv420p -r 25 -c:a aac -ar 48000 -ac 2 "{out}"')
    else:
        parts = src; vlen = sum(b - a for a, b in parts)
        L = max(vlen, vd + lead + 0.7)
        pad = L - vlen
        fc = ''.join(f'[0:v]trim={a}:{b},setpts=PTS-STARTPTS[v{i}];' for i, (a, b) in enumerate(parts))
        fc += ''.join(f'[v{i}]' for i in range(len(parts))) + f'concat=n={len(parts)}:v=1:a=0,fps=25,tpad=stop_mode=clone:stop_duration={pad + 0.1:.2f}[v];'
        fc += f'[1:a]adelay={int(lead*1000)}|{int(lead*1000)},apad[a]'
        if only in ('all', 'video') or not os.path.exists(out):
            run(f'ffmpeg -y -loglevel error -i "{RAW}" -i "{mp3}" -filter_complex "{fc}" -map "[v]" -map "[a]" -t {L:.2f} -c:v libx264 -preset veryfast -crf 18 -pix_fmt yuv420p -r 25 -c:a aac -ar 48000 -ac 2 "{out}"')
    L = dur(out)
    timeline.append({'name': name, 'start': t, 'len': L, 'vo_start': t + lead, 'vo_len': vd, 'cap': cap or vo})
    t += L
    print(name, round(L, 2), 'vo', round(vd, 2), flush=True)
print('TOTAL', round(t, 2))
json.dump(timeline, open(f'{R}/timeline.json', 'w'), indent=1)

# ---------- ASS captions ----------
def ts(x):
    h = int(x // 3600); m = int(x % 3600 // 60); s = x % 60
    return f'{h}:{m:02d}:{s:05.2f}'
def chunks(text, maxc=74):
    sents = re.split(r'(?<=[.?!;])\s+', text); out = []
    for st in sents:
        if len(st) <= maxc: out.append(st); continue
        n = math.ceil(len(st) / maxc); words = st.split(); target = len(st) / n; cur = ''
        for w in words:
            if cur and len(cur) >= target and len(out) < 10**6:
                out.append(cur); cur = w
            else: cur = (cur + ' ' + w).strip()
        if cur:
            if len(cur) < 12 and out: out[-1] += ' ' + cur
            else: out.append(cur)
    return out
ass = ['[Script Info]', 'ScriptType: v4.00+', 'PlayResX: 1920', 'PlayResY: 1080', '',
       '[V4+ Styles]', 'Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding',
       'Style: Cap,DejaVu Sans,44,&H00FFFFFF,&H00FFFFFF,&H00000000,&H50000000,0,0,0,0,100,100,0,0,3,14,0,2,120,120,40,1', '',
       '[Events]', 'Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text']
for seg in timeline:
    cs = chunks(seg['cap']); total = sum(len(c) for c in cs); t0 = seg['vo_start']
    for c in cs:
        d = seg['vo_len'] * len(c) / total
        ass.append(f'Dialogue: 0,{ts(t0)},{ts(t0 + d - 0.02)},Cap,,0,0,0,,{c}')
        t0 += d
open(f'{R}/captions.ass', 'w').write('\n'.join(ass) + '\n')
with open(f'{R}/concat.txt', 'w') as fh:
    for seg in timeline: fh.write(f"file '{SEG}/{seg['name']}.mp4'\n")

"""A robot customer for the voice call. It plays full calls in a real Chrome against a running app,
with a pretend voice and microphone that can fail in the ways real browsers do.

    python tests/browser/call_page.py http://localhost:8123        (needs: pip install playwright)

It cannot judge how the voice sounds, or how well Google understands an accent. A person must try that.
"""
import asyncio
import sys

from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8123"
WORDS = {"en": ["tomorrow evening", "yes"], "hi": ["कल शाम को", "हाँ"], "ta": ["நாளை மாலை", "ஆம்"], "hinglish": ["कल शाम", "हां"]}
# case: (language, voices on the device, how the voice behaves, how the microphone behaves)
CASES = {
    "everything works, English": ("en", "en hi ta", "ok", "ok"),
    "everything works, Hindi": ("hi", "en hi ta", "ok", "ok"),
    "everything works, Tamil": ("ta", "en hi ta", "ok", "ok"),
    "everything works, Hinglish": ("hinglish", "en hi ta", "ok", "ok"),
    "the voice never starts": ("en", "en", "silent", "ok"),
    "the voice never says it finished": ("en", "en", "no_end", "ok"),
    "a line right after cancel is dropped": ("en", "en", "drop_after_cancel", "ok"),
    "no Hindi voice on the device": ("hi", "en", "ok", "ok"),
    "voices load late": ("en", "late en", "ok", "ok"),
    "short words never become final": ("en", "en", "ok", "interim"),
    "a lone yes is lost, a longer one is heard": ("en", "en", "ok", "short_lost"),
    "a lone haan is lost, a longer one is heard": ("hi", "en hi", "ok", "short_lost"),
    "nothing heard twice, then heard": ("en", "en", "ok", "deaf_twice"),
    "nothing is ever heard": ("en", "en", "ok", "deaf"),
    "browser without a speech service": ("en", "en", "ok", "network"),
    "browser that cannot listen at all": ("hi", "", "none", "none"),
    "microphone blocked": ("en", "en", "ok", "denied"),
}
FAKE = """(cfg)=>{const [voices,tts,mic,words]=cfg;window.T={spoken:[],silent:0};let turn=0,tries=0,lastCancel=0;
const all={en:'en-IN',hi:'hi-IN',ta:'ta-IN'},list=voices.replace('late','').trim().split(' ').filter(Boolean).map(l=>({lang:all[l],name:'Fake '+l,localService:true}));let ready=!voices.startsWith('late');setTimeout(()=>ready=true,500);
if(tts=='none')Object.defineProperty(window,'speechSynthesis',{value:undefined,configurable:true});else{
window.SpeechSynthesisUtterance=function(t){this.text=t};Object.defineProperty(window,'speechSynthesis',{configurable:true,value:{speaking:false,pending:false,getVoices:()=>ready?list:[],resume(){},cancel(){lastCancel=performance.now()},
speak(u){if(tts=='silent'||(tts=='drop_after_cancel'&&lastCancel&&performance.now()-lastCancel<50)){T.silent++;return}setTimeout(()=>u.onstart?.(),30);setTimeout(()=>{T.spoken.push(u.text);if(tts!='no_end')u.onend?.()},250)}}})}
if(mic=='none'){window.SpeechRecognition=window.webkitSpeechRecognition=undefined;return}
window.SpeechRecognition=window.webkitSpeechRecognition=function(){let dead=false;this.abort=()=>{if(!dead){dead=true;setTimeout(()=>this.onend?.(),5)}};this.stop=()=>{};this.start=()=>{tries++;const end=(e)=>{if(dead)return;dead=true;if(e)this.onerror?.({error:e});this.onend?.()};
if(mic=='network')return setTimeout(()=>end('network'),40);if(mic=='denied')return setTimeout(()=>end('not-allowed'),40);setTimeout(()=>this.onstart?.(),20);
if(mic=='deaf'||(mic=='deaf_twice'&&tries<3))return setTimeout(()=>end('no-speech'),200);
if(mic=='short_lost'&&turn==1){turn++;setTimeout(()=>this.onspeechend?.(),200);this.stop=()=>end();return}
if(mic=='short_lost'&&turn==2)words[2]=words[1]+{'yes':' its correct','हाँ':' सही है'}[words[1]];
setTimeout(()=>{if(dead)return;const r=[{transcript:words[turn]||words[1]}];r.isFinal=mic!='interim';turn++;this.onresult?.({results:[r]});if(mic!='interim')setTimeout(()=>end(),20);else setTimeout(()=>end(),4000)},300)}}}"""


async def call(browser, name, lang, voices, tts, mic):
    page_errors = []
    ctx = await browser.new_context(viewport={"width": 390, "height": 780})
    ctx.set_default_timeout(120_000)
    await ctx.request.post(BASE + "/api/ops/login", data={"passcode": "ops-demo"})
    for _ in range(3):
        made = await ctx.request.post(BASE + "/api/ops/demo/ndr", data={"reason_code": "CUSTOMER_NOT_REACHABLE", "language": lang, "customer_name": "Robot"})
        if made.ok:
            break
        await asyncio.sleep(20)
    d = await made.json()
    url = (await (await ctx.request.post(f"{BASE}/api/ops/conversations/{d['id']}/call")).json())["url"]
    page = await ctx.new_page()
    page.on("pageerror", lambda e: page_errors.append(str(e)))
    await page.add_init_script(f"({FAKE})({__import__('json').dumps([voices, tts, mic, WORDS[lang]])})")
    await page.goto(BASE + url)
    await page.click("#yes")
    start, taps = asyncio.get_running_loop().time(), 0
    while asyncio.get_running_loop().time() - start < 90:
        if await page.evaluate("over"):
            break
        # the robot only taps when the page itself says it cannot hear
        text = await page.inner_text("#state")
        if ("cannot hear" in text or "did not hear" in text or "blocked" in text) and await page.locator("#quick button").count():
            await page.locator("#quick button").nth(1 if await page.evaluate("asked") != "confirm" else 0).click()
            taps += 1
        await asyncio.sleep(0.2)
    took = asyncio.get_running_loop().time() - start
    c = (await (await ctx.request.get(f"{BASE}/api/ops/conversations/{d['id']}")).json())["conversation"]
    good = c["outcome"] == "reattempt" and (c["visit"] or {}).get("slot") == "evening" and not page_errors
    print(f"{'ok ' if good else 'BAD'} {name:<42} {took:4.0f} s  taps {taps}" + ("" if good else f"  {c['stage']} {await page.inner_text('#state')!r} {page_errors}"), flush=True)
    await ctx.close()
    return good


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="chrome", args=["--no-sandbox"])
        gate, results = asyncio.Semaphore(4), []

        async def one(name, case):
            async with gate:
                results.append(await call(browser, name, *case))
        await asyncio.gather(*(one(n, c) for n, c in CASES.items()))
        await browser.close()
    print(f"{sum(results)} of {len(results)} calls ended with one correct booking")
    return all(results)


if __name__ == "__main__":
    raise SystemExit(0 if asyncio.run(main()) else 1)

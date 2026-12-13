"""OpenRouter vision calls for the yearbook pilot (openrouter.ai is authenticated by the session proxy; dummy key).
Every call is logged with its usage and cost to $YB_PILOT_CACHE/vlm_log.jsonl."""
import base64, io, json, re, time, urllib.request
from common import CACHE

URL = "https://openrouter.ai/api/v1/chat/completions"
PAGE_MODEL = "google/gemini-3.5-flash-lite"
UNIT_MODEL = "google/gemini-3.8-flash"


def b64(im, longside=1600, gray=False, quality=85):
    im = im.copy()
    im.thumbnail((longside, longside))
    if gray:
        im = im.convert("L")
    buf = io.BytesIO()
    im.convert("RGB" if not gray else "L").save(buf, "JPEG", quality=quality)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def parse(txt):
    """first JSON object in txt; tolerates code fences, trailing commas and single-line comments"""
    i = txt.find("{")
    if i < 0:
        raise ValueError("no JSON object")
    t = txt[i:]
    try:
        return json.JSONDecoder().raw_decode(t)[0]
    except ValueError:
        t2 = re.sub(r",\s*([}\]])", r"\1", re.sub(r"//[^\n]*", "", t))
        return json.JSONDecoder().raw_decode(t2)[0]


def call(prompt, images, model, tag, max_tokens=3000, retries=4, longside=1600, effort=None):
    content = [{"type": "text", "text": prompt}] + [
        {"type": "image_url", "image_url": {"url": im if isinstance(im, str) else b64(im, longside)}} for im in images]
    body = {"model": model, "temperature": 0, "max_tokens": max_tokens, "response_format": {"type": "json_object"},
            "usage": {"include": True}, **({"reasoning": {"effort": effort}} if effort else {}), "messages": [{"role": "user", "content": content}]}
    data = json.dumps(body).encode()
    err = None
    for a in range(retries):
        try:
            req = urllib.request.Request(URL, data=data, headers={"Content-Type": "application/json",
                                                                  "Authorization": "Bearer dummy"})
            t0 = time.time()
            with urllib.request.urlopen(req, timeout=240) as r:
                js = json.loads(r.read())
            txt = js["choices"][0]["message"]["content"] or ""
            out = parse(txt)
            u = js.get("usage", {}) or {}
            rec = {"tag": tag, "model": js.get("model", model), "seconds": round(time.time() - t0, 2),
                   "prompt_tokens": u.get("prompt_tokens"), "completion_tokens": u.get("completion_tokens"),
                   "cost": u.get("cost"), "t": time.strftime("%Y-%m-%dT%H:%M:%S")}
            with open(CACHE / "vlm_log.jsonl", "a") as f:
                f.write(json.dumps(rec) + "\n")
            return out, rec
        except Exception as e:
            err = repr(e)[:300]
            time.sleep(3 * 2 ** a)
    return {"error": err}, {"tag": tag, "error": err}

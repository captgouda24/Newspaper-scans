"""Classify one half-page of an M1490 passport-application spread and extract fields with a VLM via OpenRouter.

openrouter.ai is authenticated by the session proxy; a dummy key is sent. Returns (parsed_json, usage dict).
"""
import base64, io, json, re, time, urllib.request

URL = "https://openrouter.ai/api/v1/chat/completions"
MODEL = "google/gemini-3.1-flash-lite"

PROMPT = """This is one page from a bound volume of US passport applications (1914-1925), microfilmed.
Pages of different sizes are bound together: a smaller sheet (letter, affidavit, certificate) often lies on top
of a form page and covers part of it. Classify by the document that is on top and dominates the page: if a smaller
document covers a large part of a form, the page_type is "attachment" (do not extract the partly hidden form).
Classify the page and transcribe fields exactly as written (keep original spelling; use null if blank/illegible).
Return ONLY a JSON object with these keys:
"page_type": one of "application" (page 1 of the application form: oath with applicant name, birth, father, residence; the oath form "... hereby apply to the Department of State, at Washington, for a passport", including emergency and derivative-citizen forms. An "Application for extension and amendment of passport" is NOT an application: classify it as "attachment"), "description" (page with "Description of Applicant" / identification / photograph), "attachment" (affidavit, letter, birth certificate, other document), "target" (microfilm target, roll label, title card), "blank",
"form_type": for application pages: "native", "naturalized", "derivative" (wife/minor of naturalized/derivative citizen), "emergency", "other", else null,
"certificate_no": passport/certificate number stamped at the top right (digits) or null,
For application pages also: "surname", "given_names", "birth_date" (as written, e.g. "April 7, 1866"), "birth_place" (city/town, state or country as written), "father_name", "father_birthplace" (the form line reads "my {father|husband} ... was born in"; transcribe that person), "relative_type" ("father" or "husband": whichever word on that line is NOT struck out; derivative forms for wives usually name the husband), "residence_city", "residence_state", "occupation" (only what is written after "where I follow the occupation of"; null if that line is blank, never copy the purpose of the trip), "application_date" (date sworn), "countries" (to visit), "purpose", "ship", "departure_date",
For description pages also: "age", "stature" (e.g. "5 ft 8 in"), "forehead", "eyes", "nose", "mouth", "chin", "hair", "complexion", "face", "distinguishing_marks", "has_photo" (true/false), "photo_people" (number of people in the photograph, 0 if none), "name_on_page" (name of the applicant if written anywhere on this page, e.g. signature, identification text, mailing address), 
"covered": true if a smaller sheet lies on top of a larger page, else false,
"confidence": your confidence 0-1 that the transcribed fields are correct.
Omit keys that do not apply to the page type."""


def encode(im, longside=1600):
    im = im.copy()
    im.thumbnail((longside, longside))
    buf = io.BytesIO()
    im.convert("L").save(buf, "JPEG", quality=80)
    return base64.b64encode(buf.getvalue()).decode()


def call(im, model=MODEL, longside=1600, retries=4):
    body = {"model": model, "temperature": 0, "max_tokens": 1200, "response_format": {"type": "json_object"},
            "usage": {"include": True},
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": PROMPT},
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + encode(im, longside)}}]}]}
    data = json.dumps(body).encode()
    err = None
    for a in range(retries):
        try:
            req = urllib.request.Request(URL, data=data, headers={"Content-Type": "application/json",
                                                                  "Authorization": "Bearer dummy"})
            t0 = time.time()
            with urllib.request.urlopen(req, timeout=180) as r:
                js = json.loads(r.read())
            txt = js["choices"][0]["message"]["content"]
            i = txt.find("{")
            out = json.JSONDecoder().raw_decode(txt[i:])[0] if i >= 0 else {}
            if isinstance(out, list):
                out = out[0] if out and isinstance(out[0], dict) else {}
            u = js.get("usage", {})
            u["seconds"] = round(time.time() - t0, 2)
            u["model"] = js.get("model", model)
            return out, u
        except Exception as e:
            err = repr(e)[:300]
            time.sleep(3 * 2 ** a)
    return {"error": err}, {"model": model}

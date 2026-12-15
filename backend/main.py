import base64, io, json, os, re, sqlite3
from datetime import date
import anthropic, requests
from fastapi import FastAPI, File, Form, UploadFile
from PIL import Image
try:
    from pyzbar.pyzbar import decode as zdecode
except Exception:
    zdecode = None

app = FastAPI()
client = anthropic.Anthropic()  # needs ANTHROPIC_API_KEY in the environment
MODEL = os.getenv("MODEL", "claude-sonnet-5-5")
db = sqlite3.connect("reports.db", check_same_thread=False)
db.execute("create table if not exists reports(id integer primary key, gtin text, brand text, note text, lat real, lon real)")

# EDIT: add more brands (lowercase) with their official domains
BRAND_DOMAINS = {"amul": ["amul.com"], "britannia": ["britannia.co.in"], "nestle": ["nestle.in"]}

SCAN_PROMPT = """Read this photo of an Indian packaged food product. Return ONLY JSON with keys:
brand, product, batch, mfg (YYYY-MM or null), exp (YYYY-MM or null), mrp, fssai (14 digits or null),
barcode_digits, qr_url, verify_url, verify_sms_number, verify_code (company verification instructions printed on pack),
nutrition_per_100g {kcal, protein_g, sugar_g, fat_g}, print_issues (list of visible spelling, blur or layout problems),
photo_ok (false if too blurry/dark/cropped), photo_hint. Use null when not visible. Never guess."""

FOOD_PROMPT = """Photo of cooked or unpacked Indian food. Return ONLY JSON: dish, portion (e.g. '1 plate'),
kcal_low, kcal_high, protein_low, protein_high (numbers for the visible portion). This is an estimate."""


def load(raw):
    img = Image.open(io.BytesIO(raw)).convert("RGB")
    img.thumbnail((1600, 1600))
    return img


def ask(img, prompt):
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    r = client.messages.create(model=MODEL, max_tokens=900, messages=[{"role": "user", "content": [
        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                     "data": base64.b64encode(buf.getvalue()).decode()}},
        {"type": "text", "text": prompt}]}])
    return json.loads(re.search(r"\{.*\}", r.content[0].text, re.S).group(0))


def gtin_ok(g):
    if not g or not g.isdigit() or len(g) not in (8, 12, 13, 14):
        return False
    s = sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(reversed(g[:-1])))
    return (10 - s % 10) % 10 == int(g[-1])


def ym(s):
    m = re.match(r"(\d{4})-(\d{2})", s or "")
    return (int(m[1]), int(m[2])) if m else None


def run_checks(d, gtin):
    c = []
    add = lambda n, s, r: c.append({"name": n, "status": s, "reason": r})
    brand = (d.get("brand") or "").lower()

    if not gtin: add("Barcode", "unknown", "No barcode could be read")
    elif gtin_ok(gtin): add("Barcode", "pass", "Barcode number is valid")
    else: add("Barcode", "fail", "Barcode number is invalid (wrong check digit)")

    if gtin and gtin_ok(gtin):
        try:
            p = requests.get(f"https://world.openfoodfacts.org/api/v2/product/{gtin}.json",
                             timeout=6, headers={"User-Agent": "foodguard/1.0"}).json()
            if p.get("status") == 1:
                ob = (p["product"].get("brands") or "").lower()
                if brand and ob and brand.split()[0] not in ob:
                    add("Product database", "fail", f"Barcode belongs to '{ob}', pack says '{brand}'")
                else:
                    add("Product database", "pass", "Barcode found in Open Food Facts")
            else:
                add("Product database", "unknown", "Barcode not in Open Food Facts")
        except Exception:
            add("Product database", "unknown", "Lookup failed")

    f = re.sub(r"\D", "", str(d.get("fssai") or ""))
    if len(f) == 14: add("FSSAI number", "pass", "FSSAI number has 14 digits")
    elif f: add("FSSAI number", "fail", "FSSAI number has the wrong length")
    else: add("FSSAI number", "fail", "No FSSAI number found on pack")

    m, e, t = ym(d.get("mfg")), ym(d.get("exp")), (date.today().year, date.today().month)
    if not e: add("Dates", "unknown", "Expiry date not readable")
    elif e < t: add("Dates", "fail", "Product is expired")
    elif m and e <= m: add("Dates", "fail", "Expiry is before manufacture date")
    else: add("Dates", "pass", "Dates look normal")

    u = d.get("qr_url")
    if u and brand:
        host = re.sub(r"^https?://", "", u).split("/")[0].lower()
        for k, doms in BRAND_DOMAINS.items():
            if k in brand:
                ok = any(host == x or host.endswith("." + x) for x in doms)
                add("QR link", "pass" if ok else "fail", f"QR points to {host}" + ("" if ok else ", not the official site"))

    if d.get("print_issues"): add("Print quality", "fail", "; ".join(d["print_issues"][:3]))
    else: add("Print quality", "pass", "No printing problems seen")
    return c


def verdict(c):
    fails = sum(2 if x["name"] == "Barcode" else 1 for x in c if x["status"] == "fail")
    if fails >= 2: return "red", "Likely fake", "नकली होने की संभावना"
    if fails == 1: return "yellow", "Be careful", "सावधान रहें"
    return "green", "No red flags found", "कोई गड़बड़ी नहीं मिली"  # never say "100% genuine"


@app.post("/scan")
async def scan(image: UploadFile = File(...)):
    img = load(await image.read())
    d = ask(img, SCAN_PROMPT)
    if d.get("photo_ok") is False:
        return {"retake": d.get("photo_hint") or "Move closer and show the back of the pack"}
    gtin = None
    if zdecode:
        for z in zdecode(img):
            txt = z.data.decode()
            if z.type == "QRCODE": d["qr_url"] = txt
            else: gtin = txt
    gtin = gtin or re.sub(r"\D", "", d.get("barcode_digits") or "") or None
    c = run_checks(d, gtin)
    col, en, hi = verdict(c)
    return {"color": col, "en": en, "hi": hi, "checks": c, "data": d, "gtin": gtin}


@app.post("/food")
async def food(image: UploadFile = File(...)):
    return ask(load(await image.read()), FOOD_PROMPT)


@app.post("/report")
def report(gtin: str = Form(""), brand: str = Form(""), note: str = Form(""), lat: float = Form(0), lon: float = Form(0)):
    db.execute("insert into reports(gtin,brand,note,lat,lon) values(?,?,?,?,?)", (gtin, brand, note, lat, lon))
    db.commit()
    return {"ok": True}

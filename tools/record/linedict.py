"""Dictionary line breaking: Thai, Lao, Khmer and Burmese (docs/ops-segment.md, `dictionary`).

    CHROME=/path/to/chrome python tools/record/linedict.py            write suites/segment/own/line-dictionary/
    CHROME=/path/to/chrome python tools/record/linedict.py --check    fail when a committed case differs

UAX #14 leaves the breaks inside runs of SA-class letters to a dictionary, so the annex gives no expectation.
The expectations are the line break opportunities of Chrome for Testing, used as a black box: each text is
laid out in a container of zero width with default line breaking, and a break is recorded wherever a code
point starts a new line. The texts are short sentences written for the kit. Plain Python; the browser is the
only dependency (tools/capture/fetch-chrome.sh of onerender-kit fetches the pinned build).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "suites" / "segment" / "own" / "line-dictionary"

TEXTS = {
    "thai": [
        "ฉันชอบกินข้าวผัดกับไข่เจียว",
        "วันนี้อากาศดีมากเราไปเดินเล่นที่สวนสาธารณะกันเถอะ",
        "นักเรียนทุกคนต้องส่งการบ้านก่อนเวลาเที่ยง",
        "เด็กๆวิ่งเล่นอยู่หน้าบ้านหลังฝนตก",
        "ร้านอาหารแห่งนี้เปิดให้บริการทุกวันตั้งแต่เช้าจนถึงดึก",
        "ฉันอ่านหนังสือ Thai ทุกเย็น",
        "พรุ่งนี้ฉันจะไปตลาดเพื่อซื้อผักและผลไม้สด",
        "คุณแม่ทำอาหารอร่อยให้ครอบครัวทุกวัน",
    ],
    "lao": [
        "ຂ້ອຍມັກກິນເຂົ້າໜຽວກັບປາແດກ",
        "ມື້ນີ້ອາກາດດີຫຼາຍ ພວກເຮົາໄປຍ່າງຫຼິ້ນຢູ່ສວນສາທາລະນະ",
        "ນັກຮຽນທຸກຄົນຕ້ອງສົ່ງວຽກບ້ານກ່ອນທ່ຽງ",
        "ເດັກນ້ອຍຫຼິ້ນຢູ່ໜ້າເຮືອນຫຼັງຝົນຕົກ",
        "ຮ້ານອາຫານແຫ່ງນີ້ເປີດທຸກມື້ ແຕ່ເຊົ້າຈົນຮອດແລງ",
        "ນະຄອນຫຼວງວຽງຈັນເປັນເມືອງໃຫຍ່ຂອງປະເທດລາວ",
    ],
    "khmer": [
        "ខ្ញុំចូលចិត្តញ៉ាំបាយជាមួយត្រីអាំង",
        "ថ្ងៃនេះអាកាសធាតុល្អណាស់ យើងទៅដើរលេងនៅឧទ្យាន",
        "សិស្សទាំងអស់ត្រូវដាក់កិច្ចការផ្ទះមុនពេលថ្ងៃត្រង់",
        "កុមារលេងនៅមុខផ្ទះក្រោយពេលភ្លៀងធ្លាក់",
        "ភោជនីយដ្ឋាននេះបើកដំណើរការរៀងរាល់ថ្ងៃ",
        "ភ្នំពេញជារាជធានីនៃប្រទេសកម្ពុជា។",
    ],
    "burmese": [
        "ကျွန်တော် ထမင်းကြော်စားရတာ ကြိုက်ပါတယ်",
        "ဒီနေ့ရာသီဥတုကောင်းလို့ ပန်းခြံမှာ လမ်းလျှောက်ကြမယ်",
        "ကျောင်းသားအားလုံး အိမ်စာကို မနက်ဖြန်မတိုင်မီ ပို့ရမယ်",
        "ရန်ကုန်မြို့သည် မြန်မာနိုင်ငံ၏ အကြီးဆုံးမြို့ဖြစ်သည်။",
    ],
}

PAGE = """<!doctype html><meta charset=utf-8><body><pre id=out></pre><script>
const texts=%s;
const res=[];
for(const t of texts){
  const d=document.createElement('div');
  d.style.cssText='width:0;font:20px sans-serif;white-space:normal;overflow-wrap:normal;word-break:normal;line-break:auto';
  d.textContent=t; document.body.appendChild(d);
  const node=d.firstChild; const tops=[]; let u=0; const cps=Array.from(t);
  for(const c of cps){ const r=document.createRange(); r.setStart(node,u); r.setEnd(node,u+c.length); const rs=r.getClientRects(); tops.push(rs.length?Math.round(rs[0].top):null); u+=c.length; }
  const br=[]; let last=null; for(let i=0;i<cps.length;i++){ if(tops[i]===null) continue; if(last!==null && tops[i]>last+1) br.push(i); last=tops[i]; }
  br.push(cps.length); res.push(br); d.remove();
}
document.getElementById('out').textContent='@@'+JSON.stringify(res)+'@@';
</script>"""

FLAGS = ["--headless=new", "--no-sandbox", "--disable-gpu", "--virtual-time-budget=5000"]


def chrome_breaks(chrome: str, texts: list[str]) -> tuple[list[list[int]], str]:
    with tempfile.TemporaryDirectory() as td:
        page = Path(td, "a.html")
        page.write_text(PAGE % json.dumps(texts), encoding="utf-8")
        out = subprocess.run([chrome, *FLAGS, f"--user-data-dir={td}/profile", "--dump-dom", f"file://{page}"],
                             capture_output=True, text=True, timeout=180, check=True).stdout
        version = subprocess.run([chrome, "--version"], capture_output=True, text=True, check=True).stdout.strip()
    m = re.search(r'<pre id="out">@@(.*?)@@</pre>', out, re.S)
    if not m:
        raise SystemExit("no answer from the browser")
    return json.loads(m.group(1)), version


def build(chrome: str) -> dict[str, str]:
    names, texts = [], []
    for script, items in TEXTS.items():
        for i, t in enumerate(items, 1):
            names.append(f"{script}-{i}")
            texts.append(t)
    breaks, version = chrome_breaks(chrome, texts)
    files = {}
    for name, text, b in zip(names, texts, breaks):
        case = {
            "id": f"own:segment/line/dictionary/{name}",
            "suite": "segment",
            "origin": "own",
            "refs": ["https://www.unicode.org/reports/tr14/#LB1",
                     "https://www.w3.org/TR/css-text-3/#line-breaking"],
            "tags": ["dictionary"],
            "requires": [],
            "provenance": {
                "note": "a sentence written for the kit; the breaks are those of the browser's default line breaking, "
                        "which finds words in SA-class runs with a dictionary",
                "reference": version + ", black box, container of zero width (tools/record/linedict.py)",
            },
            "operation": {"type": "segment", "text": text, "args": {"kind": "line", "dictionary": True}},
            "expect": {"breaks": b},
        }
        files[f"{name}/case.json"] = json.dumps(case, ensure_ascii=False, indent=1) + "\n"
    return files


def main() -> int:
    chrome = os.environ.get("CHROME")
    if not chrome:
        print("set CHROME to a Chrome for Testing executable", file=sys.stderr)
        return 2
    files = build(chrome)
    if "--check" in sys.argv:
        bad = [n for n, c in files.items() if not (OUT / n).exists() or (OUT / n).read_text(encoding="utf-8") != c]
        bad += [str(p.relative_to(OUT)) for p in OUT.glob("*/case.json") if str(p.relative_to(OUT)) not in files]
        for n in bad:
            print("differs:", n)
        return 1 if bad else 0
    for n, c in files.items():
        (OUT / n).parent.mkdir(parents=True, exist_ok=True)
        (OUT / n).write_text(c, encoding="utf-8")
    print(f"wrote {len(files)} cases")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""300 ta aralash test (../testlar-1-5-bob) -> 30 variant × 10 savol: rasmlar + seed/variants.json.

    python tools/build_variants.py            # media/questions/vNN_qNN.png + seed/variants.json
    python tools/build_variants.py --sheet D  # D papkaga ko'z bilan tekshirish varaqlari

Tartib PDF bilan bir xil (savollar unda allaqachon aralash): N-variant = (10N-9)…10N-savollar.
"300 test" video yechimlari ham shu tartibda. Playwright va internet (Poppins shrifti) kerak.
"""
import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT.parent / "testlar-1-5-bob"
OUT_IMG = ROOT / "media" / "questions"
OUT_JSON = ROOT / "seed" / "variants.json"
W = 360  # css px; .qwrap .qno doirasi kenglikka nisbatan foizda joylashadi

CSS = f"""
body {{ margin: 0; width: {W}px; background: #fff; font-size: 14px; }}
.q {{ width: {W}px; margin: 0; padding: 10px 12px 12px; background: #fff; }}
.qh {{ gap: 0; }}
.qn {{ visibility: hidden; width: 32px; min-width: 32px; }}  /* raqamni ilova o'zi chizadi */
.img svg {{ max-width: 100%; }}
.opts {{ margin: 12px 0 0 32px; gap: 9px 10px; }}
.l {{ width: 21px; height: 21px; font-size: 12px; }}
.opt {{ gap: 6px; }}
"""


PREP = r"""el => {
  const o = el.querySelector('.opts');
  const opts = [...o.children].map(x => x.children[1].innerHTML);  // solishtirish uchun asl holi
  // "3 000", "7 2*9", "4-shakl" qator oxirida bo'linmasin
  const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  while (w.nextNode()) w.currentNode.data = w.currentNode.data
    .replace(/(?<=[\d*])\s(?=[\d*])/g, '\u00a0').replace(/(?<=\d)-(?=\p{L})/gu, '-\u2060');
  // variantlar sig'masa: 4 ustun -> 2 -> 1
  const bad = () => o.scrollWidth > o.clientWidth + 1 || [...o.children].some(x =>
    x.scrollWidth > x.clientWidth + 1 || (o.classList.contains('o4') && !x.querySelector('.fr') && x.children[1].getBoundingClientRect().height > 30));
  for (const [a, b] of [['o4', 'o2'], ['o2', 'o1']]) if (o.classList.contains(a) && bad()) o.classList.replace(a, b);
  const r = el.getBoundingClientRect();
  const over = [...el.querySelectorAll('*')].some(x => x.getBoundingClientRect().right > r.right + 1);
  return {no: +el.querySelector('.qn').textContent, over, svg: !!el.querySelector('.img svg'), opts};
}"""
NORM = "a => a.map(h => { const d = document.createElement('span'); d.innerHTML = h; return d.innerHTML; })"
WORKERS = 3


def img_path(no: int) -> Path:
    v, n = divmod(no - 1, 10)
    return OUT_IMG / f"v{v + 1:02d}_q{n + 1:02d}.png"


def launch(p):
    try:
        return p.chromium.launch(channel="chrome")
    except Exception:
        return p.chromium.launch()


def render(part: int) -> list[int]:
    """Savollarning uchdan birini chizadi; chetidan chiqib ketganlari qaytadi."""
    bank = json.loads((SRC / "bank.json").read_text(encoding="utf-8"))
    problems = []
    with sync_playwright() as p:
        b = launch(p)
        pg = b.new_page(viewport={"width": W, "height": 900}, device_scale_factor=2)
        pg.goto((SRC / "testlar.html").as_uri(), wait_until="networkidle")
        pg.add_style_tag(content=CSS)
        pg.evaluate("() => document.body.replaceChildren(...document.querySelectorAll('.q'))")
        pg.evaluate("document.fonts.ready.then(() => 1)")
        assert pg.evaluate("[...document.fonts].some(f => f.family.includes('Poppins') && f.status === 'loaded')"), "Poppins yuklanmadi"
        els = pg.query_selector_all(".q")
        assert len(els) == 300
        for q, el in list(zip(bank, els))[part::WORKERS]:
            info = el.evaluate(PREP)
            # rasm, raqam va variantlar javoblar kaliti bilan bir savolniki ekaniga ishonch
            assert info["no"] == q["no"] and info["svg"] == q["rasm"] and info["opts"] == pg.evaluate(NORM, q["opts"]), q["no"]
            if info["over"]:
                problems.append(q["no"])
            el.screenshot(path=img_path(q["no"]))
        b.close()
    return problems


def sheets(bank, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = launch(p)
        pg = b.new_page(viewport={"width": 1880, "height": 1000})
        for k in range(0, 300, 50):
            cells = "".join(
                f'<div style="break-inside:avoid;border:1px solid #ccc;margin-bottom:6px"><b style="color:red">{q["no"]} → {q["ans"]}</b>'
                f'<img style="width:100%;display:block" src="{img_path(q["no"]).as_uri()}"></div>'
                for q in bank[k : k + 50]
            )
            f = out / "sheet.html"
            f.write_text(f'<meta charset="utf-8"><body style="margin:4px;columns:7;column-gap:6px;font:14px sans-serif">{cells}', encoding="utf-8")
            pg.goto(f.as_uri(), wait_until="load")
            pg.screenshot(path=out / f"s{k // 50 + 1}.png", full_page=True)
        b.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet")
    args = ap.parse_args()
    bank = json.loads((SRC / "bank.json").read_text(encoding="utf-8"))
    assert len(bank) == 300
    for i, q in enumerate(bank, 1):
        assert q["no"] == i and len(set(q["opts"])) == 4 and q["ans"] in "abcd", q["no"]
    with ProcessPoolExecutor(WORKERS) as ex:
        problems = sorted(n for r in ex.map(render, range(WORKERS)) for n in r)
    data = [
        {
            "num": v,
            "title": "Aralash test",
            "questions": [
                {"num": n, "image": f"questions/{img_path(10 * (v - 1) + n).name}", "answer": bank[10 * (v - 1) + n - 1]["ans"]}
                for n in range(1, 11)
            ],
        }
        for v in range(1, 31)
    ]
    OUT_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print("300 rasm tayyor | chetidan chiqqan:", problems)
    if args.sheet:
        sheets(bank, Path(args.sheet))


if __name__ == "__main__":
    main()

"""MEZON kitobi PDF'idan 25 bobning test savollarini rasm qilib qirqadi va javoblarni o'qiydi.

Ishlatish:
    python tools/extract_tests.py            # media/questions/*.png + seed/questions.json
    python tools/extract_tests.py --sheet    # tekshirish uchun har bob bo'yicha kontakt-varaq

Kitob tuzilishi (aniqlangan):
  * har bob TOC'da "N-bob. Nomi" ko'rinishida;
  * test 2 sahifada: sarlavhada "N-mashq Test";
  * savol raqami: oq rangli Poppins-Bold ~9.5pt, ko'k doira ichida, ustun chap chetida;
  * variant harflari a-d: ko'k (#2f6db5) Poppins-Bold ~9.5pt;
  * javoblar bobning oxirgi sahifasida: "Test: 1–b, 2–d, ...".
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import pymupdf as fitz

ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT.parent / "MEZON - Final version ready for printing.pdf"
OUT_IMG = ROOT / "media" / "questions"
OUT_JSON = ROOT / "seed" / "questions.json"
ZOOM = 3  # ~216 dpi, telefonda tiniq

OPTION_COLOR = 0x2F6DB5
WHITE = 0xFFFFFF
COLS = [(50, 304), (308, 566)]  # pt: chap va o'ng ustun


def chapters(doc):
    toc = doc.get_toc()
    items = [(t[1], t[2]) for t in toc if re.match(r"\d+-bob", t[1])]
    end = next(t[2] for t in toc if t[1].startswith("Atamalar"))
    out = []
    for i, (title, start) in enumerate(items):
        last = (items[i + 1][1] if i + 1 < len(items) else end) - 1
        num, name = re.match(r"(\d+)-bob\.\s*(.+)", title).groups()
        out.append({"num": int(num), "title": name.strip(), "start": start, "end": last})
    return out


def find_test_page(doc, ch):
    for p in range(ch["start"], ch["end"] + 1):
        t = doc[p - 1].get_text()
        if re.search(r"\bTest\b", t) and "mashq" in t:
            return p
    raise RuntimeError(f"{ch['num']}-bob: test sahifasi topilmadi")


def parse_answers(doc, ch):
    text = doc[ch["end"] - 1].get_text().replace("\n", " ")
    m = re.search(r"Test:?\s*(.+?)\.\s", text)
    pairs = re.findall(r"(\d+)\s*[–-]\s*([abcd])", m.group(1))
    ans = {int(n): a for n, a in pairs}
    if sorted(ans) != list(range(1, 11)):
        raise RuntimeError(f"{ch['num']}-bob: javoblar to'liq emas: {ans}")
    return ans


def spans(page):
    for b in page.get_text("dict")["blocks"]:
        for line in b.get("lines", []):
            for s in line["spans"]:
                yield s


def col_of(x):
    return 0 if x < 306 else 1


def question_boxes(page):
    """Sahifadagi savollar: {raqam: Rect}."""
    nums, opts = [], []
    for s in spans(page):
        t = s["text"].strip()
        x0, y0, x1, y1 = s["bbox"]
        if s["color"] == WHITE and 8.5 < s["size"] < 10.5 and t.isdigit() and 1 <= int(t) <= 10:
            # doiradagi raqam ustunning chap chetida turadi
            if x0 < 80 or 312 < x0 < 340:
                nums.append((int(t), col_of(x0), y0, fitz.Rect(x0, y0, x1, y1)))
        elif s["color"] == OPTION_COLOR and t in "abcd" and len(t) == 1 and 8.5 < s["size"] < 10.5:
            opts.append((col_of(x0), y0, y1))
    boxes = {}
    for n, c, y, badge in nums:
        below = [yy for nn, cc, yy, _ in nums if cc == c and yy > y + 1]
        limit = min(below) if below else page.rect.height - 40
        ys = [y1 for cc, oy0, y1 in opts if cc == c and y < oy0 < limit]
        if not ys:
            raise RuntimeError(f"{n}-savol uchun variantlar topilmadi (sahifa {page.number + 1})")
        x0, x1 = COLS[c]
        r = grow(fitz.Rect(x0, y - 7, x1, max(ys) + 5), page_items(page), limit - 2)
        boxes[n] = (r, badge + (-6, -3, 6, 3))  # doiradagi kitob raqami: ilova o'z raqamini ko'rsatadi
    return boxes


def page_items(page):
    """Sahifadagi matn, kichik chizmalar va rasmlar to'rtburchaklari."""
    if not hasattr(page, "_items"):
        items = [fitz.Rect(s["bbox"]) for s in spans(page) if s["text"].strip()]
        items += [d["rect"] for d in page.get_drawings() if d["rect"].width < 240 and d["rect"].height < 300]
        items += [fitz.Rect(i["bbox"]) for i in page.get_image_info()]
        page._items = [r for r in items if r.get_area() > 4]
    return page._items


def grow(r, items, max_y):
    """Qisman kesilib qolgan elementlarni to'liq sig'dirguncha to'rtburchakni kengaytiradi."""
    for _ in range(5):
        changed = False
        for it in items:
            if it.y1 > max_y or it.x0 < 36 or it.x1 > 580:
                continue
            if it.intersects(r) and not r.contains(it) and (it & r).get_area() > 0.15 * it.get_area():
                r |= it
                changed = True
        if not changed:
            break
    return r + (-2, -2, 2, 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet", action="store_true", help="tekshirish uchun kontakt-varaqlar")
    ap.add_argument("--sheet-dir", default=str(ROOT / "seed" / "sheets"))
    args = ap.parse_args()

    doc = fitz.open(PDF)
    OUT_IMG.mkdir(parents=True, exist_ok=True)
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    result = []
    for ch in chapters(doc):
        tp = find_test_page(doc, ch)
        ans = parse_answers(doc, ch)
        boxes = {}
        for p in (tp, tp + 1):
            for n, (r, badge) in question_boxes(doc[p - 1]).items():
                boxes[n] = (p, r, badge)
        if sorted(boxes) != list(range(1, 11)):
            raise RuntimeError(f"{ch['num']}-bob: savollar {sorted(boxes)}")
        qs = []
        for n in range(1, 11):
            p, r, badge = boxes[n]
            name = f"ch{ch['num']:02d}_q{n:02d}.png"
            pix = doc[p - 1].get_pixmap(matrix=fitz.Matrix(ZOOM, ZOOM), clip=r)
            pix.set_rect(fitz.IRect((badge * ZOOM).round()), (255, 255, 255))  # pixmap sahifa koordinatasida
            pix.save(OUT_IMG / name)
            qs.append({"num": n, "image": f"questions/{name}", "answer": ans[n], "page": p - 1})
        result.append({**ch, "test_page": tp - 1, "questions": qs})
        print(f"{ch['num']:>2}-bob  test s.{tp - 1}  ok", file=sys.stderr)

    OUT_JSON.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{sum(len(c['questions']) for c in result)} ta savol -> {OUT_JSON}", file=sys.stderr)

    if args.sheet:
        make_sheets(result, Path(args.sheet_dir))


def make_sheets(result, out: Path):
    """Har bob uchun 10 savolni bitta varaqqa joylab, ko'z bilan tekshirish uchun."""
    out.mkdir(parents=True, exist_ok=True)
    for ch in result:
        pixes = [fitz.Pixmap(str(OUT_IMG / Path(q["image"]).name)) for q in ch["questions"]]
        w = max(p.width for p in pixes)
        h = sum(p.height + 30 for p in pixes)
        sheet = fitz.open()
        page = sheet.new_page(width=w, height=h)
        y = 0
        for q, pm in zip(ch["questions"], pixes):
            page.insert_text((5, y + 20), f"{q['num']}  javob: {q['answer']}", fontsize=18, color=(1, 0, 0))
            page.insert_image(fitz.Rect(0, y + 28, pm.width, y + 28 + pm.height), pixmap=pm)
            y += pm.height + 30
        page.get_pixmap(matrix=fitz.Matrix(0.35, 0.35)).save(out / f"ch{ch['num']:02d}.png")


if __name__ == "__main__":
    main()

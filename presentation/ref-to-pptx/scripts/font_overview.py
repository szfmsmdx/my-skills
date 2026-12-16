"""Render an anonymous same-text font sheet from documented local desktop faces."""

import argparse
import importlib.util
from hashlib import sha256
import json
from pathlib import Path
import random

from PIL import Image, ImageDraw, ImageFont, ImageOps
import uharfbuzz as hb


def verify_indexed_faces(records, directory, text, include_pack):
    """Old project catalogues cannot reintroduce excluded or unselected index fonts."""
    if any(r.get("reference_only") for r in records):
        raise ValueError("本地参考仅用于对照，不能导入试排。")
    if not any("indexed_face" in r or "scope" in r for r in records):
        return  # Standalone source catalogues for commissioned or prescribed work.
    scripts = Path(__file__).resolve().parents[1] / "skills" / "font-index" / "scripts"

    def local_module(name):
        spec = importlib.util.spec_from_file_location(name, scripts / (name + ".py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    index = local_module("font_index")
    obtain = local_module("obtain")
    data, _ = index.load()
    families = {r["id"]: r for r in data["families"]}
    for record in records:
        if "indexed_face" not in record:
            raise ValueError("索引候选与表外字体不能混入同一批试排。")
        obtain.validate_candidate(families, data, record, directory, text, include_pack)


def collect_faces(records, directory, text, weight):
    groups, excluded, seen_files, outline_groups = {}, [], set(), {}
    for row in records:
        if not all(
            isinstance(row.get(k), str) and row[k].strip() for k in ("source", "license", "file")
        ):
            raise ValueError("Each catalogue row needs its original source, licence and local font file")
        files = [row, *row.get("variants", [])]
        for entry in files:
            if isinstance(entry, str):
                entry = {"file": entry}
            path = (directory / entry["file"]).resolve()
            index = entry.get("face_index", row.get("face_index", 0))
            if (path, index) in seen_files:
                continue
            seen_files.add((path, index))
            font = hb.Face(hb.Blob.from_file_path(str(path)), index)
            family = font.get_name(16) or font.get_name(1) or font.get_name(6)
            if not family or not font.glyph_count:
                raise ValueError(f"Invalid desktop font face at {path.name}, index {index}")
            cmap = font.unicodes
            missing = "".join(dict.fromkeys(c for c in text if not c.isspace() and ord(c) not in cmap))
            if missing:
                excluded.append({"family": family, "file": str(path), "missing": missing})
                continue
            table = font.reference_table("OS/2").data
            declared = int.from_bytes(table[4:6], "big") if len(table) >= 6 else 400
            style = font.get_name(17) or font.get_name(2) or ""
            # Some older Bold faces (e.g. Fandol) carry a Regular OS/2 weight.
            head = font.reference_table("head").data
            bold_bit = len(head) >= 46 and int.from_bytes(head[44:46], "big") & 1
            actual = 700 if declared == 400 and (bold_bit or "bold" in style.casefold()) else declared
            axes = {}
            for axis in font.axis_infos:
                value = axis.default_value
                if axis.tag == "wght":
                    value = min(axis.max_value, max(axis.min_value, weight))
                    actual = value
                axes[axis.tag] = value
            group = (row.get("outline_lineage") or family).casefold()
            table_tag = next((tag for tag in ("glyf", "CFF ", "CFF2") if tag in font.table_tags), None)
            if table_tag:
                shape_hash = sha256(font.reference_table(table_tag).data).digest()
                group = outline_groups.setdefault(shape_hash, group)
            face = {
                "family": family,
                "style": style,
                "source": row["source"],
                "license": row["license"],
                "file": str(path),
                "face_index": index,
                "weight": actual,
                "declared_weight": declared,
                "lineage": group,
            }
            if axes:
                face["axes"] = axes
            if group not in groups or abs(actual - weight) < abs(groups[group]["weight"] - weight):
                groups[group] = face
    return list(groups.values()), excluded


def glyph_mask(face, text, height):
    font = ImageFont.truetype(face["file"], height * 3, index=face["face_index"])
    if face.get("axes"):
        font.set_variation_by_axes(list(face["axes"].values()))
    box = font.getbbox(text)
    image = Image.new("L", (max(box[2] - box[0], 1), max(box[3] - box[1], 1)))
    ImageDraw.Draw(image).text((-box[0], -box[1]), text, fill=255, font=font)
    ink = image.getbbox()
    if ink is None:
        raise ValueError(f"No visible ink for {face['family']} on the reference text")
    image = image.crop(ink)
    return image.resize(
        (max(1, round(image.width * height / image.height)), height), Image.Resampling.LANCZOS
    )


def build_catalogue_board(
    catalog,
    reference,
    reference_text,
    slide_text,
    output,
    *,
    weight=400,
    ink_height=34,
    columns=3,
    foreground="#282421",
    background="#f6f2eb",
    include_pack=False,
):
    if not reference_text.strip() or not slide_text.strip():
        raise ValueError("Supply both the reference's exact wording and the intended slide text")
    raw = json.loads(catalog.read_text(encoding="utf-8-sig"))
    records = raw["candidates"] if isinstance(raw, dict) else raw
    verify_indexed_faces(records, catalog.parent, reference_text + slide_text, include_pack)
    faces, excluded = collect_faces(records, catalog.parent, reference_text + slide_text, weight)
    if not faces:
        raise ValueError(
            f"No eligible face covers both samples; {len(excluded)} file(s) failed coverage"
        )
    original = Image.open(reference).convert("RGB")
    seed = sha256(reference.read_bytes() + reference_text.encode("utf8")).hexdigest()
    faces.sort(key=lambda f: (f["lineage"], f["family"]))
    random.Random(seed).shuffle(faces)
    masks = [glyph_mask(f, reference_text, ink_height) for f in faces]
    label_font = ImageFont.load_default()
    cell_w = max(173, max(m.width for m in masks) + 24)
    ncol = min(columns, len(faces))
    width = cell_w * ncol + 30
    original.thumbnail((width - 36, 95))
    head = original.height + 35
    cell_h = ink_height + 45
    rows = (len(faces) + ncol - 1) // ncol
    board = Image.new("RGB", (width, head + rows * cell_h + 12), "#faf8f3")
    board.paste(original, (15, 12))
    draw = ImageDraw.Draw(board)
    evidence = {}
    for ix, (face, mask) in enumerate(zip(faces, masks)):
        code = f"F{ix+1:03d}"
        x = 15 + (ix % ncol) * cell_w
        y = head + (ix // ncol) * cell_h
        draw.text((x + 4, y), code, font=label_font, fill="#514a42")
        draw.rectangle((x, y + 18, x + cell_w - 6, y + cell_h - 5), fill=background)
        tile = ImageOps.colorize(mask, black=background, white=foreground)
        board.paste(tile, (x + 7, y + 23))
        evidence[code] = face
    output.mkdir(parents=True, exist_ok=True)
    written = [output / "anonymous.png", output / "private-key.json"]
    if any(p.exists() for p in written):
        raise ValueError("Choose a new output directory for this screening round")
    board.save(written[0])
    receipt = {
        "catalog_sha256": sha256(catalog.read_bytes()).hexdigest(),
        "board_sha256": sha256(written[0].read_bytes()).hexdigest(),
        "reference_sha256": sha256(reference.read_bytes()).hexdigest(),
        "reference_text": reference_text,
        "slide_text": slide_text,
        "requested_weight": weight,
        "faces": evidence,
        "excluded": excluded,
    }
    written[1].write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("catalog", "reference", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--reference-text", required=True)
    parser.add_argument("--slide-text", required=True)
    parser.add_argument("--weight", type=int, default=400)
    parser.add_argument("--ink-height", type=int, choices=range(12, 121), metavar="12..120", default=34)
    parser.add_argument("--columns", type=int, choices=range(1, 7), default=3)
    parser.add_argument("--include-pack", action="store_true", help="仅在用户本轮主动选择组合包扩展表时使用")
    parser.add_argument("--foreground", default="#282421")
    parser.add_argument("--background", default="#f6f2eb")
    args = parser.parse_args()
    try:
        receipt = build_catalogue_board(
            args.catalog,
            args.reference,
            args.reference_text,
            args.slide_text,
            args.out,
            weight=args.weight,
            ink_height=args.ink_height,
            columns=args.columns,
            foreground=args.foreground,
            background=args.background,
            include_pack=args.include_pack,
        )
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, str(exc) + "\n")
    print(
        f"Rendered {len(receipt['faces'])} independent catalogue entries; private key beside the board."
    )


if __name__ == "__main__":
    main()

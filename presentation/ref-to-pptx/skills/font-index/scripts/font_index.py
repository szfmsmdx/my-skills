"""Browse real raster specimens and screen sample-edition cmap data without using the network."""
import argparse
import base64
import hashlib
import json
import random
import sys
import zlib
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "assets"
SUPPLY = {"official": "官方单款", "publisher": "扩展 · 自取核对"}
# Review every source, version and permission change before updating this digest.
CATALOG_SHA256 = "c5e1e840bf1a25e682ca9cfbbcd99af8918153e14c655c6ced6c9c645200e451"


def asset(name):
    value = (ASSETS / (name + ".js")).read_text(encoding="utf8")
    if name == "catalog" and hashlib.sha256(value.encode("utf8")).hexdigest() != CATALOG_SHA256:
        raise ValueError("字体索引记录有变化，请先复核来源和许可。")
    return json.loads(value.split("=", 1)[1].rstrip(";\r\n"))


def coverage_maps():
    data = memoryview(zlib.decompress(base64.b64decode(asset("coverage"), validate=True)))
    maps = []
    while data:
        n = int.from_bytes(data[:4], "little")
        if n < 1 or n + 4 > len(data):
            raise ValueError("Invalid coverage map")
        maps.append(data[4:4 + n])
        data = data[n + 4:]
    return maps


def missing(bits, text):
    def absent(c):
        u = ord(c)
        return u // 8 >= len(bits) or not bits[u // 8] & (1 << (u % 8))
    return "".join(c for c in dict.fromkeys(text) if not c.isspace() and absent(c))


def distance(face, weight):
    lo, hi = face.get("axis", [face["weight"]] * 2)
    return max(lo - weight, 0, weight - hi)


def face_at(family, maps, text, weight, *, italic=None, supply=None, require_all=True, fixed=None):
    choices = []
    for face in family["faces"]:
        if fixed and fixed != face["id"]:
            continue
        if italic is not None and bool(face.get("italic")) != italic:
            continue
        if supply and face["mode"] not in supply:
            continue
        absent = missing(maps[face["coverage"]], text)
        if require_all and absent:
            continue
        score = (len(absent), bool(face.get("italic")), distance(face, weight),
                 "extended" in face["style"].lower(), face["style"] != "Regular", face["idx"])
        choices.append((score, face, absent))
    if not choices:
        return None
    _, face, absent = min(choices, key=lambda item: item[0])
    if "axis" in face:
        lo, hi = face["axis"]
        face = dict(face, default_weight=face["weight"], default_style=face["style"],
                    weight=min(max(weight, lo), hi), style="Variable")
    sample = min(family["samples"], key=lambda item: (
        item["face"] != face["id"], abs(item["weight"] - weight)))
    return face, sample, absent


def load():
    data = asset("catalog")
    if data["version"] != 1:
        raise ValueError("Unsupported font index format")
    for family in data["families"]:
        for face in family["faces"]:
            if "link" in face:
                face["mode"] = data["links"][face["link"]]["mode"]
            elif family.get("page") and family["supply"] == "publisher" and family.get("rights", {}).get("terms"):
                face["mode"] = "publisher"
            else:
                raise ValueError("Unreviewed font source")
    return data, coverage_maps()


def detail(data, family, choice):
    face, sample, absent = choice
    entry = {k: v for k, v in family.items() if k not in ("samples", "faces")}
    entry.update(face=face, sample=sample, missing=absent,
                 supply=face["mode"],
                 specimen_is_selected_face=face["id"] == sample["face"] and face["weight"] == sample["weight"])
    if "link" in face:
        entry["download"] = data["links"][face["link"]]
    return entry


def get_family(data, ident, *, include_pack=False):
    exact = [r for r in data["families"] if ident.lower() == r["id"].lower()]
    matches = exact or [r for r in data["families"] if ident.casefold() in (
        r["name"].casefold(), r["family"].casefold())]
    if len(matches) != 1:
        raise ValueError(f"Use find and specify a unique ID for {ident!r} ({len(matches)} matches)")
    if not include_pack and matches[0]["supply"] != "official":
        raise ValueError("该字体仅在组合包扩展表中。用户主动选择扩展后才可加 --include-pack。")
    return matches[0]


def query(data, maps, args):
    langs = {"zh": {"SC", "TC"}, "all": None}.get(args.lang, {args.lang.upper()})
    def tokens(s):
        return {x.strip() for x in s.replace("，", ",").split(",") if x.strip()} or None
    cats = tokens(args.category)
    supplies = tokens(args.supply)
    if cats and (unknown := cats - {r["category"] for r in data["families"]}):
        raise ValueError("Unknown categories: " + ", ".join(sorted(unknown)) + ". See stats.")
    if supplies and supplies - SUPPLY.keys():
        raise ValueError("Use official or publisher")
    if not getattr(args, "include_pack", False):
        if supplies and supplies - {"official"}:
            raise ValueError("默认仅选官方单款。用户明确选择组合包扩展表后，才可加 --include-pack。")
        supplies = {"official"}
    text = "".join(dict.fromkeys(args.reference_text + args.text))
    hits, rejected = [], []
    for f in data["families"]:
        if langs and f["lang"] not in langs or cats and f["category"] not in cats:
            continue
        if args.name and args.name.casefold() not in " ".join((f["id"], f["name"], f["family"])).casefold():
            continue
        c = face_at(f, maps, text, args.weight, italic=args.italic, supply=supplies, require_all=False)
        if not c:
            continue
        face, sample, absent = c
        if not args.min_ink <= sample["ink"] <= args.max_ink:
            continue
        if not args.min_width <= sample["ratio"] <= args.max_width:
            continue
        if absent:
            rejected.append({"id": f["id"], "missing": absent})
            if not args.include_missing:
                continue
        hits.append(detail(data, f, c))
    # Weight selects the closest face *within* a family. Index order, download
    # convenience and the default 400 weight must not rank unrelated families.
    seed = args.seed or hashlib.sha256(json.dumps([
        args.reference_text, args.text, sorted(cats or []), args.lang, args.weight,
        args.italic, getattr(args, "direction", ""), args.min_ink, args.max_ink,
        args.min_width, args.max_width
    ], ensure_ascii=False).encode()).hexdigest()
    return discovery_order(hits, seed), rejected, seed


def discovery_order(hits, seed):
    """Distribute each category proportionally, delaying aliases without dropping them."""
    rng = random.Random(seed)
    ordered = []
    for missing in (False, True):
        batch = sorted((h for h in hits if bool(h["missing"]) == missing), key=lambda h: h["id"])
        rng.shuffle(batch)
        seen, deferred, buckets = set(), [], {}
        for row in batch:
            face = row["face"]
            keys = {("face", face["fingerprint"], face["idx"])}
            if row.get("lineage"):
                keys.add(("lineage", row["lineage"]))
            if keys & seen:
                deferred.append(row)
                continue
            seen.update(keys)
            buckets.setdefault(row["category"], []).append(row)
        # One uniformly jittered position per stratum. A 3-family category no
        # longer gets as many first-page slots as a 30-family category.
        positions = [((i + rng.random()) / len(group), row)
                     for group in buckets.values() for i, row in enumerate(group)]
        ordered.extend(row for _, row in sorted(positions, key=lambda item: item[0]))
        ordered.extend(deferred)
    return ordered


def sheet(data, rows, offset, columns):
    from PIL import Image, ImageDraw, ImageFont
    from functools import lru_cache
    w, h, across, down = data["tile"]
    @lru_cache(maxsize=3)
    def plate(i):
        with Image.open(ASSETS / f"plate-{i:02d}.webp") as source:
            return source.convert("L")
    columns = min(columns, len(rows))
    cw, ch = w + 24, h + 45
    board = Image.new("L", (columns*cw + 24, ((len(rows)+columns-1)//columns)*ch+24), 255)
    draw = ImageDraw.Draw(board)
    font = ImageFont.load_default(size=19)
    small = ImageFont.load_default(size=15)
    for i, row in enumerate(rows):
        x, y = 24 + (i % columns) * cw, 18 + (i // columns) * ch
        sample = row["sample"]
        cell = sample["cell"]
        x0, y0 = cell % across * w, (cell // across % down) * h
        tile = plate(cell // (across * down)).crop((x0, y0, x0+w, y0+h))
        draw.line((x, y, x+w-1, y), fill=209, width=1)
        draw.text((x+4, y+6), f"S{offset+i+1:04d}", font=font, fill=84)
        flag = "*" if not row["specimen_is_selected_face"] else ""
        if row["missing"]:
            flag += " !"
        draw.text((x+w-86, y+9), f"w{sample['weight']} {flag}", font=small, fill=100)
        board.paste(tile, (x, y+30))
    return board


def local_reference(path, text, index, authorized):
    """Inspect one user-selected reference in memory. No enrollment or font installation."""
    if not authorized:
        raise ValueError("请确认有权预览后再用 --authorized-reference，或提供有权分享的字样截图。")
    from obtain import MAX_SIZE
    import uharfbuzz as hb
    if not path.is_file() or path.suffix.lower() not in (".otf", ".ttf", ".ttc") or path.stat().st_size > MAX_SIZE:
        raise ValueError("请选择一个 96 MB 内的 TTF、OTF 或 TTC 字体文件。")
    raw = path.read_bytes()
    if raw[:4] not in (b"\x00\x01\x00\x00", b"OTTO", b"ttcf", b"true"):
        raise ValueError("Invalid desktop font")
    blob = hb.Blob(raw)
    if index < 0 or index >= hb.Face(blob).count:
        raise ValueError("Invalid face index")
    face = hb.Face(blob, index)
    if not face.glyph_count:
        raise ValueError("Invalid reference font")
    font = hb.Font(face)
    absent = "".join(c for c in dict.fromkeys(text) if not c.isspace() and not font.get_nominal_glyph(ord(c)))
    return dict(reference_only=True, family=face.get_name(16) or face.get_name(1),
                style=face.get_name(17) or face.get_name(2), face_index=index, missing=absent,
                note="只供本地对照。未加入候选、安装或上传，不能凭此判断商用、嵌入或分发许可。")


def browse(data, maps, args):
    if args.include_pack:
        print("组合包扩展表已开启。额外字族需自行取得并逐款核对实际文件和许可。"
              + data["review"]["pack"], file=sys.stderr)
    hits, rejected, seed = query(data, maps, args)
    if getattr(args, "all_pages", False):
        if args.page != 1:
            raise ValueError("Use --all-pages without --page")
        if not hits:
            raise ValueError(f"No matches. Families missing characters: {len(rejected)}")
        pages = (len(hits)+args.limit-1)//args.limit
        for page in range(1, pages + 1):
            if any((args.out / name).exists() for name in (f"map-{page:03d}.json", f"samples-{page:03d}.png")):
                raise ValueError("Use a fresh directory for a complete review")
        for page in range(1, pages + 1):
            write_results(hits, rejected, seed, data, argparse.Namespace(**{**vars(args), "page": page}))
        return
    write_results(hits, rejected, seed, data, args)


def write_results(hits, rejected, seed, data, args):
    start = (args.page-1)*args.limit
    some = hits[start:start+args.limit]
    summary = dict(matches=len(hits), missing_families=len(rejected),
                   page=args.page if hits else 0, pages=(len(hits)+args.limit-1)//args.limit)
    if hits and not some:
        raise ValueError(f"Only {summary['pages']} pages available")
    if args.action == "find":
        if args.json:
            print(json.dumps(dict(summary, results=some), ensure_ascii=False, indent=2))
        else:
            note="including" if args.include_missing else "excluded"
            print(f"{len(hits)} matches | {note} {len(rejected)} with missing characters | "
                  f"page {summary['page']}/{summary['pages']}")
            for r in some:
                print(r["id"], r["lang"], r["category"], r["name"], r["face"]["style"],
                      r["face"]["weight"], SUPPLY[r["supply"]], "缺 "+r["missing"] if r["missing"] else "")
        return
    if not some:
        raise ValueError(f"No rows on this page. Matches: {len(hits)}, with missing characters: {len(rejected)}")
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    key = out / f"map-{args.page:03d}.json"
    plate = out / f"samples-{args.page:03d}.png"
    if key.exists() or plate.exists():
        raise ValueError("Use a fresh output path or the next page")
    board = sheet(data, some, start, args.columns)
    with plate.open("xb") as stream:
        board.save(stream, format="PNG")
    settings = {k: v for k, v in vars(args).items() if k != "out"}
    report = dict(summary, phase="specimens", settings=settings, seed=seed,
                  board_sha256=hashlib.sha256(plate.read_bytes()).hexdigest(),
                  ordered_ids=[r["id"] for r in hits], missing=rejected,
                  excluded=[] if args.include_missing else rejected,
                  codes={f"S{start+i+1:04d}": r for i, r in enumerate(some)})
    with key.open("x", encoding="utf8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    print(f"{len(hits)} matches, {len(some)} shown, page {args.page}/{summary['pages']}. "
          f"Specimens only. * sibling face, ! missing. {plate} | {key}")


def common(p):
    p.add_argument("--weight", type=int, default=400)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--italic", action="store_true", default=None, help="Italics only")
    g.add_argument("--upright", action="store_false", dest="italic", default=None)
    p.add_argument("--reference-text", default="", help="Exact reference text, used locally")
    p.add_argument("--text", default="", help="Actual new text, used locally")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="action", required=True)
    cmd.add_parser("stats")
    ref = cmd.add_parser("local-reference", help="Check an authorized local reference only, without adding a candidate")
    ref.add_argument("--file", type=Path, required=True)
    ref.add_argument("--text", default="")
    ref.add_argument("--index", type=int, default=0)
    ref.add_argument("--authorized-reference", action="store_true")
    pack_help = "用户自愿选择组合包扩展表时启用，不下载整包"
    join = cmd.add_parser("merge", help="Combine verified local finalist batches, checking coverage again")
    join.add_argument("catalogs", nargs="+", type=Path)
    join.add_argument("--out", type=Path, required=True)
    join.add_argument("--text", required=True)
    join.add_argument("--reference-text", default="")
    join.add_argument("--include-pack", action="store_true", help=pack_help)
    for action in ("find", "board", "show", "get"):
        p = cmd.add_parser(action)
        common(p)
        p.add_argument("--include-pack", action="store_true", help=pack_help)
        if action in ("find", "board"):
            p.add_argument("--lang", choices=["zh","sc","tc","en","jp","all"], default="all")
            p.add_argument("--name", default="")
            p.add_argument("--category", default="", help="Comma-separated categories, see stats")
            p.add_argument("--supply", default="", help="Comma-separated official,publisher")
            p.add_argument("--direction", default="", help="Record role and observed glyph features for this review, not a score")
            p.add_argument("--include-missing", action="store_true")
            p.add_argument("--min-ink", type=float, default=0)
            p.add_argument("--max-ink", type=float, default=100)
            p.add_argument("--min-width", type=float, default=0)
            p.add_argument("--max-width", type=float, default=20)
            p.add_argument("--seed", default="")
            p.add_argument("--page", type=int, default=1)
            p.add_argument("--limit", type=int, default=16)
            if action == "board":
                p.add_argument("--columns", type=int, choices=range(1,5), default=2)
                p.add_argument("--all-pages", action="store_true", help="Render every matched family as numbered blind sheets")
                p.add_argument("--out", type=Path, required=True)
            else:
                p.add_argument("--json",action="store_true")
        elif action == "show":
            p.add_argument("id")
            p.add_argument("--all-faces",action="store_true")
        else:
            p.add_argument("ids",nargs="+")
            p.add_argument("--from-board", type=Path, metavar="MAP", help="Resolve S codes from a private map-NNN.json")
            p.add_argument("--out",type=Path, required=True)
            p.add_argument("--face", help="Specific face ID for a single family")
            p.add_argument("--cache",type=Path)
            p.add_argument("--fetch",action="store_true",help="Allow on-demand network retrieval")
            p.add_argument("--file",type=Path,help="User-supplied desktop file for one family")
            p.add_argument("--license", help="Verified license for one user-supplied local file")
            p.add_argument("--source", help="Verified source for a user-supplied file")
            p.add_argument("--confirmed-use", action="store_true",
                           help="仅在已核实当前扩展文件的版本、许可及本次用途后使用")
    args = parser.parse_args()
    try:
        if not (1 <= getattr(args, "weight", 400) <= 1000 and 1 <= getattr(args,"limit",1) <= 100
                and getattr(args,"page",1) > 0):
            raise ValueError("Expected weight 1..1000, limit 1..100 and page >= 1")
        if args.action == "local-reference":
            print(json.dumps(local_reference(args.file, args.text, args.index, args.authorized_reference),
                             ensure_ascii=False, indent=2))
            return
        data, maps = load()
        if args.action == "stats":
            from collections import Counter
            families = data["families"]
            single = [f for f in families if f["supply"] == "official"]
            def stats(rows):
                return {"families":len(rows), "faces":sum(len(f["faces"]) for f in rows),
                        "language":Counter(f["lang"] for f in rows)}
            print(json.dumps({"tables":{"single":stats(single), "extended":stats(families)},
               "families":len(families),
               "samples":sum(len(f["samples"]) for f in families),
               "faces":sum(len(f["faces"]) for f in families),
               "language": Counter(f["lang"] for f in families),
               "review": data["review"],
               "category": Counter(f["category"] for f in families),
               "sources": Counter(f["supply"] for f in families)},ensure_ascii=False,indent=2))
        elif args.action == "merge":
            from obtain import merge
            merge(data, args)
        elif args.action in ("find","board"):
            browse(data, maps, args)
        elif args.action == "show":
            f = get_family(data, args.id, include_pack=args.include_pack)
            c = face_at(f, maps, args.reference_text+args.text, args.weight,
                        italic=args.italic, require_all=False)
            if not c:
                raise ValueError("No matching style")
            row = detail(data,f,c)
            if row["supply"] != "official":
                row["requires_self_supply"] = True
                row["pack_if_needed"] = data["review"]["pack"]
            if args.all_faces:
                row["faces"]=f["faces"]
            print(json.dumps(row, ensure_ascii=False, indent=2))
        else:
            from obtain import collect
            collect(data, maps, args, get_family, face_at, detail)
    except (ValueError, KeyError, OSError, ImportError) as exc:
        parser.exit(1, str(exc)+"\n")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf8")
    main()

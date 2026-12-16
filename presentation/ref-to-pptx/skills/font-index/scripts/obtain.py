"""Materialize explicit finalists. No OS installation, web search, archives, or implicit downloads."""
import hashlib
import http.client
import json
import os
import re
import time
import urllib.error
import urllib.request
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

MAX_SIZE = 96_000_000
RELEASES = frozenset({
    "Hansha2011/NanoByongGyeHei",
    "Hansha2011/NanoMyongWenFangSong",
    "Hansha2011/NanoQyoanDaSong",
    "LingDong-/qiji-font",
    "Warren2060/ChillZhuoKai",
    "chilingg/YufanDanQingSong",
    "chilingg/YufanLixing",
    "chilingg/yufanxiliu",
    "chilingg/yufanzhensu",
})
TRUSTED = frozenset({
    "NightFurySL2001/WD-XL-font",
    "Partyb0ssishere/cef-fonts-cjk",
    "Steve-Yuu/YShi-Written",
    "Warren2060/ChillCalligraphy",
    "Warren2060/ChillKSans",
    "bytedance/fonts",
    "raphaelbastide/steps-mono",
    "Hulenkius/sotyr",
    "Miiiller/Xiangcui-Chaoxisong",
    "Miiiller/Xiangcui-Dengcusong",
    "Miiiller/Xiangcui-Duanzhuangsongti",
    "Miiiller/Xiangcui-Jixuesong",
    "Miiiller/Xiangcui-Kesong",
    "Miiiller/Xiangcui-Wave-Sans",
    "RosaWagner/Borel",
    "Skr-ZERO/Xuandong-Kaishu",
    "adobe-fonts/source-han-sans",
    "adobe-fonts/source-han-serif",
    "crozynski/comicneue",
    "ctrlcctrlv/chomsky",
    "ggbotnet/fonts-cc0",
    "githubnext/monaspace",
    "google/fonts",
    "howlingFounts/ShatteredDisplay",
    "howlingFounts/ShatteredGrotesque",
    "jasonhandwriting/JasonHandwriting",
    "jaywcjlove/pinyin-font",
    "jeffreyxuan/toneoz-font-pinyin-wenkai",
    "jeffreyxuan/toneoz-font-tsuipita",
    "lxgw/LxgwWenKai",
    "lxgw/SlabMod",
    "theleagueof/blackout",
    "theleagueof/chunk",
    "theleagueof/fanwood",
    "theleagueof/junction",
    "theleagueof/knewave",
    "theleagueof/ostrich-sans",
    "theleagueof/prociono",
    "velvetyne/Format_1452",
    "velvetyne/Trickster",
    "velvetyne/Typefesse",
})
# Update this digest only after reviewing the new publisher, revision, license and file hashes.
SOURCE_PIN = "e4493d2710dd1ec167face6d5211b108cf47b870d385802c8ef6e0f7988bbf7a"

def source_key(link):
    return tuple(link.get(k) for k in ("url", "hash", "size", "source", "license", "terms"))


@lru_cache(maxsize=1)
def approved_sources():
    path = Path(__file__).resolve().parent.parent / "assets" / "catalog.js"
    catalog = json.loads(path.read_text("utf8").split("=", 1)[1].rstrip(";\r\n"))
    rows = frozenset(source_key(link) for link in catalog["links"] if link["mode"] == "official")
    if digest(json.dumps(sorted(rows),separators=(",", ":")).encode()) != SOURCE_PIN:
        raise ValueError("Publisher records changed. Restore the reviewed font index.")
    return rows


def approved(link):
    return bool(link and link.get("mode") == "official" and source_key(link) in approved_sources())


def source_hint(entry):
    return (entry.get("download") or {}).get("source") or entry["page"]


class AssetRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlparse(newurl)
        if (urlparse(req.full_url).netloc != "github.com" or target.scheme != "https"
                or target.netloc != "release-assets.githubusercontent.com"):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def verify(raw, link):
    if len(raw) != link["size"] or len(raw) > MAX_SIZE:
        raise ValueError("Unexpected font size")
    if raw[:4] not in (b"\x00\x01\x00\x00", b"OTTO", b"ttcf", b"true"):
        raise ValueError("Not a desktop font")
    method, expected = link["hash"].split(":",1)
    if method == "sha256":
        actual = digest(raw)
    elif method == "git":
        actual = hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()
    else:
        raise ValueError("Unknown checksum")
    if actual != expected:
        raise ValueError("Font integrity check failed. Refresh the source or provide a verified local file.")


def fetch(link):
    if not approved(link):
        raise ValueError("Only reviewed official files may be fetched")
    url = urlparse(link["url"])
    fields = url.path.strip("/").split("/")
    repo="/".join(fields[:2])
    pinned = (url.netloc=="raw.githubusercontent.com" and len(fields)>=4 and repo in TRUSTED
              and re.fullmatch("[0-9a-f]{40}",fields[2]))
    release = (url.netloc=="github.com" and repo in RELEASES and len(fields)==6
               and fields[2:4]==["releases","download"] and link["hash"].startswith("sha256:"))
    if (url.scheme != "https" or not (pinned or release)
        or url.query or url.fragment or not 0 < link["size"] <= MAX_SIZE or ".." in fields
        or Path(fields[-1]).suffix.lower() not in (".otf",".ttf",".ttc")):
        raise ValueError("Expected a pinned desktop font from a listed source")
    opener = urllib.request.build_opener(AssetRedirect())
    for attempt in range(3):
        try:
            with opener.open(link["url"],timeout=22) as reply:
                data = reply.read(link["size"]+1)
            verify(data,link)
            return data
        except urllib.error.HTTPError as exc:
            if exc.code not in {408,500,502,503,504} or attempt==2:
                raise
        except (TimeoutError,ConnectionError,urllib.error.URLError,http.client.IncompleteRead):
            if attempt==2:
                raise
        time.sleep(2**attempt)


def canonical(name):
    return "".join(c for c in name.casefold() if c.isalnum())


def inspect(raw, entry, text, weight):
    import uharfbuzz as hb
    blob = hb.Blob(raw)
    original = entry["face"]
    same = digest(raw) == original["fingerprint"]
    idx = original["idx"] if same else 0
    if not same and (hb.Face(blob).count != 1 or raw[:4] == b"ttcf"):
        raise ValueError("Use the indexed edition for font collections")
    face = hb.Face(blob, idx)
    if not face.glyph_count or idx >= face.count:
        raise ValueError("No valid font face at this index")
    family = face.get_name(16) or face.get_name(1) or face.get_name(6)
    if not family:
        raise ValueError("Invalid family name")
    names = {canonical(x) for x in (entry["family"],entry["name"],original.get("family","")) if x}
    actual_names = {canonical(s) for lang in ("en","zh-cn","zh-tw") for key in (1,16)
                    if (s := face.get_name(key,lang))}
    if not same and not names.intersection(actual_names | {canonical(family)}):
        raise ValueError(f"Unexpected font family {family!r}. Review the source.")
    os2 = face.reference_table("OS/2").data
    declared = int.from_bytes(os2[4:6],"big") or 400
    style = face.get_name(17) or face.get_name(2) or "Regular"
    bold = int.from_bytes(face.reference_table("head").data[44:46],"big") & 1
    if declared == 400 and ("bold" in style.lower() or bold):
        declared = 700
    axis = next((a for a in face.axis_infos if a.tag=="wght"),None)
    applied = min(max(weight,axis.min_value),axis.max_value) if axis else declared
    if not same:
        italic = bool(int.from_bytes(os2[62:64],"big") & 1 or re.search("italic|oblique",style,re.I))
        if italic != bool(original.get("italic")):
            raise ValueError("Requested and received different slants")
        if abs(applied-original["weight"])>120 and not axis:
            raise ValueError("Font weight differs. Specify --weight or --face for the file.")
    font=hb.Font(face)
    if axis:
        font.set_variations({"wght":applied})
    missing=[]
    for char in dict.fromkeys(text):
        if char.isspace():
            continue
        gid=font.get_nominal_glyph(ord(char))
        if not gid:
            missing.append(char)
    if missing:
        raise ValueError("Actual file lacks " + "".join(missing))
    return {"family":family,"style":style,"face_index":idx,"weight":applied,
            "edition_matches_sample":same,"sha256":digest(raw)}


def cache_file(cache,link):
    return cache / (link["hash"].replace(":","-")+Path(urlparse(link["url"]).path).suffix.lower())


def check_edition(entry, raw, source, license_name, *, include_pack=False, confirmed=False):
    link = entry.get("download")
    if entry["supply"] == "official":
        if not approved(link) or (source, license_name) != (link["source"], link["license"]):
            raise ValueError("单款来源或许可与已核记录不符。")
        verify(raw, link)
        return link["terms"]
    if entry["supply"] != "publisher" or not include_pack:
        raise ValueError("请先选择组合包扩展表 --include-pack。")
    rights = entry["rights"]
    if not confirmed:
        raise ValueError("请逐款核对实际文件、作者许可和本次用途后才使用 --confirmed-use。")
    if not source or source not in (entry["page"], rights.get("single"), entry["pack"]):
        raise ValueError("来源与本字族记录不符，不能凭同名文件判断授权。")
    if license_name != rights["license"]:
        raise ValueError("许可与作者记录不符。请复核版本和使用范围。")
    if digest(raw) != entry["face"]["fingerprint"]:
        raise ValueError("文件指纹与已核样张不符，请先另核该版本。")
    return rights["terms"]


def resolve(entry,args,cache):
    link = entry.get("download")
    if args.file:
        path = args.file.resolve(strict=True)
        if path.stat().st_size > MAX_SIZE or path.suffix.lower() not in (".ttf",".ttc",".otf"):
            raise ValueError("Supply a TTF, OTF or TTC desktop font up to 96 MB")
        raw = path.read_bytes()
        license_ = args.license or (link or {}).get("license")
        source = args.source or (link or {}).get("source")
        terms = check_edition(entry, raw, source, license_, include_pack=args.include_pack,
                              confirmed=args.confirmed_use)
        how="local"
    else:
        if not approved(link):
            raise ValueError("No verified single file. " + source_hint(entry))
        license_=link["license"]
        terms=link["terms"]
        source=link["source"]
        path=cache_file(cache,link)
        if path.exists():
            if path.stat().st_size != link["size"]:
                raise ValueError("Cache size mismatch. Use a fresh cache directory.")
            raw=path.read_bytes()
            verify(raw,link)
            how="cache"
        elif args.fetch:
            raw=fetch(link)
            how="download"
        else:
            raise ValueError("Offline. Use --file or explicitly enable --fetch for the chosen ID.")
    result=inspect(raw, entry, args.reference_text+args.text, args.weight)
    if how=="download":
        cache.mkdir(parents=True,exist_ok=True)
        # The completed, verified file is never allowed to overwrite an existing cache entry.
        with path.open("xb") as stream:
            stream.write(raw)
    try:
        relative=Path(os.path.relpath(path,args.out)).as_posix()
    except ValueError:
        relative=path.as_posix()
    return dict(result, id=entry["id"],file=relative,source=source,license=license_,
                terms=terms, scope="single" if link else "extended", use_confirmed=not link and args.confirmed_use,
                outline_lineage=entry.get("lineage",entry["family"]),obtained=how,
                indexed_face=entry["face"]["id"],sample_weight=entry["sample"]["weight"])


def validate_candidate(families, data, row, directory, text, include_pack):
    """Recheck index membership, actual file, declared use and edition before rendering."""
    if row.get("variants") or row.get("reference_only"):
        raise ValueError("请按具体字面逐款核对，不能导入附加字体或参考记录。")
    family = families.get(row["id"])
    if not family:
        raise ValueError("该字体已移出可选范围，请重新选字。")
    if family["supply"] != "official" and not include_pack:
        raise ValueError("合并扩展表字体须明确使用 --include-pack。")
    path=(directory / row["file"]).resolve(strict=True)
    if not row["source"] or not row["license"] or path.stat().st_size > MAX_SIZE:
        raise ValueError("Unverified entry")
    raw=path.read_bytes()
    if digest(raw)!=row["sha256"]:
        raise ValueError(f"Changed file for {row['id']}")
    face=next((x for x in family["faces"] if x["id"]==row["indexed_face"]),None)
    if face is None:
        raise ValueError("Unknown face")
    link = data["links"][face["link"]] if "link" in face else None
    entry = dict(family, face=face, download=link, pack=data["review"]["pack"])
    terms = check_edition(entry, raw, row["source"], row["license"], include_pack=include_pack,
                          confirmed=row.get("use_confirmed") is True)
    if row.get("terms") != terms:
        raise ValueError("许可依据不符，请重新核对。")
    verified=inspect(raw,dict(family,face=face),text,row["weight"])
    if verified["face_index"]!=row["face_index"]:
        raise ValueError("Wrong face index")
    return path, verified


def merge(data,args):
    families={r["id"]:r for r in data["families"]}
    target=args.out / "catalog.json"
    if not args.text.strip() or target.exists():
        raise ValueError("Provide actual text and a fresh output directory")
    rows={}
    for catalog in args.catalogs:
        for row in json.loads(catalog.read_text("utf-8-sig"))["candidates"]:
            path, verified = validate_candidate(families, data, row, catalog.parent,
                                                args.reference_text+args.text, args.include_pack)
            try:
                row["file"]=Path(os.path.relpath(path,args.out)).as_posix()
            except ValueError:
                row["file"]=path.as_posix()
            rows[row["sha256"],row["face_index"]]=dict(row,**verified)
    if not rows:
        raise ValueError("No finalists")
    args.out.mkdir(parents=True,exist_ok=True)
    with target.open("x",encoding="utf8") as stream:
        json.dump({"candidates":list(rows.values())},stream,ensure_ascii=False,indent=2)
    print(f"{len(rows)} verified candidates: {target}")


def collect(data,maps,args,get_family,face_at,detail):
    picks={}
    if args.from_board:
        board=json.loads(args.from_board.read_text(encoding="utf8"))
        if board.get("phase")!="specimens" or args.face:
            raise ValueError("Expected a private specimen map, without --face")
        settings=board["settings"]
        args.weight=int(settings["weight"])
        args.reference_text=args.reference_text or settings["reference_text"]
        args.text=args.text or settings["text"]
        for code in args.ids:
            if code not in board["codes"]:
                raise ValueError(f"{code} is not on this page")
            pick=board["codes"][code]
            picks[code]=(pick["id"],pick["face"]["id"])
    if not (args.text.strip() or args.reference_text.strip()):
        raise ValueError("Supply the actual --text or --reference-text for coverage checks")
    if any((args.file,args.face,args.license,args.source)) and len(args.ids)!=1:
        raise ValueError("Select one family for an explicit file, face or license")
    if args.confirmed_use and not (args.file and args.include_pack):
        raise ValueError("--confirmed-use requires --include-pack and one --file")
    if args.file and args.fetch or (args.source or args.license) and not args.file:
        raise ValueError("Use --source and --license only with --file. --fetch uses the catalog terms.")
    target=args.out / "catalog.json"
    if target.exists():
        raise ValueError("Choose a fresh output directory. Use --cache to reuse verified files.")
    cache=args.cache or args.out/"fonts"
    entries=[]
    seen=set()
    for ident in args.ids:
        family_id,face_id=picks.get(ident,(ident,args.face))
        r=get_family(data,family_id,include_pack=args.include_pack)
        if r["id"] in seen:
            continue
        seen.add(r["id"])
        c=face_at(r,maps,args.reference_text+args.text,args.weight,italic=args.italic,
                  fixed=face_id,require_all=False)
        if not c:
            raise ValueError(f"{ident}: no such style or face")
        entry=detail(data,r,c)
        if entry["supply"] == "publisher":
            entry["pack"] = data["review"]["pack"]
        if c[2] and not args.file:
            raise ValueError(f"{ident}: sample edition lacks {c[2]}")
        if not args.file and not approved(entry.get("download")):
            raise ValueError(f"{ident}: no verified single file. " + source_hint(entry))
        entries.append(entry)
    rows=[]
    for entry in entries:
        try:
            row=resolve(entry,args,cache)
        except (OSError, ValueError) as exc:
            raise ValueError(f"{entry['id']} {entry['name']} — {exc} Source: "+
                source_hint(entry)) from exc
        rows.append(row)
        print(f"{row['obtained']} {row['family']} (wght {row['weight']})"+
              (" [different edition: compare again]" if not row["edition_matches_sample"] else ""))
    args.out.mkdir(parents=True,exist_ok=True)
    with target.open("x",encoding="utf8") as stream:
        json.dump({"candidates":rows},stream,ensure_ascii=False,indent=2)
    print(target)

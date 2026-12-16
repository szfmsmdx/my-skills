"""Offline regression tests. Run python -B scripts/test_font_index.py from this skill."""
import argparse
import io
import csv
from pathlib import Path
from unittest import TestCase,main
from unittest.mock import patch

from PIL import Image
import font_index as fi
import obtain


class FontIndex(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.maps = fi.load()

    def rows(self, **opts):
        args=dict(lang="zh",category="宋体, 仿宋, 楷体, 书法",name="",weight=400,italic=None,
                  text="玉琀与佩饰",reference_text="山水之间",supply="",include_missing=False,include_pack=True,
                  min_ink=0,max_ink=100,min_width=0,max_width=20,seed="")
        args.update(opts)
        return fi.query(self.doc,self.maps,argparse.Namespace(**args))

    def test_consent_and_scope(self):
        base=dict(category="",text="",reference_text="",lang="all")
        rows=self.rows(**base,include_pack=False)[0]
        self.assertEqual(561,len(rows))
        self.assertEqual(51,len(self.rows(**dict(base,lang="zh"),include_pack=False)[0]))
        self.assertEqual(71,len(self.rows(**dict(base,lang="zh"))[0]))
        self.assertEqual({r["supply"] for r in rows},{"official"})
        with self.assertRaisesRegex(ValueError, "include-pack"):
            self.rows(**base,include_pack=False,supply="publisher")
        all_rows=self.rows(**base)[0]
        self.assertEqual(len(all_rows),671)
        self.assertLess({r["id"] for r in rows},{r["id"] for r in all_rows})
        self.assertEqual(len(all_rows),len(self.doc["families"]))
        for r in all_rows:
            if r["supply"]!="official":
                self.assertNotIn("download",r)
                self.assertTrue(r["rights"]["license"] and r["rights"]["terms"].startswith("https://"))
        for name in ("F385C89F","F4A7B8E1","FA382C5B","F240C6F4","F3CF717D","F2F74991"):
            with self.assertRaises(ValueError):
                fi.get_family(self.doc,name,include_pack=True)

    def test_pack_scope_and_edition(self):
        self.assertFalse(any(r.get("rights",{}).get(k) for r in self.doc["families"]
                             for k in ("mirror","local_only")))
        with self.assertRaisesRegex(ValueError,"include-pack"):
            fi.get_family(self.doc, "FF199EBA")
        family=fi.get_family(self.doc, "FF199EBA", include_pack=True)
        raw=b"OTTO-test"
        entry=dict(family,face={"fingerprint":obtain.digest(raw)},pack=self.doc["review"]["pack"])
        args=dict(include_pack=True, confirmed=True, source=entry["pack"], license_name=entry["rights"]["license"])
        self.assertEqual(obtain.check_edition(entry,raw,**args),entry["rights"]["terms"])
        for change in (dict(include_pack=False),dict(confirmed=False),dict(license_name="unknown"),
                       dict(source="https://example.org/unknown"),dict(source=None)):
            with self.assertRaises(ValueError):
                obtain.check_edition(entry,raw,**dict(args,**change))
        with self.assertRaisesRegex(ValueError,"指纹"):
            obtain.check_edition(entry,raw+b"!",**args)
        link=self.doc["links"][0]
        single=dict(supply="official", download=link)
        with self.assertRaisesRegex(ValueError,"来源"):
            obtain.check_edition(single,raw,"https://example.org/unknown",link["license"])
        with self.assertRaisesRegex(ValueError,"size"):
            obtain.check_edition(single,raw,link["source"],link["license"])

    def test_two_tables_match_all_faces(self):
        directory=fi.ASSETS.parent/"tables"
        self.assertEqual({"single.csv","extended.csv"},{p.name for p in directory.glob("*.csv")})
        for table in ("single","extended"):
            with (directory/(table+".csv")).open(encoding="utf-8-sig",newline="") as stream:
                rows=list(csv.DictReader(stream))
            expected={(f["id"],x["id"]):(f,x) for f in self.doc["families"] for x in f["faces"]
                      if table=="extended" or f["supply"]=="official"}
            self.assertEqual(len(rows),len(expected))
            for row in rows:
                f,x=expected.pop((row["字族编号"],row["字面编号"]))
                self.assertEqual(f["page"],row["作者或项目"])
                self.assertTrue(row["许可依据"].startswith("https://"))
                self.assertTrue(row["许可标识"])
                if "link" in x:
                    link=self.doc["links"][x["link"]]
                    self.assertEqual(link["url"],row["官方单款下载"])
                    self.assertEqual(link["hash"],row["校验值"])
                else:
                    self.assertEqual(self.doc["review"]["pack"],row["组合包入口（可选）"])
                    self.assertEqual(row["校验值"],"sha256:"+x["fingerprint"])
                    self.assertFalse(row["官方单款下载"])
            self.assertFalse(expected)

    def test_reference_requires_permission_before_read(self):
        with patch.object(Path,"read_bytes") as read:
            with self.assertRaisesRegex(ValueError,"authorized-reference"):
                fi.local_reference(Path("reference.otf"),"Test",0,False)
            read.assert_not_called()

    def test_inventory_and_glyphs(self):
        ids=set()
        cells=[]
        w,h,cols,nrows=self.doc["tile"]
        for f in self.doc["families"]:
            self.assertNotIn(f["id"],ids)
            ids.add(f["id"])
            self.assertFalse({"search","detail","collection"} & f.keys())
            self.assertEqual(f["supply"], "official" if any("link" in x for x in f["faces"]) else
                             "publisher")
            if f.get("page"):
                self.assertTrue(f["page"].startswith("https://"))
            self.assertTrue(f["samples"])
            for fc in f["faces"]:
                self.assertGreater(len(self.maps[fc["coverage"]]),0)
                if "link" in fc:
                    file=self.doc["links"][fc["link"]]
                    self.assertEqual(file["mode"],"official")
                    self.assertEqual(file["same"],not bool(fc.get("different")))
                    self.assertTrue(file["terms"].startswith("https://github.com/"))
                else:
                    self.assertEqual(fc["mode"],"publisher")
            for s in f["samples"]:
                cells.append(s["cell"])
                fc=next(x for x in f["faces"] if x["id"]==s["face"])
                if f["category"]!="符号":
                    self.assertFalse(fi.missing(self.maps[fc["coverage"]],s["text"]),f["name"])
        self.assertEqual(sorted(cells),list(range(len(cells))))
        for plate in range((len(cells)+cols*nrows-1)//(cols*nrows)):
            with Image.open(fi.ASSETS/f"plate-{plate:02d}.webp") as image:
                image=image.convert("L")
                self.assertEqual(image.size,(w*cols,h*nrows))
                for n in range(min(len(cells)-plate*cols*nrows,cols*nrows)):
                    x,y=n%cols*w,n//cols*h
                    lo,hi=image.crop((x,y,x+w,y+h)).getextrema()
                    self.assertGreater(hi-lo,50)
        self.assertFalse(any(p.suffix.lower() in (".ttc",".ttf",".woff",".woff2",".otf",".otc")
                             for p in fi.ASSETS.rglob("*")))

    def test_discovery(self):
        rows,missing,seed=self.rows()
        again,_,_=self.rows(category="宋体，仿宋，楷体，书法")
        self.assertEqual(rows,again)
        self.assertEqual(len({r["id"] for r in rows}),len(rows))
        self.assertTrue(rows and missing)
        self.assertIn("琀",{r["missing"] for r in missing})
        self.assertIn("霞鹜文楷",{r["name"] for r in rows})
        self.assertTrue(all(not r["missing"]for r in rows))
        self.assertNotEqual(seed,self.rows(reference_text="宋人书法")[2])
        thin,rejected,_=self.rows(max_ink=17,include_missing=True)
        self.assertEqual(len(rejected),sum(bool(x["missing"]) for x in thin))
        self.assertEqual(([],[]),self.rows(max_ink=1,include_missing=True)[:2])
        wide=self.rows(category="无衬线,衬线",lang="en",reference_text="AgR",text="FORM 0123",weight=700)[0]
        self.assertFalse({r["id"] for r in rows}&{r["id"] for r in wide})
        self.assertTrue(wide)
        self.assertEqual(fi.missing(memoryview(bytes(4)),"𠮷𠮷 间"),"𠮷间")

    def test_first_look_is_independent_of_names_supply_and_inventory_order(self):
        rows,_,seed=self.rows(text="山水之间",category="宋体,楷体,仿宋")
        def ordered(pool):
            return [r["id"] for r in fi.discovery_order(pool,seed)]
        self.assertEqual(ordered(rows),ordered([dict(r,name="X",family="Y",supply="publisher",
                                          download=None) for r in reversed(rows)]))
        self.assertGreater(len(rows),12)
        self.assertEqual(len({r["id"] for r in rows}),len(rows))
        self.assertNotEqual(ordered(rows),[r["id"] for r in fi.discovery_order(rows,seed+"2")])
        self.assertEqual(set(ordered(rows)),{r["id"] for r in fi.discovery_order(rows,seed+"2")})
        self.assertTrue({"publisher","official"}.issubset({r["supply"] for r in rows}))
        small=[dict(rows[i],category="small" if i<2 else "large") for i in range(24)]
        seen=set()
        for n in range(40):
            first=fi.discovery_order(small,str(n))[:6]
            self.assertLessEqual(sum(r["category"]=="small" for r in first),1)
            seen.update(r["id"] for r in first)
        self.assertEqual(len(seen),24)

    def test_aliases_and_missing_are_deferred_not_lost(self):
        src=self.rows(text="山水之间",category="黑体")[0]
        first=src[0]
        same=dict(first,id="duplicate")
        alias=dict(src[1],id="sibling",lineage="one")
        missing=dict(src[2],id="missing",missing="字")
        items=[first,same,alias,dict(src[1],lineage="one"),missing]
        order=fi.discovery_order(items,"fixed")
        self.assertEqual({r["id"] for r in items},{r["id"] for r in order})
        self.assertEqual(order[-1]["id"],"missing")
        self.assertEqual(len({r["face"]["id"] for r in order[:2]}),2)

    def test_publisher_only_and_unverified_stay_offline(self):
        args=argparse.Namespace(file=None,fetch=True,source=None,license="test")
        with patch.object(obtain.urllib.request,"build_opener") as opener:
            for mode in ("publisher",):
                row=self.rows(category="",text="",reference_text="",supply=mode)[0][0]
                self.assertEqual(row["supply"],mode)
                with self.assertRaisesRegex(ValueError,"No verified single file"):
                    obtain.resolve(row,args,Path("none"))
            real=self.doc["links"][0]
            for changed in (dict(real,mode="mirror"),dict(real,hash="sha256:"+"a"*64),
                            dict(real,url=real["url"]+"/other.ttf"),dict(real,size=13)):
                with self.assertRaises(ValueError):
                    obtain.fetch(changed)
            opener.assert_not_called()

    def test_variable_weight(self):
        rows,_,_=self.rows(name="Noto Serif SC",weight=700)
        self.assertEqual(rows[0]["face"]["weight"],700)
        self.assertEqual(rows[0]["face"]["style"],"Variable")
        self.assertEqual(rows[0]["sample"]["weight"],700)
        self.assertTrue(rows[0]["specimen_is_selected_face"])

    def test_urls_and_integrity(self):
        class Stub:
            def open(self,*a,**kw):
                raise RuntimeError("Networking disabled")
        with patch.object(obtain.urllib.request,"build_opener",return_value=Stub()):
            for link in self.doc["links"]:
                with self.assertRaisesRegex(RuntimeError,"Networking disabled"):
                    obtain.fetch(link)
            with self.assertRaises(ValueError):
                obtain.fetch(dict(self.doc["links"][0],url="https://example.org/file.ttf"))
        raw=b"OTTO"+b"x"*23
        src=dict(size=len(raw),hash="sha256:"+obtain.digest(raw))
        obtain.verify(raw,src)
        for bad in (raw[:-1],raw[:-1]+b"y",b"<htm"+raw[4:]):
            with self.assertRaises(ValueError):
                obtain.verify(bad,src)

    def test_offline_and_retry(self):
        row=self.rows(name="霞鹜文楷")[0][0]
        args=argparse.Namespace(file=None,license=None,fetch=False,source=None)
        with patch.object(Path,"exists",return_value=False),patch.object(obtain,"fetch") as fetch:
            with self.assertRaisesRegex(ValueError,"Offline"):
                obtain.resolve(row,args,Path("work"))
            fetch.assert_not_called()
        raw=b"OTTO"+b"x"*23
        link=dict(row["download"],size=len(raw),hash="sha256:"+obtain.digest(raw))
        with patch.object(obtain.urllib.request,"build_opener") as make,patch.object(obtain.time,"sleep"), \
                patch.object(obtain,"approved_sources",return_value={obtain.source_key(link)}):
            make.return_value.open.side_effect=[TimeoutError(),ConnectionError(),io.BytesIO(raw)]
            self.assertEqual(obtain.fetch(link),raw)
            self.assertEqual(make.return_value.open.call_count,3)


if __name__=="__main__":
    main(verbosity=2)

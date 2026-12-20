from __future__ import annotations

import base64
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib

from core import covers,storage as st
from core.api import handle

JPEG_16X24=base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAcFBQYFBAcGBgYIBwcICxILCwoKCxYPEA0SGhYbGhkWGRgcICgiHB4mHhgZIzAkJiorLS4tGyIyNTEsNSgsLSz/2wBDAQcICAsJCxULCxUsHRkdLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCwsLCz/wAARCAAYABADASIAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAb/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/8QAFQEBAQAAAAAAAAAAAAAAAAAAAAX/xAAUEQEAAAAAAAAAAAAAAAAAAAAA/9oADAMBAAIRAxEAPwCfATFkAB//2Q=="
)


def png(color=(128,90,70),extras=()):
    w,h=32,48
    header=struct.pack(">IIBBBBB",w,h,8,2,0,0,0)
    compressed=zlib.compress((b"\x00"+bytes(color)*w)*h)
    return covers.PNG_MAGIC+covers._chunk(b"IHDR",header)+b"".join(covers._chunk(k,v) for k,v in extras)+covers._chunk(b"IDAT",compressed)+covers._chunk(b"IEND",b"")


class Covers(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env=patch.dict(os.environ,{"AI_LITERARY_STUDIO_HOME":tmp.name})
        env.start()
        self.addCleanup(env.stop)
        self.p=handle("create_project",{"title":"У уже написанной книги","idea":"Ветер в проливе"})["project"]
        self.pid=self.p["id"];self.base=st.project_dir(self.pid)
    def call(self,action,**d):
        return handle(action,{"project_id":self.pid,**d})
    def book(self):
        return self.call("open_project")["project"]
    def assign(self,data,mime="image/png",filename="illustration.png",**d):
        return self.call("save_cover",mime=mime,filename=filename,content_b64=base64.b64encode(data).decode("ascii"),**d)
    def test_existing_book_has_deterministic_local_default_without_asset_on_disk(self):
        first=self.call("get_cover");second=self.call("get_cover")
        self.assertEqual(first,second)
        self.assertEqual("default",first["cover"]["kind"])
        self.assertEqual("image/png",first["mime"])
        self.assertEqual((360,540),(first["cover"]["width"],first["cover"]["height"]))
        self.assertFalse((self.base/"cover").exists())
        self.assertIsNone(covers.active_asset(self.book()))
    def test_add_existing_book_image_and_keep_only_metadata_in_manifest(self):
        noisy=png(extras=[(b"tEXt",b"Author\x00Confidential location")])
        p=self.assign(noisy,filename=r"C:\test\illustration.png",expected_revision=self.p["revision"])["project"]
        self.assertEqual("custom",p["cover"]["kind"])
        self.assertEqual("illustration.png",p["cover"]["filename"])
        image=self.call("get_cover")
        decoded=base64.b64decode(image["content_b64"])
        self.assertNotIn(b"Confidential",decoded)
        self.assertEqual(p["cover"]["sha256"],st.byte_hash(decoded))
        member=self.base/"cover"/(p["cover"]["sha256"]+".png")
        self.assertEqual(decoded,member.read_bytes())
        manifest=st.read_json(self.base/"project.json")
        self.assertNotIn("content_b64",manifest["cover"])
        self.assertEqual(p["cover"]["sha256"],covers.active_asset(p)["sha256"])
        self.assertIn(member.name,covers.validate_assets(self.base,manifest))
    def test_jpeg_and_removed_cover_restore_via_snapshot_and_branch(self):
        p=self.assign(JPEG_16X24,"image/jpeg","portrait.jpg")["project"]
        art=p["cover"]
        snap=self.call("snapshot_project",label="Before changing cover")["snapshot"]
        removed=self.call("remove_cover",expected_revision=p["revision"])["project"]
        self.assertEqual("default",removed["cover"]["kind"])
        self.assertTrue((self.base/"cover"/(art["sha256"]+".jpg")).is_file())
        self.call("restore_snapshot",snapshot_id=snap["id"])
        self.assertEqual(art["sha256"],self.call("get_cover")["cover"]["sha256"])
        other=self.call("branch_project",title="Version with the portrait")["project"]
        self.assertNotEqual(self.pid,other["id"])
        copied=handle("get_cover",{"project_id":other["id"]})
        self.assertEqual(art["sha256"],copied["cover"]["sha256"])
        self.assertEqual((16,24),(copied["cover"]["width"],copied["cover"]["height"]))
    def test_invalid_images_and_stale_request_do_not_replace_cover(self):
        p=self.assign(png())["project"]
        candidate=png(color=(20,50,80))
        samples=[
            (b'<svg onload="void(0)" />',"image/png"),
            (candidate[:-3],"image/png"),(candidate+b"trailing text","image/png"),
            (candidate,"image/jpeg"),(JPEG_16X24+b"trailing text","image/jpeg"),
            (covers.PNG_MAGIC+covers._chunk(b"IHDR",struct.pack(">IIBBBBB",6200,6200,8,2,0,0,0)),"image/png"),
            (png(extras=[(b"acTL",struct.pack(">II",1,1))]),"image/png"),
        ]
        for data,mime in samples:
            with self.subTest(mime=mime,size=len(data)),self.assertRaises(ValueError):
                self.assign(data,mime)
        with self.assertRaisesRegex(ValueError,"conflict"):
            self.assign(candidate,expected_revision=p["revision"]-1)
        self.assertEqual(p["cover"]["sha256"],self.call("get_cover")["cover"]["sha256"])
        self.assertEqual(1,len(list((self.base/"cover").iterdir())))
    def test_interrupted_cover_manifest_recovers_exactly_once_and_keeps_old_asset(self):
        first=self.assign(png())["project"]
        candidate=png(color=(20,50,80))
        atomic=st.atomic
        def stop(path,body):
            if Path(path).name=="project.json":
                raise OSError("interruption before new cover manifest")
            return atomic(path,body)
        args={"expected_revision":first["revision"],"request_id":"single-author-cover-change"}
        with patch("core.storage.atomic",side_effect=stop):
            with self.assertRaises(OSError):
                self.assign(candidate,**args)
        self.assertTrue((self.base/".pending.json").exists())
        new=self.call("get_cover")["cover"]
        self.assertNotEqual(first["cover"]["sha256"],new["sha256"])
        version=self.book()["revision"]
        again=self.assign(candidate,**args)
        self.assertTrue(again["replayed"])
        self.assertEqual(version,again["project"]["revision"])
        self.assertEqual(2,len(list((self.base/"cover").iterdir())))
    def test_failed_mismatched_asset_is_diagnosed_instead_of_serving_it(self):
        p=self.assign(png())["project"];m=p["cover"]
        f=self.base/"cover"/(m["sha256"]+".png")
        f.write_bytes(png(color=(1,2,3)))
        with self.assertRaisesRegex(ValueError,"changed"):
            self.call("get_cover")
        self.assertEqual(m["sha256"],self.book()["cover"]["sha256"])

if __name__=="__main__":
    unittest.main()


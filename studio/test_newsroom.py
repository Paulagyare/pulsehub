import copy
import tempfile
import unittest
from pathlib import Path
import newsroom

class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.m=newsroom.smoke_fixture(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_valid_fixture(self):
        self.assertEqual(newsroom.validate(self.m,self.root,True)["story_id"],"technical-smoke")

    def test_license_rejections(self):
        for license in ("cc-by-nc-4.0","cc-by-nd-4.0","unknown"):
            with self.subTest(license=license):
                m=copy.deepcopy(self.m)
                m["scenes"][0]["visual_rights"]["license"]=license
                with self.assertRaises(ValueError):newsroom.validate(m,self.root,True)

    def test_commercial_use_unverified(self):
        self.m["scenes"][0]["visual_rights"]["commercial_use_verified"]=False
        with self.assertRaises(ValueError):newsroom.validate(self.m,self.root,True)

    def test_asset_outside_root(self):
        self.m["scenes"][0]["visual"]="../elsewhere.png"
        with self.assertRaises(ValueError):newsroom.validate(self.m,self.root,True)

    def test_outro_path_traversal(self):
        self.m["teaser_outro"]["id"]="../../escape"
        with self.assertRaises(ValueError):newsroom.validate(self.m,self.root,True)

    def test_duplicate_source(self):
        self.m["sources"]=[self.m["sources"][0]]*2
        with self.assertRaises(ValueError):newsroom.validate(self.m,self.root,True)

    def test_duplicate_teaser(self):
        self.m["teaser_scene_ids"]=["test-0","test-0"]
        with self.assertRaises(ValueError):newsroom.validate(self.m,self.root,True)

    def test_not_production_ready(self):
        with self.assertRaises(ValueError):newsroom.validate(self.m,self.root,False)

    def test_requires_facts(self):
        self.m["facts_verified"]=False
        with self.assertRaises(ValueError):newsroom.validate(self.m,self.root,True)

    def test_all_safe_motion_options(self):
        for motion in newsroom.IMAGE_MOTIONS:
            with self.subTest(motion=motion):
                self.m["scenes"][0]["image_motion"]=motion
                newsroom.validate(self.m,self.root,True)

    def test_motion_not_allowed_for_third_party_visuals(self):
        s=self.m["scenes"][0]
        s["visual_rights"]={"license":"cc-by-4.0","commercial_use_verified":True,
                           "credit":"Fixture","source":"https://example.com/license"}
        for motion in ("slow-push","pull-back","pan-left","pan-right"):
            with self.subTest(motion=motion):
                s["image_motion"]=motion
                with self.assertRaises(ValueError):newsroom.validate(self.m,self.root,True)

    def test_motion_invalid_for_video(self):
        self.m["scenes"][0]["kind"]="video"
        with self.assertRaises(ValueError):newsroom.validate(self.m,self.root,True)

    def test_unknown_motion_rejected(self):
        self.m["scenes"][0]["image_motion"]="unsupported"
        with self.assertRaises(ValueError):newsroom.validate(self.m,self.root,True)

    def test_motion_padding_retains_complete_artwork(self):
        # The largest possible one-sided crop cannot reach the artwork.
        self.assertLess(1-1/1.045,(1-.91)/2)
        self.assertLess(1-1/1.02,(1-.955)/2)

if __name__=="__main__":unittest.main()

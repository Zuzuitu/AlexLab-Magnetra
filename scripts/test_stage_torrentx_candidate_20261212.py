"""Offline release guards; no Cloudflare or source requests."""
import os
import unittest
from unittest.mock import patch
import stage_torrentx_candidate_20261212 as s

HASH = "0123456789abcdef0123456789abcdef01234567"
NEW = "11111111-2222-4333-8444-555555555555"

def fixture():
    return {"query":s.QUERY,"errors":[],"warnings":[],"total":1,
            "stats":[{"provider":"btdigg","ok":True,"count":1,"rawCount":1}],
            "results":[{"id":"btdigg:"+HASH,"provider":"btdigg","engine":"torrentx",
                        "name":s.QUERY,"seeders":None,"peers":None,"magnet":"magnet:?xt=urn:btih:"+HASH}]}

class StageTests(unittest.TestCase):
    def test_explicit_gate(self):
        with patch.dict(os.environ, {"TORRENTX_STAGE_ACTION":"CANCEL"}), patch.object(s,"run") as run:
            self.assertEqual(s.main(),2)
            run.assert_not_called()

    def test_bad_source_guard(self):
        with self.assertRaisesRegex(s.Stop,"EXACT_REVIEWED_SOURCE_SHA_REQUIRED"):
            s.source_guard("main")

    def test_no_upload_on_baseline_mismatch(self):
        with patch.object(s,"source_guard",return_value={}), patch.object(s,"account_list",return_value={}), \
             patch.object(s,"verify_account_scripts"), patch.object(s,"snapshot",return_value=({}, {NEW:100})), \
             patch.object(s,"upload_only") as upload:
            with self.assertRaisesRegex(s.Stop,"EXPECTED_313_BASELINE_CHANGED"):
                s.run("a"*40)
            upload.assert_not_called()

    def test_no_arbitrary_or_unversioned_search(self):
        with self.assertRaisesRegex(s.Stop,"LIVE_SEARCH_WITHOUT_VERSION_OVERRIDE"):
            s.get_json(s.PROBE)
        with self.assertRaisesRegex(s.Stop,"UNAPPROVED_API_ROUTE"):
            s.get_json("/api/search?q=Ubuntu",NEW)

    def test_positive_fresh_result(self):
        self.assertEqual(s.validate_search(fixture()),1)

    def test_reject_stale_wrong_hash_and_refusal(self):
        for mutate in (
            lambda d:d["stats"][0].update(cacheMode="fresh"),
            lambda d:d["results"][0].update(engine="legacy"),
            lambda d:d["results"][0].update(magnet="magnet:?xt=urn:btih:"+"a"*40),
            lambda d:d["results"][0].update(seeders=0),
            lambda d:d.update(errors=[{"code":"RATE_LIMIT"}]),
            lambda d:d.update(results=[])):
            data=fixture()
            mutate(data)
            with self.assertRaises(s.Stop):
                s.validate_search(data)

    def test_exact_zero_slot_only_one_probe(self):
        before,dep={"id":"before"},{"id":"after"}
        zero={s.ACTIVE:100,NEW:0}
        with patch.object(s,"source_guard",return_value={}), patch.object(s,"account_list",return_value={}), \
             patch.object(s,"verify_account_scripts"), patch.object(s,"snapshot",return_value=(before,s.BASELINE)), \
             patch.object(s,"critical_binding_guard"), patch.object(s,"verify_health"), patch.object(s,"catalog_guard"), \
             patch.object(s,"stable"), patch.object(s,"upload_only",return_value=NEW), patch.object(s,"_get_api",return_value={}), \
             patch.object(s,"binding_pairs",return_value={(s.FLAG,"plain_text")}), \
             patch.object(s,"_wrangler_deploy",return_value=True) as deploy, patch.object(s,"wait_for",return_value=dep) as wait, \
             patch.object(s,"verify_all_assets"), patch.object(s,"verify_candidate_catalog"), \
             patch.object(s,"get_json",return_value=fixture()) as get:
            self.assertEqual(s.run("a"*40),0)
            deploy.assert_called_once()
            self.assertEqual(deploy.call_args.args[0],[s.ACTIVE+"@100%",NEW+"@0%"])
            self.assertEqual(wait.call_args.args[2],zero)
            get.assert_called_once_with(s.PROBE,NEW)

if __name__ == "__main__":
    unittest.main()

"""Offline release safety tests. No Cloudflare or source requests."""
import os
import unittest
from unittest.mock import patch, call
import promote_torrentx_verified_20261212 as r

class PromotionTests(unittest.TestCase):
    def test_exact_pins(self):
        self.assertEqual(r.REVIEWED,"afc92d76c72bcca2cc945d55ca88d0508613b9be")
        self.assertEqual(r.STAGE_RUN,49011208149)
        self.assertEqual(r.NEW,"84e909c2-9a76-4a60-b023-3e5d988867de")
        self.assertEqual(r.OLD,"4543f6fb-0fae-4794-91c0-1bc2cac0ad1f")

    def test_no_action(self):
        with patch.dict(os.environ, {"TORRENTX_RELEASE_ACTION":"CANCEL"}), patch.object(r,"run") as run:
            self.assertEqual(r.main(),2)
            run.assert_not_called()

    def test_source_has_not_changed(self):
        r.source_guard()

    def test_source_drift_stops(self):
        with patch.object(r,"git",side_effect=["","web/app.js"]), patch.object(r,"validated_source") as cfg:
            with self.assertRaisesRegex(r.Stop,"DEPLOYED_SOURCE_CHANGED_AFTER_STAGE"):
                r.source_guard()
            cfg.assert_not_called()

    def test_unknown_split_stops_before_writes(self):
        with patch.object(r,"snapshot",return_value=({"id":"unknown"},{r.OLD:100})), \
             patch.object(r,"_wrangler_deploy") as deploy:
            with self.assertRaisesRegex(r.Stop,"EXPECTED_TRAFFIC_SPLIT_CHANGED"):
                r.promote()
            deploy.assert_not_called()

    def test_zero_to_canary_to_full(self):
        d0,d5,d100={"id":"zero"},{"id":"canary"},{"id":"full"}
        with patch.object(r,"known_split",return_value=d0), patch.object(r,"guard_bindings"), \
             patch.object(r,"verify_health") as health, patch.object(r,"verify_candidate_catalog"), \
             patch.object(r,"verify_all_assets"), patch.object(r,"stable"), \
             patch.object(r,"_wrangler_deploy",return_value=True) as deploy, \
             patch.object(r,"wait_for",side_effect=[d5,d100]) as wait, \
             patch.object(r,"verify_public_with_html_settle") as public, patch.object(r,"restore_exact") as restore:
            r.promote()
            self.assertEqual([x.args[0] for x in deploy.call_args_list],
                             [[r.OLD+"@95%",r.NEW+"@5%"],[r.OLD+"@0%",r.NEW+"@100%"]])
            self.assertEqual([x.args[2] for x in wait.call_args_list],[r.CANARY,r.FULL])
            public.assert_called_once_with(d100,r.FULL)
            self.assertIn(call(None,True),health.call_args_list)
            restore.assert_not_called()

    def test_failed_preflight_never_writes_or_restores(self):
        with patch.object(r,"known_split",return_value={"id":"zero"}),patch.object(r,"guard_bindings"), \
             patch.object(r,"verify_health",side_effect=r.Stop("BAD_FINGERPRINT")), \
             patch.object(r,"_wrangler_deploy") as deploy,patch.object(r,"restore_exact") as restore:
            with self.assertRaisesRegex(r.Stop,"BAD_FINGERPRINT"):
                r.promote()
            deploy.assert_not_called()
            restore.assert_not_called()

    def test_failed_canary_attempts_exact_restore(self):
        with patch.object(r,"known_split",return_value={"id":"zero"}),patch.object(r,"guard_bindings"), \
             patch.object(r,"verify_health"),patch.object(r,"verify_candidate_catalog"), \
             patch.object(r,"verify_all_assets"),patch.object(r,"stable"), \
             patch.object(r,"_wrangler_deploy",return_value=True) as deploy, \
             patch.object(r,"wait_for",side_effect=r.Stop("CANARY_NOT_VERIFIED")),patch.object(r,"restore_exact") as restore:
            with self.assertRaisesRegex(r.Stop,"CANARY_NOT_VERIFIED"):
                r.promote()
            deploy.assert_called_once()
            restore.assert_called_once()

    def test_restore_refuses_unknown_split(self):
        with patch.object(r,"snapshot",return_value=({"id":"other"},{r.OLD:80,r.NEW:20})), \
             patch.object(r,"_wrangler_deploy") as deploy:
            with self.assertRaisesRegex(r.Stop,"ROLLBACK_REFUSED_UNKNOWN_SPLIT"):
                r.restore_exact()
            deploy.assert_not_called()

    def test_restore_exact_full(self):
        before,after={"id":"full"},{"id":"zero"}
        with patch.object(r,"snapshot",return_value=(before,r.FULL)),patch.object(r,"guard_bindings"), \
             patch.object(r,"stable"),patch.object(r,"_wrangler_deploy",return_value=True) as deploy, \
             patch.object(r,"wait_for",return_value=after),patch.object(r,"verify_health"),patch.object(r,"catalog_guard"):
            r.restore_exact()
            self.assertEqual(deploy.call_args.args[0],[r.OLD+"@100%",r.NEW+"@0%"])

if __name__ == "__main__":
    unittest.main()

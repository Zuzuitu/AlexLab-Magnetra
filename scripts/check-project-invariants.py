#!/usr/bin/env python3
"""Fail-fast guard for AlexLab Magnetra's repository invariants.

Uses only Python's standard library so it can run before build toolchains are
installed or signing material is materialized.
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "project-invariants.json"
STATE_PATH = ROOT / "docs" / "PROJECT_STATE.md"
AGENTS_PATH = ROOT / "AGENTS.md"
ANDROID_GRADLE = ROOT / "app" / "build.gradle.kts"

ERRORS: list[str] = []


def fail(message: str) -> None:
    ERRORS.append(message)


def require_file(path: Path) -> None:
    if not path.is_file():
        fail(f"required file missing: {path.relative_to(ROOT)}")


def load_config() -> dict:
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        fail("config/project-invariants.json is missing")
    except json.JSONDecodeError as exc:
        fail(f"config/project-invariants.json is invalid JSON: {exc}")
    return {}


def nested(data: dict, *keys: str):
    cur = data
    for key in keys:
        if not isinstance(cur, dict) or key not in cur:
            fail("missing invariant key: " + ".".join(keys))
            return None
        cur = cur[key]
    return cur


def require_equal(actual, expected, label: str) -> None:
    if actual != expected:
        fail(f"{label}: expected {expected!r}, found {actual!r}")


def first_regex(text: str, pattern: str, label: str):
    match = re.search(pattern, text, flags=re.MULTILINE)
    if not match:
        fail(f"could not locate {label} in app/build.gradle.kts")
        return None
    return match.group(1)


def check_required_memory_files(config: dict) -> None:
    for path in (STATE_PATH, AGENTS_PATH, ANDROID_GRADLE):
        require_file(path)

    if not STATE_PATH.is_file() or not AGENTS_PATH.is_file():
        return

    state = STATE_PATH.read_text(encoding="utf-8")
    agents = AGENTS_PATH.read_text(encoding="utf-8")

    product_name = nested(config, "project", "product_name")
    repository = nested(config, "project", "repository")
    upstream = nested(config, "project", "upstream_repository")

    for value, label in (
        (product_name, "product name"),
        (repository, "canonical repository"),
        (upstream, "upstream repository"),
    ):
        if value and value not in state:
            fail(f"PROJECT_STATE.md does not mention canonical {label}: {value}")

    for required_reference in (
        "docs/PROJECT_STATE.md",
        "config/project-invariants.json",
        "scripts/check-project-invariants.py",
        "docs/NEXT_CHAT_HANDOFF.md",
    ):
        if required_reference not in agents:
            fail(f"AGENTS.md must reference {required_reference}")

    handoff_rel = nested(config, "delivery", "handoff_document")
    if handoff_rel != "docs/NEXT_CHAT_HANDOFF.md":
        fail("delivery.handoff_document must point to the canonical next-chat handoff")
    else:
        handoff_path = ROOT / handoff_rel
        require_file(handoff_path)
        if handoff_path.is_file():
            handoff = handoff_path.read_text(encoding="utf-8")
            for required in (
                "docs/PROJECT_STATE.md",
                "config/project-invariants.json",
                "https://index.alexlab.media",
                "46",
                "Flud Companion",
                "BTDigg",
            ):
                if required not in handoff:
                    fail(f"handoff missing essential project context: {required}")
    if nested(config, "delivery", "handoff_subordinate_to_repository_truth") is not True:
        fail("new-chat handoff must remain subordinate to current main and canonical checkpoint")


def check_project_identity(config: dict) -> None:
    require_equal(nested(config, "schema_version"), 1, "schema_version")
    require_equal(nested(config, "project", "product_name"), "AlexLab Magnetra", "product name")
    require_equal(
        nested(config, "project", "repository"),
        "Zuzuitu/AlexLab-Magnetra",
        "canonical repository",
    )
    require_equal(
        nested(config, "project", "upstream_repository"),
        "prajwalch/TorrentSearch",
        "upstream repository",
    )
    require_equal(nested(config, "project", "default_branch"), "main", "default branch")
    require_equal(nested(config, "project", "license"), "MIT", "license")

    github_repo = os.environ.get("GITHUB_REPOSITORY")
    if github_repo and github_repo != nested(config, "project", "repository"):
        fail(
            "CI repository does not match project invariant: "
            f"GITHUB_REPOSITORY={github_repo!r}"
        )

    license_path = ROOT / "LICENSE"
    require_file(license_path)
    if license_path.is_file() and "MIT License" not in license_path.read_text(
        encoding="utf-8", errors="replace"
    ):
        fail("LICENSE no longer contains the MIT License baseline")


def check_cost_policy(config: dict) -> None:
    require_equal(
        nested(config, "cost_policy", "unapproved_paid_services_allowed"),
        False,
        "unapproved paid services policy",
    )
    require_equal(
        nested(config, "cost_policy", "max_unapproved_recurring_cost_eur"),
        0,
        "maximum unapproved recurring cost",
    )


def check_android_baseline(config: dict) -> None:
    if not ANDROID_GRADLE.is_file():
        return

    text = ANDROID_GRADLE.read_text(encoding="utf-8")
    expected_app_id = nested(config, "android_baseline", "application_id")
    expected_min_sdk = nested(config, "android_baseline", "min_sdk")
    expected_target_sdk = nested(config, "android_baseline", "target_sdk")
    expected_java = nested(config, "android_baseline", "java_version")

    actual_app_id = first_regex(text, r'applicationId\s*=\s*"([^"]+)"', "applicationId")
    actual_min_sdk = first_regex(text, r'\bminSdk\s*=\s*(\d+)', "minSdk")
    actual_target_sdk = first_regex(text, r'\btargetSdk\s*=\s*(\d+)', "targetSdk")
    actual_source_java = first_regex(
        text,
        r'sourceCompatibility\s*=\s*JavaVersion\.VERSION_(\d+)',
        "Java sourceCompatibility",
    )
    actual_target_java = first_regex(
        text,
        r'targetCompatibility\s*=\s*JavaVersion\.VERSION_(\d+)',
        "Java targetCompatibility",
    )

    if actual_app_id is not None:
        require_equal(actual_app_id, expected_app_id, "Android applicationId")
    if actual_min_sdk is not None:
        require_equal(int(actual_min_sdk), expected_min_sdk, "Android minSdk")
    if actual_target_sdk is not None:
        require_equal(int(actual_target_sdk), expected_target_sdk, "Android targetSdk")
    if actual_source_java is not None:
        require_equal(int(actual_source_java), expected_java, "Java source compatibility")
    if actual_target_java is not None:
        require_equal(int(actual_target_java), expected_java, "Java target compatibility")

    expected_jbr_version = nested(config, "android_baseline", "ci_gradle_daemon_java")
    expected_jbr_vendor = nested(config, "android_baseline", "ci_gradle_daemon_vendor")
    daemon_config = ROOT / "gradle" / "gradle-daemon-jvm.properties"
    require_file(daemon_config)
    if daemon_config.is_file():
        daemon_text = daemon_config.read_text(encoding="utf-8")
        if f"toolchainVersion={expected_jbr_version}" not in daemon_text:
            fail("Gradle daemon JDK version differs from protected CI toolchain")
        if f"toolchainVendor={str(expected_jbr_vendor).upper()}" not in daemon_text:
            fail("Gradle daemon JVM vendor differs from protected CI toolchain")

    expected_variants = nested(config, "android_baseline", "build_variants") or []
    variant_patterns = {
        "debug": r"(?m)^\s*debug\s*\{",
        "release": r"(?m)^\s*release\s*\{",
        "staging": r'create\("staging"\)\s*\{',
    }
    for variant in expected_variants:
        pattern = variant_patterns.get(variant)
        if pattern is None:
            fail(f"guard has no validation rule for configured build variant {variant!r}")
        elif not re.search(pattern, text):
            fail(f"required Android build variant is missing: {variant}")


def check_manual_magnetra_worker_staging(config: dict) -> None:
    """Guard the version-only manual Cloudflare stage, not a production deploy."""
    stage = nested(config, "cloudflare_worker_stage")
    expected = {
        "staged_secret_version_owner_reported": "ce808b27",
        "active_production_version_owner_reported": "a9df4429",
        "active_traffic_owner_reported_percent": 100,
        "manual_version_upload_workflow": ".github/workflows/stage-magnetra-worker.yml",
        "stage_workflow_has_no_deploy_command": True,
        "stage_workflow_has_required_secret_name_checks": True,
        "worker_code_version_uploaded": True,
        "manual_stage_workflow_run_succeeded_owner_screenshot": True,
        "manual_stage_workflow_run_number_owner_screenshot": 1,
        "manual_stage_workflow_branch_owner_screenshot": "main",
        "manual_stage_workflow_duration_seconds_owner_screenshot": 23,
        "new_code_version_cloudflare_id_verified": True,
        "new_code_version_id_verified_from_actions": "249d6767-f4dc-4f4d-bbf7-f57bea2e5554",
        "read_only_version_inspection_workflow": ".github/workflows/inspect-magnetra-cloudflare-version.yml",
        "new_code_version_required_bindings_verified": True,
        "read_only_version_audit_run": 39047958484,
        "read_only_version_audit_result": "PASS",
        "zero_percent_slot_owner_approved": True,
        "zero_percent_slot_owner_approval_date": "2026-10-17",
        "zero_percent_slot_configured": True,
        "zero_percent_slot_run": 39053562983,
        "zero_percent_slot_verified_by_api": True,
        "candidate_e2e_diagnostic_workflow": ".github/workflows/test-magnetra-candidate-e2e.yml",
        "candidate_e2e_diagnostic_executed": True,
        "candidate_e2e_diagnostic_last_run": 39119359606,
        "candidate_e2e_diagnostic_last_result": "SUCCESS_FOCUSED_EZTV29_BTDIGG_SOURCE_TIMEOUT_HTTP_504",
        "candidate_eztv_recent_original_source_positive_samples_discovered": 2,
        "candidate_btdigg_upstream_error_observed": True,
        "candidate_eztv_upstream_error_observed": True,
        "eztv_rate_limit_minimum_gap_seconds": 3,
        "eztv_rate_limit_as_root_cause_confirmed": False,
        "candidate_e2e_focused_gateway_mode_staged": True,
        "candidate_e2e_override_attribution_verified": True,
        "candidate_e2e_html_search_and_magnet_passed": ["oxtorrent", "torrent9"],
        "candidate_eztv_positive_e2e_verified": True,
        "candidate_eztv_positive_e2e_result_count": 29,
        "candidate_eztv_last_success_run": 39119359606,
        "candidate_btdigg_positive_e2e_verified": True,
        "candidate_btdigg_positive_result_count": 10,
        "btdigg_production_positive_e2e_verified": True,
        "btdigg_production_positive_result_count": 10,
        "btdigg_intermittent_source_unavailability_observed": True,
        "btdigg_differential_run": 39134428856,
        "candidate_btdigg_source_timeout_http_504_observed": True,
        "btdigg_differential_workflow": ".github/workflows/diagnose-btdigg-differential.yml",
        "btdigg_differential_executed": True,
        "btdigg_differential_outcome": "PASS_BOTH_OLD_AND_CANDIDATE_10",
        "btdigg_differential_old_first_no_retry": True,
        "btdigg_gateway_code_changed": False,
        "btdigg_source_timeout_fix_verified": False,
        "btdigg_mobile_observation_date": "2026-10-18",
        "btdigg_mobile_first_search_error_code": "BTDIGG_SOURCE_TIMEOUT",
        "btdigg_mobile_first_search_timeout_approx_seconds": 12,
        "btdigg_mobile_second_search_after_approx_seconds": 60,
        "btdigg_mobile_second_search_real_results_observed": True,
        "btdigg_mobile_same_search_query_confirmed": None,
        "btdigg_mobile_persistent_reliability_proven": False,
        "btdigg_timeout_physical_root_cause_identified": False,
        "btdigg_next_diagnostic": "DNS/TCP/TLS/TTFB",
        "btdigg_next_diagnostic_executed": False,
        "btdigg_next_diagnostic_requires_owner_approval": True,
        "current_master_prompt": "docs/MAGNETRA_MASTER_PROMPT_2026-10-21.md",

        "candidate_btdigg_last_diagnostic_run": 39134428856,
        "candidate_e2e_verified_provider_ids": ["btdigg", "eztvx", "oxtorrent", "torrent9"],
        "candidate_all_46_providers_e2e_verified": False,
        "eztv_min_gap_mitigation_success_observed": True,
        "candidate_btdigg_e2e_observed": True,
        "zero_percent_deployment_workflow": ".github/workflows/configure-magnetra-zero-percent.yml",
        "zero_percent_target_traffic_percent": 0,
        "zero_percent_rollback_traffic_percent": 100,
        "zero_percent_no_fractional_fallback": True,
        "active_100_percent_after_stage_reverified": True,
        "staged_worker_authenticated_test_passed": True,
        "canary_rollout_approved": True,
        "canary_approval_date": "2026-10-19",
        "canary_approval_target_percent": 5,
        "canary_rollout_manual_workflow": ".github/workflows/deploy-magnetra-canary-5.yml",
        "canary_deployment_completed": True,
        "canary_run_id": 39234183618,
        "canary_postflight_95_5_verified": True,
        "canary_active_candidate_traffic_percent": 5,
        "canary_active_old_traffic_percent": 95,
        "canary_readonly_e2e_workflow": ".github/workflows/verify-magnetra-canary-e2e.yml",
        "canary_readonly_e2e_completed": True,
        "canary_readonly_e2e_run_id": 39241165033,
        "canary_readonly_html_results": {"oxtorrent": 3, "torrent9": 3},
        "canary_readonly_deferred_magnets_verified": ["oxtorrent", "torrent9"],
        "canary_post_e2e_share_verified_95_5": True,
        "full_promotion_workflow": ".github/workflows/release-magnetra-candidate-100.yml",
        "full_promotion_prepared": True,
        "full_promotion_owner_approved": True,
        "full_promotion_executed": True,
        "full_promotion_run_id": 39243522237,
        "full_promotion_main_commit": "d026ef841f716f000dc8231ef68189a6b75107bc",
        "full_promotion_100_percent_postflight_verified": True,
        "current_production_candidate_traffic_percent": 0,
        "current_rollback_version_traffic_percent": 0,
        "full_promotion_pwa_user_acceptance_confirmed": False,
        "full_promotion_independent_http_smoke_confirmed": False,
        "resolve_fix_staged_version_id": "540b3417-f845-47e8-96bd-856ccc9f1350",
        "resolve_fix_stage_run_id": 39298077357,
        "resolve_fix_staged_source_commit": "c6867647c10bba33db0361178f3380a7ffa48385",
        "resolve_fix_staged_upload_confirmed": True,
        "resolve_fix_staged_binding_audit_passed": True,
        "resolve_fix_binding_audit_run_id": 39303873161,
        "resolve_fix_binding_audit_result": "PASS_540B_BINDINGS_AND_249D100",
        "resolve_fix_staged_version_currently_deployed": True,
        "resolve_fix_staged_audit_workflow": ".github/workflows/inspect-magnetra-resolve-fix-stage.yml",
        "resolve_fix_zero_slot_workflow": ".github/workflows/magnetra-resolve-fix-zero-slot.yml",
        "resolve_fix_zero_slot_prepared": True,
        "resolve_fix_zero_slot_owner_approved": True,
        "resolve_fix_zero_slot_executed": True,
        "resolve_fix_zero_slot_run_id": 39310908577,
        "resolve_fix_zero_e2e_workflow": ".github/workflows/verify-magnetra-fix-zero-e2e.yml",
        "resolve_fix_zero_e2e_prepared": True,
        "resolve_fix_zero_e2e_executed": True,
        "resolve_fix_zero_e2e_run_id": 39311804881,
        "resolve_fix_staged_e2e_verified": True,
        "resolve_fix_staged_e2e_oxtorrent_results": 50,
        "resolve_fix_staged_e2e_torrent9_results": 20,
        "resolve_fix_staged_e2e_magnets_verified": ["oxtorrent", "torrent9"],
        "resolve_fix_staged_asset_attribution_verified": True,
        "resolve_fix_canary_workflow": ".github/workflows/magnetra-resolve-fix-canary-5.yml",
        "resolve_fix_canary_prepared": True,
        "resolve_fix_canary_owner_approved": True,
        "resolve_fix_canary_executed": True,
        "resolve_fix_canary_run_id": 39323736403,
        "resolve_fix_canary_postflight_95_5_verified": True,
        "resolve_fix_current_active_249d_traffic_percent": 0,
        "resolve_fix_current_540b_traffic_percent": 0,
        "resolve_fix_canary_e2e_workflow": ".github/workflows/verify-magnetra-fix-canary-5-e2e.yml",
        "resolve_fix_canary_e2e_prepared": True,
        "resolve_fix_canary_e2e_executed": True,
        "resolve_fix_canary_e2e_run_id": 39324007635,
        "resolve_fix_canary_e2e_verified": True,
        "resolve_fix_canary_e2e_oxtorrent_results": 50,
        "resolve_fix_canary_e2e_torrent9_results": 20,
        "resolve_fix_canary_e2e_immutable_assets_verified": True,
        "resolve_fix_canary_e2e_provider_catalog_verified": 46,
        "resolve_fix_canary_e2e_resolved_magnets": ["oxtorrent","torrent9"],
        "resolve_fix_canary_user_acceptance_confirmed": False,
        "resolve_fix_rollout_owner_approved": True,
        "resolve_fix_rollout_executed": True,
        "resolve_fix_full_promotion_workflow": ".github/workflows/magnetra-resolve-fix-full-100.yml",
        "resolve_fix_full_promotion_prepared": True,
        "resolve_fix_full_promotion_owner_approved": True,
        "resolve_fix_full_promotion_owner_approval_date": "2026-10-20",
        "resolve_fix_full_promotion_executed": True,
        "resolve_fix_full_promotion_postflight_verified": True,
        "resolve_fix_full_promotion_run_id": 39337836125,
        "resolve_fix_full_promotion_workflow_conclusion": "FAILURE_AT_FIRST_PUBLIC_JS_HASH_POSTFLIGHT",
        "resolve_fix_full_promotion_readonly_diagnostic_workflow": ".github/workflows/magnetra-public-postflight-diagnostic.yml",
        "resolve_fix_full_promotion_readonly_diagnostic_run_id": 39338307381,
        "resolve_fix_full_promotion_readonly_diagnostic_result": "PASS_540B100_PUBLIC_APPJS_46_CATALOG_AND_TWO_PROVIDER_RESOLVES",
        "resolve_fix_full_promotion_public_asset_sha256_verified": True,
        "resolve_fix_full_promotion_public_resolve_verified": ["oxtorrent", "torrent9"],
        "resolve_fix_full_promotion_initial_asset_mismatch_observed": True,
        "resolve_fix_full_promotion_asset_mismatch_root_cause_proven": False,
        "resolve_fix_full_promotion_iphone_acceptance_confirmed": False,
        "relevance_fix_main_commit": "83e1659538e037a12f4bf8044d2cb52f89e72d7f",
        "relevance_fix_staged_version_id": "136c1425-0070-48db-b995-5708bd35bb75",
        "relevance_fix_stage_run_id": 39450609144,
        "relevance_fix_stage_uploaded": True,
        "relevance_fix_stage_binding_audit_run_id": 39451169718,
        "relevance_fix_stage_binding_audit_passed": True,
        "relevance_fix_stage_override_asset_verified": True,
        "relevance_fix_current_source_version_id": "540b3417-f845-47e8-96bd-856ccc9f1350",
        "relevance_fix_current_source_traffic_percent": 0,
        "relevance_fix_current_staged_traffic_percent": 0,
        "relevance_fix_zero_slot_workflow": ".github/workflows/magnetra-relevance-136c-zero-slot.yml",
        "relevance_fix_zero_slot_prepared": True,
        "relevance_fix_zero_slot_owner_dispatched": True,
        "relevance_fix_zero_slot_executed": True,
        "relevance_fix_zero_slot_e2e_verified": True,
        "relevance_fix_title_query_e2e_verified": True,
        "relevance_fix_iphone_search_acceptance_confirmed": True,
        "relevance_fix_zero_slot_run_id": 39475416019,
        "relevance_fix_zero_slot_workflow_conclusion": "FAILURE_AT_FIRST_STAGED_APP_JS_HASH_POSTFLIGHT",
        "relevance_fix_zero_slot_metadata_verified": True,
        "relevance_fix_independent_asset_e2e_run_id": 39475837891,
        "relevance_fix_independent_screenshot_source_e2e_run_id": 39476148621,
        "relevance_fix_screenshot_source_e2e_providers": ["torrent9","oxtorrent","ytsmx"],
        "relevance_fix_screenshot_source_e2e_matches": 4,
        "relevance_fix_screenshot_source_e2e_excluded": 70,
        "relevance_fix_screenshot_source_e2e_provider_errors": 0,
        "relevance_fix_prior_two_sources_e2e_providers": ["knaben","torrentscsv"],
        "relevance_fix_prior_two_sources_e2e_matches": 89,
        "relevance_fix_prior_two_sources_e2e_excluded": 1,
        "relevance_fix_prior_two_sources_e2e_errors": 0,
        "relevance_fix_canary_workflow": ".github/workflows/magnetra-relevance-136c-canary-5.yml",
        "relevance_fix_canary_prepared": True,
        "relevance_fix_canary_executed": True,
        "relevance_fix_canary_postflight_verified": True,
        "relevance_fix_canary_rollback_prepared": True,
        "relevance_fix_canary_run_id": 39482838883,
        "relevance_fix_canary_readonly_e2e_run_id": 39484084015,
        "relevance_fix_canary_readonly_e2e_verified": True,
        "relevance_fix_canary_live_knaben_torrentscsv_matches": 89,
        "relevance_fix_canary_live_knaben_torrentscsv_excluded": 1,
        "relevance_fix_canary_live_torrent9_oxtorrent_yts_matches": 4,
        "relevance_fix_canary_live_torrent9_oxtorrent_yts_excluded": 70,
        "relevance_fix_canary_live_five_provider_errors": 0,
        "relevance_fix_full_promotion_workflow": ".github/workflows/magnetra-relevance-136c-full-100.yml",
        "relevance_fix_full_promotion_prepared": True,
        "relevance_fix_full_promotion_dispatched": True,
        "relevance_fix_full_promotion_executed": True,
        "relevance_fix_full_promotion_postflight_verified": True,
        "relevance_fix_full_restore_prepared": True,
        "relevance_fix_full_promotion_attempt_run_id": 39495655870,
        "relevance_fix_full_promotion_attempt_conclusion": "FAILURE_BEFORE_TRAFFIC_WRITE",
        "relevance_fix_full_promotion_preflight_abort_reason": "TORRENT9_OXTORRENT_TIMEOUT",
        "relevance_fix_full_promotion_first_attempt_traffic_write_executed": False,
        "relevance_fix_full_promotion_readonly_diagnostic_run_id": 39496009852,
        "relevance_fix_full_promotion_readonly_diagnostic_540b_percent": 95,
        "relevance_fix_full_promotion_readonly_diagnostic_136c_percent": 5,
        "relevance_fix_full_promotion_readonly_diagnostic_yts_valid_matches": 4,
        "relevance_fix_full_promotion_readonly_diagnostic_timeouts": ["torrent9","oxtorrent"],
        "relevance_fix_full_promotion_timeout_isolation_prepared": True,
        "relevance_fix_full_promotion_success_run_id": 39500459736,
        "relevance_fix_full_promotion_success_run_conclusion": "SUCCESS",
        "relevance_fix_full_promotion_public_independent_audit_run_id": 39500843622,
        "relevance_fix_full_promotion_public_independent_audit_conclusion": "SUCCESS",
        "relevance_fix_full_promotion_public_app_js_sha256_prefix": "ca9c44f311aa00f0",
        "relevance_fix_full_promotion_public_app_js_bytes": 28637,
        "relevance_fix_full_promotion_public_query": "the good dinosaur 2015",
        "relevance_fix_full_promotion_public_matching_results": 93,
        "relevance_fix_full_promotion_public_excluded_offtopic": 71,
        "relevance_fix_full_promotion_public_provider_errors": 0,
        "relevance_fix_full_promotion_public_tested_provider_ids": ["knaben","torrentscsv","torrent9","oxtorrent","ytsmx"],
        "relevance_fix_full_promotion_public_provider_counts": {"knaben":77,"torrentscsv":12,"torrent9":0,"oxtorrent":0,"ytsmx":4},
        "relevance_fix_full_promotion_public_title_gate_verified": True,
        "relevance_fix_full_promotion_public_catalog_ids_verified": 46,
        "relevance_fix_full_promotion_rollback_540b_share": 0,
        "relevance_fix_full_promotion_readonly_workflow": ".github/workflows/verify-relevance-136c-full-public-readonly.yml",
        "auto_pause_source_main_commit": "fc3bceb2f56c59bf9aa95667cb9b95a827a4faf9",
        "auto_pause_new_candidate_version": "c86c9a32-31fd-4952-86ed-b35f1763b342",
        "auto_pause_original_stable_version": "136c1425-0070-48db-b995-5708bd35bb75",
        "auto_pause_single_action_attempt_run_id": 39510888059,
        "auto_pause_single_action_conclusion": "FAILURE_AFTER_ZERO_SHARE_BEFORE_FULL_WRITE",
        "auto_pause_slot_136c_percent": 0,
        "auto_pause_slot_c86c_percent": 100,
        "auto_pause_candidate_js_verified": True,
        "auto_pause_candidate_css_verified": True,
        "auto_pause_candidate_html_root_verified": True,
        "auto_pause_html_original_request_redirect_status": 307,
        "auto_pause_html_cloudflare_beacon_source_equivalence_proven": True,
        "auto_pause_html_readonly_diagnostic_run_id": 39511936377,
        "auto_pause_resume_workflow": ".github/workflows/magnetra-auto-pause-resume-c86c.yml",
        "auto_pause_resume_prepared": True,
        "auto_pause_resume_dispatched": True,
        "auto_pause_resume_full_executed": True,
        "auto_pause_resume_full_postflight_verified": True,
        "auto_pause_manual_restore_prepared": True,
        "auto_pause_resume_success_run_id": 39516593949,
        "auto_pause_resume_success_run_conclusion": "SUCCESS",
        "auto_pause_public_js_sha_prefix": "9998e0130b19ece9",
        "auto_pause_public_css_sha_prefix": "1c7080d499b00207",
        "auto_pause_public_html_source_sha_prefix": "6e6e2ca3388a5ce7",
        "auto_pause_public_html_cf_beacon_verified": True,
        "auto_pause_new_app_iphone_acceptance_confirmed": False,
        "btdigg_patch_rock64_install_user_output_received": True,
        "resolve_fix_btdigg_rate_limit_root_cause_identified": False,
        "resolve_fix_btdigg_429_unchanged_by_resolve_fix": True,
        "resolve_fix_rollback_to_249d_live_executed": False,
        "resolve_fix_rollback_249d_100_540b_0_guarded": True,
        "canary_rollback_verified": False,
        "production_worker_promotion_completed": True,
        "worker_code_version_activated": True,
        "requires_binding_review_before_activation": True,
        "rollout_rollback_version_owner_reported": "a9df4429",
        "worker_to_tunnel_authenticated_e2e_confirmed": True,
    }
    if not isinstance(stage, dict):
        fail("Cloudflare staged Worker state is missing.")
        return
    for key, value in expected.items():
        require_equal(stage.get(key), value, "cloudflare_worker_stage." + key)
    relevance_zero = ROOT / ".github/workflows/magnetra-relevance-136c-zero-slot.yml"
    require_file(relevance_zero)
    if relevance_zero.is_file():
        body = relevance_zero.read_text(encoding="utf8")
        for marker in ("workflow_dispatch:", "github.ref == 'refs/heads/main'",
                       "magnetra-production-traffic-change", "default: CANCEL",
                       "CONFIRM_540B100_136C0_SLOT_AND_READONLY_E2E",
                       "scripts/check-project-invariants.py",
                       "scripts/deploy_magnetra_relevance_136c_slot.py"):
            if marker not in body:
                fail("136c slot must remain owner-gated: " + marker)
        for forbidden in ("push:", "schedule:", "[deploy-pwa]",
                          "wrangler versions upload", "wrangler deploy",
                          "wrangler secret put"):
            if forbidden in body:
                fail("136c zero slot must never auto-deploy or upload: " + forbidden)
    relevance_source = ROOT / "scripts/deploy_magnetra_relevance_136c_slot.py"
    relevance_test = ROOT / "scripts/test_magnetra_relevance_136c_slot.py"
    require_file(relevance_source)
    require_file(relevance_test)
    if relevance_source.is_file():
        source = relevance_source.read_text(encoding="utf8")
        for marker in ("136c1425-0070-48db-b995-5708bd35bb75",
                       "CONFIRM_540B100_136C0_SLOT_AND_READONLY_E2E",
                       "PRODUCTION_REMAINS_540B_100", 'hashlib.sha256(local).digest()', "NEW_IMMUTABLE_PWA_ASSETS",
                       "expected.issubset(actual)", "excludedOffTopic"):
            if marker not in source:
                fail("136c slot provenance/relevance safety gate missing: " + marker)
    relevance_canary = ROOT / ".github/workflows/magnetra-relevance-136c-canary-5.yml"
    require_file(relevance_canary)
    if relevance_canary.is_file():
        body = relevance_canary.read_text(encoding="utf8")
        for marker in ("workflow_dispatch:", "github.ref == 'refs/heads/main'",
                       "magnetra-production-traffic-change", "default: CANCEL",
                       "CONFIRM_RELEVANCE_136C_CANARY_5",
                       "CONFIRM_RESTORE_540B100_136C0",
                       "scripts/check-project-invariants.py",
                       "scripts/deploy_magnetra_relevance_136c_canary.py"):
            if marker not in body:
                fail("136c canary must remain manually gated: " + marker)
        for forbidden in ("push:", "schedule:", "[deploy-pwa]",
                          "wrangler versions upload", "wrangler deploy",
                          "wrangler secret put"):
            if forbidden in body:
                fail("136c canary must not auto-deploy or upload: " + forbidden)
    relevance_canary_source = ROOT / "scripts/deploy_magnetra_relevance_136c_canary.py"
    relevance_canary_test = ROOT / "scripts/test_magnetra_relevance_136c_canary.py"
    require_file(relevance_canary_source)
    require_file(relevance_canary_test)
    if relevance_canary_source.is_file():
        source = relevance_canary_source.read_text(encoding="utf8")
        for marker in ("CONFIRM_RELEVANCE_136C_CANARY_5",
                       "CONFIRM_RESTORE_540B100_136C0",
                       'CURRENT+"@95%"', 'NEW+"@5%"',
                       'CURRENT+"@100%"', 'NEW+"@0%"',
                       "STAGED_ASSET_SHA_MISMATCH_NO_WRITE"):
            if marker not in source:
                fail("136c canary/restore guard missing: " + marker)
    relevance_public_audit = ROOT / ".github/workflows/verify-relevance-136c-full-public-readonly.yml"
    relevance_public_script = ROOT / "scripts/verify_relevance_136c_full_public_readonly.py"
    require_file(relevance_public_audit)
    require_file(relevance_public_script)
    if relevance_public_audit.is_file():
        audit_body = relevance_public_audit.read_text(encoding="utf8")
        for marker in ("workflow_dispatch:", "github.ref == 'refs/heads/main'",
                       "scripts/check-project-invariants.py",
                       "scripts/verify_relevance_136c_full_public_readonly.py"):
            if marker not in audit_body:
                fail("136c full public audit must remain explicitly manual and read only: " + marker)
        for forbidden in ("push:", "schedule:", "wrangler deploy",
                          "wrangler versions deploy", "wrangler versions upload",
                          "wrangler secret put", "[deploy-pwa]"):
            if forbidden in audit_body:
                fail("136c full public audit must not deploy or auto-run: " + forbidden)
    if relevance_public_script.is_file():
        audit_source = relevance_public_script.read_text(encoding="utf8")
        for marker in ("EXPECTED={CURRENT:0,NEW:100}", "PUBLIC_APP_JS",
                       "PUBLIC_IRRELEVANT_TITLE_LEAK", "PUBLIC_PER_SOURCE_COUNTS_DISAGREE",
                       "READ_ONLY_FULL_POSTFLIGHT"):
            if marker not in audit_source:
                fail("136c public audit immutable/provenance checks missing: " + marker)
    relevance_full = ROOT / ".github/workflows/magnetra-relevance-136c-full-100.yml"
    require_file(relevance_full)
    if relevance_full.is_file():
        body = relevance_full.read_text(encoding="utf8")
        for marker in ("workflow_dispatch:", "github.ref == 'refs/heads/main'",
                       "magnetra-production-traffic-change", "default: CANCEL",
                       "CONFIRM_RELEVANCE_136C_FULL_100",
                       "CONFIRM_RESTORE_540B_FROM_136C_FULL_100",
                       "scripts/check-project-invariants.py",
                       "scripts/deploy_magnetra_relevance_136c_full.py"):
            if marker not in body:
                fail("136c full release must remain manual and guarded: " + marker)
        for forbidden in ("push:", "schedule:", "[deploy-pwa]",
                          "wrangler versions upload", "wrangler deploy",
                          "wrangler secret put"):
            if forbidden in body:
                fail("136c full release cannot auto-deploy/upload: " + forbidden)
    relevance_full_source = ROOT / "scripts/deploy_magnetra_relevance_136c_full.py"
    require_file(relevance_full_source)
    require_file(ROOT / "scripts/test_magnetra_relevance_136c_full.py")
    if relevance_full_source.is_file():
        source = relevance_full_source.read_text(encoding="utf8")
        for marker in ("CONFIRM_RELEVANCE_136C_FULL_100",
                       "CONFIRM_RESTORE_540B_FROM_136C_FULL_100",
                       'CURRENT+"@0%"', 'NEW+"@100%"',
                       'CURRENT+"@100%"', 'NEW+"@0%"',
                       "SCREENSHOT_OFFTOPIC_LEAK", "read_only_preflight",
                       "UNKNOWN_OR_CONCURRENT_DEPLOYMENT_NO_AUTO_ROLLBACK",
                       "POSTFLIGHT_PUBLIC_ASSET_SHA_UNVERIFIED",
                       'err.get("code")!="TIMEOUT"',
                       "SOURCE_AVAILABILITY_DEGRADED",
                       "SCREENSHOT_NO_POSITIVE_SAMPLE",
                       "SCREENSHOT_OFFTOPIC_LEAK",
                       "SCREENSHOT_TIMEOUT_NOT_TRUTHFULLY_REPORTED"):
            if marker not in source:
                fail("136c full release safety or source provenance guard missing: " + marker)
    fix_full = ROOT / ".github/workflows/magnetra-resolve-fix-full-100.yml"
    require_file(fix_full)
    if fix_full.is_file():
        body = fix_full.read_text(encoding="utf8")
        for marker in ("workflow_dispatch:", "github.ref == 'refs/heads/main'",
                       "magnetra-production-traffic-change", "default: CANCEL",
                       "CONFIRM_PROMOTE_FIX_540B_100",
                       "CONFIRM_RESTORE_249D_FROM_FIX_540B_100",
                       "python3 scripts/check-project-invariants.py",
                       "python3 scripts/deploy_magnetra_fix_full_100.py"):
            if marker not in body:
                fail("540b full release must remain owner-gated: " + marker)
        for forbidden in ("push:", "schedule:", "[deploy-pwa]",
                          "wrangler versions upload", "wrangler deploy",
                          "wrangler secret put"):
            if forbidden in body:
                fail("540b full release must never auto-deploy or upload: " + forbidden)
    fix_public_diag = ROOT / ".github/workflows/magnetra-public-postflight-diagnostic.yml"
    require_file(fix_public_diag)
    if fix_public_diag.is_file():
        body = fix_public_diag.read_text(encoding="utf8")
        if "workflow_dispatch:" not in body or "scripts/diagnose_magnetra_public_postflight.py" not in body:
            fail("Read-only 540b postflight diagnostic must remain manually dispatched.")
        for forbidden in ("push:", "schedule:", "wrangler versions deploy",
                          "wrangler deploy", "wrangler secret put"):
            if forbidden in body:
                fail("Read-only 540b postflight diagnostic must never auto-deploy: " + forbidden)
    require_file(ROOT / "scripts/diagnose_magnetra_public_postflight.py")
    full_script = ROOT / "scripts/deploy_magnetra_fix_full_100.py"
    require_file(full_script)
    if full_script.is_file():
        text = full_script.read_text(encoding="utf8")
        for marker in ("FIVE", "FULL", "ZERO", "verify_versions_immutable_assets",
                       "verify_provider_catalog", "verify_original_sources",
                       "UNKNOWN_THIRD_OR_MISSING_VERSION_REFUSED", "confirm_postflight"):
            if marker not in text:
                fail("540b full release script is missing a critical guard: " + marker)
    prompt_file = ROOT / stage.get("current_master_prompt", "")
    require_file(prompt_file)
    if prompt_file.is_file():
        prompt_text = prompt_file.read_text(encoding="utf8")
        for marker in ("BTDIGG_SOURCE_TIMEOUT", "MAGNETRA_GATEWAY_TOKEN",
                       "46", "PR #105",
                       "9c3930f406078ee744e0473b2093ded9b91cead7",
                       "c86c9a32-31fd-4952-86ed-b35f1763b342",
                       "Instalat pe Rock64: CONFIRMAT",
                       "rock64/update-btdigg.sh",
                       "9c3930f406078ee744e0473b2093ded9b91cead7"):
            if marker not in prompt_text:
                fail("Current complete handoff prompt lacks critical evidence: " + marker)

    btdigg_workflow = ROOT / ".github/workflows/diagnose-btdigg-differential.yml"
    require_file(btdigg_workflow)
    if btdigg_workflow.is_file():
        body = btdigg_workflow.read_text(encoding="utf8")
        for marker in ("workflow_dispatch:", "github.ref == 'refs/heads/main'",
                       "COMPARE_OLD_THEN_CANDIDATE",
                       "Explicit BTDigg diagnostic approval before network use",
                       "python3 scripts/check-project-invariants.py",
                       "python3 scripts/diagnose-btdigg-production-vs-candidate.py"):
            if marker not in body:
                fail("BTDigg read-only diagnostic must be manual with gate: " + marker)
        for forbidden in ("push:", "schedule:", "wrangler versions deploy",
                          "wrangler deploy", "[deploy-pwa]", "curl --request POST"):
            if forbidden in body:
                fail("BTDigg diagnostic must never auto-deploy or post: " + forbidden)
    btdigg_script = ROOT / "scripts/diagnose-btdigg-production-vs-candidate.py"
    require_file(btdigg_script)
    if btdigg_script.is_file():
        source = btdigg_script.read_text(encoding="utf8")
        for marker in ('COMPARE_OLD_THEN_CANDIDATE', 'e2e.check_deployment()',
                       'e2e.check_routing_fingerprint()', 'check_one_version(candidate=False)',
                       'if old_status != "PASS":', 'check_one_version(candidate=True)'):
            if marker not in source:
                fail("BTDigg diagnostic missing fail-closed source gating: " + marker)
        for forbidden in ("subprocess.run(", "urllib.request.urlretrieve",
                          "wrangler versions deploy", "time.sleep("):
            if forbidden in source:
                fail("BTDigg diagnostic must not mutate or retry source requests: " + forbidden)

    candidate_e2e_workflow = ROOT / ".github/workflows/test-magnetra-candidate-e2e.yml"
    require_file(candidate_e2e_workflow)
    if candidate_e2e_workflow.is_file():
        e2e_wf = candidate_e2e_workflow.read_text(encoding="utf8")
        for marker in ("workflow_dispatch:", "github.ref == 'refs/heads/main'",
                       "RUN_READONLY_E2E", "python3 scripts/check-project-invariants.py",
                       "python3 scripts/check-magnetra-candidate-e2e.py",
                       "Mandatory manual approval before any network request",
                       "FOCUSED_GATEWAYS", "MAGNETRA_E2E_SCOPE"):
            if marker not in e2e_wf:
                fail("Candidate E2E approval/diagnostic guard missing: " + marker)
        for forbidden in ("push:", "schedule:", "wrangler deploy",
                          "wrangler versions deploy", "curl --request POST",
                          "npm run deploy", "[deploy-pwa]"):
            if forbidden in e2e_wf:
                fail("Candidate E2E workflow must remain manual, non-deploying: " + forbidden)
    e2e_script = ROOT / "scripts/check-magnetra-candidate-e2e.py"
    require_file(e2e_script)
    if e2e_script.is_file():
        e2e_txt = e2e_script.read_text(encoding="utf8")
        for marker in ('EZTV_ZERO_SAMPLE', 'check_eztv_positive()', 'discover_recent_eztv_ids()',
                       'check_btdigg_observational()'):
            if marker not in e2e_txt:
                fail("Candidate E2E must distinguish valid EZTV zero from positive data: " + marker)
        for marker in ('Cloudflare-Workers-Version-Overrides', 'check_routing_fingerprint()',
                       'check_resolve(provider, items)', 'check_deployment()',
                       'MAGNETRA_E2E_READONLY_APPROVAL', 'EZTV_MIN_GAP_SECONDS',
                       'safe_provider_error_code', 'EZTV_MAX_POSITIVE_SAMPLES'):
            if marker not in e2e_txt:
                fail("Candidate E2E script missing safe gate: " + marker)
        for forbidden in ('subprocess.run(', 'wrangler versions deploy', 'urllib.request.urlretrieve'):
            if forbidden in e2e_txt:
                fail("Candidate E2E script must not deploy or download torrent data: " + forbidden)

    zero_workflow = ROOT / ".github/workflows/configure-magnetra-zero-percent.yml"
    zero_script = ROOT / "scripts/deploy_magnetra_zero_percent.py"
    require_file(zero_workflow)
    require_file(zero_script)
    if zero_workflow.is_file():
        body = zero_workflow.read_text(encoding="utf8")
        for marker in ("workflow_dispatch:", "github.ref == 'refs/heads/main'",
                       "CONFIRM_OLD_100_NEW_0",
                       "python3 scripts/check-project-invariants.py",
                       "python3 scripts/deploy_magnetra_zero_percent.py"):
            if marker not in body:
                fail("zero-percent manual gate missing: " + marker)
        auth_step = body.find("Explicit owner confirmation gate (before any Cloudflare calls)")
        execution_step = body.find("python3 scripts/deploy_magnetra_zero_percent.py")
        if auth_step < 0 or execution_step < 0 or auth_step >= execution_step:
            fail("zero-percent manual approval validation must run before Cloudflare requests")
        if "if: github.ref == 'refs/heads/main' && inputs.confirm_zero_percent" in body:
            fail("zero-percent invalid approval must FAIL clearly, not silently SKIP")
        if "OWNER_CHOICE: ${{ inputs.confirm_zero_percent }}" not in body:
            fail("zero-percent manual approval must use the explicit workflow input")
        for forbidden in ("push:", "schedule:", "wrangler deploy",
                          "[deploy-pwa]"):
            if forbidden in body:
                fail("zero-percent manual workflow has unsafe automatic/deploy marker: " + forbidden)
    if zero_script.is_file():
        script = zero_script.read_text(encoding="utf8")
        for marker in ('VERSION + "@0%"', 'old + "@100%"',
                       '_recover(old)', '"CLOUDFLARE_API_TOKEN"'):
            if marker not in script:
                fail("zero-percent guarded script missing: " + marker)
        if '@0.01%' in script or '@1%' in script:
            fail("zero-percent slot must NEVER substitute positive traffic")

    inspector = ROOT / ".github/workflows/inspect-magnetra-cloudflare-version.yml"
    require_file(inspector)
    if inspector.is_file():
        body = inspector.read_text(encoding="utf8")
        for marker in ("workflow_dispatch:", "github.ref == 'refs/heads/main'",
                       "python3 scripts/check-project-invariants.py",
                       "python3 scripts/inspect_cloudflare_version.py"):
            if marker not in body:
                fail("read-only version inspector missing: " + marker)
        for forbidden in ("wrangler versions upload", "wrangler deploy",
                          "wrangler versions deploy", "curl -X POST", "curl --request POST"):
            if forbidden in body:
                fail("read-only version inspector would mutate Cloudflare: " + forbidden)

    target = ROOT / ".github/workflows/stage-magnetra-worker.yml"
    require_file(target)
    if target.is_file():
        txt = target.read_text(encoding="utf8")
        required = (
            "workflow_dispatch:",
            "github.ref == 'refs/heads/main'",
            "python3 scripts/check-project-invariants.py",
            "wrangler@4.102.0 versions upload",
            "--keep-vars",
            "'BTDIGG_GATEWAY_TOKEN','MAGNETRA_GATEWAY_TOKEN'",
            "--dry-run",
            "zero production traffic",
        )
        for token in required:
            if token not in txt:
                fail("manual Cloudflare staging safety guard missing: " + token)
        forbidden = ("wrangler versions deploy", "wrangler secret put",
                     "wrangler@4.102.0 deploy --config worker/.wrangler-stage-only.jsonc --yes")
        for token in forbidden:
            if token in txt:
                fail("manual Cloudflare stage would activate traffic or credentials: " + token)


def check_workflow_guards(config: dict) -> None:
    command = nested(config, "delivery", "invariant_check_command")
    workflows = nested(config, "delivery", "guarded_workflows") or []

    for relative in workflows:
        path = ROOT / relative
        require_file(path)
        if not path.is_file() or not command:
            continue

        text = path.read_text(encoding="utf-8")
        if "./gradlew" in text and ("distribution: 'jetbrains'" not in text or "java-version: '21'" not in text):
            fail(f"{relative}: missing JBR 21 Gradle daemon setup required by gradle/gradle-daemon-jvm.properties")
        guard_index = text.find(command)
        if guard_index < 0:
            fail(f"{relative}: invariant guard command is missing")
            continue

        sensitive_markers = (
            "./gradlew",
            "npm run build",
            "pnpm build",
            "yarn build",
            "wrangler deploy",
            "pages deploy",
            "base64-to-file@",
        )
        for marker in sensitive_markers:
            marker_index = text.find(marker)
            if marker_index >= 0 and guard_index > marker_index:
                fail(
                    f"{relative}: invariant guard must run before sensitive step containing {marker!r}"
                )

    workflows_dir = ROOT / ".github" / "workflows"
    configured = {str(Path(p)) for p in workflows}
    if workflows_dir.is_dir():
        for path in sorted(workflows_dir.glob("*.y*ml")):
            text = path.read_text(encoding="utf-8")
            has_build_or_deploy = any(
                marker in text
                for marker in ("./gradlew", "npm run build", "pnpm build", "yarn build", "wrangler deploy")
            )
            if has_build_or_deploy:
                relative = str(path.relative_to(ROOT))
                if relative not in configured:
                    fail(
                        f"{relative}: build/deploy workflow is not listed in delivery.guarded_workflows"
                    )


def extract_crons() -> list[str]:
    results: list[str] = []
    workflows_dir = ROOT / ".github" / "workflows"
    if not workflows_dir.is_dir():
        return results
    cron_re = re.compile(r"""\bcron\s*:\s*['"]?([^'"\n#]+)""")
    for path in workflows_dir.glob("*.y*ml"):
        text = path.read_text(encoding="utf-8")
        for match in cron_re.finditer(text):
            results.append(match.group(1).strip())
    return sorted(set(results))


def check_crons(config: dict) -> None:
    allowed = sorted(nested(config, "delivery", "allowed_cron_expressions") or [])
    actual = extract_crons()
    if actual != allowed:
        fail(f"cron schedules differ from invariant: expected {allowed!r}, found {actual!r}")


def iter_repo_files():
    ignored_parts = {".git", ".gradle", "build", "node_modules", "dist", ".idea"}
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(ROOT)
        if any(part in ignored_parts for part in relative.parts):
            continue
        yield path, relative


def check_forbidden_files(config: dict) -> None:
    forbidden_globs = nested(config, "cleanup", "forbidden_globs") or []

    for path, relative in iter_repo_files():
        rel = relative.as_posix()
        for pattern in forbidden_globs:
            if fnmatch.fnmatch(path.name, pattern) or fnmatch.fnmatch(rel, pattern):
                fail(f"forbidden temporary/debug artifact committed: {rel}")
                break

        lower_name = path.name.lower()
        if lower_name == ".env" or (
            lower_name.startswith(".env.") and lower_name not in {".env.example", ".env.sample"}
        ):
            fail(f"real environment file must not be committed: {rel}")

        if path.suffix.lower() in {".jks", ".keystore", ".p12", ".pfx", ".pem", ".key"}:
            fail(f"private key/keystore-like file must not be committed: {rel}")

        if re.fullmatch(r"(service[-_]?account|credentials)([-_.].*)?\.json", lower_name):
            fail(f"credential/service-account file must not be committed: {rel}")


def check_secret_content(config: dict) -> None:
    if not nested(config, "security", "frontend_must_not_contain_secrets"):
        return

    textual_suffixes = {
        ".kt", ".kts", ".java", ".js", ".jsx", ".ts", ".tsx", ".json", ".yml", ".yaml",
        ".md", ".properties", ".toml", ".xml", ".html", ".css", ".py", ".sh", ".txt"
    }

    secret_patterns = [
        ("private key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
        ("GitHub classic token", re.compile(r"\bghp_[A-Za-z0-9]{30,}\b")),
        ("GitHub fine-grained token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}\b")),
        ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
        ("Stripe live secret", re.compile(r"\bsk_live_[A-Za-z0-9]{20,}\b")),
    ]

    for path, relative in iter_repo_files():
        if path.suffix.lower() not in textual_suffixes:
            continue
        try:
            if path.stat().st_size > 1_000_000:
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            fail(f"could not scan {relative.as_posix()}: {exc}")
            continue

        for label, pattern in secret_patterns:
            if pattern.search(text):
                fail(f"possible {label} committed in {relative.as_posix()}")

        if relative.parts and relative.parts[0] == "web":
            if re.search(
                r"\bVITE_[A-Z0-9_]*(?:SECRET|PASSWORD|PRIVATE_KEY|ACCESS_TOKEN)[A-Z0-9_]*\b",
                text,
            ):
                fail(
                    f"frontend references a secret-class VITE_* variable: {relative.as_posix()}"
                )


def check_architecture_roots(config: dict) -> None:
    android_root = nested(config, "architecture", "android_source_root")
    preserve = nested(config, "architecture", "preserve_upstream_android_baseline")
    if preserve is not True:
        fail("architecture.preserve_upstream_android_baseline must remain true")
    if android_root and not (ROOT / android_root).is_dir():
        fail(f"protected Android source root is missing: {android_root}")

    web_root = nested(config, "architecture", "planned_web_source_root")
    worker_root = nested(config, "architecture", "planned_backend_source_root")
    if web_root == android_root or worker_root == android_root:
        fail("PWA/backend roots must remain separate from the protected Android source root")


def check_web_parity_and_companion(config: dict) -> None:
    parity = nested(config, "provider_parity")
    companion = nested(config, "companion")
    if not parity or not companion:
        return

    registry = ROOT / parity["original_registry"]
    catalog = ROOT / parity["web_catalog"]
    source_worker = ROOT / "worker" / "src" / "index.mjs"
    frontend = ROOT / "web" / "app.js"
    web_ci = ROOT / ".github" / "workflows" / "pwa.yml"
    for path in (registry, catalog, source_worker, frontend, web_ci):
        require_file(path)
    if not all(x.is_file() for x in (registry, catalog, source_worker, frontend, web_ci)):
        return

    classes = re.findall(
        r"^\s+([A-Za-z0-9]+)\(networkClient\),$",
        registry.read_text(encoding="utf-8"),
        re.MULTILINE
    )
    expected_ids = set()
    for class_name in classes:
        source = ROOT / "app" / "src" / "main" / "kotlin" / "com" / "prajwalch" / "torrentsearch" / "providers" / (class_name + ".kt")
        require_file(source)
        if not source.is_file():
            continue
        match = re.search(r'override val id\s*=\s*"([^"]+)"', source.read_text(encoding="utf-8"))
        if not match:
            fail("upstream provider has no parseable ID: " + class_name)
        else:
            expected_ids.add(match.group(1))

    raw_catalog = catalog.read_text(encoding="utf-8")
    actual_ids = re.findall(r'^\s+"id": "([^"]+)"', raw_catalog, re.MULTILINE)
    count = parity["required_builtin_count"]
    if len(classes) != count or len(expected_ids) != count:
        fail(f"upstream indexer inventory diverged: expected {count}, registered {len(classes)}, IDs {len(expected_ids)}")
    if len(actual_ids) != count or len(set(actual_ids)) != count:
        fail(f"PWA indexer registry must contain exactly {count} distinct IDs, got {len(actual_ids)}")
    if set(actual_ids) != expected_ids:
        fail(f"PWA indexer registry differs from upstream IDs (missing={sorted(expected_ids-set(actual_ids))}, extra={sorted(set(actual_ids)-expected_ids)})")

    # A registered adapter may ignore its query or return unrelated releases.
    # Reject those rows at the public API without changing source attribution.
    relevance_expected = {
        "query_relevance_gate": "worker/src/query-relevance.mjs",
        "query_relevance_default_title_terms_required": True,
        "query_year_must_appear_in_title_not_upload_date": True,
        "off_topic_rows_must_not_count_as_results": True,
        "off_topic_rejections_are_not_provider_errors": True,
        "query_relevance_exact_identifier_searches_preserved": True,
    }
    for key, value in relevance_expected.items():
        require_equal(parity.get(key), value, "provider_parity." + key)
    relevance_module = ROOT / relevance_expected["query_relevance_gate"]
    relevance_test = ROOT / "worker/test/query-relevance.test.mjs"
    for path in (relevance_module, relevance_test):
        require_file(path)
    if relevance_module.is_file():
        code = relevance_module.read_text(encoding="utf-8")
        for marker in ("relevantTitle", "filterRelevance", "LOOKUP_ID", "expected.every"):
            if marker not in code:
                fail("global query relevance guard missing: " + marker)
    if source_worker.is_file():
        worker_code = source_worker.read_text(encoding="utf-8")
        for marker in ('from "./query-relevance.mjs"', "planSearchQuery(q)",
                       'from "./release-fallback.mjs"', "partitionReleases(found,q,plan)",
                       "exact,alternatives:qualityMatches", "rawCount:item.rawCount",
                       "excludedOffTopic:item.excluded"):
            if marker not in worker_code:
                fail("global Worker relevance enforcement missing: " + marker)
    if frontend.is_file():
        frontend_code = frontend.read_text(encoding="utf-8")
        html = frontend.parent.joinpath("index.html")
        for marker in ("excludedOffTopic", "searchQuality", "MATCHES"):
            if marker not in frontend_code:
                fail("PWA truthful relevance status missing: " + marker)
        if html.is_file() and 'id="searchQuality"' not in html.read_text(encoding="utf-8"):
            fail("PWA quality/status UI is not accessible")

    legacy_specs = ROOT / parity.get("legacy_specs_path", "")
    legacy_module = ROOT / "worker" / "src" / "legacy-adapters.mjs"
    provider_impl = ROOT / "worker" / "src" / "providers.mjs"
    selector_worker = ROOT / "worker" / "test" / "selectors.worker.mjs"
    selector_config = ROOT / "worker" / "test" / "wrangler-selector.jsonc"
    for path in (legacy_specs, legacy_module, provider_impl, selector_worker, selector_config):
        require_file(path)
    if legacy_specs.is_file() and provider_impl.is_file():
        legacy_text = legacy_specs.read_text(encoding="utf-8")
        legacy_ids = set(re.findall(r'^  "([^"]+)": \{', legacy_text, re.MULTILINE))
        expected_count = parity.get("legacy_adapter_count")
        if len(legacy_ids) != expected_count:
            fail(f"legacy provider specs count changed: expected {expected_count}, found {len(legacy_ids)}")
        catalog_active = len(re.findall(r'"ported": true', raw_catalog))
        required_active = parity.get("required_executable_adapter_count")
        if catalog_active != required_active:
            fail(f"active provider adapters changed: expected {required_active}, found {catalog_active}")
        if '"ported": false' in raw_catalog and required_active == count:
            fail("an original indexer was silently marked as missing after full-parity port")
        if "legacySearch(id,q,category,fetcher)" not in provider_impl.read_text(encoding="utf-8"):
            fail("provider registry does not attach the legacy adapter implementations")
        if "deferred_magnet_resolution_required" in parity and parity["deferred_magnet_resolution_required"]:
            if not legacy_module.is_file() or "resolveLegacy" not in legacy_module.read_text(encoding="utf-8"):
                fail("deferred magnet resolver has been removed")
    if selector_config.is_file() and selector_worker.is_file() and web_ci.is_file():
        config_text = selector_config.read_text(encoding="utf-8")
        if '"main": "./selectors.worker.mjs"' not in config_text:
            fail("CI selector validation must use dedicated workerd entrypoint, not PWA assets")
        selector_ci = web_ci.read_text(encoding="utf-8")
        selector_runtime = selector_worker.read_text(encoding="utf-8")
        if (
            'x.checked!==36' not in selector_ci
            or 'x.verified?.includes("btdigg-rock64-worker-fixture")' not in selector_ci
            or 'verified.push("btdigg-rock64-worker-fixture")' not in selector_runtime
        ):
            fail(
                "CI must validate all 35 original selector checks plus the "
                "offline Rock64 workerd gateway/cache fixture (36 total)"
            )

    recovery = nested(config, "provider_recovery")
    if recovery and recovery.get("eztv_api"):
        eztv = recovery["eztv_api"]
        expected = {
            "host": "https://eztvx.to",
            "upstream_api": "https://eztvx.to/api/get-torrents",
            "metadata_lookup": "https://api.tvmaze.com/search/shows",
            "series_only": True,
            "exact_title_match_required": True,
            "exact_imdb_id_required": True,
            "tvmaze_attribution_required": True,
            "external_api_keys_required": False,
            "fabricated_legacy_html_results_forbidden": True,
        }
        for key, value in expected.items():
            require_equal(eztv.get(key), value, "provider_recovery.eztv_api." + key)
        eztv_module = ROOT / "worker" / "src" / "eztv-official-api.mjs"
        eztv_test = ROOT / "worker" / "test" / "eztv-official-api.test.mjs"
        for path in (eztv_module, eztv_test):
            require_file(path)
        if eztv_module.is_file():
            code = eztv_module.read_text(encoding="utf-8")
            for token in (expected["upstream_api"], expected["metadata_lookup"],
                          "exact.length!==1", "imdb_id", "sourceMagnet"):
                if token not in code:
                    fail("EZTV official API parity or attribution guard missing: " + token)
        if provider_impl.is_file() and 'async eztvx(q,category,fetcher)' not in provider_impl.read_text(encoding="utf-8"):
            fail("EZTV must use the original-source official API adapter")
        if frontend.is_file() and 'href="https://www.tvmaze.com"' not in frontend.parent.joinpath("index.html").read_text(encoding="utf-8"):
            fail("PWA must attribute TVmaze title metadata")
    if recovery:
        recovery_path = ROOT / "worker" / "src" / "provider-recovery.mjs"
        recovery_test = ROOT / "worker" / "test" / "provider-recovery.test.mjs"
        for path in (recovery_path, recovery_test):
            require_file(path)
        if recovery_path.is_file():
            recovery_text = recovery_path.read_text(encoding="utf-8")
            if recovery.get("source_links_must_use_catalog_allowlist") and (
                "PROVIDER_MAP.get(id)" not in recovery_text
                or "target.origin!==expected.origin" not in recovery_text
                or 'target.protocol!=="https:"' not in recovery_text
            ):
                fail("provider recovery links must use exact HTTPS catalog origins")
            if recovery.get("auto_retry_rate_limited_sources") is not False:
                fail("do not automatically retry a rate-limited provider")
            if recovery.get("never_relabel_alternative_results") and "RATE_LIMIT" not in recovery_text:
                fail("source error status classifier is missing")
        if source_worker.is_file() and recovery.get("provider_errors_must_report_code"):
            worker_text_recovery = source_worker.read_text(encoding="utf-8")
            if "classifyProviderError(e)" not in worker_text_recovery or "directSearchUrl(id,providerQuery)" not in worker_text_recovery:
                fail("Worker does not expose typed provider errors and exact source recovery URL")
        if frontend.is_file() and recovery.get("clipboard_read_requires_explicit_user_action"):
            frontend_clip = frontend.read_text(encoding="utf-8")
            if ('$("pasteMagnetButton").addEventListener("click"' not in frontend_clip
                    or "navigator.clipboard.readText()" not in frontend_clip):
                fail("clipboard access must be initiated by explicit user interaction")
            if recovery.get("manual_magnets_use_existing_companion_dispatch") and "sendMagnet({magnet}" not in frontend_clip:
                fail("manual clipboard magnet must reuse the approved Companion dispatch path")
        if frontend.is_file() and recovery.get("never_relabel_alternative_results"):
            frontend_recovery = frontend.read_text(encoding="utf-8")
            if "renderProviderErrors" not in frontend_recovery or "Search with available indexers" not in frontend_recovery:
                fail("PWA must provide explicitly attributed alternative search on source failure")

    if recovery and recovery.get("manual_btdigg_import_forbidden"):
        for retired in (
            ROOT / "web" / "btdigg-bridge.js",
            ROOT / "worker" / "test" / "btdigg-browser-import.test.mjs",
            ROOT / "worker" / "test" / "btdigg-three-step-guide.test.mjs",
        ):
            if retired.exists():
                fail("retired BTDigg manual import file must not exist: " + str(retired.relative_to(ROOT)))
        for rel in ("web/index.html", "web/app.js", "web/styles.css", "web/sw.js"):
            source = ROOT / rel
            if source.is_file():
                text = source.read_text(encoding="utf-8")
                if any(x in text for x in (
                    "BTDiggBridge", "btdiggDialog", "btdigg-guide-step",
                    "copyBTDiggBookmarklet", "btdigg-bridge.js"
                )):
                    fail("retired BTDigg manual import UI remains in " + rel)

    pwa_cache = nested(config, "pwa_cache")
    if pwa_cache:
        sw_path = ROOT / "web" / "sw.js"
        require_file(sw_path)
        if sw_path.is_file():
            sw_text = sw_path.read_text(encoding="utf-8")
            if pwa_cache.get("api_requests_never_cached") and 'url.pathname.startsWith("/api/")' not in sw_text:
                fail("service worker must never cache /api/ requests")
            if pwa_cache.get("application_assets_network_first") and (
                'fetch(event.request,{cache:"no-store"})' not in sw_text
                or '"/app.js"' not in sw_text or '"/styles.css"' not in sw_text
            ):
                fail("PWA JavaScript and CSS must use network-first refresh")
            if pwa_cache.get("offline_shell_preserved") and 'caches.match("/")' not in sw_text:
                fail("PWA offline shell fallback must remain available")

    recovery = nested(config, "provider_recovery")
    if recovery and recovery.get("audited_results_selection_separate_from_select_all"):
        audit_module = ROOT / recovery["audit_snapshot_module"]
        require_file(audit_module)
        if audit_module.is_file():
            audit_content = audit_module.read_text(encoding="utf-8")
            if f'workflowRunId: {recovery["audit_source_workflow_run"]}' not in audit_content:
                fail("provider audit snapshot no longer points to the source workflow run")
            if "export const SOURCE_AUDIT" not in audit_content:
                fail("the date-stamped provider audit snapshot was removed")
        default_ids = recovery.get("default_searched_provider_ids", [])
        if not default_ids or len(default_ids) != 5 or default_ids[0] != "bt4g":
            fail("the PWA and API must default to BT4G first and four audited companion sources")
        else:
            ids_str = ",".join('"' + i + '"' for i in default_ids)
            if "const DEFAULT_IDS=[" + ids_str + "]" not in source_worker.read_text(encoding="utf-8"):
                fail("Worker API default sources diverged from the project invariants")
            if "const preferred=[" + ids_str + "]" not in frontend.read_text(encoding="utf-8"):
                fail("PWA default sources diverged from API/project invariants")
        frontend_content = frontend.read_text(encoding="utf-8")
        if 'p.lastAudit?.state==="results"' not in frontend_content:
            fail("the dated provider audit must remain distinct from live session status")
        if '$("selectAllProviders")' not in frontend_content:
            fail("full all-46 indexer selection must remain independently available")
        if 'state.audit=audit||null' not in frontend_content:
            fail("provider health UI must display the explicit dated audit")
        endpoint_content = source_worker.read_text(encoding="utf-8")
        if "auditFor(p.id)" not in endpoint_content:
            fail("provider API must expose the last known audit source metadata")

    # Owner-corrected UI: restore 34 formerly hidden providers, plus SubsPlease.
    # Original 46 API/Android adapter identities stay intact.
    curation = nested(config, "pwa_indexer_curation")
    if curation:
        expected_hidden = ["anirena","btdigg","bitsearch","extdotto","eztvx","filemood","limetorrents","nyaasi","1337x","tokyotoshokan","torrentdatabase","torrentdownloadinfo","torrentdownloads","torrentkitty","uindex","xxxclub","torrentz","animetosho","mikanproject","bangumimoe","btsow","dmhy","linuxtracker","mypornclub","nekobt","sukebeinyaa","ytsmx","anilibria","blueroms","epublibre","megapeer","rutorinfo","xxxtracker","fitgirlrepacks","subsplease","audiobookbay"]
        hidden_ids = curation.get("hidden_ids", [])
        priority_ids = curation.get("priority_visible_ids", [])
        if (hidden_ids != expected_hidden
                or curation.get("hidden_from_picker_and_pwa_search_count") != 36
                or curation.get("visible_picker_count") != 10
                or curation.get("original_adapter_ids_retained") != 46
                or priority_ids[:3] != ["bt4g", "torrent9", "oxtorrent"]
                or curation.get("bulk_select_deselect_toggle") is not True
                or curation.get("explicit_empty_selection_persists") is not True
                or not curation.get("do_not_reenable_by_clicking_select_all")):
            fail("PWA must preserve the 10 curated indexers with 36 excluded sources")
        picker_text = frontend.read_text(encoding="utf-8")
        html_text = (ROOT / "web/index.html").read_text(encoding="utf-8")
        for marker in ("const hiddenIndexerIds=new Set([\"anirena\",\"btdigg\",\"bitsearch\",\"extdotto\",\"eztvx\",\"filemood\",\"limetorrents\",\"nyaasi\",\"1337x\",\"tokyotoshokan\",\"torrentdatabase\",\"torrentdownloadinfo\",\"torrentdownloads\",\"torrentkitty\",\"uindex\",\"xxxclub\",\"torrentz\",\"animetosho\",\"mikanproject\",\"bangumimoe\",\"btsow\",\"dmhy\",\"linuxtracker\",\"mypornclub\",\"nekobt\",\"sukebeinyaa\",\"ytsmx\",\"anilibria\",\"blueroms\",\"epublibre\",\"megapeer\",\"rutorinfo\",\"xxxtracker\",\"fitgirlrepacks\",\"subsplease\",\"audiobookbay\"]);",
                       'function selectableProviders()',
                       'const valid=new Set(selectableProviders().map(p=>p.id))',
                       'const ids=selectableProviders().map(p=>p.id);',
                       'function toggleAllProviders()',
                       'function updateSelectAllButton()',
                       'stored.length===0',
                       'state.selected.clear();',
                       'orderedProviders(selectableProviders())',
                       'const visibleFailures=failures.filter(f=>!hiddenIndexerIds.has(f.provider))'):
            if marker not in picker_text:
                fail("PWA picker lost a curation/toggle guard: " + marker)
        if (curation.get("btdigg_temporarily_hidden_and_not_dispatched_by_pwa") is not True
                or curation.get("bt4g_is_first_and_new_install_default") is not True
                or curation.get("bt4g_existing_origin_unchanged") != "https://bt4gprx.com"
                or 'if(allowed&&!hiddenIndexerIds.has("btdigg"))' not in picker_text
                or 'state.selected=new Set([...state.selected].filter(id=>!hiddenIndexerIds.has(id)))' not in picker_text):
            fail("Temporary BTDigg PWA pause must block stale selections and verification retry")
        if ('id="selectAllProviders">Selectează toate' not in html_text
                or 'id="selectWorking"' in html_text
                or '$("selectWorking")' in picker_text):
            fail("PWA must expose the one Select All / Deselect All toggle")

    pagination = nested(config, "pwa_results_pagination")
    if pagination:
        if (pagination.get("page_size") != 50
                or pagination.get("client_side_only") is not True
                or pagination.get("all_fetched_matches_retained") is not True
                or pagination.get("sort_before_paginating") is not True):
            fail("PWA result pagination invariants changed")
        html_text = (ROOT / "web/index.html").read_text(encoding="utf-8")
        frontend_text = frontend.read_text(encoding="utf-8")
        for marker in ("const RESULTS_PER_PAGE=50;",
                       'const sorted=sortItems(items);',
                       'function renderPagination(total)',
                       'state.resultsPage=1',
                       'sorted.slice((state.resultsPage-1)*RESULTS_PER_PAGE,state.resultsPage*RESULTS_PER_PAGE)'):
            if marker not in frontend_text:
                fail("PWA 50-result page contract missing: " + marker)
        if ('id="resultsPagination"' not in html_text
                or 'sorted.slice(0,400)' in frontend_text):
            fail("PWA result pagination must preserve all matching results")

    headers_path = ROOT / "worker" / "src" / "request-headers.mjs"
    require_file(headers_path)
    if headers_path.is_file():
        headers_text = headers_path.read_text(encoding="utf-8")
        expected_agent = parity.get("upstream_user_agent")
        if not expected_agent or expected_agent not in headers_text:
            fail("outbound source User-Agent differs from the protected Android baseline")
        if parity.get("max_same_origin_redirects") != 1:
            fail("provider redirect limit must remain exactly 1")
        if "target.origin!==original.origin" not in headers_text or "target.protocol!==\"https:\"" not in headers_text:
            fail("provider redirect helper lost strict origin/HTTPS requirements")
    for source_name in ("legacy-adapters.mjs", "html-adapters.mjs"):
        path = ROOT / "worker" / "src" / source_name
        if path.is_file() and "fetchProviderSameOrigin" not in path.read_text(encoding="utf-8"):
            fail(f"{source_name}: must use the origin-restricted provider request helper")
    worker_text = source_worker.read_text(encoding="utf-8")
    origin = companion["allowed_remote_relay_origin"]
    if f'COMPANION_RELAY_ORIGIN="{origin}"' not in worker_text:
        fail("Flud Companion relay must remain fixed to the approved HTTPS origin")
    if 'crypto.randomUUID()' not in worker_text or '"requestId"' not in worker_text and "requestId:" not in worker_text:
        fail("Companion command must use an idempotent request ID")
    if "checkSameOrigin(request)" not in worker_text:
        fail("Companion API must retain same-origin submission checks")
    if '"/api/resolve"' not in worker_text:
        fail("deferred magnet resolution endpoint missing in Worker")
    if "validateLegacyDetail(provider,details)" not in worker_text:
        fail("deferred magnet resolution lost provider origin allowlisting")
    frontend_text = frontend.read_text(encoding="utf-8")
    if companion.get("command_receipt_polling_required") and "verifyCompanionReceipt" not in frontend_text:
        fail("Companion command acknowledgement polling was removed")
    if companion.get("queued_is_not_delivery_confirmation") and "Shield acknowledged" not in frontend_text:
        fail("Companion UI no longer separates queue acceptance from Shield acknowledgement")
    if 'searchParams.set("token"' in frontend_text or "location.hash=" in frontend_text:
        fail("PWA must not serialize remote Companion credentials into URLs")
    if "python3 scripts/check-project-invariants.py" not in web_ci.read_text(encoding="utf-8"):
        fail("PWA CI must run the invariant gate before JS tests")
    audit_path = ROOT / parity.get("production_audit_script", "")
    require_file(audit_path)
    deploy_workflow = ROOT / ".github" / "workflows" / "deploy-pwa.yml"
    if deploy_workflow.is_file() and parity.get("production_audit_script"):
        expected_audit = "python3 " + parity["production_audit_script"]
        if expected_audit not in deploy_workflow.read_text(encoding="utf-8"):
            fail("explicit production deploy must audit all 46 source search responses")



    deployment = nested(config, "deployment")
    if deployment:
        wrangler = ROOT / "worker" / "wrangler.jsonc"
        deploy_ci = ROOT / ".github" / "workflows" / "deploy-pwa.yml"
        for path in (wrangler, deploy_ci):
            require_file(path)
        if wrangler.is_file():
            wrangler_text = wrangler.read_text(encoding="utf-8")
            domain = deployment["production_domain"]
            if f'"pattern": "{domain}"' not in wrangler_text or '"custom_domain": true' not in wrangler_text:
                fail("Cloudflare Worker must retain the canonical custom domain binding")
        if deploy_ci.is_file():
            deploy_text = deploy_ci.read_text(encoding="utf-8")
            marker = deployment["explicit_commit_marker"]
            if marker not in deploy_text:
                fail("production deploy workflow must require the explicit deploy marker")
            if 'branches: [ "main" ]' not in deploy_text:
                fail("production push deploy must remain limited to main")
            if "CLOUDFLARE_API_TOKEN" not in deploy_text or "CLOUDFLARE_ACCOUNT_ID" not in deploy_text:
                fail("production deploy must use external Cloudflare credentials")
            if "python3 scripts/check-project-invariants.py" not in deploy_text:
                fail("production deploy must run invariants before deployment")


            smoke_cmd = deployment.get("production_smoke_command")
            if not smoke_cmd or smoke_cmd not in deploy_text:
                fail("production deploy must verify live PWA endpoints after publishing")
            elif deploy_text.find(smoke_cmd) <= deploy_text.find("npx --yes wrangler@4.45.4 deploy --config worker/wrangler.jsonc"):
                fail("production smoke must run AFTER deployment, not before")
        smoke_workflow = ROOT / ".github" / "workflows" / "production-smoke.yml"
        smoke_script = ROOT / "scripts" / "check-production-smoke.py"
        for path in (smoke_workflow, smoke_script):
            require_file(path)
        if smoke_workflow.is_file() and deployment.get("production_smoke_command") not in smoke_workflow.read_text(encoding="utf-8"):
            fail("standalone production smoke workflow must execute the canonical check")
        if smoke_script.is_file():
            smoke_text = smoke_script.read_text(encoding="utf-8")
            for endpoint in deployment.get("production_smoke_required_endpoints", []):
                if endpoint not in smoke_text:
                    fail(f"production smoke script must cover endpoint: {endpoint}")



def check_btdigg_residential_gateway(config: dict) -> None:
    """Prevent an accidentally open proxy or a BTDigg source substitution."""
    gateway = nested(config, "btdigg_residential_gateway")
    if not isinstance(gateway, dict):
        return
    expected = {
        "upstream_origin": "https://btdig.com",
        "tunnel_origin": "https://btdigg-rock64.alexlab.media",
        "worker_secret_name": "BTDIGG_GATEWAY_TOKEN",
        "rock64_secret_name": "MAGNETRA_BTDIGG_TOKEN",
        "loopback_listener": "127.0.0.1:8796",
        "max_content_bytes": 3000000,
        "auth_required": True,
        "disabled_without_worker_secret": True,
        "open_proxy_forbidden": True,
        "provider_substitution_forbidden": True,
        "auto_retry_429_forbidden": True,
        "must_not_modify_companion_or_other_providers": True,
        "requires_real_rock64_probe_before_production_activation": True,
        "2026_10_21_transport_patch_pr": 105,
        "2026_10_21_transport_patch_source_merged": True,
        "2026_10_21_transport_patch_merged_sha": "9c3930f406078ee744e0473b2093ded9b91cead7",
        "2026_10_21_transport_patch_ci_four_pass": True,
        "2026_10_21_transport_patch_only_rock64": True,
        "2026_10_21_transport_patch_single_ipv4_tcp": True,
        "2026_10_21_transport_patch_tls_ca_sni_verified": True,
        "2026_10_21_transport_patch_no_retry_or_redirect": True,
        "2026_10_21_transport_patch_rock64_installed": True,
        "2026_10_21_transport_patch_local_authenticated_health_pass": True,
        "2026_10_21_transport_patch_local_offline_tests_passed": 99,
        "2026_10_21_transport_patch_real_postinstall_verified": True,
        "2026_10_21_transport_patch_local_original_http_200": True,
        "2026_10_21_transport_patch_local_original_rows": 10,
        "2026_10_21_transport_patch_local_original_btih_links": 10,
        "2026_10_21_transport_patch_local_success_total_ms": 1094,
        "2026_10_21_transport_patch_local_success_dns_ms": 430,
        "2026_10_21_transport_patch_local_success_tcp_cumulative_ms": 483,
        "2026_10_21_transport_patch_local_success_tls_cumulative_ms": 865,
        "2026_10_21_transport_patch_local_success_open_cumulative_ms": 1013,
        "2026_10_21_transport_patch_local_success_read_ms": 80,
        "2026_10_21_transport_patch_local_postinstall_tcp_timeouts_observed": 2,
        "2026_10_21_transport_patch_postinstall_iphone_positive_e2e_proven": True,
        "2026_10_21_transport_timeout_permanent_fix_proven": False,
        "2026_10_21_previous_rock64_errors_ms": [12852,12753],
        "2026_10_21_previous_rock64_success_ms": 5734,
        "2026_10_21_curl_http200_total_ms": 1135,
        "2026_10_21_python_ipv4_connect_ms": 56,
        "2026_10_21_ipv6_unreachable_caused_timeout_proven": False,
        "2026_10_21_install_script": "rock64/update-btdigg.sh",
        "2026_10_21_rollback_available": True,
    }
    for key, value in expected.items():
        require_equal(gateway.get(key), value, "btdigg_residential_gateway." + key)
    # Physical installer success now has owner-provided SSH stdout evidence.
    # No post-install genuine upstream search or permanent reliability is proven.
    require_file(ROOT / "docs/MAGNETRA_MASTER_PROMPT_2026-10-21.md")
    prompt = ROOT / "docs/MAGNETRA_MASTER_PROMPT_2026-10-21.md"
    if prompt.is_file():
        content = prompt.read_text(encoding="utf8")
        for marker in ("Instalat pe Rock64: CONFIRMAT",
                       "PR #105", "9c3930f406078ee744e0473b2093ded9b91cead7"):
            if marker not in content:
                fail("BTDigg physical-install handoff loses explicit unverified state: " + marker)

    files = [
        ROOT / "worker" / "src" / "btdigg-rock64.mjs",
        ROOT / "rock64" / "btdigg_gateway.py",
        ROOT / "rock64" / "check-btdigg.py",
        ROOT / "rock64" / "magnetra-btdigg.service",
        ROOT / "rock64" / "magnetra-btdigg-tunnel.service",
        ROOT / "rock64" / "test_btdigg_gateway.py",
        ROOT / "rock64" / "install-btdigg.sh",
        ROOT / "rock64" / "README.md",
        ROOT / "worker" / "test" / "btdigg-rock64.test.mjs",
    ]
    for path in files:
        require_file(path)
    if any(not path.is_file() for path in files):
        return
    gateway_py = (ROOT / "rock64" / "btdigg_gateway.py").read_text(encoding="utf-8")
    gateway_js = (ROOT / "worker" / "src" / "btdigg-rock64.mjs").read_text(encoding="utf-8")
    worker = (ROOT / "worker" / "src" / "index.mjs").read_text(encoding="utf-8")
    for required in ("127.0.0.1", "https://btdig.com",
                     "http.client.HTTPConnection(HOSTNAME, 443)",
                     "response.status != 200", "socket.AF_INET",
                     "ssl.create_default_context()", "server_hostname=HOSTNAME",
                     "MIN_SEARCH_INTERVAL = 5", "hmac.compare_digest",
                     "MAGNETRA_BTDIGG_TOKEN"):
        if required not in gateway_py:
            fail("gateway safety guard missing: " + required)
    for required in ("https://btdigg-rock64.alexlab.media",
                     "BTDIGG_GATEWAY_TOKEN", "redirect:\"manual\"",
                     "source.origin!==\"https://btdig.com\""):
        if required not in gateway_js:
            fail("worker BTDigg tunnel safety guard missing: " + required)
    for required in ("rock64BTDiggFetcher(env)", 'id==="btdigg"&&btdiggFetcher'):
        if required not in worker:
            fail("Worker no longer scopes private gateway to BTDigg alone: " + required)
    pwa_workflow = (ROOT / ".github" / "workflows" / "pwa.yml").read_text(encoding="utf-8")
    if "python3 -m unittest discover -s rock64" not in pwa_workflow:
        fail("CI must exercise Rock64 loopback gateway tests")
    state = STATE_PATH.read_text(encoding="utf-8")
    if "BTDigg Rock64" not in state:
        fail("project state missing Rock64 gateway decision")


def check_eztv_residential_gateway(config: dict) -> None:
    """Never allow the EZTV feature flag to broaden the original source proxy."""
    gw = nested(config, "eztv_residential_gateway")
    if not isinstance(gw, dict):
        return
    expected = {
        "upstream_api": "https://eztvx.to/api/get-torrents",
        "legacy_inactive_worker_origin": "https://eztv-rock64.alexlab.media",
        "dedicated_cloudflare_tunnel_deprecated": True,
        "worker_secret_name": "MAGNETRA_GATEWAY_TOKEN",
        "rock64_secret_name": "MAGNETRA_EZTV_TOKEN",
        "loopback_listener": "127.0.0.1:8797",
        "allowed_provider": "eztvx",
        "max_response_bytes": 1000000,
        "auth_required": True,
        "disabled_without_worker_secret": True,
        "open_proxy_forbidden": True,
        "no_cross_origin_redirects": True,
        "independent_of_btdigg_and_other_services": True,
        "activation_requires_owner_approval": True,
    }
    for key, value in expected.items():
        require_equal(gw.get(key), value, "eztv_residential_gateway." + key)
    required = [
        "worker/src/eztv-rock64.mjs",
        "worker/test/eztv-rock64.test.mjs",
        "rock64/eztv_gateway.py",
        "rock64/test_eztv_gateway.py",
        "rock64/magnetra-eztv.service",
        "rock64/install-eztv.sh",
        "rock64/README_EZTV.md",
    ]
    for p in required:
        require_file(ROOT / p)
    if any(not (ROOT / p).is_file() for p in required):
        return
    worker = (ROOT / "worker/src/index.mjs").read_text(encoding="utf8")
    proxy = (ROOT / "worker/src/eztv-rock64.mjs").read_text(encoding="utf8")
    gateway = (ROOT / "rock64/eztv_gateway.py").read_text(encoding="utf8")
    for phrase in ('id==="eztvx"&&eztvFetcher', 'rock64EZTVFetcher(env)'):
        if phrase not in worker:
            fail("EZTV gateway missing source-scoped Worker integration: " + phrase)
    for phrase in ("MAGNETRA_GATEWAY_TOKEN", "https://magnetra-rock64.alexlab.media",
                   "/v1/eztvx/torrents",
                   "https://eztvx.to/api/get-torrents", "redirect:\"manual\""):
        if phrase not in proxy:
            fail("EZTV Rock64 Worker allowlist/auth is missing: " + phrase)
    if "https://eztv-rock64.alexlab.media" in proxy or "env?.EZTV_GATEWAY_TOKEN" in proxy:
        fail("obsolete per-indexer EZTV Worker route or token must not be activated")
    for phrase in ("127.0.0.1", "https://eztvx.to/api/get-torrents",
                   "MAGNETRA_EZTV_TOKEN", "hmac.compare_digest",
                   "NoRedirect", "ProxyHandler({})"):
        if phrase not in gateway:
            fail("EZTV Rock64 source isolation missing: " + phrase)
    pwa = (ROOT / ".github/workflows/pwa.yml").read_text(encoding="utf8")
    if "rock64/eztv_gateway.py" not in pwa or "test_*.py" not in pwa:
        fail("PWA CI must compile and test EZTV gateway")
    state = STATE_PATH.read_text(encoding="utf8")
    if "EZTV residential gateway" not in state:
        fail("canonical project state must include EZTV residential gateway decision")



def check_shared_magnetra_gateway(config: dict) -> None:
    """Owner requires reuse of the existing Tunnel, not one per indexer."""
    gw = nested(config, "shared_magnetra_gateway")
    expected = {
        "reuse_existing_btdigg_tunnel": True,
        "per_indexer_new_tunnel_forbidden": True,
        "proposed_gateway_origin": "https://magnetra-rock64.alexlab.media",
        "proposed_loopback_listener": "127.0.0.1:8798",
        "gateway_deployed": True,
        "physical_8798_acceptance_passed": True,
        "installer_code_staged": True,
        "read_only_acceptance_code_staged": True,
        "worker_activated": True,
        "dispatcher_code_staged": True,
        "new_tunnel_installed": False,
        "new_dns_route_created": True,
        "public_unauth_https_401_verified": True,
        "rock64_default_ipv4_dns_resolved": True,
        "worker_1042_probe_code_staged": True,
        "worker_1042_git_build_config_staged": True,
        "worker_1042_git_connected": False,
        "worker_1042_live_test_passed": True,
        "worker_1042_live_authenticated_test_passed": False,
        "worker_1042_temporary_worker_cleanup_confirmed": True,
        "worker_secret_name": "MAGNETRA_GATEWAY_TOKEN",
        "allowed_provider_paths": ["/v1/eztvx/torrents", "/v1/oxtorrent/html", "/v1/torrent9/html", "/v1/torrentx/search"],
        "html_8798_implementation_staged": True,
        "html_8798_physical_update_confirmed": True,
        "html_8798_real_source_acceptance_passed": True,
        "html_8798_physical_acceptance_providers": ["oxtorrent", "torrent9"],
        "html_authenticated_worker_e2e_passed": True,
        "html_8798_startup_readiness_patch_staged": True,
        "html_8798_owner_rollback_verified": True,
        "legacy_btdigg_route_must_remain_unchanged": True,
        "authenticated_provider_allowlist_required": True,
        "global_worker_compatibility_changes_forbidden": True,
        "requires_physical_and_dash_verification": True,
        "requires_separate_activation_approval": True,
    }
    for key, expected_value in expected.items():
        require_equal(gw.get(key) if isinstance(gw, dict) else None,
                      expected_value, "shared_magnetra_gateway." + key)
    # A staged 1042 probe MUST remain isolated from the deployed Worker.
    if gw.get("worker_1042_probe_code_staged") is True:
        # The Git-linked temporary Worker must not deploy any production route.
        temporary_config = ROOT / "worker/probes/wrangler.jsonc"
        require_file(temporary_config)
        if temporary_config.is_file():
            try:
                probe_config = json.loads(temporary_config.read_text(encoding="utf8"))
            except (OSError, ValueError):
                fail("temporary 1042 Worker config must be valid JSON")
            else:
                expected_config = {
                    "name": "magnetra-1042-probe",
                    "main": "tunnel-1042-probe.mjs",
                    "compatibility_date": "2026-10-01",
                    "workers_dev": False,
                    "observability": {"enabled": False},
                    "routes": [{"pattern": "magnetra-probe.alexlab.media",
                                "custom_domain": True}],
                }
                if probe_config != expected_config:
                    fail("temporary Worker must retain exactly one reviewed non-production domain")
        for filename in ("worker/probes/tunnel-1042-probe.mjs",
                         "worker/probes/README.md",
                         "worker/test/tunnel-1042-probe.test.mjs"):
            require_file(ROOT / filename)
        index = ROOT / "worker/src/index.mjs"
        if index.is_file() and "tunnel-1042-probe" in index.read_text(encoding="utf8"):
            fail("temporary 1042 probe must not be imported by production Worker")
        probe = ROOT / "worker/probes/tunnel-1042-probe.mjs"
        if probe.is_file():
            src = probe.read_text(encoding="utf8")
            for fragment in ("https://magnetra-rock64.alexlab.media/healthz",
                             "PASS_UNAUTHENTICATED_401", "CLOUDFLARE_1042",
                             "AbortSignal.timeout(8000)"):
                if fragment not in src:
                    fail("staged 1042 probe contract missing: " + fragment)
            for forbidden in ("MAGNETRA_GATEWAY_TOKEN", "BTDIGG_GATEWAY_TOKEN",
                              "global_fetch_strictly_public", "index.alexlab.media"):
                if forbidden in src:
                    fail("staged 1042 probe must not contain: " + forbidden)
    # Owner-authorized, verified shared route is separate from Worker activation.
    # Neither local nor public smoke proves Worker->Tunnel compatibility.
    if (gw.get("gateway_deployed") is True or
            gw.get("physical_8798_acceptance_passed") is True):
        for needed in ("rock64/install-magnetra-gateway.sh",
                       "rock64/check-magnetra-gateway.py",
                       "rock64/test_magnetra_install.py"):
            require_file(ROOT / needed)
        if gw.get("new_tunnel_installed") is not False:
            fail("shared route must not imply a new Cloudflare tunnel")
        # Activation is evidenced by the exact owner-approved Cloudflare 95/5
        # postflight, not merely by installing or accepting the local gateway.
        stage = config.get("cloudflare_worker_stage", {})
        if (gw.get("worker_activated") is not True or
                stage.get("canary_deployment_completed") is not True or
                stage.get("canary_run_id") != 39234183618 or
                stage.get("canary_postflight_95_5_verified") is not True):
            fail("shared Worker activation requires documented 95/5 postflight")
    for old in ("rock64/install-eztv-tunnel.sh",
                "rock64/magnetra-eztv-tunnel.service",
                "rock64/test_eztv_tunnel_install.py"):
        if (ROOT / old).exists():
            fail("obsolete per-indexer EZTV tunnel artifact must be removed: " + old)
    for required in ("docs/SHARED_MAGNETRA_GATEWAY.md",
                     "rock64/check-shared-tunnel.sh",
                     "rock64/test_shared_tunnel_preflight.py"):
        require_file(ROOT / required)

    for required in ("rock64/magnetra_gateway.py", "rock64/magnetra-gateway.service",
                     "rock64/test_magnetra_gateway.py", "worker/src/eztv-rock64.mjs",
                     "worker/test/eztv-rock64.test.mjs"):
        require_file(ROOT / required)
    code = ROOT / "rock64/magnetra_gateway.py"
    if code.is_file():
        hub_source = code.read_text(encoding="utf8")
        for fragment in ('BIND = "127.0.0.1"', 'PORT = 8798',
                         'ROUTES = frozenset({"/v1/eztvx/torrents", "/v1/oxtorrent/html", "/v1/torrent9/html", "/v1/torrentx/search"})',
                         'ProxyHandler({})', 'NoRedirect',
                         'MAGNETRA_GATEWAY_TOKEN', 'MAGNETRA_EZTV_TOKEN'):
            if fragment not in hub_source:
                fail("shared dispatcher security contract missing: " + fragment)
    # HTML recovery remains code-staged; existing 8798 service is not yet updated.
    if gw.get("html_8798_implementation_staged") is True:
        for filename in ("rock64/magnetra_html_egress.py",
                         "rock64/test_html_egress.py",
                         "rock64/upgrade-magnetra-gateway.sh",
                         "worker/src/html-rock64.mjs",
                         "worker/test/html-rock64.test.mjs"):
            require_file(ROOT / filename)
        worker = ROOT / "worker/src/index.mjs"
        if worker.is_file():
            content = worker.read_text(encoding="utf8")
            for required in ("rock64HtmlFetcher", "resolveLegacy(provider,details,sourceFetch)"):
                if required not in content:
                    fail("html recovery Worker integration missing: " + required)
    if gw.get("html_8798_startup_readiness_patch_staged") is True:
        for filename in ("rock64/wait-magnetra-8798.py",
                         "rock64/test_wait_magnetra_8798.py"):
            require_file(ROOT / filename)
        path = ROOT / "rock64/upgrade-magnetra-gateway.sh"
        if path.is_file():
            data = path.read_text(encoding="utf8")
            for expected_call in ('wait-magnetra-8798.py" --post-restart',
                                  'wait-magnetra-8798.py" --rollback',
                                  'check-magnetra-html.py"'):
                if expected_call not in data:
                    fail("8798 readiness/rollback contract missing: " + expected_call)
    docs = (ROOT / "docs/SHARED_MAGNETRA_GATEWAY.md")
    if docs.is_file() and "ONE existing Cloudflare Tunnel" not in docs.read_text(encoding="utf8"):
        fail("shared gateway architecture docs must prohibit per-indexer tunnels")


def check_all_provider_recovery(config: dict) -> None:
    """The common recovery plan never silently activates an untested source."""
    plan = nested(config, "provider_recovery_v1")
    expected = {
        "required_original_indexers": 46,
        "planned_indexers": 46,
        "read_only_plan": True,
        "auto_reroute": False,
        "worker_secret_activation": False,
        "production_deployed": False,
        "source_evidence_required": True,
        "existing_verified_gateway_providers": ["btdigg", "eztvx"],
        "physical_403_no_benefit": ["1337x", "bt4g", "extdotto"],
        "physical_redirect_candidates": ["bitsearch", "oxtorrent", "torrent9"],
        "dated_audit_run": 38373699387,
        "html_source_fix_staged": ["oxtorrent", "torrent9"],
        "physical_search_to_detail_magnet_verified": ["oxtorrent", "torrent9"],
        "auto_pause_source_errors_after_completed_search": True,
        "auto_pause_persisted_per_browser": True,
        "allow_manual_source_reselection": True,
        "never_remove_original_46_adapters": True,
        "source_zero_matching_rows_not_error": True,
        "no_extra_provider_health_queries": True,
        "failures_never_pause_all_selected_sources": True,
        "auto_pause_release_status": "PRODUCTION_C86C100_VERIFIED",
    }
    for name, value in expected.items():
        require_equal(plan.get(name) if isinstance(plan, dict) else None,
                      value, "provider_recovery_v1." + name)
    app = ROOT / "web/app.js"
    page = ROOT / "web/index.html"
    auto_pause_test = ROOT / "worker/test/auto-pause-indexers.test.mjs"
    require_file(app)
    require_file(page)
    require_file(auto_pause_test)
    if app.is_file():
        js = app.read_text(encoding="utf8")
        for snippet in ('pausedFromFailures(ids,failures,selected)',
                        'pauseFailedSources(ids,failures)',
                        'STORAGE.paused', 'savePausedSources()',
                        'unpauseSources(ids)', 'if(!controller.signal.aborted)',
                        'const paused=pauseFailedSources(ids,failures);'):
            if snippet not in js:
                fail("auto-pause genuine error-only selection gate missing: " + snippet)
    if page.is_file() and 'id="sourceHealthSummary"' not in page.read_text(encoding="utf8"):
        fail("source auto-pause needs visible, accessible status")

    # Owner-manual one-action asset-only release: never trigger by push/cron.
    one_action = ROOT / ".github/workflows/magnetra-auto-pause-single-action.yml"
    release_source = ROOT / "scripts/deploy_magnetra_auto_pause_once.py"
    release_test = ROOT / "scripts/test_magnetra_auto_pause_release.py"
    for path in (one_action, release_source, release_test):
        require_file(path)
    if one_action.is_file():
        wf = one_action.read_text(encoding="utf8")
        for marker in ("workflow_dispatch:", "default: CANCEL",
                       "github.ref == 'refs/heads/main'",
                       "magnetra-production-traffic-change",
                       "CONFIRM_AUTO_PAUSE_SINGLE_ACTION_RELEASE",
                       "CONFIRM_AUTO_PAUSE_MANUAL_RESTORE",
                       "scripts/deploy_magnetra_auto_pause_once.py"):
            if marker not in wf:
                fail("auto-pause single action requires owner guard: " + marker)
        for prohibited in ("push:", "schedule:", "[deploy-pwa]",
                           "wrangler deploy --config", "wrangler secret put"):
            if prohibited in wf:
                fail("auto-pause release must not auto-deploy: " + prohibited)
    if release_source.is_file():
        src = release_source.read_text(encoding="utf8")
        for marker in ("136c1425-0070-48db-b995-5708bd35bb75",
                       'OLD+"@100%"', 'OLD+"@0%"',
                       'new+"@0%"', 'new+"@100%"',
                       "verify_assets(new,deployed_slot,slot)",
                       "verify_assets(None,deployed_full,full)",
                       "STATIC_TRANSPORT_OR_HTTP_UNVERIFIED",
                       "UNKNOWN_POSTWRITE_DEPLOYMENT_NO_AUTORETRY",
                       "RESTORE_REQUIRES_EXACT_CANDIDATE_VERSION_ID"):
            if marker not in src:
                fail("one-action release asset/version guard missing: " + marker)
    # Cloudflare 136c100/c86c0 is already live. Resume MUST NOT upload again.
    resume_workflow = ROOT / ".github/workflows/magnetra-auto-pause-resume-c86c.yml"
    resume_source = ROOT / "scripts/resume_magnetra_auto_pause_c86c.py"
    html_guard = ROOT / "scripts/cloudflare_html_asset_guard.py"
    resume_test = ROOT / "scripts/test_magnetra_auto_pause_resume.py"
    for path in (resume_workflow, resume_source, html_guard, resume_test):
        require_file(path)
    if resume_workflow.is_file():
        body = resume_workflow.read_text(encoding="utf8")
        for required in ("workflow_dispatch:", "default: CANCEL",
                         "magnetra-production-traffic-change",
                         "github.ref == 'refs/heads/main'",
                         "CONFIRM_RESUME_VERIFIED_C86C_100",
                         "CONFIRM_RESTORE_136C_FROM_C86C_100",
                         "scripts/resume_magnetra_auto_pause_c86c.py"):
            if required not in body:
                fail("c86c resume must remain owner-manual with rollback: " + required)
        for forbidden in ("push:", "schedule:", "wrangler versions upload", "[deploy-pwa]"):
            if forbidden in body:
                fail("c86c resume must not upload or run automatically: " + forbidden)
    if resume_source.is_file():
        code = resume_source.read_text(encoding="utf8")
        for required in ("c86c9a32-31fd-4952-86ed-b35f1763b342",
                         'OLD+"@0%"', 'NEW+"@100%"',
                         'OLD+"@100%"', 'NEW+"@0%"',
                         "verify_reviewed_html(raw,html_root(version))",
                         "NO VERSION UPLOAD", "RESUME_FULL_POSTFLIGHT_PASS",
                         "HTML_ROOT_TRANSPORT_NO_RETRY"):
            if required not in code:
                fail("c86c resume missing strict immutable/PWA source gates: " + required)
        for forbidden in ("upload_version(", "/api/search", "/api/resolve"):
            if forbidden in code:
                fail("c86c resume cannot re-upload or query sources: " + forbidden)
    if html_guard.is_file():
        code = html_guard.read_text(encoding="utf8")
        for required in ("verify_reviewed_html", "static.cloudflareinsights.com",
                         "data-cf-beacon", "HTMLAssetMismatch",
                         "NON_CLOUDFLARE_HTML_DIFFERENCE"):
            if required not in code:
                fail("Cloudflare HTML source guard missing: " + required)

    for filename in ("worker/src/recovery-strategy.mjs",
                     "worker/test/recovery-strategy.test.mjs",
                     "scripts/recovery-plan.mjs"):
        require_file(ROOT / filename)
    source = ROOT / "worker/src/recovery-strategy.mjs"
    if source.is_file():
        data = source.read_text(encoding="utf8")
        for required in ('gatewayEligible:false', 'autoReroute:false',
                         'historicalObservedAt:SOURCE_AUDIT.observedAt',
                         'requiresRealSourceProof:true'):
            if required not in data:
                fail("common recovery safety contract missing: " + required)
    for filename in ("worker/src/index.mjs",):
        f = ROOT / filename
        if f.is_file():
            contents = f.read_text(encoding="utf8")
            for required in ('"/api/recovery-plan"', 'recoveryFor(p.id)'):
                if required not in contents:
                    fail("common 46-provider API contract missing: " + required)


def check_torrentx_candidate(config: dict) -> None:
    candidate = nested(config, "torrentx_candidate_2026_12_12")
    for key, value in {
        "upstream_commit": "4d169eb8cb51395f34c8eb3ddb5be2c981368193",
        "source": "btdigg", "loopback": "127.0.0.1:9696",
        "route": "/v1/torrentx/search", "activation_flag": "MAGNETRA_TORRENTX_ENABLED",
        "default_enabled": False, "no_automatic_fallback_or_retry": True,
        "durable_cooldown_candidate": True, "production_activated": False,
        "rock64_gateway_install_owner_verified": True,
        "rock64_gateway_live_magnets_verified": 10,
        "rock64_gateway_live_ms": 3072,
        "candidate_pwa_visible_count": 11,
        "candidate_pwa_requires_server_advertisement": True,
        "candidate_only_search_path": "/api/torrentx/search",
        "stage_workflow": ".github/workflows/magnetra-torrentx-stage-20261212.yml",
        "stage_manual_action": "STAGE_TEST_TORRENTX_0",
        "stage_retains_old_at_100": True,
        "stage_single_benign_probe": True,
        "stage_verified_run": 49011208149,
        "stage_verified_source": "afc92d76c72bcca2cc945d55ca88d0508613b9be",
        "stage_verified_version": "84e909c2-9a76-4a60-b023-3e5d988867de",
        "stage_verified_live_magnets": 5,
        "stage_verified_live_ms": 2880,
        "stage_verified_node_tests": 296,
        "promotion_rollback_version": "4543f6fb-0fae-4794-91c0-1bc2cac0ad1f",
        "promotion_workflow": ".github/workflows/magnetra-torrentx-promote-20261212.yml",
        "promotion_action": "PROMOTE_TORRENTX_84E909C2",
        "promotion_no_new_upload_or_source_probe": True,
    }.items():
        require_equal(candidate.get(key), value, "torrentx_candidate." + key)
    for filename in ("rock64/torrentx-api.mjs", "rock64/torrentx_gateway.py",
                     "rock64/test_torrentx_gateway.py", "worker/src/torrentx-rock64.mjs",
                     "worker/test/torrentx-rock64.test.mjs", "worker/test/torrentx-local-api.test.mjs",
                     "docs/TORRENTX_CANDIDATE.md",
                     "scripts/stage_torrentx_candidate_20261212.py",
                     "scripts/test_stage_torrentx_candidate_20261212.py",
                     ".github/workflows/magnetra-torrentx-stage-20261212.yml",
                     "scripts/promote_torrentx_verified_20261212.py",
                     "scripts/test_promote_torrentx_verified_20261212.py",
                     ".github/workflows/magnetra-torrentx-promote-20261212.yml"):
        require_file(ROOT / filename)
    for path, markers in {
        ".github/workflows/magnetra-torrentx-promote-20261212.yml": (
            "workflow_dispatch:", "github.ref == 'refs/heads/main'", "default: CANCEL",
            "PROMOTE_TORRENTX_84E909C2", "RESTORE_MAGNETRA_4543F6FB",
            "group: magnetra-production-traffic-change", "test_promote_torrentx_verified_20261212.py"),
        "scripts/promote_torrentx_verified_20261212.py": (
            'REVIEWED = "afc92d76c72bcca2cc945d55ca88d0508613b9be"',
            'NEW = "84e909c2-9a76-4a60-b023-3e5d988867de"',
            'OLD = "4543f6fb-0fae-4794-91c0-1bc2cac0ad1f"',
            "known_split(ZERO)", "DEPLOYED_SOURCE_CHANGED_AFTER_STAGE",
            "ROLLBACK_REFUSED_UNKNOWN_SPLIT", "verify_health(None, True)"),
        "web/app.js": ('engine==="torrentx-candidate"', 'hiddenIndexerIds.delete("btdigg")',
                       'useTorrentX?"/api/torrentx/search":"/api/search"', 'id==="btdigg"&&!useTorrentX'),
        "worker/src/index.mjs": ('url.pathname==="/api/torrentx/search"', 'if(forceTorrentx)',
                                 'if(!torrentxAvailable(env))return error("TorrentX candidate unavailable.",503)'),
    }.items():
        source = ROOT / path
        if source.is_file():
            for marker in markers:
                if marker not in source.read_text(encoding="utf8"):
                    fail("TorrentX conditional activation guard missing: " + marker)


def main() -> int:
    for required in (CONFIG_PATH, STATE_PATH, AGENTS_PATH, ANDROID_GRADLE):
        require_file(required)

    config = load_config()
    if config:
        check_project_identity(config)
        check_cost_policy(config)
        check_required_memory_files(config)
        check_architecture_roots(config)
        check_android_baseline(config)
        check_manual_magnetra_worker_staging(config)
        check_workflow_guards(config)
        check_crons(config)
        check_forbidden_files(config)
        check_secret_content(config)
        check_web_parity_and_companion(config)
        check_btdigg_residential_gateway(config)
        check_eztv_residential_gateway(config)
        check_all_provider_recovery(config)
        check_shared_magnetra_gateway(config)
        check_torrentx_candidate(config)

    if ERRORS:
        print("Project invariant check FAILED:", file=sys.stderr)
        for index, error in enumerate(ERRORS, start=1):
            print(f"  {index}. {error}", file=sys.stderr)
        return 1

    print("Project invariant check PASSED")
    print("Protected: identity, cost policy, Android baseline, CI ordering, cron policy, secrets, cleanup.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

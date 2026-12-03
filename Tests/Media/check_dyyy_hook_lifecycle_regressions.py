#!/usr/bin/env python3
"""Host-side regression fixtures for DYYY URL and Hook lifecycle repairs.

These tests cannot execute Objective-C/UIKit on Linux. They pair small behavioral
fixtures (including the pre-fix implementation) with source-contract checks so
that the old failure is reproducible and the repaired call paths are guarded.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]


def read_source(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def block_after(source: str, marker: str) -> str:
    start = source.index(marker)
    opening = source.index("{", start)
    depth = 0
    for index in range(opening, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[start : index + 1]
    raise AssertionError(f"unterminated source block for {marker!r}")


def path_kind(path: str) -> Optional[str]:
    """Contract fixture: path-only matching, with a slash segment boundary."""
    for marker, kind in (("/familiar/video/stats", "aweme"), ("/profile/record", "profile")):
        position = path.find(marker)
        if position >= 0:
            end = position + len(marker)
            if end == len(path) or path[end] == "/":
                return kind
    return None


def fixed_privacy_kind(value: str) -> Optional[str]:
    """Naked relative path fallback strips query/fragment before matching."""
    value = value.strip()
    parsed = urlsplit(value)
    if parsed.scheme or parsed.netloc:
        path = parsed.path
    else:
        path = re.split(r"[?#]", value, maxsplit=1)[0]
    return path_kind(path.rstrip("/"))


def legacy_privacy_kind(value: str) -> Optional[str]:
    """Exact pre-fix decision order: parse path, then scan the whole URL."""
    if not any(marker in value for marker in ("/profile/record", "/familiar/video/stats")):
        return None
    parsed = urlsplit(value)
    kind = path_kind(parsed.path.rstrip("/"))
    if kind:
        return kind
    if "/familiar/video/stats" in value:
        return "aweme"
    if "/profile/record" in value:
        return "profile"
    return None


def legacy_header_rewrite(headers: dict[str, str]) -> dict[str, str]:
    """Pre-fix copy of the case-sensitive key probes."""
    result = dict(headers)
    supported = ("X-Bundle-ID", "X-App-Bundle-ID", "Bundle-Identifier", "App-Bundle-ID")
    for name in supported:
        for key in (name, name.lower()):
            if key in result and result[key] == "com.ss.iphone.ugc.Aweme":
                result[key] = "replacement.bundle"
    return result


def case_insensitive_header_rewrite(headers: dict[str, str]) -> dict[str, str]:
    """Contract fixture: preserve keys, normalize names only for comparison."""
    result = dict(headers)
    names = {"x-bundle-id", "x-app-bundle-id", "bundle-identifier", "app-bundle-id"}
    for key, value in tuple(result.items()):
        if key.lower() in names and value == "com.ss.iphone.ugc.Aweme":
            result[key] = "replacement.bundle"
    return result


class PrivacyURLRegressionTests(unittest.TestCase):
    def test_legacy_fixture_reproduces_query_and_fragment_false_positives(self) -> None:
        self.assertEqual(
            legacy_privacy_kind("https://api.example/ping?next=/aweme/v1/profile/record"),
            "profile",
        )
        self.assertEqual(
            legacy_privacy_kind("https://api.example/ping#/aweme/v1/profile/record"),
            "profile",
        )

    def test_path_only_fallback_and_segment_boundaries(self) -> None:
        self.assertIsNone(fixed_privacy_kind("https://api.example/ping?next=/aweme/v1/profile/record"))
        self.assertIsNone(fixed_privacy_kind("https://api.example/ping#/aweme/v1/profile/record"))
        self.assertEqual(fixed_privacy_kind("https://api.example/aweme/v1/profile/record"), "profile")
        self.assertEqual(fixed_privacy_kind("aweme/v1/profile/record?next=/familiar/video/stats"), "profile")
        self.assertIsNone(fixed_privacy_kind("https://api.example/aweme/v1/profile/recording"))
        source = read_source("Sources/Features/DYYYPrivacyRecordUploadGuard.m")
        classifier = block_after(source, "+ (DYYYPrivacyRecordUploadKind)uploadKindForURLString:(NSString *)URLString {")
        self.assertNotIn("[URLString containsString:", classifier)
        self.assertIn("uploadKindForNormalizedPath:path", classifier)
        normalizer = block_after(source, "+ (NSString *)normalizedPathFromURLString:(NSString *)URLString {")
        self.assertIn("components.scheme", normalizer)
        self.assertIn("components.host", normalizer)
        self.assertIn('rangeOfString:@"?"', normalizer)
        self.assertIn('rangeOfString:@"#"', normalizer)
        self.assertIn("matchesMarker:", block_after(source, "+ (DYYYPrivacyRecordUploadKind)uploadKindForNormalizedPath:(NSString *)path {"))


class LoginHeaderRegressionTests(unittest.TestCase):
    def test_legacy_fixture_misses_mixed_case_but_contract_preserves_key(self) -> None:
        headers = {"x-BuNdLe-Id": "com.ss.iphone.ugc.Aweme", "X-APP-bundle-ID": "com.ss.iphone.ugc.Aweme"}
        self.assertEqual(legacy_header_rewrite(headers), headers)
        updated = case_insensitive_header_rewrite(headers)
        self.assertEqual(set(updated), set(headers))
        self.assertEqual(updated["x-BuNdLe-Id"], "replacement.bundle")
        self.assertEqual(updated["X-APP-bundle-ID"], "replacement.bundle")

    def test_source_matches_header_names_without_changing_original_keys(self) -> None:
        source = read_source("Sources/Features/DYYYLoginBypassManager.m")
        method = block_after(source, "+ (NSDictionary *)headersByReplacingBundleIdentifiers:(NSDictionary *)headers {")
        self.assertRegex(method, r"for\s*\(id\s+key\s+in\s+headers\)")
        self.assertIn("lowercaseString", method)
        self.assertRegex(method, r"mutableHeaders\s*\[\s*key\s*\]\s*=")
        self.assertNotIn("NSArray<NSString *> *headerKeys", method)


class AgreementLifecycleRegressionTests(unittest.TestCase):
    def test_accepting_agreement_calls_shared_runtime_entry(self) -> None:
        settings = read_source("Sources/Settings/DYYYSettingViewController.m")
        accepted = block_after(settings, "- (void)showAgreementAlert {")
        self.assertIn('setBool:YES forKey:@"DYYYUserAgreementAccepted"', accepted)
        self.assertIn("DYYYStartAgreementHooksForCurrentProcess();", accepted)
        manager_header = read_source("Sources/Hooking/DYYYHookManager.h")
        self.assertIn("DYYYStartAgreementHooksForCurrentProcess(void)", manager_header)

    def test_repeated_agreement_phase_only_retries_idempotent_installers(self) -> None:
        manager = read_source("Sources/Hooking/DYYYHookManager.m")
        self.assertIn("retryOnRepeatedPhaseStart", manager)
        self.assertRegex(manager, r"!firstPhaseStart\s*&&\s*!descriptor\.retryOnRepeatedPhaseStart")
        self.assertIn('"feed.music-button"', manager)
        self.assertIn('"tabs.message-mine"', manager)
        self.assertIn('"comment.extra-tabs"', manager)


class MusicButtonLifecycleRegressionTests(unittest.TestCase):
    def test_legacy_detach_fixture_cannot_restore_same_object(self) -> None:
        class View:
            def __init__(self, parent=None):
                self.parent = parent
                self.hidden = False

            def remove_from_superview(self):
                self.parent = None

        parent = View()
        child = View(parent)
        child.hidden = True
        child.remove_from_superview()
        self.assertIsNone(child.parent)
        self.assertIsNotNone(parent)
        # The old code has destroyed the live parent/child relationship.

    def test_reversible_fixture_restores_original_state_without_detaching(self) -> None:
        class View:
            def __init__(self, parent=None, hidden=False):
                self.parent = parent
                self.hidden = hidden
                self.original_hidden = hidden
                self.plugin_hidden = False

        parent = View()
        child = View(parent)

        def apply_music_setting(view: View, enabled: bool) -> None:
            if enabled:
                view.hidden = True
                view.plugin_hidden = True
            elif view.plugin_hidden:
                view.hidden = view.original_hidden
                view.plugin_hidden = False

        apply_music_setting(child, True)
        self.assertTrue(child.hidden)
        self.assertIs(child.parent, parent)
        apply_music_setting(child, False)
        self.assertFalse(child.hidden)
        self.assertIs(child.parent, parent)

        initially_hidden = View(parent, hidden=True)
        apply_music_setting(initially_hidden, True)
        apply_music_setting(initially_hidden, False)
        self.assertTrue(initially_hidden.hidden)

    def test_music_hide_tracks_host_visibility_changes_before_disable(self) -> None:
        # Reproduce the reviewer sequence: host initially shows; DYYY masks; host
        # subsequently wants hidden; disabling DYYY must restore that latest intent.
        view = {"native_hidden": False, "hidden": False, "plugin_hidden": False}

        def apply(enabled: bool) -> None:
            if enabled:
                view["hidden"] = True
                view["plugin_hidden"] = True
            elif view["plugin_hidden"]:
                view["hidden"] = view["native_hidden"]
                view["plugin_hidden"] = False

        apply(True)
        view["native_hidden"] = True  # intercepted host setHidden:YES while masked
        view["hidden"] = True
        apply(False)
        self.assertTrue(view["hidden"])

        music = read_source("Sources/Features/DYYYHideMusicButtonHooks.m")
        xm = read_source("DYYY.xm")
        setter = block_after(xm, "%hook UIView")
        setter = setter[setter.index("- (void)setHidden:(BOOL)hidden {"):]
        self.assertIn("BOOL DYYYMusicButtonApplyHostHiddenIntent", music)
        self.assertIn("state.originalHidden = hidden;", music)
        self.assertIn("DYYYMusicButtonApplyHostHiddenIntent(self, hidden)", setter)
        self.assertIn("gDYYYMusicVisibilityMutationDepth++", music)
        self.assertIn("gDYYYMusicVisibilityMutationDepth > 0", music)

    def test_source_keeps_hierarchy_and_exposes_immediate_restore(self) -> None:
        music = read_source("Sources/Features/DYYYHideMusicButtonHooks.m")
        settings = read_source("Sources/Settings/DYYYSettingViewController.m")
        self.assertNotIn("removeFromSuperview", music)
        self.assertIn("DYYYRefreshMusicButtonVisibilityForCurrentViews", music)
        self.assertIn("DYYYRefreshMusicButtonVisibilityForCurrentViews", settings)
        self.assertIn("weakToStrongObjectsMapTable", music)
        self.assertIn("state.originalHidden", music)
        self.assertIn("FOUNDATION_EXPORT void DYYYRefreshMusicButtonVisibilityForCurrentViews(void)", settings)


class BackupSettingsDependencyRegressionTests(unittest.TestCase):
    def test_dependency_accumulator_allows_writes_from_both_blocks(self) -> None:
        settings = read_source("Sources/Settings/DYYYSettingViewController.m")
        decision = block_after(settings, "- (BOOL)isSettingEnabledForKey:(NSString *)key {")
        # 两个枚举 block 都会更新同一结果；缺少 __block 会导致原生编译失败。
        self.assertRegex(decision, r"__block\s+BOOL\s+enabled\s*=")
        for marker in ("[valueDependencies enumerateKeysAndObjectsUsingBlock:",
                       "[mutualExclusions enumerateKeysAndObjectsUsingBlock:"):
            self.assertIn("enabled =", block_after(decision, marker))
        self.assertIn("return enabled;", decision)

    @staticmethod
    def _legacy_backup_page_enabled(key: str) -> bool:
        # The old fallback returned YES for every non-speed-button key.
        return key not in {"DYYYAutoHideSpeedButton", "DYYYAutoHideSpeedButtonTime"}

    @staticmethod
    def _shared_rule_enabled(key: str, values: dict[str, bool]) -> bool:
        sources = {
            "DYYYDanmuColor": "DYYYEnableDanmuColor",
            "DYYYLongPressPanelBlur": "DYYYEnableModernPanel",
            "DYYYLongPressPanelDark": "DYYYEnableModernPanel",
        }
        source = sources.get(key)
        return values.get(source, False) if source else True

    def test_legacy_backup_page_leaves_dependency_targets_editable(self) -> None:
        self.assertTrue(self._legacy_backup_page_enabled("DYYYDanmuColor"))
        self.assertFalse(self._shared_rule_enabled("DYYYDanmuColor", {"DYYYEnableDanmuColor": False}))
        self.assertFalse(self._shared_rule_enabled("DYYYLongPressPanelBlur", {"DYYYEnableModernPanel": False}))
        self.assertTrue(self._shared_rule_enabled("DYYYLongPressPanelBlur", {"DYYYEnableModernPanel": True}))

    def test_blur_dark_sync_removes_xor_and_source_uses_shared_config(self) -> None:
        blur, dark = True, False  # Legacy/external defaults can already contain XOR.
        dark = blur  # Deterministic normalization: Blur is canonical at page entry.
        self.assertEqual(blur, dark)
        dark = False  # Toggling either synchronized switch updates its peer.
        blur = dark
        self.assertEqual(blur, dark)

        settings = read_source("Sources/Settings/DYYYSettingViewController.m")
        cell = block_after(settings, "- (UITableViewCell *)tableView:(UITableView *)tableView cellForRowAtIndexPath:")
        self.assertIn("isSettingEnabledForKey:item.key", cell)
        self.assertIn("settingsDependencyConfig", settings)
        self.assertIn("conditionalDependencies", settings)
        self.assertIn("valueDependencies", settings)
        self.assertIn("mutualExclusions", settings)
        self.assertIn("normalizeSynchronizedSettings", settings)
        self.assertIn("handleConflictsAndDependenciesForSetting:item.key isEnabled:sender.isOn", settings)
        text_change = block_after(settings, "- (void)textFieldDidChange:(UITextField *)textField {")
        self.assertIn("valueDependencyRules[item.key]", text_change)
        self.assertIn("updateDependentItemsForSetting:item.key", text_change)
        self.assertIn("DYYYRefreshMusicButtonVisibilityForCurrentViews", settings)
        helper = read_source("Sources/Settings/DYYYSettingsHelper.m")
        self.assertIn('@"DYYYLongPressPanelBlur" : @[ @"DYYYLongPressPanelDark" ]', helper)
        self.assertIn('@"DYYYLongPressPanelDark" : @[ @"DYYYLongPressPanelBlur" ]', helper)


class InstallerRetryRegressionTests(unittest.TestCase):
    def test_legacy_started_before_lookup_loses_late_class(self) -> None:
        started = False
        installed = False
        attempts = 0

        def old_start(target_present: bool) -> None:
            nonlocal started, installed, attempts
            if started:
                return
            started = True
            attempts += 1
            if target_present:
                installed = True

        old_start(False)
        old_start(True)
        self.assertEqual(attempts, 1)
        self.assertFalse(installed)

    def test_safe_retry_installs_late_class_once(self) -> None:
        installed = False
        attempts = 0

        def retryable_start(target_present: bool) -> None:
            nonlocal installed, attempts
            if installed:
                return
            attempts += 1
            if target_present:
                installed = True

        retryable_start(False)
        retryable_start(True)
        retryable_start(True)
        self.assertTrue(installed)
        self.assertEqual(attempts, 2)

    def test_feature_installers_have_safe_retry_and_deduplicated_hook_paths(self) -> None:
        expected = {
            "Sources/Features/DYYYHideMusicButtonHooks.m": "DYYYStartHideMusicButtonHooks",
            "Sources/Features/DYYYHideMessageAndMinePageHooks.m": "DYYYStartHideMessageAndMinePageHooks",
            "Sources/Features/DYYYHideCommentAIAnalysisHooks.m": "DYYYStartHideCommentAIAnalysisHooks",
        }
        for relative, entry in expected.items():
            with self.subTest(entry=entry):
                source = read_source(relative)
                self.assertIn("_dyld_register_func_for_add_image", source)
                self.assertIn("DYYYAttemptInstall", source)
                entry_block = block_after(source, f"void {entry}(void) {{")
                self.assertNotIn("atomic_compare_exchange_strong(&gDYYY", entry_block)
        comment = read_source("Sources/Features/DYYYHideCommentAIAnalysisHooks.m")
        self.assertIn("DYYYRuntimeHookInstallStatusAlreadyInstalled", comment)
        self.assertIn("DYYYInstallRuntimeHook", comment)

        manager = read_source("Sources/Hooking/DYYYHookManager.m")
        self.assertRegex(manager, r'\{ "feed\.template", DYYYHookPhaseAfterAgreement, DYYYStartHideTemplateCollectionHooks, YES \}')
        self.assertRegex(manager, r'\{ "interaction-counts\.exact", DYYYHookPhaseAfterAgreement, DYYYStartExactInteractionCountHooks, YES \}')
        template = read_source("Sources/Features/DYYYHideTemplateCollectionHooks.m")
        exact = read_source("Sources/Features/DYYYExactInteractionCountHooks.m")
        self.assertIn("gDYYYHideTemplateCollectionHooksInProgress", template)
        self.assertNotIn("gDYYYHideTemplateCollectionHooksStarted", template)
        self.assertIn("previous == (IMP)DYYYCommentHeaderBuildSubComponents", template)
        self.assertIn("gDYYYExactInteractionCountInstallInProgress", exact)
        self.assertNotIn("gDYYYExactInteractionCountHooksStarted", exact)
        self.assertIn("DYYYInstallRuntimeHook", exact)
        xm = read_source("DYYY.xm")
        callback = block_after(xm, "static void DYYYRunAgreementClassRetry")
        self.assertIn("DYYYUserAgreementAccepted", callback)
        self.assertIn("DYYYHookManagerStartAfterAgreementPhase()", callback)
        manager = read_source("Sources/Hooking/DYYYHookManager.m")
        self.assertRegex(manager, r'\{ "feed\.template", DYYYHookPhaseAfterAgreement, DYYYStartHideTemplateCollectionHooks, YES \}')
        self.assertRegex(manager, r'\{ "interaction-counts\.exact", DYYYHookPhaseAfterAgreement, DYYYStartExactInteractionCountHooks, YES \}')
        template = read_source("Sources/Features/DYYYHideTemplateCollectionHooks.m")
        exact = read_source("Sources/Features/DYYYExactInteractionCountHooks.m")
        self.assertIn("gDYYYHideTemplateCollectionHooksInProgress", template)
        self.assertNotIn("gDYYYHideTemplateCollectionHooksStarted", template)
        self.assertIn("previous == replacement", template)
        self.assertIn("gDYYYExactInteractionCountInstallInProgress", exact)
        self.assertNotIn("gDYYYExactInteractionCountHooksStarted", exact)
        self.assertIn("DYYYInstallRuntimeHook", exact)

    def test_mine_page_chrome_restores_original_hidden_and_tracks_native_hidden_intent(self) -> None:
        view = {"native_hidden": False, "hidden": False, "plugin_hidden": False}

        def apply(enabled: bool) -> None:
            if enabled:
                view["hidden"] = True
                view["plugin_hidden"] = True
            elif view["plugin_hidden"]:
                view["hidden"] = view["native_hidden"]
                view["plugin_hidden"] = False

        apply(True)
        view["native_hidden"] = True  # captured by the shared UIView setter
        view["hidden"] = True
        apply(False)
        self.assertTrue(view["hidden"])

        feature = read_source("Sources/Features/DYYYHideMessageAndMinePageHooks.m")
        settings = read_source("Sources/Settings/DYYYSettingViewController.m")
        xm = read_source("DYYY.xm")
        state_apply = block_after(feature, "static void DYYYApplyMineChromeState(")
        self.assertIn("DYYYMineChromeApplyHostHiddenIntent", feature)
        self.assertIn("state.originalHidden = hidden;", feature)
        self.assertNotIn("view.alpha =", state_apply)
        self.assertNotIn("view.userInteractionEnabled =", state_apply)
        self.assertNotIn("view.accessibilityElementsHidden =", state_apply)
        self.assertIn("DYYYRefreshMinePageChromeForCurrentViews", settings)
        setter = block_after(xm, "%hook UIView")
        self.assertIn("DYYYMineChromeApplyHostHiddenIntent(self, hidden)", setter)

    def test_mini_program_keeps_existing_bounded_retry_and_duplicate_guard(self) -> None:
        reward = read_source("Sources/Features/DYYYMiniProgramRewardBypass.m")
        self.assertIn("DYYYMiniProgramScheduleRetryIfNeeded", reward)
        self.assertIn("DYYYMiniProgramImageAdded", reward)
        self.assertIn("currentImplementation == replacement", reward)
        self.assertIn("MSHookMessageEx", reward)


if __name__ == "__main__":
    unittest.main(verbosity=2)

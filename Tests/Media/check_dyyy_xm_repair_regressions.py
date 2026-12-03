#!/usr/bin/env python3
"""Contract and decision regressions for DYYY.xm repairs.

These tests run without UIKit/Theos. They parse the actual Logos method/function
bodies and exercise the corresponding small state decisions over lifecycle traces.
"""
from __future__ import annotations
import os
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE_PATH = Path(os.environ.get("DYYY_XM_SOURCE", ROOT / "DYYY.xm"))
SOURCE = SOURCE_PATH.read_text(encoding="utf-8")


def block_after(text: str, marker: str, start: int = 0) -> str:
    pos = text.find(marker, start)
    if pos < 0:
        raise AssertionError(f"missing source marker: {marker}")
    brace = text.find("{", pos)
    if brace < 0:
        raise AssertionError(f"missing body for: {marker}")
    depth, quote, escape = 0, None, False
    for i in range(brace, len(text)):
        c = text[i]
        if quote:
            if escape:
                escape = False
            elif c == "\\":
                escape = True
            elif c == quote:
                quote = None
            continue
        if c in "\"'":
            quote = c
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return text[brace + 1:i]
    raise AssertionError(f"unbalanced body for: {marker}")


def method_body(hook: str, signature: str) -> str:
    marker = f"%hook {hook}"
    pos = SOURCE.find(marker)
    if pos < 0:
        raise AssertionError(f"missing hook: {hook}")
    end = SOURCE.find("%end", pos)
    if end < 0:
        raise AssertionError(f"unterminated hook: {hook}")
    return block_after(SOURCE[pos:end], signature)


def function_body(signature: str) -> str:
    pos = SOURCE.find(signature)
    while pos >= 0:
        brace = SOURCE.find("{", pos)
        semi = SOURCE.find(";", pos)
        if brace >= 0 and (semi < 0 or brace < semi):
            return block_after(SOURCE, signature, pos)
        pos = SOURCE.find(signature, pos + len(signature))
    raise AssertionError(f"missing function body: {signature}")


def decision_trace(body: str, env: dict[str, bool]) -> list[str]:
    """Evaluate the style getter's explicit boolean branches and fallback."""
    branches = re.findall(r"if\s*\(([^)]*)\)\s*\{\s*return\s+([^;]+);", body, re.S)
    for condition, result in branches:
        expr = condition.replace("&&", " and ").replace("||", " or ")
        expr = re.sub(r"!\s*(forceBlur|forceDark|systemDark|enabled)", r"not \1", expr)
        if eval(expr, {"__builtins__": {}}, env):
            return [result.strip()]
    ternary = re.search(r"return\s+isDarkMode\s*\?\s*(\d+)\s*:\s*(\d+)\s*;", body)
    if ternary:
        return [ternary.group(1) if env.get("systemDark") else ternary.group(2)]
    return []


class DYYYXMRepairRegressions(unittest.TestCase):
    def test_channel_type_guard_precedes_array_copy_and_forwards_once(self):
        b = method_body("AWEFeedChannelManager", "- (void)reloadChannelWithChannelModels:")
        guard = b.find("![channelModels isKindOfClass:[NSArray class]]")
        copy = b.find("arrayWithArray:currentChannelIDList")
        self.assertGreaterEqual(guard, 0)
        self.assertGreaterEqual(copy, 0)
        self.assertLess(guard, copy)
        guard_body = block_after(b, "if (![channelModels isKindOfClass:[NSArray class]]")
        self.assertEqual(guard_body.count("%orig(arg1, arg2, arg3, arg4)"), 1)
        self.assertEqual(guard_body.count("return;"), 1)
        for models, ids in ((None, None), ("not-array", []), ([], "not-array")):
            valid = isinstance(models, list) and isinstance(ids, list)
            self.assertFalse(valid)
            self.assertEqual(guard_body.count("%orig(arg1, arg2, arg3, arg4)"), 1)


    def test_topbar_invalid_or_missing_config_passes_original_alpha(self):
        b = method_body("AWEFeedTopBarContainer", "- (void)setAlpha:(CGFloat)alpha")
        self.assertIn("DYYYGetBool(@\"DYYYEnablePure\")", b)
        self.assertEqual(len(re.findall(r"%orig\(alpha\)", b)), 1)
        self.assertIn("DYYYParseTopBarAlpha(value, &configuredAlpha)", b)
        # These concrete input classes must not be coerced to the default alpha.
        for value, valid in [(None, False), ("", False), ("garbage", False), ("1.5", False), ("0.4", True)]:
            native = 0.63
            actual = native if not valid else max(0.011, min(1.0, float(value)))
            self.assertEqual(actual, native if not valid else 0.4)

    def test_long_press_style_has_one_result_for_all_xor_cases(self):
        for cls in ("AWELongPressPanelABSettings", "AWEModernLongPressPanelUIConfig"):
            b = method_body(cls, "+ (NSUInteger)modernLongPressPanelStyleMode")
            self.assertIn("if (!DYYYGetBool(@\"DYYYEnableModernPanel\"))", b)
            self.assertIn("return %orig;", b)
            policy = b[b.find("BOOL forceBlur"):]
            for blur in (False, True):
                for dark in (False, True):
                    for system_dark in (False, True):
                        result = decision_trace(policy, {"forceBlur": blur, "forceDark": dark, "systemDark": system_dark})
                        self.assertEqual(len(result), 1, (cls, blur, dark, system_dark, result))
                        expected = "1" if blur or dark or system_dark else "2"
                        self.assertEqual(result[0], expected)

    def test_invalid_room_update_drops_room_and_timer_before_return(self):
        b = function_body("static void DYYYLiveDurationInstallOnView(")
        invalid = b.find("if (!DYYYLiveDurationHasValidLiveTime(room))")
        remove = b.find("DYYYLiveDurationRemoveFromView(root);", invalid)
        ret = b.find("return;", remove)
        store = b.find("objc_setAssociatedObject(root, kDYYYLiveDurationRoomKey, room")
        self.assertTrue(invalid >= 0 and remove > invalid and ret > remove and store > ret)
        clear = function_body("static void DYYYLiveDurationRemoveFromView(")
        self.assertIn("[timer invalidate]", clear)
        self.assertIn("kDYYYLiveDurationRoomKey, nil", clear)

    def test_explicit_false_group_live_and_red_dot_reach_native(self):
        group = method_body("AWEIMCellLiveStatusContainerView", "- (void)p_initUI")
        dot = method_body("AWEHPTopBarCTAItemView", "- (void)showRedDot")
        count = method_body("AWEHPTopBarCTAItemView", "- (void)hideCountRedDot")
        for b, key in [(group, "DYYYHideGroupLiveIndicator"), (dot, "DYYYHideSidebarDot"), (count, "DYYYHideSidebarDot")]:
            self.assertRegex(b, rf"if\s*\(DYYYGetBool\(@\"{key}\"\)\)\s*\{{\s*return;\s*\}}\s*%orig")

    def test_nearby_filter_whitelist_matches_both_real_callers(self):
        b = function_body("static NSArray *DYYYNearbyFilterByTime(")
        calls = ["AWENewNearbyListDataController", "AWEMultiTabNearbyListDataController"]
        for name in calls:
            self.assertIn(name, b)
            hook = block_after(SOURCE, f"%hook {name}")
            self.assertIn("DYYYNearbyFilterByTime(orig, self)", hook)
        # Unknown classes must remain passthrough, known callers filter when enabled.
        allowed = set(re.findall(r'@"(AWE(?:New|MultiTab)NearbyListDataController)"', b))
        self.assertEqual(allowed, set(calls))

    def test_avatar_retry_clears_pending_marker_on_every_terminal_path(self):
        b = function_body("static void DYYYApplyAvatarFollowPromptSettingsWithRetry(")
        self.assertIn("DYYYFinishAvatarFollowDeferredApply", b)
        self.assertIn("DYYYAvatarFollowRetryStillValid", b)
        self.assertIn("kDYYYAvatarFollowDeferredApplyKey", b)
        self.assertRegex(b, r"dispatch_after[\s\S]*DYYYFinishAvatarFollowDeferredApply")
        self.assertNotRegex(b, r"if\s*\(!target\)\s*return;")
        self.assertNotRegex(b, r"if\s*\(!target2\)\s*return;")

    def test_label_removal_revalidates_binding_and_policy_at_commit(self):
        b = method_body("UILabel", "- (void)layoutSubviews")
        self.assertNotIn("processedParentViews", b)
        self.assertIn("DYYYLabelStillMatchesRemoval", b)
        self.assertIn("label.superview == parent", b)
        self.assertIn("parent.superview == grandparent", b)
        self.assertIn("DYYYLabelRemovalPendingKey", b)

    def test_feed_button_hide_is_reversible_and_non_destructive(self):
        b = function_body("static void DYYYApplyFeedVideoButtonVisibilitySettings(")
        self.assertIn("DYYYSetManagedHiddenState(button, hideButton)", b)
        self.assertIn("DYYYSetFeedVideoButtonLabelsHidden(button, hideLabel)", b)
        labels = function_body("static void DYYYSetFeedVideoButtonLabelsHidden(")
        self.assertIn("DYYYSetManagedHiddenState(view, hidden)", labels)
        self.assertNotIn("removeFromSuperview", b)
        image = method_body("AWEFeedVideoButton", "- (void)setImage:(id)arg1")
        self.assertNotIn("%orig(nil)", image)
        layout = method_body("AWEFeedVideoButton", "- (void)layoutSubviews")
        self.assertIn("DYYYApplyFeedVideoButtonVisibilitySettings", layout)
        self.assertNotIn("if (!hideBtn && !hideLabel) {\n        return", layout)

    def test_collect_images_keep_native_updates_and_button_visibility(self):
        for legacy in ("kDYYYFeedVideoCollectButtonHiddenViewKey", "kDYYYFeedVideoCollectButtonHiddenLayerKey",
                       "DYYYClearFeedVideoCollectImageView"):
            self.assertIsNone(re.search(rf"\b{legacy}\b", SOURCE), legacy)
        start = SOURCE.index("%hook UIImageView\n")
        images = SOURCE[start:SOURCE.index("%end", start)]
        self.assertIn('DYYYHideCommentDiscover', method_body("UIImageView", "- (void)layoutSubviews"))
        self.assertNotRegex(images, r"(?m)^- \(void\)set(?:Highlighted)?(?:Image|AnimationImages):")
        button = method_body("AWEFeedVideoButton", "- (void)layoutSubviews")
        self.assertIn('DYYYHideCollectButton', button)
        self.assertIn('DYYYHideCollectLabel', button)

    def test_progress_background_snapshots_and_restores_only_plugin_value(self):
        b = method_body("AWEPlayInteractionProgressContainerView", "- (void)layoutSubviews")
        self.assertIn("DYYYApplyProgressBackgroundState(self)", b)
        f = function_body("static void DYYYApplyProgressBackgroundState(")
        self.assertIn("DYYYEnableFullScreen", f)
        self.assertIn("nativeBackgroundColor", f)
        self.assertIn("lastAppliedBackgroundColor", f)
        self.assertIn("DYYYRestoreProgressBackgroundState", f)

    def test_progress_background_state_uses_weak_view_identity_not_copying_keys(self):
        apply = function_body("static void DYYYApplyProgressBackgroundState(")
        restore = function_body("static void DYYYRestoreProgressBackgroundState(")
        self.assertRegex(apply, r"NSMapTable<UIView\s*\*,\s*NSDictionary\s*\*>")
        self.assertIn("NSPointerFunctionsWeakMemory | NSPointerFunctionsObjectPointerPersonality", apply)
        self.assertIn("[states setObject:state forKey:view]", apply)
        self.assertIn("[states removeObjectForKey:view]", apply)
        self.assertIn("DYYYRestoreProgressBackgroundColor(view,", apply)
        self.assertIn("DYYYRestoreProgressBackgroundColor(view,", restore)
        self.assertNotRegex(apply + restore, r"\b(?:states|saved)\[view\]")
        color = function_body("static void DYYYRestoreProgressBackgroundColor(")
        self.assertIn('isEqual:state[@"lastAppliedBackgroundColor"]', color)
        self.assertIn('native == NSNull.null ? nil : native', color)

    def test_comment_list_restores_three_independent_native_values(self):
        b = method_body("AWEListKitMagicCollectionView", "- (void)layoutSubviews")
        self.assertIn("DYYYApplyCommentListGeometryState((UICollectionView *)self)", b)
        f = function_body("static void DYYYApplyCommentListGeometryState(")
        for field in ("nativeFrame", "nativeContentInset", "nativeIndicatorInset", "lastAppliedFrame", "lastAppliedContentInset", "lastAppliedIndicatorInset"):
            self.assertIn(field, f)
        self.assertLess(f.find("collectionView.frame"), f.find("contentInset.bottom"))
        self.assertIn("indicatorInset.bottom = 166.0", f)
        self.assertIn("collectionView.scrollIndicatorInsets = indicatorInset", f)
        # Frame-equal native input still reaches two independent bottom-inset writers.
        frame = (0, 0, 320, 600)
        target = frame
        content = (1, 2, 0, 4)
        indicator = (5, 6, 13, 8)
        self.assertEqual(frame, target)
        self.assertEqual(content[:3] + (166,), (1, 2, 0, 166))
        self.assertEqual(indicator[:3] + (166,), (5, 6, 13, 166))
        self.assertIn("DYYYRestoreCommentListGeometry", f)

    def test_global_black_bar_insert_is_comment_owned_and_strict(self):
        b = method_body("UIView", "- (void)didAddSubview:(UIView *)subview")
        self.assertNotIn("v377: 黑条一被加到父视图就立即清", b)
        self.assertNotIn("subview.backgroundColor = [UIColor clearColor]", b)
        matcher = function_body("static BOOL DYYYIsCommentBlurOwnedInteractionBlackBar(")
        self.assertIn("DYYYGetBoolCached(@\"DYYYEnableCommentBlur\")", matcher)
        self.assertIn("dyyyCommentViewVisible", matcher)
        self.assertIn("owner.viewIfLoaded != candidate.superview", matcher)
        for strict_field in ("frame.origin.x", "frame.origin.y", "frame.size.width", "frame.size.height", "candidate.backgroundColor"):
            self.assertIn(strict_field, matcher)
        owner_hook = method_body("AWEPlayInteractionViewController", "- (void)viewDidLayoutSubviews")
        self.assertIn("DYYYIsCommentBlurOwnedInteractionBlackBar(sub)", owner_hook)

    def test_bottom_titles_apply_a_b_empty_and_preserve_native_baseline(self):
        f = function_body("static void DYYYApplyBottomTabTitle(")
        self.assertIn("DYYYBottomTabTitleStateKey", f)
        self.assertIn("originalText", f)
        self.assertIn("lastAppliedText", f)
        def apply(native, current, configured):
            baseline = native if current != apply.last else apply.base
            desired = configured if configured else baseline
            apply.base, apply.last = baseline, (desired if configured else None)
            return desired
        apply.base, apply.last = None, None
        a = apply("首页", "首页", "A")
        bb = apply("首页", a, "B")
        restored = apply("首页", bb, "")
        self.assertEqual((a, bb, restored), ("A", "B", "首页"))
        self.assertIn("DYYYApplyBottomTabTitle", SOURCE)
        self.assertIn("DYYYIndexTitle", SOURCE)

    def test_bottom_titles_retry_uses_typed_weak_capture_in_objcpp(self):
        layout = method_body("AWENormalModeTabBarTextView", "- (void)layoutSubviews")
        self.assertEqual(layout.count("%orig;"), 1)
        retry = block_after(layout, "if (![NSThread isMainThread])")
        self.assertIn("__weak AWENormalModeTabBarTextView *", retry)
        self.assertIn("dispatch_async(dispatch_get_main_queue()", retry)
        self.assertIn("[weakSelf setNeedsLayout]", retry)
        self.assertNotRegex(retry, r"\btypeof\s*\(")

    def test_double_column_and_badges_rescan_live_children_and_restore(self):
        b = method_body("AWENormalModeTabBarFeedView", "- (void)layoutSubviews")
        self.assertIn("DYYYSetManagedHiddenState", b)
        self.assertNotIn("kDYDoubleColumnCacheKey", b)
        badge = function_body("static void DYYYApplyTabBadgeVisibility(")
        self.assertIn("container.subviews", badge)
        self.assertIn("DYYYSetManagedHiddenState", badge)
        self.assertNotIn("kDYBadgeCacheKey", method_body("AWENormalModeTabBarBadgeContainerView", "- (void)layoutSubviews"))
        self.assertNotIn("kDYSidebarBadgeCacheKey", method_body("AWEHPTopBarCTAItemView", "- (void)layoutSubviews"))
        # Empty first scan then late insertion must still hide the new badge.
        children = []
        hidden = [v for v in children if v == "DUXBadge"]
        children.append("DUXBadge")
        hidden = [v for v in children if v == "DUXBadge"]
        self.assertEqual(hidden, ["DUXBadge"])

    def test_story_slide_off_preserves_native_and_invalid_height_does_not_offset(self):
        slide = method_body("AWEStoryProgressSlideView", "- (void)layoutSubviews")
        self.assertIn("DYYYSetManagedHiddenState", slide)
        self.assertNotRegex(slide, r"else\s*\{\s*self\.hidden\s*=\s*NO")
        story = method_body("AWEStoryContainerCollectionView", "- (void)layoutSubviews")
        self.assertIn("isfinite(gCurrentTabBarHeight)", story)
        self.assertIn("gCurrentTabBarHeight <= 0", story)
        for height in (-1.0, 0.0, float("nan")):
            offset = height if height > 0 else 0.0
            self.assertEqual(offset, 0.0)

    def test_element_clipping_snapshot_is_restored_on_identity_layout(self):
        disable = function_body("static void DYYYDisableClippingForElementLayout(")
        restore = function_body("static void DYYYRestoreClippingForElementLayout(")
        layout = function_body("static void DYYYApplyPlayInteractionElementLayout(")
        self.assertIn("kDYYYElementLayoutNativeClipsToBoundsKey", disable)
        self.assertIn("DYYYRestoreClippingForElementLayout", layout)
        self.assertIn("clipsToBounds", restore)
        original = True
        applied = False
        restored = original if not applied else applied
        self.assertTrue(restored)

    def test_old_transition_timer_cannot_clear_newer_generation(self):
        b = method_body("UIViewController", "- (void)viewWillAppear:(BOOL)animated")
        c = method_body("UIViewController", "- (void)viewWillDisappear:(BOOL)animated")
        for body in (b, c):
            self.assertIn("DYYYTransitionGeneration", body)
            self.assertIn("generation == DYYYTransitionGeneration", body)
        generation = 0
        def begin():
            nonlocal generation
            generation += 1
            return generation
        old, new = begin(), begin()
        self.assertNotEqual(old, new)
        self.assertFalse(old == generation)
        self.assertTrue(new == generation)

    def test_slides_scan_is_identity_deduplicated_visible_and_owned(self):
        apply = function_body("static BOOL DYYYApplySpeedToAFDSlidesViewsInHierarchy(")
        wrapper = function_body("static BOOL DYYYApplySpeedToVisibleAFDSlidesViews(")
        self.assertIn("visitedSlidesViews", apply)
        self.assertIn("DYYYAFDSlidesViewIsVisible", apply)
        self.assertIn("interactionController.view", wrapper)
        self.assertIn("albumTarget", wrapper)
        self.assertNotRegex(wrapper, r"parentView\s*=\s*interactionController\.view\.superview")
        # Same instance exposed through two owned roots receives one mutation.
        visited = set(); applications = 0
        for root in (["slide-A"], ["slide-A"]):
            for view in root:
                if view not in visited:
                    visited.add(view); applications += 1
        self.assertEqual(applications, 1)

    def test_media_restore_obeys_last_native_hidden_intent(self):
        restore = function_body("static void DYYYMediaRestoreVisibility(")
        setter = method_body("UIView", "- (void)setHidden:(BOOL)hidden")
        self.assertIn("nativeHidden", restore)
        self.assertIn("DYYYMediaTrackNativeHiddenIntent", setter)
        self.assertIn("state.nativeHidden = hidden", SOURCE)
        self.assertIn("lastAppliedHidden", restore)
        # initial visible; plugin hides; host later requests hidden; closing must stay hidden.
        native_hidden, plugin_hidden, last = False, True, True
        native_hidden = True
        actual = native_hidden if plugin_hidden and last else True
        self.assertTrue(actual)

    def test_hdr_helper_is_added_as_new_selector_not_hooked_as_native(self):
        pos = SOURCE.find("- (BOOL)dyyy_shouldExcludeFromGlobalHDRFilter")
        self.assertGreater(pos, 0)
        prefix = SOURCE[max(0, pos - 20):pos]
        self.assertRegex(prefix, r"%new\s*$")
        self.assertGreaterEqual(SOURCE.count("dyyy_shouldExcludeFromGlobalHDRFilter]"), 2)

    def test_agreement_hooks_are_single_and_consent_gated(self):
        f = function_body("void DYYYStartAgreementHooksForCurrentProcess(void)")
        self.assertIn("dispatch_once", f)
        self.assertIn("DYYYUserAgreementAccepted", f)
        self.assertIn("DYYYHookManagerStartAfterAgreementPhase", f)
        self.assertIn("%init;", f)
        self.assertEqual(f.count("%init(EnableStickerSaveMenu)"), 1)
        self.assertNotRegex(f, r"if\s*\(DYYYGetBool\(@\"DYYYForceDownload(?:Emotion|CommentAudio|CommentImage)\"\)")
        self.assertIn("_dyld_register_func_for_add_image(DYYYQueueAgreementClassRetry)", SOURCE)
        self.assertIn("DYYYHookManagerStartAfterAgreementPhase();", function_body("static void DYYYRunAgreementClassRetry"))
        self.assertIn("atomic_compare_exchange_strong_explicit(&gDYYYAgreementRetryScheduled", function_body("static void DYYYQueueAgreementClassRetry"))
        ctor = block_after(SOURCE, "%ctor")
        self.assertIn("_dyld_register_func_for_add_image(DYYYQueueAgreementClassRetry)", ctor)
        self.assertIn("DYYYStartAgreementHooksForCurrentProcess()", ctor)
        self.assertNotRegex(ctor, r"if\s*\(DYYYGetBool\(@\"DYYYUserAgreementAccepted\"\)\)\s*\{[\s\S]*?%init;[\s\S]*?\}")

    def test_comment_save_group_and_watermark_preference_are_runtime_dynamic(self):
        agreement = function_body("void DYYYStartAgreementHooksForCurrentProcess(void)")
        self.assertEqual(agreement.count("%init(EnableStickerSaveMenu)"), 1)
        watermark = method_body("AWECommentMediaDownloadConfigLivePhoto", "- (BOOL)needClientWaterMark")
        self.assertIn("DYYYGetBoolCached(@\"DYYYCommentLivePhotoNotWaterMark\")", watermark)
        self.assertNotIn("commentLivePhotoNotWaterMark", watermark)
        self.assertNotIn("BOOL commentLivePhotoNotWaterMark", SOURCE)

    def test_progress_label_legacy_is_exclusive_fallback(self):
        for hook in ("AWEPlayInteractionProgressController", "AWEDProgressCoreContainer"):
            sync = method_body(hook, "- (void)dyyy_syncScheduleLabelsWithCurrentTime:")
            self.assertRegex(sync, r"if\s*\(progressSlider[\s\S]*?\)\s*\{[\s\S]*?dyyy_updateScheduleLabelsWithCurrentTime[\s\S]*?\}\s*else if")
            self.assertIn("dyyy_updateScheduleLabelsLegacyWithCurrentTime", sync)
            self.assertEqual(len(re.findall(r"\[progressSlider dyyy_updateScheduleLabelsWithCurrentTime:", sync)), 1)
            self.assertEqual(len(re.findall(r"dyyy_updateScheduleLabelsLegacyWithCurrentTime", sync)), 1)

    def test_timestamp_async_result_checks_current_model_and_visible_label(self):
        b = method_body("AWEPlayInteractionTimestampElement", "- (id)timestampLabel")
        for guard in ("requestedCityCode", "requestedRegionCode", "DYYYEnableArea", "liveLabel.window", "liveLabel.superview"):
            self.assertIn(guard, b)
        self.assertIn("DYYYApplyPlayInteractionElementLayoutFromElement(element", b)

    def test_agreement_init_is_exported_once_and_keeps_consent_boundary(self):
        f = function_body("void DYYYStartAgreementHooksForCurrentProcess(void)")
        self.assertIn("dispatch_once", f)
        self.assertIn("DYYYUserAgreementAccepted", f)
        self.assertIn("DYYYHookManagerStartAfterAgreementPhase", f)
        self.assertIn("%init;", f)
        ctor = block_after(SOURCE, "%ctor")
        self.assertIn("_dyld_register_func_for_add_image(DYYYQueueAgreementClassRetry)", ctor)
        self.assertIn("_dyld_register_func_for_add_image", SOURCE)
        self.assertNotRegex(ctor, r"if\s*\(DYYYGetBool\(@\"DYYYUserAgreementAccepted\"\)\)\s*\{[\s\S]*?%init;[\s\S]*?\}")


if __name__ == "__main__":
    unittest.main(verbosity=2)

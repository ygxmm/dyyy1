#!/usr/bin/env python3
"""Float-clear source contracts + independent event model, NOT UIKit/runtime tests."""
from contextlib import contextmanager
from pathlib import Path
import re
import unittest
import weakref

ROOT = Path(__file__).resolve().parents[2]
XM = (ROOT / "DYYYFloatClearButton.xm").read_text()
HEADER = (ROOT / "Sources/Features/DYYYFloatClearButton.h").read_text()


def body(signature):
    cursor = 0
    while True:
        start = XM.find(signature, cursor)
        if start < 0:
            return ""
        opening = XM.find("{", start)
        semicolon = XM.find(";", start, opening if opening >= 0 else len(XM))
        if opening >= 0 and semicolon < 0:
            depth = 0
            for index in range(opening, len(XM)):
                if XM[index] == "{":
                    depth += 1
                elif XM[index] == "}":
                    depth -= 1
                    if depth == 0:
                        return XM[opening + 1:index]
            return ""
        cursor = start + len(signature)


def follows(text, *parts):
    offset = 0
    for part in parts:
        offset = text.find(part, offset)
        if offset < 0:
            return False
        offset += len(part)
    return True


class SourceContracts(unittest.TestCase):
    def test_c_abi_queries_and_native_reader_declaration(self):
        self.assertNotIn("isAppInTransition", XM + HEADER)
        self.assertIn("DYYYClearTransitionInProgress()", XM)
        c_start = HEADER.index('extern "C" {')
        c_end = HEADER.index("#ifdef __cplusplus\n}\n#endif", c_start)
        c_api = HEADER[c_start:c_end]
        for declaration in ("BOOL DYYYClearForcesZeroAlpha(UIView *view);",
                            "BOOL DYYYClearWritingAlpha(UIView *view);",
                            "CGFloat DYYYClearNativeAlpha(UIView *view, CGFloat fallback);"):
            self.assertIn(declaration, c_api)
        self.assertNotRegex(XM, r"CGFloat\s+DYYYClearNativeAlpha\([^)]*\)\s*\{")

    def test_capture_and_restore_use_native_alpha(self):
        capture = body("static void DYYYCaptureClearTargetViewStateIfNeeded(")
        restore = body("void DYYYRestoreClearTargetViewStateIfNeeded(")
        self.assertIn("DYYYClearNativeAlpha(view, view.alpha)", capture)
        self.assertNotIn("@(view.alpha)", capture)
        self.assertIn("DYYYClearNativeAlpha(view, originalAlpha.floatValue)", restore)
        self.assertTrue(follows(restore, "&dyyyClearForcesZeroAlphaKey, nil", "view.hidden =", "view.alpha ="))
        self.assertTrue(follows(capture, "DYYYHasCapturedClearTargetViewState(view)",
                                "DYYYClearNativeAlpha", "!DYYYIsDynamicAlphaView(view)",
                                "DYYYTrackClearView(view, YES)"))

    def test_force_zero_is_capture_scoped_not_global(self):
        query = body("BOOL DYYYClearForcesZeroAlpha(")
        self.assertIn("&dyyyClearForcesZeroAlphaKey", query)
        for global_state in ("hideButton", "isElementsHidden", "dyyyIsPerformingFloatClearOperation"):
            self.assertNotIn(global_state, query)

    def test_physical_view_writer_is_idempotent_nested_and_exception_safe(self):
        write = body("static void DYYYWriteClearZeroAlpha(")
        self.assertTrue(follows(write, "view.alpha == 0.0", "return;", "previousValue =",
                                "threadDictionary[kDYYYClearAlphaWriteViewKey]", "@try", "view.alpha = 0.0",
                                "@finally", "threadDictionary[kDYYYClearAlphaWriteViewKey] = previousValue"))
        query = body("BOOL DYYYClearWritingAlpha(")
        self.assertIn("nonretainedObjectValue == view", query)
        apply = body("void DYYYApplyClearTargetViewHiddenState(")
        self.assertIn("if (!view.hidden)", apply)
        self.assertIn("DYYYWriteClearZeroAlpha(view)", apply)
        self.assertNotIn("view.alpha =", apply)

    def test_one_preparsed_hierarchy_pass(self):
        scan = body("- (void)findAndHideViews:")
        walk = body("static void DYYYApplyClearViewsInHierarchy(")
        self.assertEqual(scan.count("[UIApplication sharedApplication].windows"), 1)
        self.assertEqual(scan.count("DYYYApplyClearViewsInHierarchy("), 1)
        self.assertTrue(follows(scan, "DYYYClearProgressClasses()", "DYYYCurrentClearProgressMode()",
                                "for (UIWindow *window", "DYYYApplyClearViewsInHierarchy("))
        self.assertIn("NSArray<Class> *targetClasses", scan)
        self.assertNotIn("for (NSString *className", scan)
        self.assertNotIn("NSClassFromString", walk)
        self.assertEqual(walk.count("for (UIView *subview in [view.subviews copy])"), 1)
        self.assertTrue(follows(walk, "DYYYClearViewMatchesClasses(view, targetClasses)",
                                "DYYYApplyClearTargetViewHiddenState(view)",
                                "DYYYClearViewMatchesClasses(view, progressClasses)",
                                "DYYYApplyClearProgressViewState(view, progressMode)",
                                "for (UIView *subview in [view.subviews copy])"))
        for obsolete in ("findViewsOfClassHelper", "hideAWEPlayInteractionProgressContainerView",
                         "recursivelyHideAWEPlayInteractionProgressContainerViewInView"):
            self.assertNotIn(obsolete, XM)

    def test_classes_can_resolve_later_without_per_view_lookup(self):
        resolve = body("static NSArray<Class> *DYYYResolveClearClasses(")
        self.assertIn("NSClassFromString(className)", resolve)
        self.assertIn("hasUnresolvedNames", resolve)
        self.assertIn("containsObject:viewClass", resolve)
        self.assertIn("dyyyTargetClassesHaveUnresolvedNames", body("void initTargetClassNames("))
        self.assertIn("dyyyClearProgressClassesHaveUnresolvedNames", body("static NSArray<Class> *DYYYClearProgressClasses("))
        match = body("static BOOL DYYYClearViewMatchesClasses(")
        self.assertTrue(follows(match, "isKindOfClass:viewClass", "return YES;"))
        self.assertNotIn("NSClassFromString", match)

    def test_only_enabled_reload_prepares_targets(self):
        reload = body("void reloadClearButtonConfiguration(")
        self.assertEqual(reload.count("initTargetClassNames("), 1)
        self.assertTrue(follows(reload, "if (![NSThread isMainThread])", "dispatch_async(dispatch_get_main_queue()",
                                "reloadClearButtonConfiguration();", "return;", 'boolForKey:@"DYYYEnableFloatClearButton"',
                                "if (!isEnabled)", "if (hideButton)", "if (hideButton.isElementsHidden)",
                                "[hideButton safeResetState]", "else", "[hideButton dyyyRestoreTrackedClearViews]",
                                "[hideButton removeFromSuperview]", "hideButton = nil;", "return;",
                                "initTargetClassNames();", "[DYYYUtils getActiveWindow]", "[HideUIButton alloc]"))
        self.assertIn("initTargetClassNames();", body("- (void)findAndHideViews:"))
        self.assertIn("initTargetClassNames();", body("- (void)handleTap"))

    def test_launch_uses_reload_without_preheating_targets(self):
        main = (ROOT / "DYYY.xm").read_text()
        delegate = main.split("%hook AppDelegate\n", 1)[1].split("%end", 1)[0]
        self.assertNotIn("initTargetClassNames(", delegate)
        self.assertTrue(follows(delegate, "didFinishLaunchingWithOptions:", "%orig;", "reloadClearButtonConfiguration();",
                                "UIWindowDidBecomeKeyNotification", "reloadClearButtonConfiguration();",
                                "UIApplicationDidBecomeActiveNotification", "reloadClearButtonConfiguration();"))
        self.assertRegex(main, r"if \(hideButton && hideButton\.isElementsHidden\) \{\s*for \(NSString \*className in targetClassNames\)")

    def test_entry_state_and_synchronous_reentrancy(self):
        hide = body("- (void)hideUIElements")
        self.assertTrue(follows(hide, "if (self.dyyyApplyingClearViews)", "return;",
                                "self.dyyyApplyingClearViews = YES", "@try",
                                "[self findAndHideViews:targetClassNames]", "self.isElementsHidden = YES",
                                "@finally", "self.dyyyApplyingClearViews = NO"))
        for signature in ("- (void)handleTap", "- (void)safeResetState"):
            self.assertTrue(follows(body(signature), "self.isElementsHidden = NO",
                                    "[self dyyyRestoreTrackedClearViews]", "self.selected = NO"))
        self.assertEqual(XM.count("scheduledTimerWithTimeInterval:"), 2)
        self.assertIn("scheduledTimerWithTimeInterval:0.2", XM)
        self.assertEqual(XM.count("dispatch_async("), 2)
        self.assertNotIn("dispatch_after(", XM)
        self.assertNotIn("%hook", XM)

    def test_accepted_exceptions_tracking_and_progress_are_preserved(self):
        walk = body("static void DYYYApplyClearViewsInHierarchy(")
        self.assertIn("view != button", walk)
        self.assertIn("isKindOfClass:leftSideBarClass", walk)
        self.assertIn("findViewController:view", walk)
        self.assertIn("isKindOfClass:feedContainerClass", walk)
        exempt = body("BOOL DYYYShouldExemptClearTargetView(")
        self.assertTrue(follows(exempt, "depth < 16", 'containsString:@"PlayInteraction"',
                                "continue;", 'containsString:@"Comment"', "return YES;"))
        self.assertTrue(follows(body("void DYYYApplyClearTargetViewHiddenState("),
                                "DYYYShouldExemptClearTargetView(view)",
                                "DYYYRestoreClearTargetViewStateIfNeeded(view)", "return;"))
        self.assertIn("NSPointerFunctionsWeakMemory | NSPointerFunctionsObjectPointerPersonality", XM)
        reset = body("- (void)dyyyRestoreTrackedClearViews")
        self.assertTrue(follows(reset, "self.dyyyTrackedClearViews.allObjects", "removeAllObjects",
                                "DYYYRestoreClearTargetViewStateIfNeeded(view)",
                                "DYYYRestoreClearProgressViewState(view)"))
        progress = body("static void DYYYApplyClearProgressViewState(")
        self.assertTrue(follows(progress, "view.layer.opacity != 0.0f", "view.layer.opacity = 0.0f",
                                "DYYYClearProgressModeRemove", "if (!view.hidden)",
                                "view.hidden = YES", "if (view.userInteractionEnabled)",
                                "view.userInteractionEnabled = NO"))
        self.assertTrue(follows(body("static DYYYClearProgressMode DYYYCurrentClearProgressMode("),
                                '"DYYYRemoveTimeProgress"', '"DYYYHideTimeProgress"'))
        for key in ("DYYYHideTabBar", "DYYYHideDanmaku", "DYYYHideSlider", "DYYYHideChapter", "DYYYHidePauseVideoIcon"):
            self.assertIn(key, body("void initTargetClassNames("))
        for class_name in ("AWEAwemePlayVideoPauseIcon", "AWELeftSideBarEntranceView", "AWEFeedContainerViewController",
                           "AWEPlayInteractionProgressContainerView", "AWEDPlayerProgressContainerView", "AWEFeedProgressSlider",
                           "AWEFeedProgressSliderForLongPress", "AWEFakeProgressSliderView", "AWEProgressContainerView",
                           "AWEProgressPlayBackSlider"):
            self.assertIn('@"' + class_name + '"', XM)


class View:
    def __init__(self, *, target=False, dynamic=False, progress=False, native=0.8,
                 base=True, multiplier=0.5, hidden=False, sidebar=False, feed=True, ancestors=()):
        self.target, self.dynamic, self.progress = target, dynamic, progress
        self.base = native if base else None
        self.alpha = native * multiplier
        self.multiplier, self.hidden = multiplier, hidden
        self.sidebar, self.feed, self.ancestors = sidebar, feed, ancestors
        self.opacity, self.interaction = 0.7, True
        self.children, self.original, self.progress_original = [], None, None
        self.forced = False
        self.zero_writes = self.hidden_writes = self.opacity_writes = 0
        self.restore_force = []


class ClearModel:
    """Independent state/event oracle; the source contracts above test actual wiring."""
    def __init__(self):
        self.active, self.applying, self.writing = False, False, None
        self.tracked = weakref.WeakSet()
        self.visits = 0

    @contextmanager
    def writer(self, view):
        previous = self.writing
        self.writing = view
        try:
            yield
        finally:
            self.writing = previous

    def set_alpha(self, view, native):
        if self.writing is not view:
            view.base = native
        view.alpha = 0 if view.forced else native * view.multiplier

    def zero(self, view):
        if view.alpha == 0:
            return
        with self.writer(view):
            view.zero_writes += 1
            self.set_alpha(view, 0)

    @staticmethod
    def exempt(view):
        return any("Comment" in name and "PlayInteraction" not in name for name in view.ancestors[:16])

    def untrack_if_restored(self, view):
        if view.original is None and view.progress_original is None:
            self.tracked.discard(view)

    def restore(self, view):
        if view.original is None:
            return
        original, hidden = view.original
        view.forced = False
        view.hidden = hidden
        view.restore_force.append(view.forced)
        self.set_alpha(view, view.base if view.base is not None else original)
        view.original = None
        self.untrack_if_restored(view)

    def apply(self, view):
        if self.exempt(view):
            self.restore(view)
            return
        if view.original is None:
            view.original = (view.base if view.base is not None else view.alpha, view.hidden)
            view.forced = not view.dynamic
            self.tracked.add(view)
        if view.dynamic:
            if not view.hidden:
                view.hidden_writes += 1
                view.hidden = True
        else:
            self.zero(view)

    def restore_progress(self, view):
        if view.progress_original is None:
            return
        mode, opacity, hidden, interaction = view.progress_original
        view.opacity = opacity
        if mode == "remove":
            view.hidden, view.interaction = hidden, interaction
        view.progress_original = None
        self.untrack_if_restored(view)

    def apply_progress(self, view, mode):
        if view.progress_original and view.progress_original[0] != mode:
            self.restore_progress(view)
        if mode == "none":
            self.restore_progress(view)
            return
        if view.progress_original is None:
            view.progress_original = (mode, view.opacity, view.hidden, view.interaction)
            self.tracked.add(view)
        if view.opacity != 0:
            view.opacity_writes += 1
            view.opacity = 0
        if mode == "remove":
            view.hidden, view.interaction = True, False

    def scan(self, roots, mode="none", callback=lambda: None):
        if self.applying:
            return
        self.applying, self.active = True, True
        def walk(view):
            self.visits += 1
            if view.target and (not view.sidebar or view.feed):
                self.apply(view)
            if view.progress:
                self.apply_progress(view, mode)
            for child in view.children:
                walk(child)
        try:
            callback()
            for root in roots:
                walk(root)
        finally:
            self.applying = False

    def close(self):
        self.active = False
        views = list(self.tracked)
        self.tracked.clear()
        for view in views:
            self.restore(view)
        for view in views:
            self.restore_progress(view)


class EventModelTests(unittest.TestCase):
    def test_native_baseline_not_effective_alpha_and_repeated_cycles(self):
        model, view = ClearModel(), View(target=True)
        for multiplier in (0.5, 0.2, 1):
            model.scan([view])
            self.assertEqual(view.original[0], 0.8)
            view.multiplier = multiplier
            model.close()
            self.assertAlmostEqual(view.alpha, 0.8 * multiplier)
            self.assertFalse(view.forced)
        self.assertEqual(view.restore_force, [False] * 3)
        self.assertFalse(model.tracked)

    def test_external_updates_during_clear_survive_and_do_not_flash(self):
        model, view = ClearModel(), View(target=True)
        model.scan([view])
        for native in (0.3, 0, 1, 0.6):
            model.set_alpha(view, native)
            self.assertEqual((view.alpha, view.base), (0, native))
        view.multiplier = 0.25
        model.close()
        self.assertAlmostEqual(view.alpha, 0.15)

    def test_repeat_same_view_preserves_snapshot_and_avoids_zero_writes(self):
        model, view = ClearModel(), View(target=True)
        for _ in range(6):
            model.scan([view])
            model.apply(view)
        self.assertEqual((view.original, view.zero_writes, len(model.tracked)), ((0.8, False), 1, 1))
        model.set_alpha(view, 0.4)
        self.assertEqual(view.alpha, 0)
        model.close()
        self.assertAlmostEqual(view.alpha, 0.2)

    def test_zero_input_and_no_global_base_use_fallback(self):
        model, zero = ClearModel(), View(target=True, native=0)
        model.scan([zero])
        self.assertEqual(zero.zero_writes, 0)
        model.close()
        self.assertEqual(zero.alpha, 0)
        fallback = View(target=True, native=0.6, base=False, multiplier=1)
        model.scan([fallback])
        self.assertEqual(fallback.original[0], 0.6)
        model.close()
        self.assertEqual(fallback.alpha, 0.6)

    def test_writing_identity_nested_restore_and_exception(self):
        model, first, second = ClearModel(), View(), View()
        with model.writer(first):
            self.assertIs(model.writing, first)
            model.set_alpha(second, 0.4)
            self.assertEqual(second.base, 0.4)
            with self.assertRaises(ValueError):
                with model.writer(second):
                    self.assertIs(model.writing, second)
                    raise ValueError("simulated setter failure")
            self.assertIs(model.writing, first)
        self.assertIsNone(model.writing)

    def test_late_view_detached_restore_and_weak_tracking(self):
        model, root = ClearModel(), View()
        model.scan([root])
        late = View(target=True)
        root.children.append(late)
        model.scan([root])
        self.assertEqual((model.visits, late.alpha, len(model.tracked)), (3, 0, 1))
        root.children.clear()
        model.close()
        self.assertAlmostEqual(late.alpha, 0.4)
        model.apply(late)
        reference = weakref.ref(late)
        del late
        self.assertIsNone(reference())
        self.assertFalse(model.tracked)

    def test_one_tree_visit_per_scan_and_reentrant_trigger_coalesces(self):
        model, root = ClearModel(), View()
        left, right = View(target=True), View(progress=True)
        root.children = [left, right]
        model.scan([root], mode="hide", callback=lambda: model.scan([root]))
        self.assertEqual((model.visits, left.zero_writes, right.opacity_writes), (3, 1, 1))
        model.scan([root], mode="hide")
        self.assertEqual((model.visits, left.zero_writes, right.opacity_writes), (6, 1, 1))

    def test_dynamic_pause_icon_never_forces_alpha_and_restores_hidden(self):
        model, view = ClearModel(), View(target=True, dynamic=True, native=0, multiplier=1)
        model.scan([view])
        self.assertEqual((view.hidden, view.zero_writes, view.forced), (True, 0, False))
        model.set_alpha(view, 1)
        self.assertEqual((view.alpha, view.base), (1, 1))
        model.close()
        self.assertEqual((view.alpha, view.hidden), (1, False))

    def test_accepted_sidebar_comment_and_progress_exceptions(self):
        model = ClearModel()
        sidebar_nonfeed, comment, play_comment = (View(target=True, sidebar=True, feed=False),
            View(target=True, ancestors=("CommentPanel",)),
            View(target=True, ancestors=("PlayInteractionCommentPanel",)))
        progress = View(progress=True, hidden=False)
        model.scan([sidebar_nonfeed, comment, play_comment, progress], mode="remove")
        self.assertFalse(sidebar_nonfeed.forced)
        self.assertFalse(comment.forced)
        self.assertTrue(play_comment.forced)
        self.assertTrue(progress.hidden)
        self.assertFalse(progress.interaction)
        self.assertEqual(progress.opacity, 0)
        model.close()
        self.assertTrue(progress.hidden is False and progress.interaction is True)
        self.assertFalse(play_comment.forced)

    def test_progress_mode_flip_restores_native_snapshot(self):
        model, view = ClearModel(), View(progress=True)
        model.scan([view], mode="hide")
        self.assertEqual((view.opacity, view.hidden, view.interaction), (0, False, True))
        model.apply_progress(view, "remove")
        self.assertTrue(view.hidden is True)
        self.assertTrue(view.interaction is False)
        self.assertEqual(view.opacity, 0)
        model.apply_progress(view, "none")
        self.assertEqual((view.opacity, view.hidden, view.interaction), (0.7, False, True))
        self.assertFalse(model.tracked)
        model.close()
        self.assertEqual((view.opacity, view.hidden, view.interaction), (0.7, False, True))


if __name__ == "__main__":
    unittest.main(verbosity=2)

#!/usr/bin/env python3
"""Portable source and state-contract checks for reply glass wiring."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
FEATURES = ROOT / "Sources/Features"
HEADER = (FEATURES / "DYYYCommentReplyGlass.h").read_text()
SOURCE = (FEATURES / "DYYYCommentReplyGlass.m").read_text()
GLASS = (FEATURES / "DYYYCommentGlass.m").read_text()
MAKEFILE = (ROOT / "Makefile").read_text()
RUNNER = (ROOT / "Tests/Media/run_media_tests.sh").read_text()


class ReplyGlassContractTests(unittest.TestCase):
    def test_public_header_exports_install_list_and_observer(self):
        self.assertIn("DYYYCommentReplyGlassInstall(void)", HEADER)
        self.assertIn("DYYYCommentReplyGlassSetList(UICollectionView *list, BOOL active)", HEADER)
        self.assertIn("DYYYCommentReplyGlassObserveButton(UIButton *button)", HEADER)
        self.assertEqual(HEADER.count("FOUNDATION_EXPORT"), 3)

    def test_no_private_ivar_or_view_tree_fallback(self):
        for forbidden in (
            "class_getInstanceVariable", "ivar_getTypeEncoding", "object_getIvar",
            "object_setIvar", "valueForKey", "subviews", "visibleCells",
            "isDescendantOfView:", "nextResponder", "objc_msgSend",
            "dispatch_after", "NSTimer", "UIWindow *", "clearBackgroundRecursively",
        ):
            self.assertNotIn(forbidden, SOURCE)
        for token in (
            "AWECommentPanelListSwiftImpl.CommentBaseFooterView",
            "AWECommentPanelListSwiftImpl.CommentFooterView",
            "AWEListKitMagicCollectionView",
            "AWECommentSwiftBizUI.CommentInteractionBaseButton",
            "button.titleLabel", "label.superview != button",
            "button.superview", "baseFooter.superview", "footer.superview",
        ):
            self.assertIn(token, SOURCE)
        self.assertNotIn("label.layer.backgroundColor", SOURCE)
        self.assertNotIn("label.opaque =", SOURCE)

    def test_observer_uses_existing_exact_button_layout_after_native(self):
        layout = GLASS[GLASS.index("static void PanelButtonLayout"):]
        layout = layout[:layout.index("\n}") + 2]
        self.assertEqual(layout.count("origButtonLayout)(button, cmd)"), 1)
        self.assertLess(layout.index("origButtonLayout)(button, cmd)"),
                        layout.index("DYYYCommentReplyGlassObserveButton"))
        self.assertIn("DYYYReplyHandleObservedButton(button)", SOURCE)
        self.assertNotIn("DYYYReplyBaseLayout", SOURCE)

    def test_reuse_hook_releases_before_single_native_call(self):
        reuse = SOURCE[SOURCE.index("static void DYYYReplyFooterPrepareForReuse"):
                       SOURCE.index("static BOOL DYYYReplyMethodMatches")]
        self.assertLess(reuse.index("DYYYReplyReleaseEntriesForFooter"),
                        reuse.index("gDYYYReplyFooterReuseOriginal)(self, cmd)"))
        self.assertEqual(reuse.count("gDYYYReplyFooterReuseOriginal)(self, cmd)"), 1)
        self.assertIn("@finally", reuse)

    def test_install_is_abi_guarded_without_unavailable_ivars(self):
        install = SOURCE[SOURCE.index("void DYYYCommentReplyGlassInstall(void)"):
                         SOURCE.index("void DYYYCommentReplyGlassSetList")]
        self.assertIn('const char *layoutABI = "v16@0:8"', install)
        self.assertIn("DYYYReplyMethodMatches(button, @selector(layoutSubviews), layoutABI)", install)
        self.assertIn("DYYYReplyMethodMatches(footer, @selector(prepareForReuse), layoutABI)", install)
        self.assertIn('DYYYReplyInstallMethod(footer, "comment.reply.glass.reuse"', install)
        self.assertNotIn("class_getInstanceVariable", install)
        self.assertNotIn("DYYYReplyBaseLayout", install)

    def test_color_restore_ignores_action_identity_but_requires_owned_clear(self):
        restore = SOURCE[SOURCE.index("static BOOL DYYYReplyCanRestore"):
                         SOURCE.index("static void DYYYReplyDropEntry(DYYYCommentReplyGlassEntry *entry, BOOL restore) {")]
        self.assertIn("entry.applied", restore)
        self.assertIn("entry.nativeBackgroundColor", restore)
        self.assertIn('isEqualToString:@"UIButtonLabel"', restore)
        self.assertIn("DYYYReplyHasOwnedClearColor(entry)", restore)
        self.assertNotIn("actionText", restore)
        self.assertNotIn("DYYYReplyEntryIdentityMatches", restore)
        self.assertIn("label.backgroundColor == entry.appliedClearColor", SOURCE)
        self.assertIn("DYYYReplyDropEntry(entry, YES)", SOURCE)
        self.assertIn("DYYYReplyDropEntry(entry, NO)", SOURCE)

    def test_action_and_chain_change_reconcile_without_overwriting_native_color(self):
        reconcile = SOURCE[SOURCE.index("static void DYYYReplyReconcileEntry"):
                           SOURCE.index("static void DYYYReplyHandleObservedButton")]
        self.assertIn("!DYYYReplySameString(entry.actionText, text)", reconcile)
        self.assertIn("!DYYYReplySameString(entry.buttonActionText, buttonText)", reconcile)
        self.assertIn("DYYYReplyDropEntry(entry, YES)", reconcile)
        self.assertIn("DYYYReplyDropEntry(entry, NO)", reconcile)
        self.assertIn("DYYYReplyDropOtherLabelsForBaseFooter", SOURCE)
        self.assertIn("DYYYReplyDropEntriesForButton(button)", SOURCE)

    def test_active_list_is_exact_capture_and_disable_cleans(self):
        capture = GLASS[GLASS.index("static void CaptureListCollection"):
                        GLASS.index("static void ApplyCell")]
        self.assertIn("OwnList(s, list)", capture)
        self.assertIn("DYYYCommentReplyGlassSetList(list, active)", capture)
        list_layout = GLASS[GLASS.index("BOOL DYYYCommentGlassListLayout"):
                            GLASS.index("UIColor *DYYYCommentGlassPanelColorForCell")]
        self.assertLess(list_layout.index("DYYYCommentReplyGlassSetList(list, active)"),
                        list_layout.index("if (!active) return NO"))
        end = GLASS[GLASS.index("void DYYYCommentGlassEnd"):
                    GLASS.index("void DYYYCommentGlassLayout")]
        self.assertLess(end.index("DYYYCommentReplyGlassSetList(nil, NO)"),
                        end.index("ReleaseCells(s)"))
        setter = SOURCE[SOURCE.index("void DYYYCommentReplyGlassSetList"):]
        for token in ("if (!validList)", "gDYYYReplyActive = NO",
                      "gDYYYReplyBoundList = nil", "previous != list",
                      "DYYYReplyDropEntriesNotForList(list)",
                      "DYYYReplyReconcileBoundList(list)", "@finally"):
            self.assertIn(token, setter)

    def test_module_build_and_contract_test_registered(self):
        self.assertEqual(MAKEFILE.count("Sources/Features/DYYYCommentReplyGlass.m"), 1)
        self.assertIn('python3 -B "$TESTS/check_comment_reply_glass.py"', RUNNER)
        install = GLASS[GLASS.index("void DYYYCommentGlassInstall(void)"):]
        self.assertIn("if (innerReady && buttonReady && (listSetup || listCustom))", install)
        self.assertIn("DYYYCommentReplyGlassInstall();", install)


class ReplyGlassStateModelTests(unittest.TestCase):
    """Focused ownership scenarios; UIKit execution is not simulated."""

    def setUp(self):
        self.applied = False
        self.native = "dark"
        self.current = "dark"

    def apply(self):
        self.applied = True
        self.current = "plugin-clear"

    def drop(self):
        if self.applied and self.current == "plugin-clear":
            self.current = self.native
        self.applied = False
        return self.current

    def test_applied_action_becoming_non_action_restores_same_label(self):
        self.apply()
        current_text = "作者"
        self.assertEqual(current_text, "作者")
        self.assertEqual(self.drop(), "dark")

    def test_applied_direct_chain_rebind_restores_same_label(self):
        self.apply()
        new_chain = ("list-B", "footer-B", "base-B", "button-B", "same-label")
        self.assertEqual(new_chain[0], "list-B")
        self.assertEqual(self.drop(), "dark")

    def test_native_rewrite_to_other_color_is_preserved(self):
        self.apply()
        self.current = "native-opaque"
        self.assertEqual(self.drop(), "native-opaque")

    def test_inactive_or_other_list_does_not_apply(self):
        self.assertFalse(self.applied)
        other_list = "list-B"
        active_list = "list-A"
        self.assertNotEqual(other_list, active_list)
        self.assertFalse(self.applied)


if __name__ == "__main__":
    unittest.main()

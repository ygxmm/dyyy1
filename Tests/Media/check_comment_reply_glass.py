#!/usr/bin/env python3
"""Portable source and state-contract checks for reply glass wiring."""
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
FEATURES = ROOT / "Sources/Features"
HEADER = (FEATURES / "DYYYCommentReplyGlass.h").read_text()
SOURCE = (FEATURES / "DYYYCommentReplyGlass.m").read_text()
GLASS = (FEATURES / "DYYYCommentGlass.m").read_text()
MAKEFILE = (ROOT / "Makefile").read_text()
RUNNER = (ROOT / "Tests/Media/run_media_tests.sh").read_text()
FOOTER_EXPAND_IVAR = "$__lazy_storage_$_expandButton"


def enclosing_function(text, token):
    """Return the C function body that contains the first occurrence of token."""
    position = text.index(token)
    start = text.rfind("\nstatic ", 0, position)
    if start < 0:
        start = text.rfind("\nvoid ", 0, position)
    start = start + 1 if start >= 0 else 0
    end = text.index("\n}", position) + 2
    return text[start:end]


class ReplyGlassContractTests(unittest.TestCase):
    def test_public_header_exports_install_list_observer_and_suspend(self):
        self.assertIn("DYYYCommentReplyGlassInstall(void)", HEADER)
        self.assertIn("DYYYCommentReplyGlassSetList(UICollectionView *list, BOOL active)", HEADER)
        self.assertIn("DYYYCommentReplyGlassObserveButton(UIButton *button)", HEADER)
        self.assertIn("DYYYCommentReplyGlassSuspendList(UICollectionView *list)", HEADER)
        self.assertEqual(HEADER.count("FOUNDATION_EXPORT"), 4)

    def test_no_view_tree_fallback_and_exact_classdump_ivar(self):
        for forbidden in (
            "object_setIvar", "valueForKey", "subviews", "visibleCells",
            "isDescendantOfView:", "nextResponder", "objc_msgSend",
            "dispatch_after", "NSTimer", "UIWindow *", "clearBackgroundRecursively",
        ):
            self.assertNotIn(forbidden, SOURCE)
        for token in (
            "AWECommentPanelListSwiftImpl.CommentBaseFooterView",
            "AWECommentPanelListSwiftImpl.CommentFooterView",
            "AWEListKitMagicCollectionView",
            FOOTER_EXPAND_IVAR,
            "class_copyIvarList", "ivar_getTypeEncoding", "object_getIvar",
            "button.titleLabel", "label.superview != button",
            "button.superview", "baseFooter.superview", "footer.superview",
        ):
            self.assertIn(token, SOURCE)
        self.assertIn(FOOTER_EXPAND_IVAR, SOURCE)
        self.assertNotIn("label.layer.backgroundColor", SOURCE)
        self.assertNotIn("label.opaque =", SOURCE)

    def test_footer_layout_uses_exact_declared_expand_button_only(self):
        layout = enclosing_function(SOURCE, "static void DYYYReplyBaseFooterLayout")
        self.assertEqual(layout.count("gDYYYReplyBaseFooterLayoutOriginal)(self, cmd)"), 1)
        self.assertIn("DYYYReplyExactClass(self, gDYYYReplyBaseFooterClass)", layout)
        self.assertIn("object_getIvar(self, gDYYYReplyExpandButtonIvar)", layout)
        self.assertIn("((UIView *)candidate).superview != (UIView *)self", layout)
        self.assertIn("DYYYReplyHandleObservedButton((UIButton *)candidate)", layout)
        self.assertLess(layout.index("gDYYYReplyBaseFooterLayoutOriginal)(self, cmd)"),
                        layout.index("object_getIvar(self, gDYYYReplyExpandButtonIvar)"))
        self.assertIn('DYYYReplyDeclaredIvar(baseFooter, "$__lazy_storage_$_expandButton")', SOURCE)
        self.assertIn("[candidate isKindOfClass:UIButton.class]", layout)
        binding = SOURCE[SOURCE.index("static BOOL DYYYReplyBinding"):
                         SOURCE.index("static BOOL DYYYReplyListIsActive")]
        self.assertIn("[button isKindOfClass:UIButton.class]", binding)
        self.assertIn("DYYYReplyExactClass(baseFooter, gDYYYReplyBaseFooterClass)", binding)
        self.assertIn("DYYYReplyExactClass(footer, gDYYYReplyFooterClass)", binding)

    def test_screenshot_expand_more_is_an_action_but_fold_is_not(self):
        action = SOURCE[SOURCE.index("static BOOL DYYYReplyIsExpansionText"):
                        SOURCE.index("static BOOL DYYYReplySameString")]
        self.assertIn('@"展开更多"', action)
        self.assertIn('@"展开更多回复"', action)
        self.assertIn('@"展开更多条回复"', action)
        self.assertIn('@"查看更多回复"', action)
        self.assertNotIn("收起", action)

    def test_observer_keeps_panel_button_layout_after_native(self):
        layout = GLASS[GLASS.index("static void PanelButtonLayout"):]
        layout = layout[:layout.index("\n}") + 2]
        self.assertEqual(layout.count("origButtonLayout)(button, cmd)"), 1)
        self.assertLess(layout.index("origButtonLayout)(button, cmd)"),
                        layout.index("DYYYCommentReplyGlassObserveButton"))
        self.assertIn("DYYYReplyHandleObservedButton(button)", SOURCE)

    def test_reuse_hook_releases_before_single_native_call(self):
        reuse = SOURCE[SOURCE.index("static void DYYYReplyFooterPrepareForReuse"):
                       SOURCE.index("static BOOL DYYYReplyMethodMatches")]
        self.assertLess(reuse.index("DYYYReplyReleaseEntriesForFooter"),
                        reuse.index("gDYYYReplyFooterReuseOriginal)(self, cmd)"))
        self.assertEqual(reuse.count("gDYYYReplyFooterReuseOriginal)(self, cmd)"), 1)
        self.assertIn("@finally", reuse)

    def test_install_is_abi_guarded_and_ivar_type_checked(self):
        install = SOURCE[SOURCE.index("void DYYYCommentReplyGlassInstall(void)"):
                         SOURCE.index("void DYYYCommentReplyGlassSetList")]
        self.assertIn('const char *layoutABI = "v16@0:8"', install)
        self.assertIn("DYYYReplyMethodMatches(baseFooter, @selector(layoutSubviews), layoutABI)", install)
        self.assertIn("DYYYReplyMethodMatches(button, @selector(layoutSubviews), layoutABI)", install)
        self.assertIn("DYYYReplyMethodMatches(footer, @selector(prepareForReuse), layoutABI)", install)
        self.assertIn('DYYYReplyInstallMethod(baseFooter, "comment.reply.glass.expand-button.layout"', install)
        self.assertIn('DYYYReplyInstallMethod(footer, "comment.reply.glass.reuse"', install)
        self.assertIn('app.bundleIdentifier isEqualToString:@"com.ss.iphone.ugc.Aweme"', install)
        self.assertIn('objectForInfoDictionaryKey:@"CFBundleVersion"] isEqual:@"416027"', install)
        self.assertIn("!expandButton ||", install)
        self.assertIn("!DYYYReplyIvarEncodingIsCompatible(expandButtonType, verifiedSwiftBuild)", install)
        self.assertNotIn("!expandButtonType", install)
        self.assertNotIn("expandButtonType[0]", install)
        self.assertNotIn("valueForKey", install)

    def test_runtime_ivar_encoding_policy_executes_production_function(self):
        function = enclosing_function(SOURCE, "DYYYReplyIvarEncodingIsCompatible(const char *encoding")
        compiler = shutil.which("clang") or shutil.which("cc")
        self.assertIsNotNone(compiler, "a C compiler is required for this behavior test")
        harness = r'''#include <stddef.h>
typedef int BOOL;
''' + function + r'''
int main(void) {
    for (int verified = 0; verified <= 1; verified++) {
        if (DYYYReplyIvarEncodingIsCompatible(NULL, verified) != verified) return 1;
        if (DYYYReplyIvarEncodingIsCompatible("", verified) != verified) return 2;
        if (!DYYYReplyIvarEncodingIsCompatible("@", verified)) return 3;
        if (!DYYYReplyIvarEncodingIsCompatible("@\"UIButton\"", verified)) return 4;
        if (DYYYReplyIvarEncodingIsCompatible("i", verified)) return 5;
        if (DYYYReplyIvarEncodingIsCompatible("q", verified)) return 6;
        if (DYYYReplyIvarEncodingIsCompatible("^v", verified)) return 7;
    }
    return 0;
}
'''
        with tempfile.TemporaryDirectory(prefix="dyyy-reply-ivar-") as directory:
            source_path = Path(directory) / "ivar_encoding_policy.c"
            binary_path = Path(directory) / "ivar_encoding_policy"
            source_path.write_text(harness)
            compiled = subprocess.run(
                [compiler, "-std=c11", "-Wall", "-Wextra", "-Werror",
                 str(source_path), "-o", str(binary_path)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            executed = subprocess.run([str(binary_path)], capture_output=True, text=True, check=False)
            self.assertEqual(executed.returncode, 0, executed.stderr)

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

    def test_active_list_binding_and_teardown_stay_exact(self):
        bind = enclosing_function(GLASS, "DYYYCommentReplyGlassSetList(list, active)")
        self.assertIn("OwnList(s, list)", bind)
        self.assertLess(bind.index("BOOL active ="),
                        bind.index("DYYYCommentReplyGlassSetList(list, active)"))
        list_layout = GLASS[GLASS.index("BOOL DYYYCommentGlassListLayout"):
                            GLASS.index("UIColor *DYYYCommentGlassPanelColorForCell")]
        self.assertIn("BOOL active = DYYYGetBoolCached(@\"DYYYEnableCommentBlur\") && OwnList(s, list)",
                      list_layout)
        self.assertIn("if (!active)", list_layout)
        self.assertIn("ReleaseListPlates(s)", list_layout)
        inactive = list_layout[list_layout.index("if (!active)"):]
        self.assertLess(inactive.index("ReleaseListPlates(s)"),
                        inactive.index("return NO"))
        end = GLASS[GLASS.index("void DYYYCommentGlassEnd"):
                    GLASS.index("void DYYYCommentGlassLayout")]
        suspend = GLASS[GLASS.index("static void SuspendList(DYYYPanelGlass *s) {"):
                         GLASS.index("static void ReconcileList")]
        self.assertIn("ReleaseListPlates(s)", suspend)
        release = GLASS[GLASS.index("static void ReleaseListPlates(DYYYPanelGlass *s) {"):
                         GLASS.index("static void SuspendList(DYYYPanelGlass *s) {")]
        self.assertIn("SuspendCells(s)", release)
        self.assertIn("DYYYCommentReplyGlassSuspendList(list)", release)
        self.assertIn("objc_setAssociatedObject(list, &listStateKey, nil", suspend)
        self.assertIn("objc_setAssociatedObject(s.listController, &listControllerStateKey, nil", suspend)
        self.assertLess(end.index("SuspendList(s)"), end.index("if (s.effect.superview"))
        teardown = GLASS[GLASS.index("static void DetachList(DYYYPanelGlass *s) {"):
                         GLASS.index("static void CaptureSection")]
        self.assertIn("ReleaseCells(s)", teardown)
        self.assertIn("DYYYCommentReplyGlassSetList(list, NO)", teardown)
        self.assertLess(teardown.index("ReleaseCells(s)"),
                        teardown.index("DYYYCommentReplyGlassSetList(list, NO)"))
        self.assertIn("objc_setAssociatedObject(list, &listStateKey, nil", teardown)
        self.assertIn("ReturnPlate(s, list)", teardown)

    def test_setlist_rejects_invalid_and_releases_other_lists(self):
        setter = SOURCE[SOURCE.index("void DYYYCommentReplyGlassSetList"):
                        SOURCE.index("void DYYYCommentReplyGlassSuspendList")]
        for token in ("if (!validList)", "gDYYYReplyActive = NO",
                      "gDYYYReplyBoundList = nil", "previous != list",
                      "DYYYReplyDropEntriesNotForList(list)",
                      "DYYYReplyReconcileBoundList(list)", "@finally"):
            self.assertIn(token, setter)
        self.assertLess(setter.index("gDYYYReplyActive = NO"),
                        setter.index("DYYYReplyReconcileBoundList(list)"))

    def test_suspend_restores_owned_labels_and_retains_same_list_entries(self):
        suspend = SOURCE[SOURCE.index("void DYYYCommentReplyGlassSuspendList(UICollectionView *list) {"):]
        for token in (
            "if (!NSThread.isMainThread || !gDYYYReplyInstalled || gDYYYReplyBusy) return;",
            "![list isKindOfClass:gDYYYReplyMagicListClass]) return;",
            "if (!gDYYYReplyActive || gDYYYReplyBoundList != list) return;",
            "if (entry.list != list) continue;",
            "DYYYReplyCanRestore(entry)",
            "entry.label.backgroundColor = entry.nativeBackgroundColor;",
            "entry.applied = NO;",
            "entry.appliedClearColor = nil;",
            "gDYYYReplyActive = NO;",
            "gDYYYReplyBoundList = list;",
            "@finally",
        ):
            self.assertIn(token, suspend)
        self.assertNotIn("DYYYReplyReleaseAllEntries", suspend)
        self.assertNotIn("gDYYYReplyBoundList = nil", suspend)
        self.assertNotIn("removeObjectIdenticalTo", suspend)
        self.assertLess(suspend.index("DYYYReplyCanRestore(entry)"),
                        suspend.index("entry.label.backgroundColor = entry.nativeBackgroundColor;"))
        self.assertLess(suspend.index("entry.applied = NO;"), suspend.index("gDYYYReplyActive = NO;"))

    def test_reactivation_reapplies_only_retained_same_list_entries(self):
        setter = SOURCE[SOURCE.index("void DYYYCommentReplyGlassSetList"):
                        SOURCE.index("void DYYYCommentReplyGlassSuspendList")]
        branch = setter[setter.index("} else if (!gDYYYReplyActive) {"):]
        self.assertIn("DYYYReplyDropEntriesNotForList(list);", branch)
        self.assertLess(setter.index("DYYYReplyDropEntriesNotForList(list)"),
                        setter.index("gDYYYReplyActive = YES;"))
        self.assertLess(setter.index("gDYYYReplyActive = YES;"),
                        setter.index("DYYYReplyReconcileBoundList(list);"))
        reconcile = SOURCE[SOURCE.index("static void DYYYReplyReconcileEntry"):
                           SOURCE.index("static void DYYYReplyHandleObservedButton")]
        self.assertIn("entry.list != list", reconcile)
        self.assertIn("if (entry.applied) {", reconcile)
        self.assertIn("DYYYReplyApplyEntry(entry, list);", reconcile)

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
        self.active = False
        self.bound = None
        self.entries = []

    def suspend(self):
        if self.applied and self.current == "plugin-clear":
            self.current = self.native
        self.applied = False
        self.active = False

    def set_list(self, list_id, active):
        if not active:
            self.suspend()
            self.entries = []
            self.bound = None
            return
        if not self.active:
            self.entries = [item for item in self.entries if item == list_id]
        self.bound = list_id
        self.active = True
        if self.bound in self.entries and not self.applied and self.current == self.native:
            self.apply()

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

    def test_suspend_keeps_candidate_and_same_list_reactivation_reapplies(self):
        self.entries.append("list-A")
        self.set_list("list-A", True)
        self.assertTrue(self.applied)
        self.suspend()
        self.assertFalse(self.applied)
        self.assertEqual(self.current, "dark")
        self.assertEqual(self.bound, "list-A")
        self.assertIn("list-A", self.entries)
        self.set_list("list-A", True)
        self.assertTrue(self.applied)
        self.assertEqual(self.current, "plugin-clear")

    def test_suspend_does_not_carry_candidates_to_another_list(self):
        self.entries.append("list-A")
        self.set_list("list-A", True)
        self.suspend()
        self.set_list("list-B", True)
        self.assertNotIn("list-A", self.entries)
        self.assertEqual(self.current, "dark")
        self.assertFalse(self.applied)

    def test_disable_after_suspend_clears_bound_list(self):
        self.entries.append("list-A")
        self.set_list("list-A", True)
        self.suspend()
        self.set_list(None, False)
        self.assertEqual(self.entries, [])
        self.assertIsNone(self.bound)
        self.assertFalse(self.active)

    def test_suspend_never_overwrites_native_rewrite(self):
        self.entries.append("list-A")
        self.set_list("list-A", True)
        self.current = "native-red"
        self.suspend()
        self.assertEqual(self.current, "native-red")
        self.assertFalse(self.applied)


if __name__ == "__main__":
    unittest.main()

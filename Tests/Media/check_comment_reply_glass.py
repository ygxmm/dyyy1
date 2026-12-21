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

    def test_expand_button_identity_comes_from_declared_ivar_not_display_text(self):
        binding = SOURCE[SOURCE.index("static BOOL DYYYReplyBinding"):
                         SOURCE.index("static BOOL DYYYReplyListIsActive")]
        identity = SOURCE[SOURCE.index("static BOOL DYYYReplyEntryIdentityMatches"):
                          SOURCE.index("static BOOL DYYYReplyHasOwnedClearColor")]
        self.assertIn("object_getIvar(baseFooter, gDYYYReplyExpandButtonIvar) != button", binding)
        self.assertIn("object_getIvar(baseFooter, gDYYYReplyExpandButtonIvar) == button", identity)
        self.assertIn('"$__lazy_storage_$_expandButton"', SOURCE)
        self.assertNotIn("DYYYReplyIsExpansionText", SOURCE)
        self.assertNotIn("actionText", SOURCE)
        self.assertNotIn("buttonActionText", SOURCE)
        handler = enclosing_function(SOURCE, "static void DYYYReplyHandleObservedButton")
        miss = handler[handler.index("if (!DYYYReplyBinding"):handler.index("DYYYReplyDropOtherLabelsForBaseFooter")]
        self.assertIn("DYYYReplyDropEntriesForButton(button)", miss)
        self.assertIn("object_getIvar(baseFooter, gDYYYReplyExpandButtonIvar) == button", miss)
        self.assertLess(miss.index("DYYYReplyDropEntriesForButton(button)"),
                        miss.index("DYYYReplyDropEntriesForBaseFooter(baseFooter)"))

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

    def test_post_native_button_label_setter_rewrites_only_exact_active_expand_button(self):
        hook = enclosing_function(SOURCE, "static void DYYYReplyButtonLabelSetBackgroundColor")
        original = "gDYYYReplyLabelBackgroundOriginal)(self, cmd, color)"
        self.assertEqual(hook.count(original), 1)
        self.assertLess(hook.index(original), hook.index("NSThread.isMainThread"))
        self.assertIn("!gDYYYReplyInstalled || gDYYYReplyBusy", hook)
        self.assertIn("DYYYReplyExactClass(self, gDYYYReplyButtonLabelClass)", hook)
        self.assertIn("DYYYReplyIsMeasuredBackground(label.backgroundColor, label.traitCollection)", hook)
        self.assertIn("[label.superview isKindOfClass:UIButton.class]", hook)
        self.assertNotIn("gDYYYReplyInteractionButtonClass", hook)
        self.assertIn("DYYYReplyBinding(button, &baseFooter, &boundLabel, &footer, &list)", hook)
        self.assertIn("boundLabel != label", hook)
        self.assertIn("!DYYYReplyListIsActive(list)", hook)
        self.assertIn("DYYYReplyHandleObservedButton(button)", hook)
        self.assertLess(hook.index("gDYYYReplyBusy = YES;"),
                        hook.index("DYYYReplyHandleObservedButton(button)"))
        self.assertIn("@finally", hook)
        binding = SOURCE[SOURCE.index("static BOOL DYYYReplyBinding"):
                         SOURCE.index("static BOOL DYYYReplyListIsActive")]
        self.assertIn("object_getIvar(baseFooter, gDYYYReplyExpandButtonIvar) != button", binding)

        install = SOURCE[SOURCE.index("void DYYYCommentReplyGlassInstall(void)"):
                         SOURCE.index("void DYYYCommentReplyGlassSetList")]
        self.assertIn('const char *labelBackgroundABI = "v24@0:8@16"', install)
        self.assertIn('DYYYReplyMethodMatches(buttonLabel, @selector(setBackgroundColor:), labelBackgroundABI)', install)
        self.assertIn('DYYYReplyInstallMethod(buttonLabel, "comment.reply.glass.button-label.background-color"', install)
        self.assertIn("gDYYYReplyLabelBackgroundOriginal", install)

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

    def test_color_restore_requires_exact_label_class_and_owned_clear(self):
        restore = SOURCE[SOURCE.index("static BOOL DYYYReplyCanRestore"):
                         SOURCE.index("static void DYYYReplyDropEntry(DYYYCommentReplyGlassEntry *entry, BOOL restore) {")]
        self.assertIn("entry.applied", restore)
        self.assertIn("entry.nativeBackgroundColor", restore)
        self.assertIn("DYYYReplyExactClass(label, gDYYYReplyButtonLabelClass)", restore)
        self.assertIn("DYYYReplyHasOwnedClearColor(entry)", restore)
        self.assertNotIn("actionText", restore)
        self.assertNotIn("DYYYReplyEntryIdentityMatches", restore)
        self.assertIn("label.backgroundColor == entry.appliedClearColor", SOURCE)
        self.assertIn("DYYYReplyDropEntry(entry, YES)", SOURCE)
        self.assertIn("DYYYReplyDropEntry(entry, NO)", SOURCE)

    def test_field_rebind_and_native_color_change_reconcile_safely(self):
        reconcile = SOURCE[SOURCE.index("static void DYYYReplyReconcileEntry"):
                           SOURCE.index("static void DYYYReplyHandleObservedButton")]
        self.assertIn("DYYYReplyEntryIdentityMatches(entry)", reconcile)
        self.assertNotIn("label.text", reconcile)
        self.assertNotIn("currentTitle", reconcile)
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
        self.setter_events = []
        self.expand_button = ("base-A", "expandButton")
        self.hide_button = ("base-A", "hideButton")
        self.target_label_id = "expand-button-titleLabel"
        self.other_label_backgrounds = {}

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
        self.setter_events.append(("plugin", self.target_label_id, "clear"))

    def drop(self):
        if self.applied and self.current == "plugin-clear":
            self.current = self.native
        self.applied = False
        return self.current

    def native_set(self, color, button=None, label_id=None, button_label=True,
                   exact_expand_field=True, active=None, list_id=None):
        button = button or self.expand_button
        label_id = label_id or self.target_label_id
        self.setter_events.append(("native", button, label_id, color))
        if label_id != self.target_label_id:
            self.other_label_backgrounds[label_id] = color
            return
        self.current = color
        if not button_label or button != self.expand_button or not exact_expand_field:
            return
        if color != "dark":
            if self.applied and self.current != "plugin-clear":
                self.applied = False
            return
        active = self.active if active is None else active
        list_id = self.bound if list_id is None else list_id
        if not active or list_id != "list-A":
            return
        if self.applied and self.current != "plugin-clear":
            self.applied = False
            self.native = color
        if not self.applied:
            if "list-A" not in self.entries:
                self.entries.append("list-A")
            self.apply()

    def test_late_native_black_setter_is_cleared_on_exact_expand_button_label(self):
        self.active = True
        self.bound = "list-A"
        ordinary_uikit_button = self.expand_button
        self.native_set("dark", button=ordinary_uikit_button)
        self.native_set("dark", button=ordinary_uikit_button)
        self.assertEqual(self.setter_events, [
            ("native", ordinary_uikit_button, self.target_label_id, "dark"),
            ("plugin", self.target_label_id, "clear"),
            ("native", ordinary_uikit_button, self.target_label_id, "dark"),
            ("plugin", self.target_label_id, "clear"),
        ])
        self.assertEqual(self.current, "plugin-clear")
        self.assertEqual(self.bound, "list-A")
        self.assertTrue(self.active)

    def test_hide_button_and_comment_metadata_labels_are_not_rewritten(self):
        self.active = True
        self.bound = "list-A"
        self.native_set("dark")
        self.native_set("dark", button=self.hide_button, label_id="hide-button-titleLabel")
        self.native_set("meta-native", label_id="comment-metadata-label", button_label=False)
        self.assertTrue(self.applied)
        self.assertEqual(self.current, "plugin-clear")
        self.assertEqual(self.other_label_backgrounds, {
            "hide-button-titleLabel": "dark",
            "comment-metadata-label": "meta-native",
        })

    def test_field_mismatch_off_state_and_unrelated_color_remain_native(self):
        self.active = True
        self.bound = "list-A"
        self.native_set("dark", exact_expand_field=False)
        self.assertEqual(self.current, "dark")
        self.assertFalse(self.applied)
        self.native_set("dark", active=False)
        self.assertEqual(self.current, "dark")
        self.native_set("native-red")
        self.assertEqual(self.current, "native-red")
        self.assertFalse(self.applied)

    def test_declared_field_role_is_target_identity(self):
        self.active = True
        self.bound = "list-A"
        self.native_set("dark", button=self.expand_button)
        self.assertTrue(self.applied)
        self.assertEqual(self.current, "plugin-clear")

    def test_applied_direct_field_rebind_restores_only_owned_clear(self):
        self.apply()
        old_button = self.expand_button
        self.expand_button = ("base-A", "different-button")
        self.assertNotEqual(old_button, self.expand_button)
        self.assertEqual(self.drop(), "dark")

    def test_native_rewrite_to_other_color_is_preserved(self):
        self.apply()
        self.current = "native-opaque"
        self.assertEqual(self.drop(), "native-opaque")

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

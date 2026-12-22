#!/usr/bin/env python3
"""UI ownership source contracts. No target process or network access."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
X = (ROOT / 'DYYY.xm').read_text()
C = (ROOT / 'DYYYFloatClearButton.xm').read_text()
H = (ROOT / 'Sources/Features/DYYYFloatClearButton.h').read_text()
R = (ROOT / 'Sources/Hooking/DYYYRuntimeHookInstaller.m').read_text()
T = (ROOT / 'Sources/Features/DYYYHideTemplateCollectionHooks.m').read_text()


def hook(name):
    matches = re.findall(r'(?ms)^%hook ' + re.escape(name) + r'\s*$(.*?)^%end\s*$', X)
    return '\n'.join(matches)


def body(source, signature):
    m = re.search(r'(?ms)^' + re.escape(signature) + r'[^\n]*?\{(.*?)^\}', source)
    return m.group(1) if m else ''


class DetailOwners(unittest.TestCase):
    def in_order(self, text, *needles):
        last = 0
        for token in needles:
            loc = text.find(token, last)
            self.assertGreaterEqual(loc, last, f'缺少或顺序错误：{token}')
            last = loc + len(token)

    def test_one_comment_header_decision(self):
        header = hook('AWECommentPanelHeaderSwiftImpl_CommentPanelHeaderSectionController')
        for signature in ('sizeForItemAtIndex:', 'currentHeight', 'configCell:'):
            self.assertEqual(len(re.findall(r'(?m)^- \([^)]*\)' + signature, header)), 1)
        self.assertNotIn('CommentPanelHeaderSectionController', T)
        self.assertEqual(header.count('DYYYShouldCollapseCommentHeaderModel(model)'), 2)
        config = body(header, '- (void)configCell:')
        self.in_order(config, 'DYYYApplyCommentHeaderCollectionCell(view, NO)', '%orig(cell, index, model)',
                      'DYYYCommentHeaderIsHiddenCollectionModel(model)', 'DYYYApplyCommentHeaderCollectionCell(view, YES)',
                      'collection || verified', 'before != collapsed', 'didUpdateHeight')
        self.assertEqual(config.count('%orig'), 1)
        self.assertEqual(config.count('didUpdateHeight)();'), 1)
        self.assertIn('DYYYHideCommentViews', body(X, 'static BOOL DYYYShouldCollapseCommentHeaderModel('))
        self.assertIn('DYYYCommentHeaderIsHiddenCollectionModel', body(X, 'static BOOL DYYYShouldCollapseCommentHeaderModel('))

    def test_no_superclass_imp_replacement(self):
        self.assertNotIn('method_setImplementation(', X)
        self.in_order(R, 'DYYYClassOwnsSelector(installationClass', 'if (!ownsSelector)',
                      'class_addMethod(installationClass', 'method_setImplementation(method')
        self.assertIn('"v16@0:8"', X)
        self.assertIn('"v24@0:8@16"', X)
        self.assertEqual(X.count('DYYYInstallRuntimeHook(section)'), 1)
        self.assertEqual(X.count('DYYYInstallRuntimeHook(cell)'), 1)
        self.assertIn('DYYYIsInsideCommentPanel(view.nextResponder)', body(X, 'static void DYYYCommentSectionBackground('))

    def test_comment_section_background_opaque_ownership(self):
        bg = body(X, 'static void DYYYCommentSectionBackground(')
        self.assertIn('DYYYRuntimeHookRequest section = {"comment.section.background", objc_getClass("AWEBaseListSectionBackgroundView")', X)
        self.in_order(bg,
                      'BOOL clear = NSThread.isMainThread && DYYYGetBoolCached(@"DYYYEnableCommentBlur")',
                      'DYYYIsInsideCommentPanel(view.nextResponder)',
                      'if (clear)',
                      'NSNumber *nativeOpaque = objc_getAssociatedObject(view, &kDYYYCommentSectionOpaqueKey);',
                      'if (!nativeOpaque || view.opaque != NO)',
                      'objc_setAssociatedObject(view, &kDYYYCommentSectionOpaqueKey, @(view.opaque), OBJC_ASSOCIATION_RETAIN_NONATOMIC);',
                      'DYYYOriginalCommentSectionBackground)(view, cmd, UIColor.clearColor)',
                      'view.opaque = NO;',
                      'return;',
                      'if (NSThread.isMainThread) {',
                      'NSNumber *nativeOpaque = objc_getAssociatedObject(view, &kDYYYCommentSectionOpaqueKey);',
                      'if (nativeOpaque)',
                      'objc_setAssociatedObject(view, &kDYYYCommentSectionOpaqueKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);',
                      'if (view.opaque == NO) view.opaque = nativeOpaque.boolValue;',
                      'DYYYOriginalCommentSectionBackground)(view, cmd, color)')
        # The inactive/off-main path must reach the original setter without
        # looking up, clearing, or restoring the opaque baseline off-main.
        inactive = bg.split('view.opaque = NO;\n        return;', 1)[1]
        gate = re.search(r'(?ms)^    if \(NSThread\.isMainThread\) \{(.*?)^    \}', inactive)
        self.assertIsNotNone(gate, 'opaque restoration must have a main-thread gate')
        guarded = gate.group(1)
        self.assertIn('objc_getAssociatedObject(view, &kDYYYCommentSectionOpaqueKey)', guarded)
        self.assertIn('objc_setAssociatedObject(view, &kDYYYCommentSectionOpaqueKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);', guarded)
        self.assertIn('if (view.opaque == NO) view.opaque = nativeOpaque.boolValue;', guarded)
        self.assertNotIn('view.opaque', inactive[:gate.start()])
        self.assertNotIn('view.opaque', inactive[gate.end():])
        self.assertNotIn('objc_getAssociatedObject(view, &kDYYYCommentSectionOpaqueKey)', inactive[:gate.start()])
        self.assertNotIn('objc_setAssociatedObject(view, &kDYYYCommentSectionOpaqueKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);', inactive[gate.end():])
        original_color = 'DYYYOriginalCommentSectionBackground)(view, cmd, color)'
        self.assertGreater(inactive.index(original_color), gate.end(),
                           'original color setter must stay outside opaque gate')
        self.assertNotIn('UIColor.clearColor', inactive)
        self.assertEqual(bg.count(original_color), 1)
        self.assertEqual(bg.count('view.opaque = NO;'), 1)

    def test_top_cover_is_not_global(self):
        ui = hook('UIView')
        for token in ('CGColorGetComponents', 'f.size.height > 40', 'r.nextResponder',
                      'subview.layer.backgroundColor', 'DYYYIsInteractionCover('):
            self.assertNotIn(token, ui)
        self.assertIn('DYYYIsCommentInputDarkReserveSibling(self)', ui)
        self.assertIn('DYYYRightInteractionObserveHiddenWrite(self)', ui)
        self.assertIn('DYYYRefreshInteractionCovers(earlyView)', hook('AWEPlayInteractionViewController'))
        self.in_order(body(X, 'static void DYYYRefreshInteractionCovers('), 'DYYYEnableCommentBlur',
                      'if (sub.hidden && !owned)', 'DYYYIsInteractionCover(root, sub)', 'DYYYReleaseInteractionCover(sub)')
        self.assertIn('candidate.superview != root', body(X, 'static BOOL DYYYIsInteractionCover('))

    def test_detail_transfer(self):
        d = body(X, 'static void DYYYDetailCellLayout(')
        self.assertEqual(d.count('layoutDetailVideoContainer:child'), 1)
        self.assertNotIn('child.view;', d)
        self.assertEqual(d.count('cv.frame ='), 1)
        self.in_order(d, 'layoutDetailVideoContainer:child', 'RichContent', 'child.viewIfLoaded', 'cv.frame =')
        for sig in ('setBounds:', 'setCenter:', 'setFrame:'):
            setter = body(hook('UIView'), '- (void)' + sig)
            self.assertNotIn('dispatch_async', setter)
            self.in_order(setter, 'NSThread.isMainThread', 'DYYYEnableFullScreen', '%orig', 'return;', 'DYYYFullscreenCoordinator')

    def test_early_speed_and_safe_rebind(self):
        speed = body(X, 'static void DYYYEnsureFloatSpeedButton(')
        self.in_order(speed, 'if (!isFloatSpeedButtonEnabled)', 'return;', 'DYYYResolvePlaybackInteractionController(')
        self.assertEqual(speed.count('DYYYResolvePlaybackInteractionController('), 1)
        track = body(X, 'static void DYYYScheduleCurrentAwemeTracking(')
        self.in_order(track, 'weakSource', 'weakModel', '!= ticket', 'live.model != current',
                      'live.viewIfLoaded.window', 'current.itemID', 'DYYYHandleCurrentAwemeChanged(current)')
        self.assertIn('dyyyActivePlaybackInteractionController != strongSelf', hook('AWEPlayInteractionViewController'))

    def test_no_double_alpha(self):
        for cls in ('AWEElementStackView', 'IESLiveStackView', 'AWELandscapeFeedEntryView'):
            setter = body(hook(cls), '- (void)setAlpha:')
            self.assertEqual(setter.count('DYYYResolvedViewAlpha(self, alpha)'), 1)
            self.assertNotIn('* gGlobalTransparency', setter)
        common = body(X, 'static CGFloat DYYYResolvedViewAlpha(')
        self.in_order(common, '!DYYYClearWritingAlpha(view)', 'objc_setAssociatedObject(view',
                      'DYYYClearForcesZeroAlpha(view)', 'DYYY_IGNORE_GLOBAL_ALPHA_TAG', '* gGlobalTransparency')
        self.assertIn('DYYYClearNativeAlpha', H)
        self.assertIn('DYYYClearNativeAlpha', C)
        self.assertNotIn('dyyyGlobalTransparencyMutationDepth', X)
        self.assertIn('self.alpha = native;', hook('UIView'))

    def test_transition_deadline(self):
        controller = hook('UIViewController')
        self.assertNotIn('dispatch_after', controller)
        self.assertNotIn('isAppInTransition', X + C + H)
        self.assertEqual(controller.count('CACurrentMediaTime() + 0.5'), 2)
        self.assertIn('CACurrentMediaTime() < dyyyClearTransitionUntil', X)
        self.assertIn('DYYYClearTransitionInProgress()', body(C, '- (void)handleTap'))

    def test_coalesced_ai_discovery(self):
        interaction = hook('AWEPlayInteractionViewController')
        self.assertNotIn('DYYYHideVideoAIParseBar(self.view)', interaction)
        self.assertEqual(interaction.count('DYYYRequestAIParseRefresh(self)'), 2)
        self.in_order(body(X, 'static void DYYYRequestAIParseRefresh('), 'DYYYHideVideoAIParse',
                      'objc_getAssociatedObject(root', 'dispatch_async', 'viewIfLoaded == live',
                      'DYYYHideVideoAIParse', 'DYYYHideVideoAIParseBar(live)')

    def test_tt_player_background_write_is_enabled_only(self):
        player = hook('TTPlayerView')
        layout = body(player, '- (void)layoutSubviews')
        self.assertEqual(len(re.findall(r'^%hook TTPlayerView\s*$', X, re.M)), 1)
        self.assertEqual(layout.count('[DYYYFullscreenCoordinator preparePlayer:self];'), 1)
        self.assertEqual(layout.count('%orig;'), 1)
        self.assertEqual(layout.count('[DYYYFullscreenCoordinator finishPlayer:self];'), 1)
        self.in_order(layout,
                      '[DYYYFullscreenCoordinator preparePlayer:self];',
                      '%orig;',
                      'if (DYYYGetBool(@"DYYYEnableFullScreen"))',
                      'UIView *parent = self.superview;',
                      'parent.backgroundColor = self.backgroundColor;',
                      '[DYYYFullscreenCoordinator finishPlayer:self];')

        gate = 'if (DYYYGetBool(@"DYYYEnableFullScreen"))'
        write = 'parent.backgroundColor = self.backgroundColor;'
        self.assertRegex(layout, re.escape(gate) +
                         r'\s*\{\s*UIView \*parent = self\.superview;\s*if \(parent\) \{\s*' +
                         re.escape(write) + r'\s*\}\s*\}')
        self.assertEqual(layout.count(write), 1)
        self.assertEqual(layout.count('self.superview'), 1)
        self.assertNotIn('dispatch_', layout)
        self.assertNotIn('subviews', layout)


if __name__ == '__main__':
    unittest.main(verbosity=2)

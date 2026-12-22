#!/usr/bin/env python3
"""右栈收缩源码合同与反例；不执行生产 UIKit，也不把规格模型算作生产测试。"""
from pathlib import Path
import argparse
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
MUSIC = 'Sources/Features/DYYYHideMusicButtonHooks.m'
HEADER = 'Sources/Features/DYYYHideMusicButtonHooks.h'


def code(text):
    tokens = r'@?"(?:\\.|[^"\\])*"|/\*.*?\*/|//[^\n]*'
    return re.sub(tokens, lambda m: m[0] if not m[0].startswith('/') else
                  '\n' * m[0].count('\n'), text, flags=re.S)


def block(text, start):
    start = text.find('{', start)
    if start < 0:
        return ''
    depth = 0
    for end in range(start, len(text)):
        if text[end] == '{':
            depth += 1
        elif text[end] == '}':
            depth -= 1
            if not depth:
                return text[start + 1:end]
    return ''


def body(text, signature):
    start = text.find(signature)
    return block(text, start + len(signature)) if start >= 0 else ''


def function(text, name):
    match = re.search(r'(?m)^(?:static\s+)?[^\n;{}=]+\b' + re.escape(name) +
                      r'\s*\([^;\n]*\)\s*\{', text)
    return block(text, match.end() - 1) if match else ''


def hooks(text, name):
    return re.findall(r'^%hook ' + re.escape(name) + r'\s*$(.*?)^%end\s*$',
                      text, re.M | re.S)


def has_all(text, *terms):
    return bool(text) and all(term in text for term in terms)


def read_sources(ref=None):
    paths = ('DYYY.xm', MUSIC, HEADER)
    if ref:
        return {path: subprocess.check_output(
            ['git', '-C', str(ROOT), 'show', ref + ':' + path], text=True)
                for path in paths}
    return {path: (ROOT / path).read_text() for path in paths}


def contracts(files):
    xm, music, header = (code(files[path]) for path in ('DYYY.xm', MUSIC, HEADER))
    stack_hooks = hooks(xm, 'AWEElementStackView')
    stack = stack_hooks[0] if len(stack_hooks) == 1 else ''
    layout = body(stack, '- (void)layoutSubviews')
    right = body(layout, 'if (isRightStack)')
    arranged = body(stack, '- (NSArray<__kindof UIView *> *)arrangedSubviews')
    update = function(music, 'DYYYUpdateRightInteractionReflow')
    eligible = function(music, 'DYYYIsPlaybackRightStack')
    wants = function(music, 'DYYYRightRowWantsCollapse')
    keymap = function(music, 'DYYYRightButtonSettingKey')
    release = function(music, 'DYYYReleaseRightRow')
    binding = function(music, 'DYYYRightRowHasSameBinding')
    element = function(music, 'DYYYRightRowHasSameElement')
    needs = function(music, 'DYYYRightBoundaryNeedsSuspension')
    suspend = function(music, 'DYYYRightSuspendBoundaries')
    snapshot = function(music, 'DYYYRightBoundarySnapshotMatches')
    pin_decl_start = music.find('@interface DYYYRightBoundaryPin : NSObject')
    pin_decl_end = music.find('@end', pin_decl_start) if pin_decl_start >= 0 else -1
    pin_decl = music[pin_decl_start:pin_decl_end] if pin_decl_start >= 0 and pin_decl_end >= 0 else ''
    lease_decl_start = music.find('@interface DYYYRightBoundaryLease : NSObject')
    lease_decl_end = music.find('@end', lease_decl_start) if lease_decl_start >= 0 else -1
    lease_decl = music[lease_decl_start:lease_decl_end] if lease_decl_start >= 0 and lease_decl_end >= 0 else ''
    pin_boundary = function(music, 'DYYYRightPinBoundary')
    shares = function(music, 'DYYYRightBoundarySharesAnchors')
    replacement = function(music, 'DYYYRightBoundaryHasReplacement')
    validate_boundary = function(music, 'DYYYRightValidateBoundary')
    button_hooks = hooks(xm, 'AWEFeedVideoButton')
    button = button_hooks[0] if len(button_hooks) == 1 else ''
    button_layout = body(button, '- (void)layoutSubviews')
    image = body(button, '- (void)setImage:(id)arg1')
    collect = function(xm, 'DYYYApplyFeedVideoCollectButtonSettings')
    progress = hooks(xm, 'AWEPlayInteractionProgressController')
    offset = body(progress[0], '- (double)sliderYOffset') if len(progress) == 1 else ''
    progress_policy = function(xm, 'DYYYFullscreenProgressSliderYOffset')
    release_token = function(music, 'DYYYReleaseInteractionHidden')
    release_button = function(music, 'DYYYReleaseRightButton')
    refresh_buttons = function(music, 'DYYYRefreshTrackedRightStacks')
    row_button_apply = function(music, 'DYYYApplyRightInteractionButtonHiddenForRow')
    music_hidden = function(music, 'DYYYSetMusicChromeHidden')
    music_hidden_without_refresh = function(music, 'DYYYSetMusicChromeHiddenWithoutStackRefresh')
    settings_keys = function(music, 'DYYYRightSettingsKeys')
    settings_snapshot = function(music, 'DYYYRightSettingsSnapshot')
    settings_refresh = function(music, 'DYYYRefreshRightSettingsIfChanged')
    settings_queue = function(music, 'DYYYQueueRightSettingsRefresh')
    refresh_containing = function(music, 'DYYYRefreshRightStackContainingView')
    reentrant = function(music, 'DYYYRightStackIsReentrant')
    before_classification = wants.split('if (!buttonKey && !musicRow) return NO;', 1)[0]
    button_cleanup = body(before_classification, 'for (UIView *child in row.subviews)') if (
        'for (UIView *child in row.subviews)' in before_classification) else ''
    observe = function(music, 'DYYYRightInteractionObserveHiddenWrite')
    ui_hooks = hooks(xm, 'UIView')
    ui_hidden = body(ui_hooks[0], '- (void)setHidden:(BOOL)hidden') if len(ui_hooks) == 1 else ''
    legacy_image = re.search(r'if\s*\(([^{};]*)\)\s*\{\s*DYYYMarkFeedVideoCollectButtonViewHidden\(self\);', image)
    legacy_image_condition = legacy_image[1] if legacy_image else ''
    preserves_image = ('%orig(arg1);' in image or has_all(image,
                       'UIImage *imageToApply = arg1;', '%orig(imageToApply);'))
    retry_collect = function(xm, 'DYYYApplyFeedVideoCollectButtonSettingsWithRetry')
    leaf_hidden = re.search(r'if\s*\(([^{};]*requested[^{};]*child\.hidden[^{};]*)\)\s*explicitWholeItem\s*=\s*YES', wants)
    owned_leaf = bool(leaf_hidden and (
        'ownedWholeItem' in leaf_hidden[1] and 'objectForKey:child' in wants or
        re.search(r'DYYY\w*(?:Own|Owned)\w*\(child', leaf_hidden[1])))
    scale_rows = re.search(r'=\s*\[self\.arrangedSubviews copy\]', right)
    skip_nonrow = re.search(r'if\s*\(\s*!\s*\[self\.arrangedSubviews containsObject:view\]\s*\)\s*continue', right)
    mutation_api = r'\b(?:insertArrangedSubview|removeArrangedSubview|exchangeSubviewAtIndex|bringSubviewToFront|removeFromSuperview)\b'
    lifecycle = (
        ('DYYYMusicCoverButtonLayoutSubviews', 'gOrigMusicCoverButtonLayout', 'DYYYHideMusicCoverButtonIfNeeded'),
        ('DYYYListenFeedViewLayoutSubviews', 'gOrigListenFeedViewLayout', 'DYYYHideMusicContainerIfNeeded'),
        ('DYYYClassicMusicViewLayoutSubviews', 'gOrigClassicMusicViewLayout', 'DYYYHideMusicContainerIfNeeded'),
        ('DYYYStyleOneMusicViewLayoutSubviews', 'gOrigStyleOneMusicViewLayout', 'DYYYHideMusicContainerIfNeeded'),
        ('DYYYStyleTwoMusicViewLayoutSubviews', 'gOrigStyleTwoMusicViewLayout', 'DYYYHideMusicContainerIfNeeded'),
        ('DYYYCancelMuteAwemeViewLayoutSubviews', 'gOrigCancelMuteAwemeViewLayout', 'DYYYHideCancelMuteViewIfNeeded'),
        ('DYYYLiveCancelMuteAwemeViewLayoutSubviews', 'gOrigLiveCancelMuteAwemeViewLayout', 'DYYYHideCancelMuteViewIfNeeded'))
    return {
        'single-original-stack-layout': len(stack_hooks) == 1 and len(re.findall(
            r'^- \(void\)layoutSubviews\s*\{', stack, re.M)) == 1,
        'native-arranged-order-no-remove-reinsert': bool(re.fullmatch(
            r'\s*NSArray \*originalSubviews = %orig;\s*return originalSubviews;\s*', arranged))
            and not re.search(mutation_api, stack + music),
        'reflow-before-native-layout': layout.count('DYYYUpdateRightInteractionReflow(self);') == 1
            and '%orig;' in layout and layout.index('DYYYUpdateRightInteractionReflow(self);') < layout.index('%orig;'),
        'narrow-public-apis-in-existing-module': has_all(header,
            'DYYYUpdateRightInteractionReflow(UIView *stackView)',
            'DYYYApplyRightInteractionButtonHidden(UIView *button, BOOL hide)'),
        'only-playback-vertical-right-native-stack': has_all(eligible,
            'UIStackView.class', 'UILayoutConstraintAxisVertical', '@"right"',
            'AWEElementStackView', 'AWEPlayInteractionViewController'),
        'explicit-whole-item-known-not-label-only': has_all(wants,
            'if (!buttonKey && !musicRow) return NO;', 'explicitWholeItem')
            and has_all(keymap, 'DYYYHideLikeButton', 'DYYYHideCommentButton',
                        'DYYYHideCollectButton', 'DYYYHideShareButton') and 'Label' not in keymap,
        'visible-sibling-veto': has_all(wants, '!child.hidden', 'visibleSibling',
                                      'return explicitWholeItem && !visibleSibling;'),
        'native-prehidden-row-not-owned': has_all(update, '!lease && row.hidden',
            'continue;', 'lease.hiddenOwned = YES;') and
            ('row.hidden = YES;' in update or
             'DYYYClaimInteractionHidden(row, DYYYInteractionHiddenRow, lease)' in update),
        'physical-binding-validation': has_all(binding, 'row.superview != lease.stack',
            'DYYYRightRowHasSameElement(lease)', 'row.subviews.count',
            'lease.children.count', 'containsObject:child') and has_all(element,
            'lease.elementName', 'lease.element ==', '@"element"'),
        'invalid-bindings-retired-before-reflow': has_all(update,
            '!DYYYRightRowHasSameBinding(lease)', '[state.rows removeObjectIdenticalTo:lease]')
            and update.index('!DYYYRightRowHasSameBinding(lease)') < update.index('BOOL collapse'),
        'button-lease-retired-before-unknown-row-return': has_all(button_cleanup,
            '[gDYYYRightButtons objectForKey:child]',
            'buttonLease && !DYYYRightButtonHasSameBinding(child, buttonLease)',
            'DYYYReleaseRightButton(child);'),
        'defaults-button-lease-validates-full-binding': has_all(refresh_buttons,
            'gDYYYRightButtons.keyEnumerator.allObjects',
            '!DYYYRightButtonHasSameBinding(button, lease)',
            '!DYYYGetBool(lease.settingKey)', 'DYYYReleaseRightButton(button);'),
        'button-physical-token-release-not-binding-gated': has_all(release_button,
            '[gDYYYRightButtons removeObjectForKey:button];',
            'DYYYReleaseInteractionHidden(button, DYYYInteractionHiddenButton, lease);')
            and 'DYYYRightButtonHasSameBinding' not in release_button,
        'owned-physical-hidden-release-token': has_all(release,
            'DYYYReleaseInteractionHidden(row, DYYYInteractionHiddenRow, lease)') and
            has_all(release_token, 'lease.kind != kind', 'lease.owner != owner',
                    'DYYYWriteInteractionHidden(view, NO)') and not re.search(
                r'if\s*\([^{};]*(?:SameBinding|sameBinding|SameElement|sameElement)[^{};]*\)\s*DYYYReleaseInteractionHidden\(row', release),
        'native-same-value-write-revokes-token-in-existing-hook': len(ui_hooks) == 1
            and ui_hidden.count('DYYYRightInteractionObserveHiddenWrite(self);') == 1
            and ui_hidden.lstrip().startswith('DYYYRightInteractionObserveHiddenWrite(self);')
            and ('gDYYYInteractionHiddenMutationDepth' in observe or
                 'gDYYYInteractionHiddenWritingView == view' in observe)
            and has_all(observe, 'atomic_load_explicit', 'objc_setAssociatedObject',
                        'removeObjectForKey:view', 'rowLease.hiddenOwned = NO;')
            and not re.search(r'view\.hidden\s*=|view\.hidden\s*==', observe),
        'required-local-vertical-boundaries-only': has_all(needs, '!c.active',
            'c.priority != UILayoutPriorityRequired', 'c.relation != NSLayoutRelationEqual',
            '@"UISV-"', 'DYYYRightBoundaryIsLocal', 'NSLayoutAttributeTop',
            'NSLayoutAttributeBottom') and 'c.active = NO;' in suspend,
        'constraint-lease-endpoints-weak-and-pin-strong': has_all(lease_decl,
            '@property(nonatomic, strong) NSLayoutConstraint *constraint;',
            '@property(nonatomic, weak) UIView *row;',
            '@property(nonatomic, weak) id firstItem;',
            '@property(nonatomic, weak) id secondItem;') and has_all(pin_decl,
            '@property(nonatomic, strong) UIView *row;',
            '@property(nonatomic, strong) id firstItem;',
            '@property(nonatomic, strong) id secondItem;') and has_all(pin_boundary,
            'pin.row = saved.row;', 'pin.firstItem = saved.firstItem;',
            'pin.secondItem = saved.secondItem;',
            'DYYYRightBoundaryIsLocal(pin.firstItem, pin.secondItem, pin.row)') and
            pin_boundary.index('pin.secondItem = saved.secondItem;') <
            pin_boundary.index('DYYYRightBoundaryIsLocal(pin.firstItem, pin.secondItem, pin.row)'),
        'old-endpoint-access-gated-before-any-old-metadata': has_all(validate_boundary,
            'DYYYRightPinBoundary(saved, row)', 'if (!pin) return NO;',
            'NSLayoutConstraint *c = saved.constraint;',
            'DYYYRightBoundarySnapshotMatches(saved)',
            'DYYYRightBoundaryHasReplacement(saved, pin)',
            'if (restore) c.active = YES;') and
            validate_boundary.index('if (!pin) return NO;') <
            validate_boundary.index('NSLayoutConstraint *c = saved.constraint;') <
            validate_boundary.index('DYYYRightBoundarySnapshotMatches(saved)') <
            validate_boundary.index('if (restore) c.active = YES;') and
            not re.search(r'\b(?:saved|c)\.(?:firstItem|secondItem)\b', validate_boundary) and
            not re.search(r'\b(?:lease|c)\.(?:firstItem|secondItem)\b', snapshot) and
            not re.search(r'\b(?:saved|c)\.(?:firstItem|secondItem)\b', release),
        'active-current-constraint-children-pinned-before-inspection': has_all(suspend,
            'NSArray<UIView *> *children = [row.subviews copy];',
            'for (NSLayoutConstraint *c in [row.constraints copy])',
            'if (!c.active) continue;',
            '__attribute__((objc_precise_lifetime)) DYYYRightBoundaryPin *pin',
            'pin.firstItem = c.firstItem;', 'pin.secondItem = c.secondItem;',
            'DYYYRightBoundaryNeedsSuspension(c, pin)',
            '[children containsObject:child]', 'c.active = NO;') and
            suspend.index('NSArray<UIView *> *children = [row.subviews copy];') <
            suspend.index('for (NSLayoutConstraint *c in [row.constraints copy])') <
            suspend.index('if (!c.active) continue;') < suspend.index('pin.firstItem = c.firstItem;') <
            suspend.index('DYYYRightBoundaryNeedsSuspension(c, pin)') < suspend.index('c.active = NO;'),
        'constraint-snapshot-and-inactive-restore': has_all(snapshot,
            'c.firstAttribute == lease.firstAttribute', 'c.secondAttribute == lease.secondAttribute',
            'c.relation == lease.relation', 'c.multiplier == lease.multiplier',
            'c.constant == lease.constant', 'c.priority == lease.priority', 'c.identifier') and
            has_all(validate_boundary, 'c.active', 'DYYYRightBoundarySnapshotMatches(saved)',
                    'if (restore) c.active = YES;') and
            has_all(release, 'DYYYRightValidateBoundary(saved, row, YES);'),
        'constraint-active-replacement-veto-not-membership': has_all(replacement,
            'for (NSLayoutConstraint *current in [pin.row.constraints copy])',
            'current != saved.constraint && current.active',
            'DYYYRightBoundarySharesAnchors(current, saved, pin)') and has_all(shares,
            'if (!current.active) return NO;', 'id first = current.firstItem;',
            'id second = current.secondItem;', 'first == pin.firstItem',
            'current.firstAttribute == saved.firstAttribute') and
            'saved.constraint.firstItem' not in shares and 'saved.constraint.secondItem' not in shares and
            'DYYYRightBoundaryHasReplacement(saved, pin)' in validate_boundary,
        'native-prehidden-leaf-not-owned': owned_leaf,
        'reentrant-and-idempotent-layout': has_all(update, 'if (state.updating) return;',
            'state.updating = YES;', 'state.updating = NO;', 'if (!row.hidden)',
            'if (changed) [stack setNeedsLayout]') and has_all(suspend,
            'DYYYRightValidateBoundary(old, row, NO)',
            '[lease.boundaries removeObjectIdenticalTo:old]'),
        'stack-pass-applies-leaves-without-relookup': has_all(wants,
            'DYYYApplyRightInteractionButtonHiddenForRow(child, row, buttonKey, requested)') and
            has_all(row_button_apply, 'DYYYRightButtonHasSameBinding(button, old)',
                    'previousRow.superview != row.superview', 'DYYYReleaseRightButton(button)') and
            not any(token in row_button_apply for token in
                    ('DYYYRightStackForContent(', 'DYYYUpdateRightInteractionReflow(')),
        'music-leaf-refresh-only-on-owned-state-change': has_all(music_hidden,
            'BOOL changed = NO;', 'changed = YES;',
            'if (changed && !gDYYYSuppressRightStackRefresh) DYYYRefreshRightStackContainingView(view)') and
            has_all(music_hidden_without_refresh, 'gDYYYSuppressRightStackRefresh = YES;',
                    '@try { DYYYSetMusicChromeHidden(view, hide); }',
                    '@finally { gDYYYSuppressRightStackRefresh = previous; }') and
            has_all(wants, 'DYYYSetMusicChromeHiddenWithoutStackRefresh(child, requested)'),
        'same-stack-only-reentrant-refresh-guard': has_all(reentrant,
            'DYYYRightStackReflowContext *context = gDYYYRightStackReflowContexts',
            'context->stack == stack', 'context = context->previous') and
            '.superview' not in reentrant and has_all(update,
                'DYYYRightStackReflowContext context = { stack, gDYYYRightStackReflowContexts };',
                'gDYYYRightStackReflowContexts = &context;',
                'gDYYYRightStackReflowContexts = context.previous;') and
            has_all(refresh_containing, 'DYYYRightStackIsReentrant((UIStackView *)parent)',
                    'DYYYUpdateRightInteractionReflow(parent)'),
        'defaults-refresh-only-changed-right-visibility-switches': has_all(settings_keys,
            '@"DYYYHideMusicButton"', '@"DYYYHideCancelMute"', '@"DYYYHideLikeButton"',
            '@"DYYYHideCommentButton"', '@"DYYYHideCollectButton"', '@"DYYYHideShareButton"') and
            'Label' not in settings_keys and has_all(settings_snapshot,
                'for (NSString *key in DYYYRightSettingsKeys())', '@(DYYYGetBool(key))') and
            has_all(settings_refresh, 'if ([previous isEqualToDictionary:current]) return;',
                    'DYYYReleaseDisabledMusicChrome()', 'DYYYRefreshTrackedRightStacks();') and
            '[stack setNeedsLayout]' not in refresh_buttons,
        'defaults-callback-coalesced-and-marshalled-to-main': has_all(settings_queue,
            'atomic_compare_exchange_strong', 'true)',
            'dispatch_async(dispatch_get_main_queue()',
            'atomic_store(&gDYYYRightSettingsRefreshPending, false)',
            'DYYYRefreshRightSettingsIfChanged();') and has_all(
                function(music, 'DYYYStartHideMusicButtonHooks'),
                'NSUserDefaultsDidChangeNotification', 'DYYYQueueRightSettingsRefresh();') and
            'DYYYRefreshTrackedRightStacks();' not in function(music, 'DYYYStartHideMusicButtonHooks'),
        'existing-leaf-lifecycles-call-native-first': all(
            has_all(function(music, name), original, apply) and
            function(music, name).index(original) < function(music, name).index(apply)
            for name, original, apply in lifecycle) and has_all(
                function(music, 'DYYYSetMusicChromeHidden'),
                'DYYYRefreshRightStackContainingView(view)'),
        'button-layout-whole-item-before-legacy-remove': has_all(button_layout,
            'DYYYApplyRightInteractionButtonHidden(self, hideBtn)', 'handledRightItem',
            'DYYYUpdateButtonLabels(self, hideLabel, isCollectButton)') and
            ('if (hideBtn && !handledRightItem)' in button_layout or bool(re.search(
                r'if\s*\([^{};]*handledRightItem[^{};]*\)\s*return;', body(button_layout, 'if (hideBtn)')))),
        'collect-right-image-input-not-cleared': preserves_image and
            ('DYYYApplyRightInteractionButtonHidden(self, YES)' in image) and
            ('!DYYYApplyRightInteractionButtonHidden(self, YES)' in legacy_image_condition or
             'if (DYYYApplyRightInteractionButtonHidden(self, YES))' in image) and
            has_all(collect, 'DYYYApplyRightInteractionButtonHidden(button, hideButton)',
                    'if (!hideButton) DYYYUpdateButtonLabels'),
        'collect-init-attach-disable-no-destructive-prebinding': preserves_image and
            ('self.window' in legacy_image_condition or bool(re.search(
                r'(?:!self\.superview|self\.superview\s*==\s*nil|DYYY\w*Defer\w*\(self\))', image))) and
            has_all(collect, 'if (!button.window) return;',
                    'DYYYApplyRightInteractionButtonHidden(button, hideButton)') and
            has_all(retry_collect, '!button.window', 'DYYYApplyRightInteractionButtonHidden(button,'),
        'scale-hidden-arranged-rows-excluded-readonly': bool(scale_rows or skip_nonrow or
            '[self.arrangedSubviews containsObject:view]' in right)
            and bool(re.search(r'if\s*\([^;{}]*view\.hidden[^;{}]*\)\s*continue', right))
            and has_all(right, 'DYYYElementScale', 'viewHeight',
                        'ty += (viewHeight - viewHeight * scale) / 2;')
            and not re.search(r'view\.(?:frame|bounds|hidden)\s*=', right),
        'window-space-five-point-upshift': has_all(right,
            'CGFloat scale = scaleValue.length > 0 ? [scaleValue floatValue] : 1.0;',
            'if (scale > 0 && isfinite(scale))', 'CGFloat right_ty = ty;',
            'CGPointMake(0, -5.0)',
            '[superview convertPoint:CGPointZero fromView:window]',
            '[superview convertPoint:CGPointMake(0, -5.0) fromView:window]',
            'right_ty += offsetInSuperview.y - originInSuperview.y;',
            'CGAffineTransformMake(scale, 0, 0, scale, right_tx, right_ty)') and
            right.index('self.transform = CGAffineTransformIdentity;') <
            right.index('CGFloat right_ty = ty;') <
            right.index('CGPointMake(0, -5.0)') <
            right.index('right_ty += offsetInSuperview.y - originInSuperview.y;') <
            right.index('CGAffineTransformMake(scale, 0, 0, scale, right_tx, right_ty)'),
        'no-fixed-32-or-minus60-stack-move': bool(right)
            and 'CGAffineTransformTranslate' not in right
            and not re.search(r'(?<![\w.])(?:-60|32)(?:\.0)?\b', right)
            and not re.search(r'\.(?:frame|center)\s*=', update),
        'existing-single-slider-offset-preserved': has_all(progress_policy,
            'if (!fullScreenEnabled) return nativeOffset;',
            'nativeOffset < -0.5 && nativeOffset > -300.0',
            'return nativeOffset + 60.0;') and
            has_all(offset, 'return DYYYFullscreenProgressSliderYOffset(nativeOffset, fullScreenEnabled);'),
    }


def mutations(files):
    """In-memory source counterexamples; never edit production to manufacture RED."""
    cases = (
        ('lost-prelayout-call', 'DYYY.xm', 'DYYYUpdateRightInteractionReflow(self);',
         '(void)self;', 'reflow-before-native-layout'),
        ('reordered-native-array', 'DYYY.xm', 'return originalSubviews;',
         'return [originalSubviews reversedArray];', 'native-arranged-order-no-remove-reinsert'),
        ('fixed-32-translation', 'DYYY.xm', 'CGFloat right_tx =',
         'ty += 32.0; CGFloat right_tx =', 'no-fixed-32-or-minus60-stack-move'),
        ('fixed-minus60-translation', 'DYYY.xm', 'CGFloat right_tx =',
         'ty += -60.0; CGFloat right_tx =', 'no-fixed-32-or-minus60-stack-move'),
        ('right-upshift-removed', 'DYYY.xm', 'CGPointMake(0, -5.0)',
         'CGPointMake(0, 0.0)', 'window-space-five-point-upshift'),
        ('right-upshift-reversed', 'DYYY.xm', 'CGPointMake(0, -5.0)',
         'CGPointMake(0, 5.0)', 'window-space-five-point-upshift'),
        ('right-upshift-local-not-window', 'DYYY.xm',
         'offsetInSuperview.y - originInSuperview.y', '-5.0',
         'window-space-five-point-upshift'),
        ('unknown-row-collapse', MUSIC, 'if (!buttonKey && !musicRow) return NO;',
         '(void)buttonKey;', 'explicit-whole-item-known-not-label-only'),
        ('visible-sibling-swallowed', MUSIC, 'return explicitWholeItem && !visibleSibling;',
         'return explicitWholeItem;', 'visible-sibling-veto'),
        ('label-setting-as-whole-item', MUSIC, 'return @"DYYYHideShareButton";',
         'return @"DYYYHideShareLabel";', 'explicit-whole-item-known-not-label-only'),
        ('optional-constraint-suspended', MUSIC, 'c.priority != UILayoutPriorityRequired',
         'NO', 'required-local-vertical-boundaries-only'),
        ('stale-constraint-restore', MUSIC, 'DYYYRightBoundarySnapshotMatches(saved)',
         'YES', 'constraint-snapshot-and-inactive-restore'),
        ('stale-snapshot-endpoint-read', MUSIC,
         'return c && c.firstAttribute == lease.firstAttribute',
         'return c && c.firstItem == lease.firstItem && c.firstAttribute == lease.firstAttribute',
         'old-endpoint-access-gated-before-any-old-metadata'),
        ('stale-replacement-endpoint-read', MUSIC,
         'id first = current.firstItem;', 'id first = saved.constraint.firstItem;',
         'constraint-active-replacement-veto-not-membership'),
        ('stale-local-endpoint-read', MUSIC,
         'DYYYRightBoundarySnapshotMatches(saved)',
         'DYYYRightBoundaryIsLocal(c.firstItem, c.secondItem, row) || DYYYRightBoundarySnapshotMatches(saved)',
         'old-endpoint-access-gated-before-any-old-metadata'),
        ('right-image-cleared', 'DYYY.xm', '%orig(imageToApply);',
         '%orig(nil);', 'collect-right-image-input-not-cleared'),
        ('native-prehidden-leaf-claimed', MUSIC,
         'requested && child.hidden && ownedWholeItem', 'requested && child.hidden',
         'native-prehidden-leaf-not-owned'),
        ('native-same-value-observer-lost', 'DYYY.xm',
         'DYYYRightInteractionObserveHiddenWrite(self);', '(void)self;',
         'native-same-value-write-revokes-token-in-existing-hook'),
        ('active-anchor-replacement-ignored', MUSIC,
         'DYYYRightBoundaryHasReplacement(saved, pin)', 'NO',
         'constraint-active-replacement-veto-not-membership'),
        ('button-only-lease-cleanup-lost', MUSIC,
         'if (buttonLease && !DYYYRightButtonHasSameBinding(child, buttonLease)) DYYYReleaseRightButton(child);',
         '(void)child;', 'button-lease-retired-before-unknown-row-return'),
        ('button-only-cleanup-after-unknown-return', MUSIC,
         'for (UIView *child in row.subviews) {\n        DYYYRightButtonLease *buttonLease',
         'if (!buttonKey && !musicRow) return NO;\n    for (UIView *child in row.subviews) {\n        DYYYRightButtonLease *buttonLease',
         'button-lease-retired-before-unknown-row-return'),
        ('defaults-button-element-binding-ignored', MUSIC,
         '!DYYYRightButtonHasSameBinding(button, lease) || !DYYYGetBool(lease.settingKey)',
         'button.superview != lease.row || !DYYYGetBool(lease.settingKey)',
         'defaults-button-lease-validates-full-binding'),
        ('button-physical-release-hard-binding-gate', MUSIC,
         'DYYYReleaseInteractionHidden(button, DYYYInteractionHiddenButton, lease);',
         'if (DYYYRightButtonHasSameBinding(button, lease)) DYYYReleaseInteractionHidden(button, DYYYInteractionHiddenButton, lease);',
         'button-physical-token-release-not-binding-gated'),
        ('collect-destructive-init-reintroduced', 'DYYY.xm',
         '!DYYYApplyRightInteractionButtonHidden(self, YES) && self.window)',
         '!DYYYApplyRightInteractionButtonHidden(self, YES))',
         'collect-init-attach-disable-no-destructive-prebinding'),
        ('right-row-reenters-public-button-entry', MUSIC,
         'DYYYApplyRightInteractionButtonHiddenForRow(child, row, buttonKey, requested);',
         'DYYYApplyRightInteractionButtonHidden(child, requested);',
         'stack-pass-applies-leaves-without-relookup'),
        ('right-stack-guard-broadened-to-ancestors', MUSIC,
         'if (context->stack == stack) return YES;',
         'if ([stack isDescendantOfView:context->stack]) return YES;',
         'same-stack-only-reentrant-refresh-guard'),
        ('right-row-cross-stack-refresh-dropped', MUSIC,
         'if (previousRow.superview != row.superview) DYYYRefreshRightStackContainingView(previousRow);',
         'if (NO) DYYYRefreshRightStackContainingView(previousRow);',
         'stack-pass-applies-leaves-without-relookup'),
        ('unrelated-defaults-refresh-restored', MUSIC,
         'if ([previous isEqualToDictionary:current]) return;',
         'if (NO) return;',
         'defaults-refresh-only-changed-right-visibility-switches'),
    )
    failures = 0
    for name, path, old, new, contract in cases:
        candidate = dict(files)
        if old not in candidate[path]:
            print('FAIL source counterexample: missing current mutation site ' + name)
            failures += 1
            continue
        if name == 'right-image-cleared':
            start = candidate[path].index('%hook AWEFeedVideoButton')
            candidate[path] = candidate[path][:start] + candidate[path][start:].replace(old, new, 1)
        else:
            candidate[path] = candidate[path].replace(old, new, 1)
        rejected = not contracts(candidate)[contract]
        print(('PASS' if rejected else 'FAIL') + ' source counterexample: ' + name)
        failures += not rejected
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-ref', help='read the three production files with git show; no checkout/write')
    parser.add_argument('--contracts-only', action='store_true')
    args = parser.parse_args()
    files = read_sources(args.source_ref)
    results = contracts(files)
    for name, passed in results.items():
        print(('PASS' if passed else 'FAIL') + ' right-stack source contract: ' + name)
    failures = sum(not passed for passed in results.values())
    print('SOURCE_CONTRACTS total=%d failed=%d ref=%s' %
          (len(results), failures, args.source_ref or 'working-tree'))
    if not args.contracts_only:
        failures += mutations(files)
        result = subprocess.run([sys.executable, '-B',
                                 str(Path(__file__).with_name('right_stack_reflow_model_tests.py'))])
        failures += result.returncode != 0
    print('EVIDENCE: source contracts / in-memory source counterexamples / independent model; '
          'production UIKit executions=0; device acceptance is separate.')
    return 1 if failures else 0


if __name__ == '__main__':
    raise SystemExit(main())

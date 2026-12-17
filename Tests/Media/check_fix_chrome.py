#!/usr/bin/env python3
"""Static source contracts only. No simulator, app or device required."""
from pathlib import Path
import re

features = Path(__file__).resolve().parents[2] / 'Sources/Features'
music = (features / 'DYYYHideMusicButtonHooks.m').read_text()
mine = (features / 'DYYYHideMessageAndMinePageHooks.m').read_text()


def body(source, function):
    match = re.search(r'^static .*?\b' + function + r'\([^\n]*\) \{\n(.*?)^\}', source, re.M | re.S)
    if not match:
        raise AssertionError(function)
    return match[1]


def ordered(text, *parts):
    index = 0
    for part in parts:
        if part not in text[index:]:
            raise AssertionError(part)
        index = text.index(part, index) + len(part)


for src in (music, mine):
    for token in ['removeFromSuperview', '.alpha =', '.userInteractionEnabled =',
                  '.accessibilityElementsHidden =', '.hidden = NO']:
        if token in src:
            raise AssertionError(token)
    ordered(src, 'NSPointerFunctionsWeakMemory | NSPointerFunctionsObjectPointerPersonality',
            'NSUserDefaultsDidChangeNotification', 'dispatch_async(dispatch_get_main_queue()')

ordered(music, 'DYYYHideMusicButtonEnabled() || DYYYGetBool(kDYYYHideCancelMuteKey)',
        '@"音乐详情"', 'containsString:@"拍同款"', 'DYYYNearestMusicContainerView(button)',
        'enabled && !container && DYYYMusicCoverAccessibilityShouldHide',
        'DYYYSetMusicChromeHidden(button, fallback)', 'DYYYSetMusicChromeHidden(container, YES)',
        'if (keepMute && DYYYIsCancelMuteView(view)) continue;', 'DYYYSetMusicChromeHidden(view, NO)')
for cls in ('AWEPlayInteractionMusicView', 'AWEPlayInteractionStyleOneMusicView', 'AWEPlayInteractionStyleTwoMusicView',
            'AWEPlayInteractionListenFeedView', 'AWEPlayInteractionSingleSongMusicStyleView'):
    if '@"' + cls + '"' not in body(music, 'DYYYClassNameMatchesMusicContainer'):
        raise AssertionError('missing music container class ' + cls)
if '{"AWEPlayInteractionSingleSongMusicStyleView", &gOrigSingleSongMusicStyleViewLayout, DYYYSingleSongMusicStyleViewLayoutSubviews, NO}' not in music:
    raise AssertionError('missing SingleSongMusicStyleView layout hook spec')
ordered(body(music, 'DYYYSingleSongMusicStyleViewLayoutSubviews'),
        'gOrigSingleSongMusicStyleViewLayout(self, _cmd);',
        'DYYYHideMusicContainerIfNeeded((UIView *)self);')
# Ownership now lives in a physical hidden lease shared by music and arranged rows.
# Preserve the old NO->YES-only/reversible contract without requiring its old spelling.
ordered(body(music, 'DYYYSetMusicChromeHidden'), 'objectForKey:view',
        'if (!hide)', 'if (original)', 'removeObjectForKey:view',
        'DYYYReleaseInteractionHidden(view, DYYYInteractionHiddenMusic, nil)',
        'else if (!view.hidden)', 'setObject:@NO forKey:view',
        'DYYYClaimInteractionHidden(view, DYYYInteractionHiddenMusic, nil)',
        'DYYYRefreshRightStackContainingView(view)')
ordered(body(music, 'DYYYClaimInteractionHidden'), 'DYYYInteractionHiddenLease new',
        'lease.kind = kind', 'lease.owner = owner', 'objc_setAssociatedObject(view,',
        'DYYYWriteInteractionHidden(view, YES)')
ordered(body(music, 'DYYYReleaseInteractionHidden'), 'lease.kind != kind',
        'lease.owner != owner', 'return NO;',
        'objc_setAssociatedObject(view, &kDYYYInteractionHiddenLeaseKey, nil',
        'if (view.hidden) DYYYWriteInteractionHidden(view, NO)')
ordered(body(music, 'DYYYWriteInteractionHidden'),
        'previous = gDYYYInteractionHiddenWritingView',
        'gDYYYInteractionHiddenWritingView = view', '@try { view.hidden = hidden;',
        '@finally { gDYYYInteractionHiddenWritingView = previous;')
# Parent traversal is restricted to the known music container or a bounded, validated
# playback/right arranged-row lookup; counting '.superview' forbids that safe path.
ordered(body(music, 'DYYYNearestMusicContainerView'),
        'DYYYClassNameMatchesMusicContainer(className)', 'return current;',
        'current = current.superview;')
ordered(body(music, 'DYYYRightStackForContent'), 'content.superview', 'row.superview',
        'DYYYIsPlaybackRightStack(stack)', '[stack.arrangedSubviews containsObject:row]')
ordered(body(music, 'DYYYRefreshRightStackContainingView'),
        'view.superview', 'guard++ < 32', 'parent = parent.superview',
        '[parent isKindOfClass:stackClass]', 'DYYYUpdateRightInteractionReflow(parent)')

ordered(mine, 'respondsToSelector:@selector(setHidden:)', 'valueForKey:@"hidden"',
        'objectForKey:target] != binding', 'removeObjectForKey:target',
        'DYYYMineHidden(target).boolValue', '@(binding.originalHidden)',
        '@"story25PublishButton"', '@"containerNode"', 'UIButton.class',
        'DYYYMineTarget(binding.owner, avatar) != target', 'prior.owner != owner',
        'if (!hidden || hidden.boolValue) return;', 'binding.originalHidden = hidden.boolValue',
        'setObject:binding forKey:target', 'setValue:@YES forKey:@"hidden"')
for fn, avatar in [('ProfileStoryPublishUpdateUI', 'YES'), ('GenericOperationUpdateComponentData', 'NO')]:
    ordered(body(mine, 'DYYY' + fn), f'DYYYReleaseMineChrome(self, {avatar})',
            f'gOrig{fn}(self,', f'DYYYApplyMineChrome(self, {avatar})')
ordered(mine, 'if (DYYYHideMineAvatarPlusEnabled())', 'return NO;', 'gOrigProfileStoryPublishCanShow(self, _cmd)',
        'if (DYYYHideMineAICreationEnabled())', 'return nil;', 'gOrigGenericOperationBuildVirtualView(self, _cmd, data)',
        'if (!DYYYHideMineAvatarPlusEnabled()) DYYYReleaseMineChrome(nil, YES)',
        'if (!DYYYHideMineAICreationEnabled()) DYYYReleaseMineChrome(nil, NO)')
print('PASS music, cancel mute and profile visibility source contracts')

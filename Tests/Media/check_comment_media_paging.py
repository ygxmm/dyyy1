#!/usr/bin/env python3
"""评论图片清理只管显示，不接管原生分页。"""
from pathlib import Path
import re

xm = (Path(__file__).resolve().parents[2] / 'DYYY.xm').read_text()
media = xm.split('// ==================== 评论区图片清理底栏', 1)[1]
media = media.split('// ==================== 详情页几何', 1)[0]


def check(ok, message):
    print(('PASS' if ok else 'FAIL') + ' comment media: ' + message)
    if not ok:
        raise SystemExit(1)


check(not any(s in media for s in (
    'currentIndex', 'sizeForItemAtIndexPath:', 'scrollToItem', 'contentOffset',
    'reloadData', 'invalidateLayout', 'setNeedsLayout', 'layoutIfNeeded',
    'scrollViewDidScroll:', 'enableCommentAdaptiveWindowResponsiveLayout',
    'Reanchor', '%hook UIView\n', '%hook UIButton\n', 'dispatch_after', 'NSTimer')) and
    not re.search(r'\.(?:center|bounds|transform|contentInset|delegate|dataSource)\s*=(?!=)', media),
    '不改列表尺寸、索引、滚动或自适应布局')


def hook(name):
    entry = re.search(r'^%hook ' + name + r'\s*$(.*?)^%end\s*$', media, re.S | re.M)
    return entry.group(1) if entry else ''


page = hook('AWECommentMediaFeedViewController')
image = hook('DYYYMediaCommonImageController')
interaction = hook('DYYYMediaInteractionController')
check(media.count('%hook AWECommentMediaFeedViewController\n') == 1 and all(re.search(
    signature + r'\s*\{\s*DYYYMediaRestoreIfDisabled\(self\);\s*%orig;\s*DYYYMediaApplyPageChrome\(self\);\s*DYYYMediaCenterImageViewport\(self\);\s*\}', page)
    for signature in (r'viewDidLayoutSubviews', r'viewDidAppear:\(BOOL\)animated')),
    '大图首次入场和布局共用一套显隐，关闭时在原生更新前恢复')
check(re.search(r'viewDidAppear:\(BOOL\)animated\s*\{\s*%orig;\s*DYYYMediaApplyImagePageChrome\(\(UIViewController \*\)self\);\s*\}', image),
      '已入窗图片控制器刷新渐变与其专用互动控件')
check(re.search(r'willDisplayCell:[^{}]+forItemAtIndexPath:[^{}]+\{\s*%orig;', page) and
      'collectionView.superview != self.viewIfLoaded' in page and
      'collectionView.dataSource != (id<UICollectionViewDataSource>)self' in page and
      'DYYYMediaApplyDisplayedCellChrome(self, cell)' in page and
      '[child.viewIfLoaded isDescendantOfView:cell]' in media,
      '竖向入场只处理实际即将显示的评论图片 cell')
check(re.search(r'didUpdatePaginatedProgressWithIndex:[^{}]+totalCount:[^{}]+\{\s*%orig;\s*'
                r'UIViewController \*controller = \(UIViewController \*\)self;\s*'
                r'DYYYMediaApplyPageChrome\(DYYYMediaFeedOwner\(controller\)\);\s*'
                r'DYYYMediaApplyImagePageChrome\(controller\);\s*\}', image) and
      'viewDidLayoutSubviews' in image and
      'class_getInstanceMethod(gDYYYMediaCommonControllerClass, @selector(didUpdatePaginatedProgressWithIndex:totalCount:))' in media,
      '横向换图从已声明的图片控制器回调刷新，不写原生页码')
check(re.search(r'viewDidLayoutSubviews\s*\{\s*%orig;\s*DYYYMediaApplyInteractionChrome', interaction) and
      'item isKindOfClass:gDYYYMediaInteractionViewClass' in media and
      'item isKindOfClass:gDYYYMediaUserNameViewClass' in media and
      'item isKindOfClass:gDYYYMediaInteractionTagClass' in media and
      'DYYYMediaViewContainsClass' not in media and 'DYYYMediaControllersNamed' not in media,
      '只隐藏专用互动子视图，移除外层扫控制器和隐藏整块容器')
check('view.window == root.window' in media and '[view isDescendantOfView:root]' in media and
      'isKindOfClass:gDYYYMediaFeedClass' in media and
      'isKindOfClass:gDYYYMediaCommonControllerClass' in media and
      'previewDismissByClickBackBtn:event:' in media and
      'CGRectGetMinY(input.frame)' in media and
      'isKindOfClass:gDYYYMediaGradientClass' in media,
      '以原生类继承、同窗归属、返回键角色和输入栏上沿精确匹配')
check('[page currentCommentInputView]' in media and 'input.superview == root' in media and
      'DYYYMediaSuppressView(sub, root, YES)' in media and 'state.nativeAlpha = view.alpha;' in media and
      'BOOL shouldRestore = state.usesAlpha ? (view.alpha == 0)' in media and
      'if (state.usesAlpha) view.alpha = nativeAlpha;' in media and
      not re.search(r'\.(?:userInteractionEnabled|accessibilityElementsHidden)\s*=(?!=)', media) and
      'DYYYMediaRestoreViewsUnderRoot(self.viewIfLoaded)' in page,
      '根控件以原生输入归属定位，按插件所有权恢复透明度且不改 hidden')
viewport = media.split('static void DYYYMediaCenterImageViewport(', 1)[1].split('\nstatic ', 1)[0]
restore_viewport = media.split('static void DYYYMediaRestoreViewport(', 1)[1].split('\nstatic ', 1)[0]
resolver = media.split('static BOOL DYYYMediaResolveListFrame(', 1)[1].split('\nstatic ', 1)[0]
list_hook = re.search(r'^%hook UICollectionView\s*$(.*?)^%end\s*$', xm, re.M | re.S).group(1)
view_hook = re.search(r'^%hook UIView\s*$(.*?)^%end\s*$', xm, re.M | re.S).group(1)
check(list_hook.count('- (void)setFrame:(CGRect)frame') == 1 and
      re.search(r'BOOL matched = \[NSThread isMainThread\] && DYYYMediaResolveListFrame\(self, frame, &centered\);\s*%orig\(matched \? centered : frame\);', list_hook) and
      'DYYYMediaResolveListFrame' not in view_hook and
      re.findall(r'\b(\w+\.frame\s*=\s*[^;]+);', media) ==
      ['list.frame = state.nativeFrame', 'list.frame = f'],
      '命中的原生位置只提交居中结果，移除事后反复重写 center')
check(all(s in resolver for s in ('state.list != view', 'view.superview != root',
      '!DYYYCommentMediaCleanerEnabled()', '!CGRectEqualToRect(root.bounds, state.rootBounds)',
      '!CGAffineTransformIsIdentity(view.transform)', '!CGRectEqualToRect(proposed, state.nativeFrame)')) and
      'frame.origin.x = CGRectGetMidX(bounds)' in media and 'frame.origin.y = CGRectGetMidY(bounds)' in media and
      not re.search(r'frame\.size\s*=', media),
      '仅注册同页的对应原生矩形会被居中，开关关、转场或尺寸变化走原生')
check('CGRectEqualToRect(f, DYYYMediaCenteredFrame(state.nativeFrame, b))' in viewport and
      'if (!moving && visible.count && !hasImage)' in viewport and
      'if (!allImages || moving) return;' in viewport and
      '[cell isKindOfClass:gDYYYMediaCommonCellClass]' in viewport and
      'CGRectGetMaxY(f) - CGRectGetMinY(bar)' in viewport and
      'CGRectGetMaxY(bar) - CGRectGetMaxY(b)' in viewport,
      '绑定需确认图片及输入栏预留，同一矩形不在布局回调里反复补位')
check('objc_getAssociatedObject(list, &kDYYYMediaViewportKey) == state' in restore_viewport and
      restore_viewport.index('objc_setAssociatedObject(list, &kDYYYMediaViewportKey, nil') <
      restore_viewport.index('list.frame = state.nativeFrame') and
      'DYYYMediaRestoreViewport(self.viewIfLoaded)' in page,
      '退出先解除绑定，只还原仍由本模块拥有的几何')
caption = media.split('static BOOL DYYYMediaIsInteractionTextScroll(', 1)[1].split('\nstatic ', 1)[0]
check(all(s in caption for s in ('view.class != UIScrollView.class',
      '[parent isKindOfClass:gDYYYMediaInteractionTransparentClass]',
      '[wrapper isKindOfClass:gDYYYMediaInteractionTransparentClass]',
      '[wrapper isDescendantOfView:host]', 'child.class == gDYYYMediaInteractionTextClass')) and
      'DYYYMediaHideInteractionItems(host, host, root, 0, &budget)' in media and
      'DYYYMediaIsInteractionTextScroll(item, owner)) DYYYMediaSuppressView(item, root, YES)' in media,
      '仅在大图互动控制器内隐藏匹配原生容器层级的文案滚区')
check(all(s in media for s in (
    'UIViewContentModeScaleAspectFit', 'if (enabled) DYYYMediaApplyAspectFit(carrier)',
    'else DYYYMediaRestoreAspectFit(carrier)')),
    '图片只在原生容器内等比适配，可恢复原显示模式')

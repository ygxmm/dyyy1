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
    not re.search(r'\.(?:frame|bounds|transform|contentInset|delegate|dataSource)\s*=(?!=)', media),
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
      'if (view.alpha == 0) view.alpha = state.nativeAlpha;' in media and
      not re.search(r'\.(?:userInteractionEnabled|accessibilityElementsHidden)\s*=(?!=)', media) and
      'DYYYMediaRestoreViewsUnderRoot(self.viewIfLoaded)' in page,
      '根控件以原生输入归属定位，用可恢复透明度避开手势重写 hidden')
check(re.findall(r'\b(\w+\.center\s*=\s*[^;]+);', media) ==
      ['list.center = state.nativeCenter', 'list.center = state.appliedCenter'] and
      'list.superview == root && CGPointEqualToPoint(list.center, state.appliedCenter)' in media and
      'CGPointMake(CGRectGetMidX(b), CGRectGetMidY(b))' in media and
      '[cell isKindOfClass:gDYYYMediaCommonCellClass]' in media and
      'CGRectGetMaxY(f) - CGRectGetMinY(bar)' in media and
      'CGRectGetMaxY(bar) - CGRectGetMaxY(b)' in media and
      'DYYYMediaRestoreViewport(self.viewIfLoaded)' in page,
      '只平移已证实带回复栏预留的图片视口，改动可恢复且不接管分页')
viewport = media.split('static void DYYYMediaCenterImageViewport(', 1)[1].split('\nstatic ', 1)[0]
restore_viewport = media.split('static void DYYYMediaRestoreViewport(', 1)[1].split('\nstatic ', 1)[0]
check('sameGeometry' in viewport and 'CGRectEqualToRect(b, state.rootBounds)' in viewport and
      'CGRectEqualToRect(f, state.nativeFrame)' in viewport and
      'if ((!allImages || moving) && !sameGeometry) return;' in viewport and
      'if (!moving && visible.count && !hasImage)' in viewport and
      not re.search(r'visible\.count\s*==\s*0[^}]+DYYYMediaRestoreViewport', viewport),
      '滑动中的空列表或混合页不撤销同一几何下已确认的中心，静止的非图片页才退出')
check('if (!sameGeometry && (!input ||' in viewport and
      'state.nativeFrame = f;' in viewport and 'state.rootBounds = b;' in viewport,
      '没有输入栏或原生几何发生变化时，不把旧居中基准带进未确认的新布局')
check(re.search(r'\[UIView performWithoutAnimation:\^\{\s*list\.center = state\.appliedCenter;', viewport) and
      re.search(r'\[UIView performWithoutAnimation:\^\{\s*list\.center = state\.nativeCenter;', restore_viewport),
      '应用与恢复不参与原生手势动画，也不改变列表尺寸和滚动偏移')
check(all(s in media for s in (
    'UIViewContentModeScaleAspectFit', 'if (enabled) DYYYMediaApplyAspectFit(carrier)',
    'else DYYYMediaRestoreAspectFit(carrier)')),
    '图片只在原生容器内等比适配，可恢复原显示模式')

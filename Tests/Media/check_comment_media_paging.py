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
    'UICollectionView', 'currentIndex', 'scrollToItem', 'contentOffset',
    'setContentOffset:', 'reloadData', 'invalidateLayout', 'setNeedsLayout',
    'layoutIfNeeded', 'col.frame', 'enableCommentAdaptiveWindowResponsiveLayout',
    'Reanchor', 'DYYYMediaAdaptiveLayoutHook')),
    '移除列表几何、索引缓存、滚动以及自适应布局接管')
check(bool(re.search(r'- \(void\)viewDidLayoutSubviews\s*\{\s*%orig;\s*DYYYMediaApplyControllerState\(self\);\s*\}', media)),
      '控制器先走完整原生布局，再处理显示状态')
check(all(s in media for s in (
    'DYYYMediaSuppressView(DYYYMediaInputView(c))',
    'DYYYMediaSuppressView(DYYYMediaBackButton(c))',
    'DYYYMediaApplyInteractionControls(c)', 'DYYYMediaApplyCommonCellChrome(c)',
    'DYYYMediaApplyHairlineSeparators(c)', 'DYYYMediaRestoreViewsUnderRoot(c.view)',
    'DYYYMediaRestoreViewsUnderRoot(self.viewIfLoaded)')),
    '保留底栏、返回键和互动显示处理及关闭恢复')
check(all(s in media for s in (
    'UIViewContentModeScaleAspectFit', 'if (enabled) DYYYMediaApplyAspectFit(carrier)',
    'else DYYYMediaRestoreView(carrier)')),
    '图片只在原生容器内等比适配，可恢复原显示模式')

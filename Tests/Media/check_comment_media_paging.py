#!/usr/bin/env python3
"""评论图片全屏重排必须保留用户当前选中页。"""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
xm = (ROOT / 'DYYY.xm').read_text()
start = xm.index('static NSInteger DYYYMediaCaptureVisibleIndex(')
end = xm.index('static void DYYYMediaResetCollectionState(', start)
reanchor = xm[start:end]
apply_start = xm.index('static void DYYYMediaApplyCollectionState(')
apply_end = xm.index('static void DYYYMediaApplyControllerState(', apply_start)
apply = xm[apply_start:apply_end]
reanchor_index = re.search(r'static BOOL DYYYMediaReanchorIndex\([^\{]+\{(.*?)\n\}', reanchor, re.S)
reanchor_index_body = reanchor_index.group(1) if reanchor_index else ''

def check(ok, label):
    print(('PASS' if ok else 'FAIL') + ' comment media paging: ' + label)
    if not ok:
        raise SystemExit(1)

check('indexPathsForVisibleItems' in reanchor and 'kDYYYMediaPendingIndexKey' in xm,
      '调整布局前记录当前可见页索引，避免默认 currentIndex=0')
check('DYYYMediaReanchorIndex' in reanchor and 'kDYYYMediaPendingIndexKey' in apply,
      '扩展尺寸后的重定位使用已捕获索引，而非控制器过期索引')
check(apply.index('DYYYMediaCaptureVisibleIndex') < apply.index('col.frame = targetFrame') and
      apply.index('DYYYMediaCaptureVisibleIndex') < apply.index('[col.collectionViewLayout invalidateLayout]', apply.index('if (sizeChanged) {')),
      '先捕获当前页，再改尺寸并失效布局')
check('currentIndex' in reanchor,
      '无可见 cell 的首帧场景保留宿主索引回退')
check(reanchor_index is not None and
      re.search(r'if \(col\.numberOfSections == 1 && \[col numberOfItemsInSection:0\] == 1\) return YES;', reanchor_index_body) and
      reanchor_index_body.index('numberOfItemsInSection:0] == 1') < reanchor_index_body.index('scrollToItemAtIndexPath'),
      '单项 feed 无需滚动重定位，避免打断 cell 内部多图状态')
print('评论图片翻页回归：5 项通过')

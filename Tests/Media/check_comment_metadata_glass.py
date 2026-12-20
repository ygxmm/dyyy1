#!/usr/bin/env python3
"""评论元数据玻璃背景模块的局部源码合同检查。"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
header = (ROOT / "Sources/Features/DYYYCommentMetadataGlass.h").read_text()
source = (ROOT / "Sources/Features/DYYYCommentMetadataGlass.m").read_text()


def check(ok, message):
    print(("PASS" if ok else "FAIL") + " comment metadata glass: " + message)
    if not ok:
        raise SystemExit(1)


exports = [line.strip() for line in header.splitlines()
           if line.startswith("FOUNDATION_EXPORT ") and line.endswith(";")]
check(len(exports) == 2 and
      "FOUNDATION_EXPORT void DYYYCommentMetadataApply(UICollectionViewCell *cell, UIColor *nativePanelColor);" in exports and
      "FOUNDATION_EXPORT void DYYYCommentMetadataRelease(UICollectionViewCell *cell);" in exports,
      "接口冻结为两个外部 C 函数")
check(all(name in source for name in (
    'NSClassFromString(@"AWECommentPanelListSwiftImpl.CommentNewCell")',
    'NSClassFromString(@"AWECommentSwiftBizUI.CommentInteractionBaseLabel")',
    "NSThread.isMainThread", "contentView.subviews", "label.superview != cell.contentView"
)), "主线程复核指定 cell 与直接标签")
check("resolvedColorWithTraitCollection" in source and "getRed:&lr" in source and
      "nativePanelColor" in source and "0.0862745" not in source,
      "按当前主题与传入面板色比较")
check(all(token in source for token in (
    "entry.ownsBackgroundColor", "entry.ownsOpaque", "entry.ownsLayerOpaque",
    "label.backgroundColor = entry.nativeBackgroundColor", "label.opaque = entry.nativeOpaque",
    "label.layer.opaque = entry.nativeLayerOpaque", "UIColor.clearColor"
)), "仅归还仍持有的背景与不透明属性")
check("if (!nativePanelColor)" in source and "DYYYCommentMetadataRelease(cell);" in source and
      "objc_setAssociatedObject(cell, &kDYYYCommentMetadataCellStateKey, nil" in source,
      "nil 归还并清理 cell 复用状态")
forbidden = ("attributedText", "setText:", "label.frame", "label.bounds", "userInteractionEnabled",
             "dispatch_async", "performSelector", "%hook", "NSTimer", "CADisplayLink")
check(not any(token in source for token in forbidden), "不改文字几何交互且无 Hook 轮询异步")
print("PASS comment metadata glass: local source contract complete")

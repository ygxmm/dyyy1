#!/usr/bin/env python3
"""评论元数据玻璃的精准标签回调源码合同。"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
header = (ROOT / "Sources/Features/DYYYCommentMetadataGlass.h").read_text()
source = (ROOT / "Sources/Features/DYYYCommentMetadataGlass.m").read_text()
xm = (ROOT / "DYYY.xm").read_text()


def check(ok, message):
    print(("PASS" if ok else "FAIL") + " comment metadata glass: " + message)
    if not ok:
        raise SystemExit(1)


exports = [line.strip() for line in header.splitlines()
           if line.startswith("FOUNDATION_EXPORT ") and line.endswith(";")]
check(len(exports) == 3 and all(any(name in line for line in exports) for name in (
    "DYYYCommentMetadataObserveLabel(UILabel *label)",
    "DYYYCommentMetadataApply(UICollectionViewCell *cell, UIColor *nativePanelColor)",
    "DYYYCommentMetadataRelease(UICollectionViewCell *cell)")), "只导出 setter 观察、cell apply 与 release")
label_hook = xm[xm.index("%hook AWECommentSwiftBizUI_CommentInteractionBaseLabel"):]
label_hook = label_hook[:label_hook.index("%end")]
setter = label_hook[label_hook.index("- (void)setText:"):label_hook.index("- (void)setFrame:")]
check(setter.count("%orig(text)") == 1 and
      setter.index("%orig(text)") < setter.index("DYYYCommentMetadataObserveLabel((UILabel *)self)"),
      "现有精确 CommentInteractionBaseLabel setter 单次原生后登记 self")
check(all(name in source for name in (
    'NSClassFromString(@"AWECommentPanelListSwiftImpl.CommentNewCell")',
    'NSClassFromString(@"AWECommentSwiftBizUI.CommentInteractionBaseLabel")',
    "NSThread.isMainThread", "label.superview == cell.contentView",
    "cell.contentView != contentView", "DYYYCommentGlassPanelColorForCell")),
      "只接受精确 cell 内直接登记的 label 与玻璃列表")
check("resolvedColorWithTraitCollection" in source and "getRed:&lr" in source and
      "nativePanelColor" in source and "UIColor.clearColor" in source,
      "按当前主题和 panel 背景色做精确相等筛选")
check(all(token in source for token in (
    "entry.captured", "entry.ownsBackgroundColor", "entry.ownsOpaque", "entry.ownsLayerOpaque",
    "label.backgroundColor = entry.nativeBackgroundColor", "label.opaque = entry.nativeOpaque",
    "label.layer.opaque = entry.nativeLayerOpaque")), "仅恢复仍由插件持有的值")
check("contentView.subviews" not in source and "visibleCells" not in source and
      "nextResponder" not in source and "childViewControllers" not in source and
      "for (DYYYCommentMetadataLabelState *entry in [state.labels copy])" in source,
      "不扫描视图树，只处理精确 setter 注册表")
check("DYYYCommentMetadataRelease(cell);" in source and
      "objc_setAssociatedObject(cell, &kDYYYCommentMetadataCellStateKey, nil" in source,
      "cell reuse 与关闭时清理插件登记")
for forbidden in ("attributedText", "setText:", "label.frame", "label.bounds", "userInteractionEnabled",
                  "dispatch_async", "performSelector", "%hook", "NSTimer", "CADisplayLink"):
    check(forbidden not in source, "metadata module has no " + forbidden)
print("PASS comment metadata glass: local source contract complete")

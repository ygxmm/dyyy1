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


def method_body(start_signature, end_signature=None):
    start = source.index(start_signature)
    end = source.index(end_signature, start) if end_signature else len(source)
    return source[start:end]


release = method_body("void DYYYCommentMetadataRelease(", "void DYYYCommentMetadataApply(")
apply = method_body("void DYYYCommentMetadataApply(", "void DYYYCommentMetadataSuspend(")
suspend = method_body("void DYYYCommentMetadataSuspend(")


exports = [line.strip() for line in header.splitlines()
           if line.startswith("FOUNDATION_EXPORT ") and line.endswith(";")]
check(len(exports) == 4 and all(any(name in line for line in exports) for name in (
    "DYYYCommentMetadataObserveLabel(UILabel *label)",
    "DYYYCommentMetadataApply(UICollectionViewCell *cell, UIColor *nativePanelColor)",
    "DYYYCommentMetadataRelease(UICollectionViewCell *cell)",
    "DYYYCommentMetadataSuspend(UICollectionViewCell *cell)")),
      "只导出 setter 观察、cell apply、destructive release 与同页 suspend")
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
      "nextResponder" not in source and "childViewControllers" not in source,
      "不扫描视图树，只处理精确 setter 注册表")
for path, removals in ((release, 0), (apply, 2), (suspend, 1)):
    check(path.count("for (DYYYCommentMetadataLabelState *entry in [state labelSnapshot])") == 1 and
          path.count("[state removeEntry:entry]") == removals and
          "state.labels[" not in path and "removeObjectAtIndex" not in path,
          path.split("(")[0] + " 固定本轮集合，按对象身份剔除条目")
state = method_body("@implementation DYYYCommentMetadataCellState", "@end")
check(state.count("[_entries copy]") == 1 and
      "if (!_snapshot) _snapshot = [_entries copy];" in state and "return _snapshot;" in state and
      "[state.labels copy]" not in source,
      "同一单元格的登记成员未变时复用快照，不缓存颜色和归属判断")
check("[_entries addObject:entry];\n    _snapshot = nil;" in state and
      "[_entries removeObjectIdenticalTo:entry];\n    _snapshot = nil;" in state and
      source.count("[state addEntry:entry]") == 1 and "[state.labels " not in source,
      "增删统一使缓存失效，登记表不对外开放写入")
check(all(f"if (!{name}) {name} = NSClassFromString(" in source
          for name in ("cellClass", "labelClass")) and "dispatch_once" not in source,
      "只复用成功解析的 Swift 类，未加载时下一次重试")
check("DYYYCommentMetadataRelease(cell);" in source and
      "objc_setAssociatedObject(cell, &kDYYYCommentMetadataCellStateKey, nil" in source,
      "cell reuse 与关闭时清理插件登记")

check(suspend.count("DYYYCommentMetadataRestoreLabel(label, cell, entry);") == 1 and
      suspend.index("DYYYCommentMetadataRestoreLabel(label, cell, entry);") <
      suspend.index("entry.captured = NO;"),
      "suspend 先按 still-owned 比较恢复，再撤销捕获基线")
check(all(token in suspend for token in (
    "entry.captured = NO;", "entry.ownsBackgroundColor = NO;",
    "entry.ownsOpaque = NO;", "entry.ownsLayerOpaque = NO;",
    "entry.nativeBackgroundColor = nil;")),
      "suspend 清空所有权与基线标记，下一步 apply 重新捕获当前 panel 色")
check("DYYYCommentMetadataRelease(cell)" not in suspend and
      "removeAllObjects" not in suspend and
      suspend.count("objc_setAssociatedObject") == 1 and
      suspend.index("if (state.labels.count == 0)") < suspend.index("objc_setAssociatedObject") and
      suspend.index("[state removeEntry:entry]") < suspend.index("DYYYCommentMetadataRestoreLabel"),
      "suspend 不销毁精确标签登记，仅剔除已脱离 cell 的条目")
check(suspend.count("label.superview != cell.contentView") == 1 and
      "DYYYCommentMetadataIsSupportedLabel" in suspend,
      "suspend 只承认仍在本 cell contentView 内的精确 CommentInteractionBaseLabel")


class MetadataOwnershipModel:
    """Minimal label ownership model: suspend must not keep any baseline."""

    def __init__(self):
        self.native = "panel"
        self.background = "panel"
        self.captured = False
        self.owns_background = False
        self.baseline = None

    def apply(self, panel):
        if self.captured or self.background != panel:
            return
        self.baseline = self.background
        self.owns_background = self.background != "clear"
        self.captured = True
        if self.owns_background:
            self.background = "clear"

    def suspend(self):
        if self.captured and self.owns_background and self.background == "clear":
            self.background = self.baseline
        self.captured = False
        self.owns_background = False
        self.baseline = None


registry = []
entry = MetadataOwnershipModel()
registry.append(entry)
entry.apply("panel")
check(entry.background == "clear" and entry.captured, "apply 清除面板色并持有基线")
entry.suspend()
check(len(registry) == 1 and registry[0] is entry and entry.background == "panel" and
      not entry.captured and not entry.owns_background and entry.baseline is None,
      "suspend 恢复原生色但保留同一标签候选，且不再持有任何基线")
entry.apply("panel")
check(entry.captured and entry.background == "clear",
      "同一 cell 再次 apply 可重新捕获当前原生 panel 色")
rewritten = MetadataOwnershipModel()
rewritten.apply("panel")
rewritten.background = "native-red"
rewritten.suspend()
check(rewritten.background == "native-red" and not rewritten.captured,
      "suspend 只比较后恢复自己仍持有的值，不覆盖原生改写色")


class SnapshotRegistry:
    """只缓存成员；模拟恢复标签时同步触发登记和失效。"""

    def __init__(self):
        self.entries = []
        self.snapshot = None
        self.copies = 0

    def add(self, item):
        self.entries.append(item)
        self.snapshot = None

    def remove(self, item):
        self.entries[:] = [e for e in self.entries if e is not item]
        self.snapshot = None

    def members(self):
        if self.snapshot is None:
            self.snapshot = tuple(self.entries)
            self.copies += 1
        return self.snapshot


members = SnapshotRegistry()
first, second, third, added = (MetadataOwnershipModel() for _ in range(4))
for item in (first, second, third):
    members.add(item)
outer = members.members()
check(all(members.members() is outer for _ in range(32)) and members.copies == 1,
      "稳定布局复用同一份登记快照")
visited = []
for item in outer:
    visited.append(item)
    if item is first:
        members.add(added)
        after_add = members.members()
        members.remove(first)
        members.remove(second)
        nested = members.members()
check(visited == [first, second, third] and after_add == (first, second, third, added) and
      nested == (third, added) and members.members() is nested and members.copies == 3,
      "同步追加、连续移除时外层不跳项、不追入新条目，内层立即获得新成员")
third.apply("panel")
third.background = "native-red"
for item in members.members():
    item.suspend()
check(third.background == "native-red" and not third.captured and members.members() is nested,
      "快照不冻结标签状态，暂停仍尊重原生改色")
members.remove(third)
members.remove(added)
check(members.members() == () and SnapshotRegistry().members() == (),
      "全部脱离后不复用上一轮登记，新单元格独立")


for forbidden in ("attributedText", "setText:", "label.frame", "label.bounds", "userInteractionEnabled",
                  "dispatch_async", "performSelector", "%hook", "NSTimer", "CADisplayLink"):
    check(forbidden not in source, "metadata module has no " + forbidden)
print("PASS comment metadata glass: local source contract complete")

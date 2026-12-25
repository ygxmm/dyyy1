#import "DYYYCommentMetadataGlass.h"
#import "DYYYCommentGlass.h"
#import <objc/runtime.h>
#import <math.h>

// MARK: - 评论标签登记与单元格快照

static char kDYYYCommentMetadataCellStateKey;

@interface DYYYCommentMetadataLabelState : NSObject
@property(nonatomic, weak) UILabel *label;
@property(nonatomic, strong) UIColor *nativeBackgroundColor;
@property(nonatomic, assign) BOOL captured;
@property(nonatomic, assign) BOOL ownsBackgroundColor;
@property(nonatomic, assign) BOOL nativeOpaque;
@property(nonatomic, assign) BOOL ownsOpaque;
@property(nonatomic, assign) BOOL nativeLayerOpaque;
@property(nonatomic, assign) BOOL ownsLayerOpaque;
@end
@implementation DYYYCommentMetadataLabelState
@end

@interface DYYYCommentMetadataCellState : NSObject
@property(nonatomic, weak) UICollectionViewCell *cell;
@property(nonatomic, readonly) NSArray<DYYYCommentMetadataLabelState *> *labels;
- (NSArray<DYYYCommentMetadataLabelState *> *)labelSnapshot;
- (void)addEntry:(DYYYCommentMetadataLabelState *)entry;
- (void)removeEntry:(DYYYCommentMetadataLabelState *)entry;
@end
@implementation DYYYCommentMetadataCellState {
    NSMutableArray<DYYYCommentMetadataLabelState *> *_entries;
    NSArray<DYYYCommentMetadataLabelState *> *_snapshot;
}
- (NSArray<DYYYCommentMetadataLabelState *> *)labels { return _entries; }
// 恢复底色可能同步触发登记。外层沿用本轮快照，内层读取最新成员。
// 快照只固定成员，标签归属、底色及各属性是否仍由插件控制都要重新核对。
- (NSArray<DYYYCommentMetadataLabelState *> *)labelSnapshot {
    if (!_snapshot) _snapshot = [_entries copy];
    return _snapshot;
}
- (void)addEntry:(DYYYCommentMetadataLabelState *)entry {
    if (!_entries) _entries = [NSMutableArray array];
    [_entries addObject:entry];
    _snapshot = nil;
}
- (void)removeEntry:(DYYYCommentMetadataLabelState *)entry {
    [_entries removeObjectIdenticalTo:entry];
    _snapshot = nil;
}
@end

// MARK: - 标签类型与面板底色校验

// 在主线程核验类型；类尚未加载时，下次再查。
static BOOL DYYYCommentMetadataIsSupportedCell(UICollectionViewCell *cell) {
    if (!cell || !NSThread.isMainThread) return NO;
    static Class cellClass;
    if (!cellClass) cellClass = NSClassFromString(@"AWECommentPanelListSwiftImpl.CommentNewCell");
    return cellClass && [cell isKindOfClass:cellClass];
}
static BOOL DYYYCommentMetadataIsSupportedLabel(UIView *view) {
    if (![view isKindOfClass:UILabel.class]) return NO;
    static Class labelClass;
    if (!labelClass) labelClass = NSClassFromString(@"AWECommentSwiftBizUI.CommentInteractionBaseLabel");
    return labelClass && [view isKindOfClass:labelClass];
}
static UIColor *DYYYCommentMetadataResolvedColor(UIColor *color, UITraitCollection *traits) {
    if (!color) return nil;
    if (@available(iOS 13.0, *)) return [color resolvedColorWithTraitCollection:traits];
    return color;
}
static BOOL DYYYCommentMetadataColorsEqual(UIColor *left, UIColor *right, UITraitCollection *traits) {
    if (left == right) return YES;
    if (!left || !right) return NO;
    left = DYYYCommentMetadataResolvedColor(left, traits);
    right = DYYYCommentMetadataResolvedColor(right, traits);
    if (CGColorEqualToColor(left.CGColor, right.CGColor)) return YES;
    CGFloat lr, lg, lb, la, rr, rg, rb, ra;
    if (![left getRed:&lr green:&lg blue:&lb alpha:&la] || ![right getRed:&rr green:&rg blue:&rb alpha:&ra]) return NO;
    return fabs(lr-rr) < .0001 && fabs(lg-rg) < .0001 && fabs(lb-rb) < .0001 && fabs(la-ra) < .0001;
}

// MARK: - 背景记录与逐项恢复

static DYYYCommentMetadataCellState *DYYYCommentMetadataStateForCell(UICollectionViewCell *cell) {
    DYYYCommentMetadataCellState *state = objc_getAssociatedObject(cell, &kDYYYCommentMetadataCellStateKey);
    if (state && state.cell != cell) {
        objc_setAssociatedObject(cell, &kDYYYCommentMetadataCellStateKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        return nil;
    }
    return state;
}
static DYYYCommentMetadataCellState *DYYYCommentMetadataCreateCellState(UICollectionViewCell *cell) {
    DYYYCommentMetadataCellState *state = [DYYYCommentMetadataCellState new];
    state.cell = cell;
    objc_setAssociatedObject(cell, &kDYYYCommentMetadataCellStateKey, state, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    return state;
}
static DYYYCommentMetadataLabelState *DYYYCommentMetadataFindLabelState(DYYYCommentMetadataCellState *state, UILabel *label) {
    for (DYYYCommentMetadataLabelState *entry in state.labels) if (entry.label == label) return entry;
    return nil;
}
static BOOL DYYYCommentMetadataStillOwns(UILabel *label, DYYYCommentMetadataLabelState *entry) {
    if (!label || !entry || !entry.captured) return NO;
    BOOL background = entry.ownsBackgroundColor ?
        DYYYCommentMetadataColorsEqual(label.backgroundColor, UIColor.clearColor, label.traitCollection) :
        DYYYCommentMetadataColorsEqual(label.backgroundColor, entry.nativeBackgroundColor, label.traitCollection);
    return background && (!entry.ownsOpaque || !label.opaque) &&
           (!entry.ownsLayerOpaque || !label.layer.opaque);
}
static BOOL DYYYCommentMetadataRestoreLabel(UILabel *label, UICollectionViewCell *cell,
                                            DYYYCommentMetadataLabelState *entry) {
    if (!label || !entry || !entry.captured || label.superview != cell.contentView ||
        !DYYYCommentMetadataIsSupportedLabel(label)) return NO;
    BOOL changed = NO;
    if (entry.ownsBackgroundColor &&
        DYYYCommentMetadataColorsEqual(label.backgroundColor, UIColor.clearColor, label.traitCollection)) {
        label.backgroundColor = entry.nativeBackgroundColor; changed = YES;
    }
    if (entry.ownsOpaque && !label.opaque) { label.opaque = entry.nativeOpaque; changed = YES; }
    if (entry.ownsLayerOpaque && !label.layer.opaque) { label.layer.opaque = entry.nativeLayerOpaque; changed = YES; }
    if (changed) [label setNeedsDisplay];
    return changed;
}

// MARK: - 文本回调登记与复用清理

void DYYYCommentMetadataObserveLabel(UILabel *label) {
    if (!NSThread.isMainThread || !DYYYCommentMetadataIsSupportedLabel(label)) return;
    UIView *contentView = label.superview;
    UICollectionViewCell *cell = (id)contentView.superview;
    if (!contentView || !DYYYCommentMetadataIsSupportedCell(cell) || cell.contentView != contentView) return;
    DYYYCommentMetadataCellState *state = DYYYCommentMetadataStateForCell(cell);
    if (!state) state = DYYYCommentMetadataCreateCellState(cell);
    DYYYCommentMetadataLabelState *entry = DYYYCommentMetadataFindLabelState(state, label);
    if (!entry) {
        entry = [DYYYCommentMetadataLabelState new]; entry.label = label;
        [state addEntry:entry];
    } else if (entry.captured && !DYYYCommentMetadataStillOwns(label, entry)) {
        // 原生更新文本或复用标签后，若背景属性已变，旧记录就不能再用。
        // 只恢复仍由插件控制的属性；新底色须与当前面板一致才能重新记录。
        DYYYCommentMetadataRestoreLabel(label, cell, entry);
        entry.captured = NO; entry.ownsBackgroundColor = NO;
        entry.ownsOpaque = NO; entry.ownsLayerOpaque = NO;
    }
    UIColor *panelColor = DYYYCommentGlassPanelColorForCell(cell);
    if (panelColor) DYYYCommentMetadataApply(cell, panelColor);
}
void DYYYCommentMetadataRelease(UICollectionViewCell *cell) {
    if (!DYYYCommentMetadataIsSupportedCell(cell)) return;
    DYYYCommentMetadataCellState *state = DYYYCommentMetadataStateForCell(cell);
    if (!state) return;
    for (DYYYCommentMetadataLabelState *entry in [state labelSnapshot]) {
        UILabel *label = entry.label;
        if (label && label.superview == cell.contentView && DYYYCommentMetadataIsSupportedLabel(label))
            DYYYCommentMetadataRestoreLabel(label, cell, entry);
    }
    objc_setAssociatedObject(cell, &kDYYYCommentMetadataCellStateKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
}

// MARK: - 透明背景与同页重开

void DYYYCommentMetadataApply(UICollectionViewCell *cell, UIColor *nativePanelColor) {
    if (!NSThread.isMainThread) return;
    if (!nativePanelColor) { DYYYCommentMetadataRelease(cell); return; }
    if (!DYYYCommentMetadataIsSupportedCell(cell)) return;
    DYYYCommentMetadataCellState *state = DYYYCommentMetadataStateForCell(cell);
    if (!state) return;
    // 只遍历文本回调登记的标签，不递归查找内容视图中的其他标签。
    for (DYYYCommentMetadataLabelState *entry in [state labelSnapshot]) {
        UILabel *label = entry.label;
        if (!label || label.superview != cell.contentView || !DYYYCommentMetadataIsSupportedLabel(label)) {
            [state removeEntry:entry]; continue;
        }
        if (entry.captured) {
            if (DYYYCommentMetadataStillOwns(label, entry)) continue;
            DYYYCommentMetadataRestoreLabel(label, cell, entry);
            [state removeEntry:entry];
            continue;
        }
        // 只清除与面板同色的背景，保留作者徽章和原生强调色，不改文字、布局或交互。
        if (!DYYYCommentMetadataColorsEqual(label.backgroundColor, nativePanelColor, label.traitCollection)) continue;
        entry.nativeBackgroundColor = label.backgroundColor;
        entry.nativeOpaque = label.opaque; entry.nativeLayerOpaque = label.layer.opaque;
        entry.ownsBackgroundColor = !DYYYCommentMetadataColorsEqual(label.backgroundColor,
                                                                      UIColor.clearColor, label.traitCollection);
        entry.ownsOpaque = label.opaque; entry.ownsLayerOpaque = label.layer.opaque;
        entry.captured = YES;
        if (entry.ownsBackgroundColor) label.backgroundColor = UIColor.clearColor;
        if (entry.ownsOpaque) label.opaque = NO;
        if (entry.ownsLayerOpaque) label.layer.opaque = NO;
        [label setNeedsDisplay];
    }
    if (state.labels.count == 0)
        objc_setAssociatedObject(cell, &kDYYYCommentMetadataCellStateKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
}
void DYYYCommentMetadataSuspend(UICollectionViewCell *cell) {
    // 同页重开可能直接复用单元格和标签，因此保留有效登记。
    // 只恢复仍由插件控制的属性，清除旧记录，重开时再按当前面板底色采样。
    if (!NSThread.isMainThread || !DYYYCommentMetadataIsSupportedCell(cell)) return;
    DYYYCommentMetadataCellState *state = DYYYCommentMetadataStateForCell(cell);
    if (!state) return;
    for (DYYYCommentMetadataLabelState *entry in [state labelSnapshot]) {
        UILabel *label = entry.label;
        if (!label || label.superview != cell.contentView || !DYYYCommentMetadataIsSupportedLabel(label)) {
            [state removeEntry:entry]; continue;
        }
        DYYYCommentMetadataRestoreLabel(label, cell, entry);
        entry.captured = NO;
        entry.ownsBackgroundColor = NO;
        entry.ownsOpaque = NO;
        entry.ownsLayerOpaque = NO;
        entry.nativeBackgroundColor = nil;
    }
    if (state.labels.count == 0)
        objc_setAssociatedObject(cell, &kDYYYCommentMetadataCellStateKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
}

#import "DYYYCommentMetadataGlass.h"
#import "DYYYCommentGlass.h"
#import <objc/runtime.h>
#import <math.h>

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
@property(nonatomic, strong) NSMutableArray<DYYYCommentMetadataLabelState *> *labels;
@end
@implementation DYYYCommentMetadataCellState
@end

static BOOL DYYYCommentMetadataIsSupportedCell(UICollectionViewCell *cell) {
    if (!cell || !NSThread.isMainThread) return NO;
    Class cellClass = NSClassFromString(@"AWECommentPanelListSwiftImpl.CommentNewCell");
    return cellClass && [cell isKindOfClass:cellClass];
}
static BOOL DYYYCommentMetadataIsSupportedLabel(UIView *view) {
    if (![view isKindOfClass:UILabel.class]) return NO;
    Class labelClass = NSClassFromString(@"AWECommentSwiftBizUI.CommentInteractionBaseLabel");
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
    state.cell = cell; state.labels = [NSMutableArray array];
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
        [state.labels addObject:entry];
    } else if (entry.captured && !DYYYCommentMetadataStillOwns(label, entry)) {
        // A concrete native text/reuse write revokes our baseline. A later
        // cell layout may capture only if the new native color still matches
        // the exact panel; no badge or other label is discovered by a scan.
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
    for (DYYYCommentMetadataLabelState *entry in [state.labels copy]) {
        UILabel *label = entry.label;
        if (label && label.superview == cell.contentView && DYYYCommentMetadataIsSupportedLabel(label))
            DYYYCommentMetadataRestoreLabel(label, cell, entry);
    }
    objc_setAssociatedObject(cell, &kDYYYCommentMetadataCellStateKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
}
void DYYYCommentMetadataApply(UICollectionViewCell *cell, UIColor *nativePanelColor) {
    if (!NSThread.isMainThread) return;
    if (!nativePanelColor) { DYYYCommentMetadataRelease(cell); return; }
    if (!DYYYCommentMetadataIsSupportedCell(cell)) return;
    DYYYCommentMetadataCellState *state = DYYYCommentMetadataStateForCell(cell);
    if (!state) return;
    // Iterate only labels explicitly registered by the exact text callback;
    // this is plugin state, not a recursive content-view search.
    for (DYYYCommentMetadataLabelState *entry in [state.labels copy]) {
        UILabel *label = entry.label;
        if (!label || label.superview != cell.contentView || !DYYYCommentMetadataIsSupportedLabel(label)) {
            [state.labels removeObjectIdenticalTo:entry]; continue;
        }
        if (entry.captured) {
            if (DYYYCommentMetadataStillOwns(label, entry)) continue;
            DYYYCommentMetadataRestoreLabel(label, cell, entry);
            [state.labels removeObjectIdenticalTo:entry];
            continue;
        }
        // The color equality gate preserves author badges and labels with
        // native accent backgrounds; no text, geometry or interaction changes.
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
    // Same-page reopen keeps the exact cells and their labels, so a destructive
    // release would leave the replayed ApplyCell with no registration at all.
    // Restore only values this plugin still owns and drop every baseline flag
    // so the next Apply can capture the current native matching panel color.
    if (!NSThread.isMainThread || !DYYYCommentMetadataIsSupportedCell(cell)) return;
    DYYYCommentMetadataCellState *state = DYYYCommentMetadataStateForCell(cell);
    if (!state) return;
    for (DYYYCommentMetadataLabelState *entry in [state.labels copy]) {
        UILabel *label = entry.label;
        if (!label || label.superview != cell.contentView || !DYYYCommentMetadataIsSupportedLabel(label)) {
            [state.labels removeObjectIdenticalTo:entry]; continue;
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

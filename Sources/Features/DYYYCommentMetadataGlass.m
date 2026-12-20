#import "DYYYCommentMetadataGlass.h"
#import <objc/runtime.h>
#import <math.h>

static char kDYYYCommentMetadataCellStateKey;

@interface DYYYCommentMetadataLabelState : NSObject
@property(nonatomic, weak) UILabel *label;
@property(nonatomic, strong) UIColor *nativeBackgroundColor;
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
    if (![view isKindOfClass:[UILabel class]]) return NO;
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
    if (![left getRed:&lr green:&lg blue:&lb alpha:&la] ||
        ![right getRed:&rr green:&rg blue:&rb alpha:&ra]) return NO;
    return fabs(lr - rr) < 0.0001 && fabs(lg - rg) < 0.0001 &&
           fabs(lb - rb) < 0.0001 && fabs(la - ra) < 0.0001;
}

static DYYYCommentMetadataCellState *DYYYCommentMetadataStateForCell(UICollectionViewCell *cell) {
    DYYYCommentMetadataCellState *state = objc_getAssociatedObject(cell, &kDYYYCommentMetadataCellStateKey);
    if (state && state.cell != cell) {
        objc_setAssociatedObject(cell, &kDYYYCommentMetadataCellStateKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        return nil;
    }
    return state;
}

static DYYYCommentMetadataLabelState *DYYYCommentMetadataFindLabelState(DYYYCommentMetadataCellState *state, UILabel *label) {
    for (DYYYCommentMetadataLabelState *entry in state.labels) {
        if (entry.label == label) return entry;
    }
    return nil;
}

static BOOL DYYYCommentMetadataRestoreLabel(UILabel *label,
                                            UICollectionViewCell *cell,
                                            DYYYCommentMetadataLabelState *entry) {
    if (!label || label.superview != cell.contentView || !DYYYCommentMetadataIsSupportedLabel(label)) return NO;
    BOOL changed = NO;
    if (entry.ownsBackgroundColor &&
        DYYYCommentMetadataColorsEqual(label.backgroundColor, UIColor.clearColor, label.traitCollection)) {
        label.backgroundColor = entry.nativeBackgroundColor;
        changed = YES;
    }
    if (entry.ownsOpaque && !label.opaque) {
        label.opaque = entry.nativeOpaque;
        changed = YES;
    }
    if (entry.ownsLayerOpaque && !label.layer.opaque) {
        label.layer.opaque = entry.nativeLayerOpaque;
        changed = YES;
    }
    if (changed) [label setNeedsDisplay];
    return changed;
}

static DYYYCommentMetadataCellState *DYYYCommentMetadataCreateCellState(UICollectionViewCell *cell) {
    DYYYCommentMetadataCellState *state = [DYYYCommentMetadataCellState new];
    state.cell = cell;
    state.labels = [NSMutableArray array];
    objc_setAssociatedObject(cell, &kDYYYCommentMetadataCellStateKey, state, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    return state;
}

void DYYYCommentMetadataRelease(UICollectionViewCell *cell) {
    if (!DYYYCommentMetadataIsSupportedCell(cell)) return;
    DYYYCommentMetadataCellState *state = DYYYCommentMetadataStateForCell(cell);
    if (!state) return;
    for (DYYYCommentMetadataLabelState *entry in [state.labels copy]) {
        UILabel *label = entry.label;
        if (label && label.superview == cell.contentView && DYYYCommentMetadataIsSupportedLabel(label)) {
            DYYYCommentMetadataRestoreLabel(label, cell, entry);
        }
    }
    objc_setAssociatedObject(cell, &kDYYYCommentMetadataCellStateKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
}

void DYYYCommentMetadataApply(UICollectionViewCell *cell, UIColor *nativePanelColor) {
    if (!NSThread.isMainThread) return;
    if (!nativePanelColor) {
        DYYYCommentMetadataRelease(cell);
        return;
    }
    if (!DYYYCommentMetadataIsSupportedCell(cell)) return;

    UIView *contentView = cell.contentView;
    DYYYCommentMetadataCellState *state = DYYYCommentMetadataStateForCell(cell);
    for (UIView *view in contentView.subviews) {
        if (!DYYYCommentMetadataIsSupportedLabel(view)) continue;
        UILabel *label = (UILabel *)view;
        DYYYCommentMetadataLabelState *entry = DYYYCommentMetadataFindLabelState(state, label);
        if (entry) {
            BOOL pluginStillOwnsBackground = entry.ownsBackgroundColor &&
                DYYYCommentMetadataColorsEqual(label.backgroundColor, UIColor.clearColor, label.traitCollection);
            if (pluginStillOwnsBackground) {
                // Do not invent a new native label color from the panel. A new
                // concrete label write (e.g. an author badge) wins below.
                if (entry.ownsOpaque && label.opaque) entry.ownsOpaque = NO;
                if (entry.ownsLayerOpaque && label.layer.opaque) entry.ownsLayerOpaque = NO;
                continue;
            }
        }
        if (entry) {
            DYYYCommentMetadataRestoreLabel(label, cell, entry);
            [state.labels removeObjectIdenticalTo:entry];
        }
        if (!DYYYCommentMetadataColorsEqual(label.backgroundColor, nativePanelColor, label.traitCollection)) continue;

        UIColor *nativeBackgroundColor = label.backgroundColor;
        BOOL nativeOpaque = label.opaque;
        BOOL nativeLayerOpaque = label.layer.opaque;
        BOOL ownsBackgroundColor = !DYYYCommentMetadataColorsEqual(nativeBackgroundColor,
                                                                    UIColor.clearColor,
                                                                    label.traitCollection);
        BOOL changed = ownsBackgroundColor || nativeOpaque || nativeLayerOpaque;
        if (!changed) continue;

        if (ownsBackgroundColor) label.backgroundColor = UIColor.clearColor;
        if (nativeOpaque) label.opaque = NO;
        if (nativeLayerOpaque) label.layer.opaque = NO;
        [label setNeedsDisplay];

        if (!state) state = DYYYCommentMetadataCreateCellState(cell);
        entry = [DYYYCommentMetadataLabelState new];
        entry.label = label;
        entry.nativeBackgroundColor = nativeBackgroundColor;
        entry.ownsBackgroundColor = ownsBackgroundColor;
        entry.nativeOpaque = nativeOpaque;
        entry.ownsOpaque = nativeOpaque;
        entry.nativeLayerOpaque = nativeLayerOpaque;
        entry.ownsLayerOpaque = nativeLayerOpaque;
        [state.labels addObject:entry];
    }

    if (state) {
        for (DYYYCommentMetadataLabelState *entry in [state.labels copy]) {
            UILabel *label = entry.label;
            if (!label || label.superview != contentView || !DYYYCommentMetadataIsSupportedLabel(label)) {
                [state.labels removeObjectIdenticalTo:entry];
            }
        }
        if (state.labels.count == 0) {
            objc_setAssociatedObject(cell, &kDYYYCommentMetadataCellStateKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        }
    }
}

#import "DYYYCommentGlass.h"
#import "DYYYCommentGlassPolicy.h"
#import "DYYYCommentMetadataGlass.h"
#import "DYYYCommentReplyGlass.h"
#import "DYYYFullscreenCoordinator.h"
#import "DYYYRuntimeHookInstaller.h"
#import "DYYYUtils.h"
#import "AwemeHeaders.h"
#import <objc/message.h>
#import <objc/runtime.h>
#import <math.h>
#import <stdlib.h>
#import <string.h>

// Bind only objects passed by the exact inner/section/list callbacks. No UIKit
// tree walk, responder walk, child-controller search, or visible-cell scan.
static Class innerClass, outerClass, listClass, cellClass, emptyCellClass, magicClass;
static Class nativeFullClass, buttonsClass, bodyClass, sectionClass, holderClass, listHolderClass;
static Class pageClass;
static Ivar emptyLabelIvar;
static char pageLinkKey, registeredCellsKey;
static char stateKey, rootStateKey, listStateKey, sectionStateKey, listControllerStateKey, cellOwnerStateKey;
static IMP origInnerLoaded, origInnerLayout, origInnerSetup, origInnerCustom, origInnerSectionCreated;
static IMP origSectionItemController, origSectionConfigCell, origSectionHeight;
static IMP origListSetup, origListCustomLayout, origCellLayout, origCellReuse, origEmptyCellLayout, origEmptyCellReuse, origButtonLayout;
static IMP origEnter, origExit, origClose;
static BOOL metadataReady, emptyReady, expansionReady;
// Synchronous native section callback scope: lets a list setup nested inside
// the native item-controller callback be confirmed against its actual return.
static id pendingSectionState, pendingSection, pendingTab, pendingListController, pendingListCollection;
static long long pendingTabIndex;

@interface DYYYPanelGlass : NSObject
@property(nonatomic, weak) id pageContext;
@property(nonatomic, weak) UICollectionView *activeList;
@property(nonatomic, strong) NSMapTable<UICollectionViewCell *, UILabel *> *emptyLabels;
@property(nonatomic, weak) UICollectionViewCell *pendingEmptyCell;
@property(nonatomic, weak) UIViewController *outer, *inner;
@property(nonatomic, weak) UIView *root, *host;
@property(nonatomic, weak) UIWindow *window;
@property(nonatomic, weak) UICollectionView *shell, *list;
@property(nonatomic, weak) UIViewController *listController;
@property(nonatomic, weak) id tabController, sectionController;
@property(nonatomic, weak) UIView *bodyCell;
@property(nonatomic, weak) UIScrollView *tabContentScrollView;
@property(nonatomic, weak) UIVisualEffectView *effect;
@property(nonatomic, weak) UIView *overlay;
@property(nonatomic, strong) NSMapTable<UIView *, UIColor *> *colors;
@property(nonatomic, strong) NSMapTable<UIView *, NSNumber *> *opaqueValues, *layerOpaqueValues;
@property(nonatomic, strong) NSHashTable<UICollectionViewCell *> *cells;
@property(nonatomic, weak) id model;
@property(nonatomic, copy) NSString *item;
@property(nonatomic, weak) UIViewController *player;
@property(nonatomic, weak) UIButton *magnify, *shrink;
@property(nonatomic) long long tabIndex;
@property(nonatomic) CGRect folded, target, hostBounds;
@property(nonatomic) CGFloat foldedBody, targetBody;
@property(nonatomic) BOOL expanded, busy, dark, hasTabIndex;
@property(nonatomic, weak) UICollectionView *expansionList, *expansionShell;
@property(nonatomic, weak) UIViewController *expansionListController;
@property(nonatomic, weak) id expansionSectionController, expansionTabController, expansionPageContext;
@property(nonatomic, weak) UIWindow *expansionWindow;
@property(nonatomic) long long expansionTabIndex;
@property(nonatomic) BOOL expansionHasTabIndex, expansionActive;
@property(nonatomic) float alpha;
@end
@implementation DYYYPanelGlass
@end

// A page can reuse both controllers without asking its tab delegate again.
// The page retains only this rendezvous; closing a panel revokes its authority.
@interface DYYYCommentPageLink : NSObject
@property(nonatomic, weak) DYYYPanelGlass *panel;
@property(nonatomic, weak) UIViewController *controller;
@property(nonatomic, weak) UICollectionView *list;
@end
@implementation DYYYCommentPageLink
@end

static DYYYPanelGlass *State(UIViewController *outer) {
    return outer ? objc_getAssociatedObject(outer, &stateKey) : nil;
}
static id ReadObject(id obj, SEL sel) {
    if (!obj) return nil;
    Method method = class_getInstanceMethod(object_getClass(obj), sel);
    const char *types = method ? method_getTypeEncoding(method) : NULL;
    if (!types || strcmp(types, "@16@0:8")) return nil;
    return ((id (*)(id, SEL))objc_msgSend)(obj, sel);
}
static BOOL ReadLongLong(id obj, SEL sel, long long *value) {
    if (!obj || !value) return NO;
    Method method = class_getInstanceMethod(object_getClass(obj), sel);
    const char *types = method ? method_getTypeEncoding(method) : NULL;
    if (!types || strcmp(types, "q16@0:8")) return NO;
    *value = ((long long (*)(id, SEL))objc_msgSend)(obj, sel);
    return YES;
}
static BOOL SameRect(CGRect a, CGRect b) {
    return fabs(a.origin.x-b.origin.x) < .5 && fabs(a.origin.y-b.origin.y) < .5 &&
           fabs(a.size.width-b.size.width) < .5 && fabs(a.size.height-b.size.height) < .5;
}
static BOOL Clear(UIColor *color) { return color && CGColorGetAlpha(color.CGColor) == 0; }
static BOOL DYYYOwnsClearColor(UIColor *color) {
    CGColorRef actual = color.CGColor;
    CGColorRef clear = UIColor.clearColor.CGColor;
    return actual && clear && CGColorEqualToColor(actual, clear);
}
static BOOL Attached(DYYYPanelGlass *s) {
    return s && s.outer && s.inner && s.root && s.host && s.shell && s.window &&
        s.inner.parentViewController == s.outer && s.root == s.inner.viewIfLoaded &&
        s.root.superview == s.host && s.host == s.outer.viewIfLoaded && s.shell.superview == s.root &&
        s.root.window == s.window && !s.root.hidden && !s.shell.hidden &&
        ![s.outer.parentViewController isKindOfClass:nativeFullClass];
}
static BOOL SameMedia(DYYYPanelGlass *s) {
    if (!s.model || !s.player || !s.item.length) return NO;
    return ReadObject(s.outer, @selector(model)) == s.model &&
           ReadObject(s.outer, @selector(videoPlayer)) == s.player &&
           ReadObject(s.player, @selector(model)) == s.model &&
           [s.item isEqual:ReadObject(s.model, @selector(itemID))];
}
static void ReleaseOwnedCell(DYYYPanelGlass *s, UICollectionViewCell *cell);
static void ReleaseCells(DYYYPanelGlass *s) {
    if (!s || !s.cells) return;
    // This is only the plugin's own registration table, not a UIKit view scan.
    for (UICollectionViewCell *cell in s.cells.allObjects) ReleaseOwnedCell(s, cell);
    [s.cells removeAllObjects];
}
static UIColor *PanelColor(DYYYPanelGlass *s) {
    if (!s) return nil;
    UIColor *color = [s.colors objectForKey:s.root] ?: [s.colors objectForKey:s.shell];
    return color ?: (s.list ? [s.colors objectForKey:s.list] : nil);
}
static void ClearPlate(DYYYPanelGlass *s, UIView *view) {
    UIColor *native = view.backgroundColor;
    if (!native || Clear(native)) return;
    [s.colors setObject:native forKey:view];
    view.backgroundColor = UIColor.clearColor;
}
static void ReturnPlate(DYYYPanelGlass *s, UIView *view) {
    if (!s || !view) return;
    UIColor *native = [s.colors objectForKey:view];
    [s.colors removeObjectForKey:view];
    if (native && DYYYOwnsClearColor(view.backgroundColor)) view.backgroundColor = native;
}
static void ClearCellPlate(DYYYPanelGlass *s, UIView *view) {
    if (!s || !view) return;
    ClearPlate(s, view);
    if (view.opaque) {
        if (![s.opaqueValues objectForKey:view]) [s.opaqueValues setObject:@(view.opaque) forKey:view];
        view.opaque = NO;
    }
    if (view.layer.opaque) {
        if (![s.layerOpaqueValues objectForKey:view]) [s.layerOpaqueValues setObject:@(view.layer.opaque) forKey:view];
        view.layer.opaque = NO;
    }
}
static void ReturnCellPlate(DYYYPanelGlass *s, UIView *view) {
    if (!s || !view) return;
    ReturnPlate(s, view);
    NSNumber *nativeOpaque = [s.opaqueValues objectForKey:view];
    [s.opaqueValues removeObjectForKey:view];
    if (nativeOpaque && !view.opaque) view.opaque = nativeOpaque.boolValue;
    NSNumber *nativeLayerOpaque = [s.layerOpaqueValues objectForKey:view];
    [s.layerOpaqueValues removeObjectForKey:view];
    if (nativeLayerOpaque && !view.layer.opaque) view.layer.opaque = nativeLayerOpaque.boolValue;
}
// 空状态文字直接挂在 EmptyCell 上，不属于普通评论的 contentView。
static UILabel *EmptyLabelForCell(UICollectionViewCell *cell) {
    if (!cell || !emptyCellClass || object_getClass(cell) != emptyCellClass || !emptyLabelIvar) return nil;
    id candidate = object_getIvar(cell, emptyLabelIvar);
    return object_getClass(candidate) == UILabel.class && ((UIView *)candidate).superview == cell ? candidate : nil;
}
static void ReleaseEmptyCellLabel(DYYYPanelGlass *s, UICollectionViewCell *cell) {
    UILabel *label = [s.emptyLabels objectForKey:cell];
    if (!label) return;
    [s.emptyLabels removeObjectForKey:cell];
    if (label == EmptyLabelForCell(cell)) {
        ReturnCellPlate(s, label);
        [label setNeedsDisplay];
    } else {
        // 字段已换绑，不给离开的标签回放旧颜色或不透明状态。
        [s.colors removeObjectForKey:label];
        [s.opaqueValues removeObjectForKey:label];
        [s.layerOpaqueValues removeObjectForKey:label];
    }
}
static void ReleaseOwnedCell(DYYYPanelGlass *s, UICollectionViewCell *cell) {
    if (!s || !cell) return;
    DYYYPanelGlass *owner = objc_getAssociatedObject(cell, &cellOwnerStateKey);
    [s.cells removeObject:cell];
    if (owner && owner != s) return;
    if (owner == s) objc_setAssociatedObject(cell, &cellOwnerStateKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    if (object_getClass(cell) == emptyCellClass) {
        ReleaseEmptyCellLabel(s, cell);
    } else {
        ReturnCellPlate(s, cell);
        ReturnCellPlate(s, cell.contentView);
        DYYYCommentMetadataRelease(cell);
    }
}
static void TrackCell(DYYYPanelGlass *s, UICollectionViewCell *cell) {
    if (!s || !cell) return;
    DYYYPanelGlass *owner = objc_getAssociatedObject(cell, &cellOwnerStateKey);
    if (owner && owner != s) ReleaseOwnedCell(owner, cell);
    objc_setAssociatedObject(cell, &cellOwnerStateKey, s, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    [s.cells addObject:cell];
}
static BOOL SameSectionBinding(DYYYPanelGlass *s) {
    if (!s || !s.sectionController || !s.tabController || !s.hasTabIndex ||
        objc_getAssociatedObject(s.sectionController, &sectionStateKey) != s) return NO;
    long long selected = 0;
    return ReadLongLong(s.sectionController, @selector(selectedIndex), &selected) &&
           selected == s.tabIndex &&
           ReadObject(s.sectionController, @selector(tabContentViewController)) == s.tabController;
}
static void ApplyCell(DYYYPanelGlass *s, UICollectionViewCell *cell);
static id CommentPage(UIViewController *controller) {
    if (!pageClass || !controller.viewIfLoaded) return nil;
    id holder = ReadObject(controller, @selector(viewHolder));
    if (ReadObject(holder, @selector(view)) != controller.viewIfLoaded) return nil;
    id page = ReadObject(holder, @selector(pageContext));
    return [page isKindOfClass:pageClass] ? page : nil;
}
static DYYYCommentPageLink *PageLink(id page, BOOL create) {
    if (!page) return nil;
    DYYYCommentPageLink *link = objc_getAssociatedObject(page, &pageLinkKey);
    if (!link && create) {
        link = [DYYYCommentPageLink new];
        objc_setAssociatedObject(page, &pageLinkKey, link, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    }
    return link;
}
static BOOL SamePageBinding(DYYYPanelGlass *s, UIViewController *controller, UICollectionView *list) {
    id page = s.pageContext;
    DYYYCommentPageLink *link = PageLink(page, NO);
    return page && link.panel == s && link.controller == controller && link.list == list &&
        controller.viewIfLoaded && list.superview == controller.viewIfLoaded &&
        !controller.viewIfLoaded.hidden && !list.hidden && list.window == s.window && Attached(s) &&
        CommentPage(controller) == page && CommentPage(s.inner) == page &&
        ReadObject(s.outer, @selector(currentPageContext)) == page;
}
static BOOL OwnList(DYYYPanelGlass *s, UICollectionView *list) {
    if (!s || !list || !magicClass || ![list isKindOfClass:magicClass] || s.list != list ||
        objc_getAssociatedObject(list, &listStateKey) != s || list.window != s.window) return NO;
    if (s.hasTabIndex)
        return s.listController && objc_getAssociatedObject(s.listController, &listControllerStateKey) == s &&
               Attached(s) && SameSectionBinding(s);
    return SamePageBinding(s, s.listController, list);
}
static NSHashTable *RegisteredCells(UICollectionView *list, BOOL create) {
    if (!list || ![list isKindOfClass:magicClass]) return nil;
    NSHashTable *cells = objc_getAssociatedObject(list, &registeredCellsKey);
    if (!cells && create) {
        cells = [NSHashTable weakObjectsHashTable];
        objc_setAssociatedObject(list, &registeredCellsKey, cells, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    }
    return cells;
}
static void SuspendCells(DYYYPanelGlass *s) {
    if (!s || !s.cells) return;
    for (UICollectionViewCell *cell in s.cells.allObjects) {
        DYYYPanelGlass *owner = objc_getAssociatedObject(cell, &cellOwnerStateKey);
        [s.cells removeObject:cell];
        if (owner != s) continue;
        objc_setAssociatedObject(cell, &cellOwnerStateKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        if (object_getClass(cell) == emptyCellClass) {
            ReleaseEmptyCellLabel(s, cell);
        } else {
            ReturnCellPlate(s, cell); ReturnCellPlate(s, cell.contentView);
            DYYYCommentMetadataSuspend(cell);
        }
    }
    [s.cells removeAllObjects];
}
static void ReleaseListPlates(DYYYPanelGlass *s) {
    if (!s || !s.list) return;
    UICollectionView *list = s.list;
    if (s.activeList == list) DYYYCommentReplyGlassSuspendList(list);
    s.pendingEmptyCell = nil;
    SuspendCells(s);
    s.activeList = nil;
    ReturnPlate(s, list);
}
static void SuspendList(DYYYPanelGlass *s) {
    UICollectionView *list = s.list;
    if (!s || !list) return;
    ReleaseListPlates(s);
    if (objc_getAssociatedObject(list, &listStateKey) == s)
        objc_setAssociatedObject(list, &listStateKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    if (s.listController && objc_getAssociatedObject(s.listController, &listControllerStateKey) == s)
        objc_setAssociatedObject(s.listController, &listControllerStateKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    s.list = nil; s.listController = nil;
}
static void ReconcileList(DYYYPanelGlass *s, UICollectionView *list) {
    ClearPlate(s, list);
    if (s.activeList == list) return;
    s.activeList = list;
    for (UICollectionViewCell *cell in RegisteredCells(list, NO).allObjects)
        if (cell.superview == list && cell.window == s.window) ApplyCell(s, cell);
}
static void DetachList(DYYYPanelGlass *s) {
    UICollectionView *list = s.list;
    s.pendingEmptyCell = nil;
    ReleaseCells(s);
    if (list && objc_getAssociatedObject(list, &listStateKey) == s) {
        if (s.activeList == list) DYYYCommentReplyGlassSetList(list, NO);
        objc_setAssociatedObject(list, &listStateKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        ReturnPlate(s, list);
    }
    if (s.listController && objc_getAssociatedObject(s.listController, &listControllerStateKey) == s)
        objc_setAssociatedObject(s.listController, &listControllerStateKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    s.activeList = nil; s.list = nil; s.listController = nil;
    s.hasTabIndex = NO; s.tabController = nil;
}
static void CaptureSection(DYYYPanelGlass *s, id section) {
    if (!s || !sectionClass || ![section isKindOfClass:sectionClass]) return;
    if (s.sectionController != section) {
        if (s.sectionController && objc_getAssociatedObject(s.sectionController, &sectionStateKey) == s)
            objc_setAssociatedObject(s.sectionController, &sectionStateKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        DetachList(s);
        s.sectionController = section; s.bodyCell = nil;
    }
    objc_setAssociatedObject(section, &sectionStateKey, s, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
}
static void CaptureShell(DYYYPanelGlass *s, id candidate) {
    if (!s || !candidate || ![candidate isKindOfClass:UICollectionView.class] ||
        ((UIView *)candidate).superview != s.root) return;
    if (s.shell != candidate) {
        DetachList(s);
        if (s.shell) ReturnPlate(s, s.shell);
        s.shell = candidate;
    }
}
static DYYYPanelGlass *PrepareInner(UIViewController *inner) {
    if (!innerClass || !outerClass || ![inner isKindOfClass:innerClass]) return nil;
    UIViewController *outer = inner.parentViewController;
    if (![outer isKindOfClass:outerClass]) return nil;
    UIView *root = inner.viewIfLoaded;
    if (!root || root.superview != outer.viewIfLoaded) return nil;
    DYYYPanelGlass *s = State(outer);
    if (s && (s.inner != inner || s.root != root ||
              (s.window && root.window && s.window != root.window))) { DYYYCommentGlassEnd(outer); s = nil; }
    if (!s) {
        s = [DYYYPanelGlass new]; s.outer = outer; s.inner = inner; s.root = root; s.host = root.superview;
        s.colors = [NSMapTable weakToStrongObjectsMapTable];
        s.opaqueValues = [NSMapTable weakToStrongObjectsMapTable];
        s.layerOpaqueValues = [NSMapTable weakToStrongObjectsMapTable];
        s.cells = [NSHashTable weakObjectsHashTable];
        objc_setAssociatedObject(outer, &stateKey, s, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    }
    objc_setAssociatedObject(root, &rootStateKey, s, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    if (root.window) s.window = root.window;
    return s;
}
static void CaptureListCollection(UIViewController *controller, id candidate) {
    if (!NSThread.isMainThread || ![controller isKindOfClass:listClass] ||
        ![candidate isKindOfClass:magicClass]) return;
    UICollectionView *list = candidate;
    DYYYPanelGlass *s = objc_getAssociatedObject(controller, &listControllerStateKey);
    id page = CommentPage(controller);
    DYYYCommentPageLink *link = PageLink(page, YES);
    if (link && list.superview == controller.viewIfLoaded &&
        (!link.list.window || link.list == list || (list.window && !list.hidden && !controller.viewIfLoaded.hidden))) {
        link.controller = controller; link.list = list;
    }
    if (s && !s.hasTabIndex && (s.pageContext != page || (link.panel && link.panel != s))) {
        DetachList(s); s = nil;
    }
    if (link.panel && link.controller && link.list &&
        (link.controller != controller || link.list != list) && link.list.window && !link.list.hidden) return;
    if (!s) s = link.panel;
    if (!s || !DYYYGetBoolCached(@"DYYYEnableCommentBlur")) return;
    if (s.hasTabIndex && (!s.sectionController || !SameSectionBinding(s))) return;
    DYYYPanelGlass *previous = objc_getAssociatedObject(list, &listStateKey);
    if (previous && previous != s) {
        if (OwnList(previous, list)) return;
        DetachList(previous);
    }
    if (s.list && s.list != list) {
        UICollectionView *old = s.list;
        ReleaseListPlates(s);
        if (objc_getAssociatedObject(old, &listStateKey) == s)
            objc_setAssociatedObject(old, &listStateKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        ReturnPlate(s, old);
    }
    if (s.listController && s.listController != controller &&
        objc_getAssociatedObject(s.listController, &listControllerStateKey) == s)
        objc_setAssociatedObject(s.listController, &listControllerStateKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    s.pageContext = page;
    s.listController = controller;
    objc_setAssociatedObject(controller, &listControllerStateKey, s, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    s.list = list;
    objc_setAssociatedObject(list, &listStateKey, s, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    BOOL active = OwnList(s, list);
    DYYYCommentReplyGlassSetList(list, active);
    if (active) ReconcileList(s, list);
}
static void BindPanelPage(DYYYPanelGlass *s) {
    id page = CommentPage(s.inner);
    if (page && ReadObject(s.outer, @selector(currentPageContext)) != page) page = nil;
    if (s.pageContext != page) {
        DYYYCommentPageLink *old = PageLink(s.pageContext, NO);
        if (old.panel == s) old.panel = nil;
        if (s.pageContext || !s.hasTabIndex) DetachList(s);
        s.pageContext = page;
    }
    DYYYCommentPageLink *link = PageLink(page, YES);
    if (link && (!link.panel || link.panel == s || !Attached(link.panel))) {
        link.panel = s;
        if (link.controller && link.list && link.list != s.list)
            CaptureListCollection(link.controller, link.list);
    }
    if (s.list && !OwnList(s, s.list)) {
        if (s.activeList) DetachList(s);
    } else if (s.list && !s.activeList) {
        DYYYCommentReplyGlassSetList(s.list, YES);
        ReconcileList(s, s.list);
    } else if (s.activeList) ClearPlate(s, s.list);
}
static void ApplyEmptyCell(DYYYPanelGlass *s, UICollectionViewCell *cell) {
    DYYYPanelGlass *owner = objc_getAssociatedObject(cell, &cellOwnerStateKey);
    if (owner && owner != s) ReleaseOwnedCell(owner, cell);
    if (s.activeList != s.list || s.effect.superview != s.root) {
        if (owner == s) ReleaseOwnedCell(s, cell);
        s.pendingEmptyCell = cell;
        return;
    }
    if (s.pendingEmptyCell == cell) s.pendingEmptyCell = nil;
    UILabel *label = EmptyLabelForCell(cell);
    UILabel *previous = [s.emptyLabels objectForKey:cell];
    if (previous && previous != label) ReleaseEmptyCellLabel(s, cell);
    BOOL owned = label && previous == label && DYYYOwnsClearColor(label.backgroundColor);
    UIColor *native = owned ? [s.colors objectForKey:label] : label.backgroundColor;
    UIColor *panel = PanelColor(s);
    CGColorRef bg = native.CGColor, target = panel.CGColor;
    if (!label || label.window != s.window || !bg || !target || CGColorGetAlpha(target) < .99 ||
        !CGColorEqualToColor(bg, target)) {
        if (owner == s) ReleaseOwnedCell(s, cell);
        return;
    }
    if (!owned) {
        TrackCell(s, cell);
        if (!s.emptyLabels) s.emptyLabels = [NSMapTable weakToWeakObjectsMapTable];
        [s.emptyLabels setObject:label forKey:cell];
    }
    ClearCellPlate(s, label);
    if (!owned) [label setNeedsDisplay];
}
static void ApplyCell(DYYYPanelGlass *s, UICollectionViewCell *cell) {
    if (!cell) return;
    if (!s || !DYYYGetBoolCached(@"DYYYEnableCommentBlur") || !OwnList(s, s.list) ||
        cell.superview != s.list || cell.window != s.window) {
        DYYYPanelGlass *owner = objc_getAssociatedObject(cell, &cellOwnerStateKey);
        if (owner) ReleaseOwnedCell(owner, cell);
        return;
    }
    if (emptyReady && object_getClass(cell) == emptyCellClass) {
        ApplyEmptyCell(s, cell);
        return;
    }
    if (!cellClass || ![cell isKindOfClass:cellClass]) return;
    TrackCell(s, cell);
    ClearCellPlate(s, cell);
    ClearCellPlate(s, cell.contentView);
    UIColor *color = PanelColor(s);
    if (color && CGColorGetAlpha(color.CGColor) >= .99) DYYYCommentMetadataApply(cell, color);
}

static void EnsurePanelEffect(DYYYPanelGlass *s, float alpha, BOOL dark) {
    if (!s || !s.root) return;
    UIBlurEffectStyle style = dark ? UIBlurEffectStyleDark : UIBlurEffectStyleLight;
    if (!s.effect || s.effect.superview != s.root) {
        UIVisualEffectView *effect = [[UIVisualEffectView alloc] initWithEffect:[UIBlurEffect effectWithStyle:style]];
        effect.tag = 999; effect.frame = s.root.bounds;
        effect.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
        effect.alpha = alpha; effect.userInteractionEnabled = NO;
        UIView *overlay = [[UIView alloc] initWithFrame:effect.contentView.bounds];
        overlay.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
        overlay.backgroundColor = [UIColor colorWithWhite:(dark ? 0 : 1) alpha:(dark ? .2 : .1)];
        [effect.contentView addSubview:overlay];
        [s.root insertSubview:effect atIndex:0];
        s.effect = effect; s.overlay = overlay;
    } else if (s.alpha != alpha || s.dark != dark) {
        s.effect.effect = [UIBlurEffect effectWithStyle:style];
        s.effect.alpha = alpha;
        s.overlay.backgroundColor = [UIColor colorWithWhite:(dark ? 0 : 1) alpha:(dark ? .2 : .1)];
    }
    s.alpha = alpha; s.dark = dark;
    if (!SameRect(s.effect.frame, s.root.bounds)) s.effect.frame = s.root.bounds;
}
static BOOL ExpansionBindingIsCurrent(DYYYPanelGlass *s);
BOOL DYYYCommentGlassOwnsExpansion(UIViewController *inner, UIViewController *outer) {
    if (!NSThread.isMainThread) return NO;
    DYYYPanelGlass *s = State(outer);
    return s.expanded && s.inner == inner && Attached(s) && ExpansionBindingIsCurrent(s) && SameMedia(s) &&
           s.player.viewIfLoaded.window == s.window && SameRect(s.root.frame, s.target) &&
           DYYYGetBoolCached(@"DYYYEnableFullScreen") && DYYYGetBoolCached(@"DYYYEnableCommentBlur");
}
// 原位展开只能作用于同一个面板、正文分区、选中标签页和物理列表。
static void CaptureExpansionBinding(DYYYPanelGlass *s) {
    s.expansionWindow = s.window; s.expansionShell = s.shell;
    s.expansionList = s.list; s.expansionListController = s.listController;
    s.expansionSectionController = s.sectionController;
    s.expansionTabController = s.tabController;
    s.expansionPageContext = s.pageContext;
    s.expansionTabIndex = s.tabIndex; s.expansionHasTabIndex = s.hasTabIndex;
    s.expansionActive = YES;
}
static void ClearExpansionBinding(DYYYPanelGlass *s) {
    s.expansionActive = NO; s.expansionWindow = nil; s.expansionShell = nil;
    s.expansionList = nil; s.expansionListController = nil;
    s.expansionSectionController = nil; s.expansionTabController = nil;
    s.expansionPageContext = nil;
    s.expansionTabIndex = 0; s.expansionHasTabIndex = NO;
}
static BOOL ExpansionBindingIsCurrent(DYYYPanelGlass *s) {
    if (!s) return NO;
    id currentInnerPage = CommentPage(s.inner);
    id currentListPage = CommentPage(s.expansionListController);
    id currentOuterPage = ReadObject(s.outer, @selector(currentPageContext));
    return s.expansionActive && s.expansionWindow && s.expansionWindow == s.window &&
        s.expansionShell && s.expansionShell == s.shell &&
        s.expansionList && s.expansionList == s.list &&
        s.expansionListController && s.expansionListController == s.listController &&
        s.expansionSectionController && s.expansionSectionController == s.sectionController &&
        s.expansionHasTabIndex && s.hasTabIndex && s.expansionTabController &&
        s.expansionTabIndex == s.tabIndex && s.expansionTabController == s.tabController &&
        s.expansionPageContext && s.expansionPageContext == s.pageContext &&
        currentInnerPage == s.expansionPageContext &&
        currentListPage == s.expansionPageContext &&
        currentOuterPage == s.expansionPageContext && SameSectionBinding(s);
}
// 只有原位展开的同一作品、同一物理列表可接收额外布局请求。
// 原生同步回调可能替换控制器或列表；每次调用之后都重新核对，不能缓存资格。
static BOOL ReflowListIsCurrent(DYYYPanelGlass *s, UIViewController *controller,
                                UICollectionView *list, UIView *root) {
    return NSThread.isMainThread && controller && list && root && s.window &&
        ExpansionBindingIsCurrent(s) && Attached(s) && SameMedia(s) &&
        s.listController == controller && s.list == list &&
        controller.viewIfLoaded == root && root.window == s.window && list.window == s.window &&
        list.superview == root && !root.hidden && !list.hidden && OwnList(s, list);
}
static void Reflow(DYYYPanelGlass *s, CGRect frame) {
    // 只更新已绑定的面板和原生布局所有者，不直接改正文、播放器、单元格或滚动位置。
    UIViewController *controller = s.listController;
    UICollectionView *list = s.list;
    UIView *listRoot = controller.viewIfLoaded;
    if (!ReflowListIsCurrent(s, controller, list, listRoot)) return;
    s.root.frame = frame;
    [s.root setNeedsLayout]; [s.root layoutIfNeeded];
    if (!ReflowListIsCurrent(s, controller, list, listRoot)) return;
    [s.shell.collectionViewLayout invalidateLayout]; [s.shell layoutIfNeeded];
    if (!ReflowListIsCurrent(s, controller, list, listRoot)) return;
    id content = ReadObject(s.sectionController, @selector(contentScrollView));
    if ([content isKindOfClass:UICollectionView.class]) {
        s.tabContentScrollView = content;
        UICollectionView *tabs = content;
        [tabs.collectionViewLayout invalidateLayout]; [tabs layoutIfNeeded];
    } else if ([content isKindOfClass:UIScrollView.class]) {
        s.tabContentScrollView = content;
        [content setNeedsLayout]; [content layoutIfNeeded];
    }
    if (!ReflowListIsCurrent(s, controller, list, listRoot)) return;
    [listRoot setNeedsLayout]; [listRoot layoutIfNeeded];
    if (!ReflowListIsCurrent(s, controller, list, listRoot)) return;
    id holder = ReadObject(controller, @selector(viewHolder));
    Method update = holder && listHolderClass && [holder isKindOfClass:listHolderClass] &&
        ReadObject(holder, @selector(view)) == listRoot
        ? class_getInstanceMethod(object_getClass(holder), @selector(updateLayout)) : NULL;
    const char *types = update ? method_getTypeEncoding(update) : NULL;
    if (types && !strcmp(types, "v16@0:8"))
        ((void (*)(id, SEL))objc_msgSend)(holder, @selector(updateLayout));
    if (!ReflowListIsCurrent(s, controller, list, listRoot)) return;
    [list.collectionViewLayout invalidateLayout];
    if (!ReflowListIsCurrent(s, controller, list, listRoot)) return;
    [list setNeedsLayout]; [list layoutIfNeeded];
}
static void Collapse(DYYYPanelGlass *s) {
    if (!s || !s.expanded) return;
    BOOL bound = s.root && s.inner.viewIfLoaded == s.root && s.root.superview == s.host &&
        s.host == s.outer.viewIfLoaded && s.shell.superview == s.root && SameMedia(s);
    s.expanded = NO;
    BOOL busy = s.busy; s.busy = YES;
    if (bound) {
        if (s.magnify.superview == s.root && s.magnify.hidden) s.magnify.hidden = NO;
        if (s.shrink.superview == s.root && !s.shrink.hidden) s.shrink.hidden = YES;
        if (SameRect(s.root.frame, s.target) && SameRect(s.host.bounds, s.hostBounds)) Reflow(s, s.folded);
    }
    ClearExpansionBinding(s);
    s.player = nil; s.model = nil; s.item = nil;
    s.busy = busy;
}
static BOOL Expand(DYYYPanelGlass *s) {
    if (!expansionReady || !Attached(s) || s.busy || s.expanded || !s.effect ||
        !DYYYGetBool(@"DYYYEnableFullScreen") || !DYYYGetBool(@"DYYYEnableCommentBlur") ||
        !OwnList(s, s.list) || !SameSectionBinding(s) || !s.bodyCell ||
        s.bodyCell.superview != s.shell || ![s.bodyCell isKindOfClass:bodyClass] ||
        s.host.window != s.window || !CGAffineTransformIsIdentity(s.root.transform) ||
        !CGAffineTransformIsIdentity(s.host.transform)) return NO;
    UIViewController *player = ReadObject(s.outer, @selector(videoPlayer));
    id model = ReadObject(s.outer, @selector(model));
    NSString *item = ReadObject(model, @selector(itemID));
    if (![player isKindOfClass:UIViewController.class] || player.viewIfLoaded.window != s.window ||
        ![item isKindOfClass:NSString.class] || !item.length || ReadObject(player, @selector(model)) != model ||
        s.outer.navigationController.transitionCoordinator || s.outer.presentedViewController) return NO;
    UIButton *grow = s.magnify, *shrink = s.shrink;
    if (!grow || !shrink || grow.superview != s.root || shrink.superview != s.root ||
        grow.hidden || !shrink.hidden || !SameRect(grow.frame, shrink.frame)) return NO;
    CGRect original = s.root.frame, host = s.host.bounds;
    CGFloat top = [s.host convertPoint:CGPointMake(0, s.window.safeAreaInsets.top) fromView:s.window].y;
    CGFloat delta = CGRectGetMinY(original) - top;
    CGFloat bodyHeight = s.bodyCell.bounds.size.height;
    if (!isfinite(delta) || !isfinite(bodyHeight) || top < 0 || delta <= 1 || bodyHeight <= 0 ||
        CGRectGetWidth(host) >= CGRectGetHeight(host) || fabs(CGRectGetMaxY(original)-CGRectGetMaxY(host)) > 1 ||
        fabs(CGRectGetWidth(original)-CGRectGetWidth(host)) > 1 || !SameRect(s.shell.frame, s.root.bounds)) return NO;
    s.folded = original; s.hostBounds = host;
    s.target = CGRectMake(original.origin.x, top, original.size.width, original.size.height + delta);
    s.foldedBody = bodyHeight; s.targetBody = bodyHeight + delta;
    s.player = player; s.model = model; s.item = item;
    CaptureExpansionBinding(s);
    s.busy = YES; s.expanded = YES;
    Reflow(s, s.target);
    // The section cell is the measured body contract. Reject when the exact
    // native callback did not resize it or the active comment list no longer fits.
    CGRect rows = [s.list convertRect:s.list.bounds toView:s.root];
    if (!DYYYCommentGlassOwnsExpansion(s.inner, s.outer) || !OwnList(s, s.list) ||
        !SameSectionBinding(s) || fabs(s.bodyCell.bounds.size.height-s.targetBody) > 1 ||
        fabs(CGRectGetMaxY(rows)-CGRectGetMaxY(s.root.bounds)) > 1 ||
        CGRectGetHeight(rows) < s.targetBody-1) {
        Collapse(s); s.busy = NO; return NO;
    }
    grow.hidden = YES; shrink.hidden = NO; s.busy = NO;
    return YES;
}
void DYYYCommentGlassEnd(UIViewController *outer) {
    if (!NSThread.isMainThread) return;
    DYYYPanelGlass *s = State(outer);
    if (!s || s.busy) return;
    s.busy = YES;
    Collapse(s);
    DYYYCommentPageLink *link = PageLink(s.pageContext, NO);
    if (link.panel == s) link.panel = nil;
    SuspendList(s);
    if (s.effect.superview == s.root) [s.effect removeFromSuperview];
    if (s.sectionController && objc_getAssociatedObject(s.sectionController, &sectionStateKey) == s)
        objc_setAssociatedObject(s.sectionController, &sectionStateKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    if (s.root && objc_getAssociatedObject(s.root, &rootStateKey) == s)
        objc_setAssociatedObject(s.root, &rootStateKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    ReturnPlate(s, s.shell); ReturnPlate(s, s.root);
    objc_setAssociatedObject(outer, &stateKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
}
void DYYYCommentGlassLayout(UIViewController *inner) {
    if (!NSThread.isMainThread || !innerClass || ![inner isKindOfClass:innerClass]) return;
    UIViewController *outer = inner.parentViewController;
    if (![outer isKindOfClass:outerClass]) return;
    DYYYPanelGlass *s = PrepareInner(inner);
    if (!s || s.busy) return;
    if (!DYYYGetBool(@"DYYYEnableCommentBlur") || [outer.parentViewController isKindOfClass:nativeFullClass]) {
        DYYYCommentGlassEnd(outer); return;
    }
    if (!s.root.window || s.root.hidden || CGRectIsEmpty(s.root.bounds) || !s.shell || s.shell.superview != s.root) return;
    if (s.expanded && (!DYYYCommentGlassOwnsExpansion(inner, outer) || !SameRect(s.host.bounds, s.hostBounds))) Collapse(s);
    s.window = s.root.window;
    s.busy = YES;
    ClearPlate(s, s.root);
    float alpha = DYYYGetFloat(@"DYYYCommentBlurTransparent");
    if (!isfinite(alpha) || alpha <= 0 || alpha > 1) alpha = .9f;
    EnsurePanelEffect(s, alpha, [DYYYUtils isDarkMode]);
    ClearPlate(s, s.shell);
    BindPanelPage(s);
    // 列表可能在毛玻璃挂载前就已激活；只补交该面板登记的空态单元。
    UICollectionViewCell *pending = s.pendingEmptyCell;
    s.pendingEmptyCell = nil;
    if (pending && pending.superview == s.list && pending.window == s.window) ApplyCell(s, pending);
    s.busy = NO;
}
void DYYYCommentGlassRefresh(UIViewController *outer) {
    if (!NSThread.isMainThread || ![outer isKindOfClass:outerClass]) return;
    if (!DYYYGetBool(@"DYYYEnableCommentBlur")) { DYYYCommentGlassEnd(outer); return; }
    DYYYPanelGlass *s = State(outer);
    if (s && s.inner) DYYYCommentGlassLayout(s.inner);
}
BOOL DYYYCommentGlassListLayout(UICollectionView *list) {
    if (!NSThread.isMainThread || !list) return NO;
    DYYYPanelGlass *s = objc_getAssociatedObject(list, &listStateKey);
    if (!s || s.list != list) return NO;
    BOOL active = DYYYGetBoolCached(@"DYYYEnableCommentBlur") && OwnList(s, list);
    if (!active) {
        if (!s.busy && s.activeList == list) ReleaseListPlates(s);
        return NO;
    }
    if (!s.busy) ReconcileList(s, list);
    // The caller may resize the collection. Page identity grants color only.
    return SameSectionBinding(s);
}
UIColor *DYYYCommentGlassPanelColorForCell(UICollectionViewCell *cell) {
    if (!NSThread.isMainThread || !DYYYGetBoolCached(@"DYYYEnableCommentBlur") ||
        !cell || !cellClass || ![cell isKindOfClass:cellClass]) return nil;
    UICollectionView *list = (id)cell.superview;
    if (!list || !magicClass || ![list isKindOfClass:magicClass]) return nil;
    DYYYPanelGlass *s = objc_getAssociatedObject(list, &listStateKey);
    if (!OwnList(s, list) || cell.window != s.window) return nil;
    TrackCell(s, cell);
    return PanelColor(s);
}

static void InnerLoaded(UIViewController *inner, SEL cmd) {
    ((void (*)(id, SEL))origInnerLoaded)(inner, cmd);
    PrepareInner(inner);
}
static void InnerLayout(UIViewController *inner, SEL cmd) {
    ((void (*)(id, SEL))origInnerLayout)(inner, cmd);
    DYYYCommentGlassLayout(inner);
}
static void InnerSetupCollection(UIViewController *inner, SEL cmd, id collection) {
    ((void (*)(id, SEL, id))origInnerSetup)(inner, cmd, collection);
    CaptureShell(PrepareInner(inner), collection);
}
static void InnerCustomLayoutCollection(UIViewController *inner, SEL cmd, id collection) {
    ((void (*)(id, SEL, id))origInnerCustom)(inner, cmd, collection);
    CaptureShell(PrepareInner(inner), collection);
}
static void InnerSectionCreated(UIViewController *inner, SEL cmd, id section, id model) {
    CaptureSection(PrepareInner(inner), section);
    ((void (*)(id, SEL, id, id))origInnerSectionCreated)(inner, cmd, section, model);
    CaptureSection(PrepareInner(inner), section);
}
static id SectionItemController(id section, SEL cmd, id tabController, long long index) {
    DYYYPanelGlass *s = objc_getAssociatedObject(section, &sectionStateKey);
    long long selected = 0;
    BOOL bindScope = NSThread.isMainThread && s && s.sectionController == section && tabController &&
        ReadObject(section, @selector(tabContentViewController)) == tabController &&
        ReadLongLong(section, @selector(selectedIndex), &selected) && selected == index;
    id oldState = pendingSectionState, oldSection = pendingSection, oldTab = pendingTab;
    id oldListController = pendingListController, oldCollection = pendingListCollection;
    long long oldIndex = pendingTabIndex;
    if (bindScope) {
        pendingSectionState = s; pendingSection = section; pendingTab = tabController;
        pendingTabIndex = index; pendingListController = nil; pendingListCollection = nil;
    }
    id result = ((id (*)(id, SEL, id, long long))origSectionItemController)(section, cmd, tabController, index);
    id capturedController = bindScope ? pendingListController : nil;
    id capturedCollection = bindScope ? pendingListCollection : nil;
    if (bindScope) {
        pendingSectionState = oldState; pendingSection = oldSection; pendingTab = oldTab;
        pendingListController = oldListController; pendingListCollection = oldCollection; pendingTabIndex = oldIndex;
    }
    if (!bindScope || !listClass || ![result isKindOfClass:listClass] || s.sectionController != section ||
        objc_getAssociatedObject(section, &sectionStateKey) != s ||
        ReadObject(section, @selector(tabContentViewController)) != tabController ||
        !ReadLongLong(section, @selector(selectedIndex), &selected) || selected != index) return result;
    if (s.listController != result || (s.hasTabIndex && (s.tabController != tabController || s.tabIndex != index)))
        DetachList(s);
    s.listController = result; s.tabController = tabController;
    s.tabIndex = index; s.hasTabIndex = YES;
    objc_setAssociatedObject(result, &listControllerStateKey, s, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    if (capturedController == result && capturedCollection) CaptureListCollection(result, capturedCollection);
    else if (s.list) CaptureListCollection(result, s.list);
    return result;
}
static void SectionConfigCell(id section, SEL cmd, id cell, long long index, id model) {
    ((void (*)(id, SEL, id, long long, id))origSectionConfigCell)(section, cmd, cell, index, model);
    DYYYPanelGlass *s = objc_getAssociatedObject(section, &sectionStateKey);
    if (s && s.sectionController == section && bodyClass && [cell isKindOfClass:bodyClass]) s.bodyCell = cell;
}
static double SectionHeight(UIViewController *inner, SEL cmd, id section) {
    double native = ((double (*)(id, SEL, id))origSectionHeight)(inner, cmd, section);
    if (!NSThread.isMainThread) return native;
    DYYYPanelGlass *s = State(inner.parentViewController);
    if (!s.expanded || s.inner != inner || section != s.sectionController ||
        !SameSectionBinding(s) || !SameMedia(s) || !Attached(s)) return native;
    return DYYYCommentGlassSectionHeight(native, s.foldedBody, s.targetBody);
}
static void ListSetupCollection(UIViewController *controller, SEL cmd, id collection) {
    ((void (*)(id, SEL, id))origListSetup)(controller, cmd, collection);
    if (NSThread.isMainThread && pendingSectionState && pendingSection && [controller isKindOfClass:listClass]) {
        pendingListController = controller; pendingListCollection = collection; return;
    }
    CaptureListCollection(controller, collection);
}
static void ListCustomLayoutCollection(UIViewController *controller, SEL cmd, id collection) {
    ((void (*)(id, SEL, id))origListCustomLayout)(controller, cmd, collection);
    if (NSThread.isMainThread && pendingSectionState && pendingSection && [controller isKindOfClass:listClass]) {
        pendingListController = controller; pendingListCollection = collection; return;
    }
    CaptureListCollection(controller, collection);
}
static void ObserveCellLayout(UICollectionViewCell *cell) {
    UICollectionView *list = (id)cell.superview;
    [RegisteredCells(list, YES) addObject:cell];
    DYYYPanelGlass *s = objc_getAssociatedObject(list, &listStateKey);
    ApplyCell(s, cell);
}
static void ForgetCell(UICollectionViewCell *cell) {
    DYYYPanelGlass *s = objc_getAssociatedObject(cell, &cellOwnerStateKey);
    UICollectionView *list = s.list ?: (id)cell.superview;
    [RegisteredCells(list, NO) removeObject:cell];
    if (s) ReleaseOwnedCell(s, cell);
    if (object_getClass(cell) == emptyCellClass) {
        DYYYPanelGlass *bound = objc_getAssociatedObject(list, &listStateKey);
        if (bound.pendingEmptyCell == cell) bound.pendingEmptyCell = nil;
    }
}
static void CellLayout(UICollectionViewCell *cell, SEL cmd) {
    ((void (*)(id, SEL))origCellLayout)(cell, cmd);
    if (metadataReady && NSThread.isMainThread && cellClass && [cell isKindOfClass:cellClass]) ObserveCellLayout(cell);
}
static void CellReuse(UICollectionViewCell *cell, SEL cmd) {
    if (metadataReady && NSThread.isMainThread) {
        ForgetCell(cell);
        DYYYCommentMetadataRelease(cell);
    }
    ((void (*)(id, SEL))origCellReuse)(cell, cmd);
}
static void EmptyCellLayout(UICollectionViewCell *cell, SEL cmd) {
    ((void (*)(id, SEL))origEmptyCellLayout)(cell, cmd);
    if (emptyReady && NSThread.isMainThread && object_getClass(cell) == emptyCellClass) ObserveCellLayout(cell);
}
static void EmptyCellReuse(UICollectionViewCell *cell, SEL cmd) {
    if (emptyReady && NSThread.isMainThread && object_getClass(cell) == emptyCellClass) ForgetCell(cell);
    ((void (*)(id, SEL))origEmptyCellReuse)(cell, cmd);
}
static void PanelButtonLayout(UIView *button, SEL cmd) {
    ((void (*)(id, SEL))origButtonLayout)(button, cmd);
    if (!NSThread.isMainThread || !buttonsClass || ![button isKindOfClass:buttonsClass]) return;
    DYYYCommentReplyGlassObserveButton((UIButton *)button);
    UIView *root = button.superview;
    DYYYPanelGlass *s = root ? objc_getAssociatedObject(root, &rootStateKey) : nil;
    if (!s || root != s.root) return;
    NSString *identifier = button.accessibilityIdentifier;
    if ([identifier isEqualToString:@"CommentPanelMagnifyButton"]) s.magnify = (id)button;
    else if ([identifier isEqualToString:@"CommentPanelShrinkButton"]) s.shrink = (id)button;
}
static DYYYPanelGlass *ForHolder(id holder) {
    if (!NSThread.isMainThread || !expansionReady || !holderClass || ![holder isKindOfClass:holderClass]) return nil;
    UIView *root = ReadObject(holder, @selector(view));
    DYYYPanelGlass *s = root ? objc_getAssociatedObject(root, &rootStateKey) : nil;
    return s && s.root == root && s.inner.viewIfLoaded == root ? s : nil;
}
static void Enter(id holder, SEL cmd) {
    DYYYPanelGlass *s = ForHolder(holder);
    if (s && !s.busy && (s.expanded || Expand(s))) return;
    ((void (*)(id, SEL))origEnter)(holder, cmd);
}
static void Exit(id holder, SEL cmd) {
    DYYYPanelGlass *s = ForHolder(holder);
    if (s && s.expanded && !s.busy) { Collapse(s); return; }
    ((void (*)(id, SEL))origExit)(holder, cmd);
}
static void Close(id holder, SEL cmd) {
    DYYYPanelGlass *s = ForHolder(holder);
    if (s && s.expanded && !s.busy) Collapse(s);
    ((void (*)(id, SEL))origClose)(holder, cmd);
}
static BOOL Install(Class cls, const char *key, const char *selector, const char *abi,
                    IMP replacement, IMP *original) {
    DYYYRuntimeHookRequest request = {key, cls, sel_registerName(selector), NO,
                                      replacement, &abi, 1, original};
    return cls && DYYYInstallRuntimeHook(request).status == DYYYRuntimeHookInstallStatusInstalled && *original;
}
// 仅 416027 已实测该 Swift 字段的编码为空串。缺失字段或非对象类型一律拒绝。
static BOOL EmptyLabelEncodingAllowed(const char *encoding, BOOL verifiedBuild) {
    return encoding && (encoding[0] ? encoding[0] == '@' : verifiedBuild);
}
static void InstallEmptyCell(const char *abi) {
    if (emptyReady) return;
    Class cls = NSClassFromString(@"AWECommentPanelListSwiftImpl.EmptyCell");
    if (!cls || ![cls isSubclassOfClass:UICollectionViewCell.class]) return;
    // 只接受 EmptyCell 自己声明的实测懒加载字段，不沿父类猜测同名存储。
    unsigned int count = 0;
    Ivar *ivars = class_copyIvarList(cls, &count);
    Ivar label = NULL;
    for (unsigned int index = 0; index < count; index++) {
        const char *name = ivar_getName(ivars[index]);
        if (name && !strcmp(name, "$__lazy_storage_$_emptyLabel")) { label = ivars[index]; break; }
    }
    free(ivars);
    const char *encoding = label ? ivar_getTypeEncoding(label) : NULL;
    NSBundle *app = NSBundle.mainBundle;
    BOOL verifiedBuild = [app.bundleIdentifier isEqualToString:@"com.ss.iphone.ugc.Aweme"] &&
        [[app objectForInfoDictionaryKey:@"CFBundleVersion"] isEqual:@"416027"];
    if (!EmptyLabelEncodingAllowed(encoding, verifiedBuild)) return;
    Method layout = class_getInstanceMethod(cls, @selector(layoutSubviews));
    Method reuse = class_getInstanceMethod(cls, @selector(prepareForReuse));
    const char *layoutType = layout ? method_getTypeEncoding(layout) : NULL;
    const char *reuseType = reuse ? method_getTypeEncoding(reuse) : NULL;
    if (!layoutType || !reuseType || strcmp(layoutType, abi) || strcmp(reuseType, abi) ||
        layout == class_getInstanceMethod(class_getSuperclass(cls), @selector(layoutSubviews))) return;
    emptyCellClass = cls; emptyLabelIvar = label;
    // 先装回收回调；Install 会把继承的 prepareForReuse 隔离添加到 EmptyCell。
    emptyReady = Install(cls, "comment.glass.empty.reuse", "prepareForReuse", abi,
                         (IMP)EmptyCellReuse, &origEmptyCellReuse) &&
                 Install(cls, "comment.glass.empty.layout", "layoutSubviews", abi,
                         (IMP)EmptyCellLayout, &origEmptyCellLayout);
}
void DYYYCommentGlassInstall(void) {
    pageClass = NSClassFromString(@"AWECommentSwiftImpl.CommentPageContext");
    innerClass = NSClassFromString(@"AWECommentPanelContainerSwiftImpl.CommentContainerInnerViewController");
    outerClass = NSClassFromString(@"AWECommentContainerViewController");
    listClass = NSClassFromString(@"AWECommentPanelListSwiftImpl.CommentViewController");
    cellClass = NSClassFromString(@"AWECommentPanelListSwiftImpl.CommentNewCell");
    magicClass = NSClassFromString(@"AWEListKitMagicCollectionView");
    nativeFullClass = NSClassFromString(@"AWECommentFullScreenContainerViewController");
    buttonsClass = NSClassFromString(@"AWECommentSwiftBizUI.CommentInteractionBaseButton");
    bodyClass = NSClassFromString(@"AWETabContainerSectionCell");
    sectionClass = NSClassFromString(@"AWETabContainerSectionController");
    holderClass = NSClassFromString(@"AWECommentPanelContainerSwiftImpl.CommentContainerInnerViewHolder");
    listHolderClass = NSClassFromString(@"AWECommentPanelListSwiftImpl.CommentViewHolder");
    const char *v16 = "v16@0:8", *v24 = "v24@0:8@16";
    const char *v32 = "v32@0:8@16@24", *v40 = "v40@0:8@16q24@32";
    // EmptyCell 钩子单独可选，不参与既有面板/普通评论功能的就绪判定。
    InstallEmptyCell(v16);
    BOOL innerReady =
        Install(innerClass, "comment.glass.inner.loaded", "viewDidLoad", v16, (IMP)InnerLoaded, &origInnerLoaded) &&
        Install(innerClass, "comment.glass.inner.layout", "viewDidLayoutSubviews", v16, (IMP)InnerLayout, &origInnerLayout) &&
        Install(innerClass, "comment.glass.inner.setup", "setupCollectionView:", v24, (IMP)InnerSetupCollection, &origInnerSetup) &&
        Install(innerClass, "comment.glass.inner.custom", "customLayoutCollectionView:", v24,
                (IMP)InnerCustomLayoutCollection, &origInnerCustom) &&
        Install(innerClass, "comment.glass.inner.section", "dataSourceDidCreateSectionController:forSectionViewModel:", v32,
                (IMP)InnerSectionCreated, &origInnerSectionCreated);
    BOOL sectionItem = Install(sectionClass, "comment.glass.section.item", "itemViewControllerForTabContentViewController:atIndex:",
                               "@32@0:8@16q24", (IMP)SectionItemController, &origSectionItemController);
    BOOL sectionCell = Install(sectionClass, "comment.glass.section.cell", "configCell:index:model:", v40,
                               (IMP)SectionConfigCell, &origSectionConfigCell);
    BOOL listSetup = Install(listClass, "comment.glass.list.setup", "setupCollectionView:", v24,
                             (IMP)ListSetupCollection, &origListSetup);
    BOOL listCustom = Install(listClass, "comment.glass.list.custom", "customLayoutCollectionView:", v24,
                              (IMP)ListCustomLayoutCollection, &origListCustomLayout);
    metadataReady = Install(cellClass, "comment.glass.cell.layout", "layoutSubviews", v16,
                            (IMP)CellLayout, &origCellLayout) &&
                    Install(cellClass, "comment.glass.cell.reuse", "prepareForReuse", v16,
                            (IMP)CellReuse, &origCellReuse);
    BOOL buttonReady = Install(buttonsClass, "comment.glass.button.layout", "layoutSubviews", v16,
                               (IMP)PanelButtonLayout, &origButtonLayout);
    expansionReady = innerReady && sectionItem && sectionCell && (listSetup || listCustom) && metadataReady &&
        listHolderClass && buttonReady && nativeFullClass && bodyClass && sectionClass &&
        Install(innerClass, "comment.glass.body.height", "heightForSectionController:", "d24@0:8@16",
                (IMP)SectionHeight, &origSectionHeight) &&
        Install(holderClass, "comment.glass.exit", "exitFullScreen", v16, (IMP)Exit, &origExit) &&
        Install(holderClass, "comment.glass.close", "closeBtnClicked", v16, (IMP)Close, &origClose) &&
        Install(holderClass, "comment.glass.enter", "enterFullScreen", v16, (IMP)Enter, &origEnter);
    if (innerReady && buttonReady && (listSetup || listCustom))
        DYYYCommentReplyGlassInstall();
}

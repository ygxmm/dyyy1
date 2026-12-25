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
#import <dlfcn.h>
#import <stdbool.h>
#import <math.h>
#import <stdlib.h>
#import <string.h>

// MARK: - 评论面板状态与回调绑定

// 只绑定由内部面板、分区和列表的指定回调传入的对象。
// tree walk, responder walk, child-controller search, or visible-cell scan.
static Class innerClass, outerClass, listClass, cellClass, emptyCellClass, magicClass;
static Class nativeFullClass, buttonsClass, bodyClass, sectionClass, holderClass, listHolderClass;
static Class pageClass;
static Class tapActionClass, tapGestureClass, tabContentListClass, adapterClass, itemContainerCellClass, tabControllerClass;
static Ivar holderMagnifyIvar, holderShrinkIvar;
static Ivar emptyLabelIvar;
static char pageLinkKey, registeredCellsKey;
static char stateKey, rootStateKey, listStateKey, sectionStateKey, listControllerStateKey, cellOwnerStateKey;
static IMP origInnerLoaded, origInnerLayout, origInnerSetup, origInnerCustom, origInnerSectionCreated;
static IMP origSectionItemController, origSectionHeight;
static IMP origListSetup, origListCustomLayout, origCellLayout, origCellReuse, origEmptyCellLayout, origEmptyCellReuse, origButtonLayout;
static IMP origClose, origTapAction;
static BOOL metadataReady, emptyReady, expansionReady;
// 列表可能在原生分区回调中同步初始化。先暂存列表，等回调返回后再核对所属控制器。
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
@property(nonatomic, weak) UICollectionViewCell *bodyCell, *expansionItemCell;
@property(nonatomic, weak) UIView *expansionListRoot, *expansionListHost;
@property(nonatomic, weak) UICollectionView *expansionTabs;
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
@property(nonatomic) CGRect folded, target, hostBounds, foldedRows;
@property(nonatomic) CGFloat foldedBody, targetBody;
@property(nonatomic) BOOL expanded, busy, dark, hasTabIndex;
@property(nonatomic, weak) UICollectionView *expansionList, *expansionShell;
@property(nonatomic, weak) UIViewController *expansionListController;
@property(nonatomic, weak) id expansionSectionController, expansionTabController, expansionPageContext;
@property(nonatomic, weak) UIWindow *expansionWindow;
@property(nonatomic) long long expansionTabIndex;
@property(nonatomic, weak) id heightHolder;
@property(nonatomic) DYYYListHeightChange heightChange;
@property(nonatomic) BOOL expansionActive, ownsButtons, endPending;
@property(nonatomic, weak) UIViewController *searchPage, *searchFeed;
@property(nonatomic, weak) UIView *searchBase, *searchHost, *searchTop, *searchHome, *searchCopy;
@property(nonatomic, weak) UIWindow *searchWindow;
@property(nonatomic, weak) UIGestureRecognizer *searchTap;
@property(nonatomic, weak) id searchContext, searchModel;
@property(nonatomic, copy) NSString *searchItem;
@property(nonatomic, strong) NSObject *searchLease;
@property(nonatomic) float alpha;
@end
@implementation DYYYPanelGlass
@end

// 页面复用两个控制器时可能不再查询标签页代理，因此保留弱关联。
// 面板关闭后不能再凭该关联修改界面。
@interface DYYYCommentPageLink : NSObject
@property(nonatomic, weak) DYYYPanelGlass *panel;
@property(nonatomic, weak) UIViewController *controller;
@property(nonatomic, weak) UICollectionView *list;
@end
@implementation DYYYCommentPageLink
@end

// MARK: - 面板挂载与作品身份校验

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

// MARK: - 背景记录与单元格恢复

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
// 空态标签直接挂在 EmptyCell 上，不在普通评论的 contentView 内。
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
        // 字段已换绑，不能把旧底色或不透明状态写回原标签。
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

// MARK: - 分区、页面与列表归属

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

// MARK: - 暂停、重新激活与解除绑定

// 同页重开可能不再触发文本回调。暂停时恢复界面，但保留可复用的标签登记。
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

// MARK: - 面板与选中列表的同步登记

static void CaptureSection(DYYYPanelGlass *s, id section) {
    if (!s || !sectionClass || ![section isKindOfClass:sectionClass]) return;
    if (s.sectionController != section) {
        if (s.sectionController && objc_getAssociatedObject(s.sectionController, &sectionStateKey) == s)
            objc_setAssociatedObject(s.sectionController, &sectionStateKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        DetachList(s);
        s.sectionController = section;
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
              (s.window && root.window && s.window != root.window))) {
        DYYYCommentGlassEnd(outer);
        if (State(outer)) return nil;
        s = nil;
    }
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
    // 预加载的相邻页不能借用当前选中项，也不能覆盖当前页的登记。
    DYYYPanelGlass *owner = link.panel ?: s;
    if (owner.hasTabIndex && owner.listController && owner.listController != controller &&
        SameSectionBinding(owner)) return;
    if (owner.expansionActive && owner.expansionPageContext == page &&
        (owner.expansionListController != controller || owner.expansionList != list)) return;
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
    if (s.hasTabIndex && (s.listController != controller || !SameSectionBinding(s))) return;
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

// MARK: - 空态、评论正文与毛玻璃效果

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

// MARK: - 原位展开前的选中页核验

static BOOL ExpansionBindingIsCurrent(DYYYPanelGlass *s);
BOOL DYYYCommentGlassOwnsExpansion(UIViewController *inner, UIViewController *outer) {
    if (!NSThread.isMainThread) return NO;
    DYYYPanelGlass *s = State(outer);
    return s.expanded && !s.endPending && s.inner == inner && Attached(s) && ExpansionBindingIsCurrent(s) &&
           s.heightHolder && ReadObject(s.listController, @selector(viewHolder)) == s.heightHolder && SameMedia(s) &&
           s.player.viewIfLoaded.window == s.window && SameRect(s.root.frame, s.target) &&
           DYYYGetBoolCached(@"DYYYEnableFullScreen") && DYYYGetBoolCached(@"DYYYEnableCommentBlur");
}
// 页面绑定只允许配色。点击展开时，还须从已绑定的列表核对面板、正文分区和选中页。
// 复用时标签页代理可能不再回调，只读已加载的控制器，不触发懒加载。
static id SectionForBody(UICollectionView *shell, UICollectionViewCell *body) {
    if (body.superview != shell || !shell) return nil;
    NSIndexPath *path = [shell indexPathForCell:body];
    id adapter = shell.dataSource;
    SEL selector = @selector(sectionControllerForSection:);
    if (!path || path.section == NSNotFound || ![adapter isKindOfClass:adapterClass]) return nil;
    Method method = class_getInstanceMethod(object_getClass(adapter), selector);
    const char *types = method ? method_getTypeEncoding(method) : NULL;
    if (!types || strcmp(types, "@24@0:8q16")) return nil;
    return ((id (*)(id, SEL, long long))objc_msgSend)(adapter, selector, (long long)path.section);
}
static BOOL SelectedListIsCurrent(DYYYPanelGlass *s) {
    id section = s.expansionSectionController;
    UIViewController *tab = s.expansionTabController;
    UICollectionView *tabs = s.expansionTabs;
    UICollectionViewCell *body = s.bodyCell, *cell = s.expansionItemCell;
    UIView *root = s.expansionListRoot;
    long long selected, current;
    if (!section || !tab || !tabs || !body || !cell || !root || !s.window ||
        (s.sectionController && s.sectionController != section) ||
        (s.hasTabIndex && (!SameSectionBinding(s) || s.tabController != tab || s.tabIndex != s.expansionTabIndex)) ||
        ReadObject(section, @selector(delegate)) != s.inner || ReadObject(section, @selector(dataSource)) != s.inner ||
        ReadObject(section, @selector(tabContentViewController)) != tab ||
        !ReadLongLong(section, @selector(selectedIndex), &selected) || selected != s.expansionTabIndex ||
        !ReadLongLong(tab, @selector(currentIndex), &current) || current != selected) return NO;
    // 旧分区仍在并不代表它还被选中，须再核对当前数据源和索引。
    NSIndexPath *path = [tabs indexPathForCell:cell];
    if (!path || path.item != selected || SectionForBody(s.expansionShell, body) != section) return NO;
    NSDictionary *items = ReadObject(tab, @selector(itemViewControllerDictionary));
    return [items isKindOfClass:NSDictionary.class] && [items objectForKey:@(selected)] == s.expansionListController &&
        s.expansionListController.viewIfLoaded == root && s.expansionList.superview == root &&
        root.superview == s.expansionListHost && s.expansionListHost == cell.contentView &&
        ReadObject(cell, @selector(itemView)) == root && cell.superview == tabs &&
        ReadObject(section, @selector(contentScrollView)) == tabs && tabs.superview == tab.viewIfLoaded &&
        ReadObject(body, @selector(tabContentView)) == tab.viewIfLoaded && tab.viewIfLoaded.superview == body.contentView &&
        body.superview == s.expansionShell && root.window == s.window && !cell.hidden && !tabs.hidden &&
        !body.hidden && !tab.viewIfLoaded.hidden && !s.expansionListHost.hidden;
}
static BOOL CaptureExpansionBinding(DYYYPanelGlass *s) {
    UIView *root = s.listController.viewIfLoaded;
    UIView *host = root.superview;
    UICollectionViewCell *cell = (id)host.superview;
    if (!root || !host || ![cell isKindOfClass:itemContainerCellClass] || cell.contentView != host ||
        ReadObject(cell, @selector(itemView)) != root || !CGAffineTransformIsIdentity(root.transform) ||
        !SameRect(root.frame, host.bounds)) return NO;
    UICollectionView *tabs = (id)cell.superview;
    if (![tabs isKindOfClass:tabContentListClass] || tabs.dragging || tabs.decelerating) return NO;
    UIView *tabView = tabs.superview;
    UICollectionViewCell *body = (id)tabView.superview.superview;
    if (![body isKindOfClass:bodyClass] || body.contentView != tabView.superview ||
        ReadObject(body, @selector(tabContentView)) != tabView || body.superview != s.shell) return NO;
    id section = SectionForBody(s.shell, body);
    if (![section isKindOfClass:sectionClass]) return NO;
    UIViewController *tab = ReadObject(section, @selector(tabContentViewController));
    NSIndexPath *path = [tabs indexPathForCell:cell];
    if (![tab isKindOfClass:tabControllerClass] || !path || path.item == NSNotFound ||
        !s.pageContext || !SamePageBinding(s, s.listController, s.list)) return NO;
    s.expansionWindow = s.window; s.expansionShell = s.shell;
    s.expansionList = s.list; s.expansionListController = s.listController;
    s.expansionSectionController = section; s.expansionTabController = tab;
    s.expansionPageContext = s.pageContext; s.expansionTabIndex = path.item;
    s.expansionListRoot = root; s.expansionListHost = host; s.expansionItemCell = cell;
    s.expansionTabs = tabs; s.bodyCell = body;
    s.expansionActive = YES;
    return SelectedListIsCurrent(s);
}
static void ClearExpansionBinding(DYYYPanelGlass *s) {
    s.expansionActive = NO; s.expansionWindow = nil; s.expansionShell = nil;
    s.expansionList = nil; s.expansionListController = nil;
    s.expansionSectionController = nil; s.expansionTabController = nil;
    s.expansionPageContext = nil; s.expansionTabIndex = 0;
    s.expansionListRoot = nil; s.expansionListHost = nil; s.expansionItemCell = nil;
    s.expansionTabs = nil; s.bodyCell = nil;
    s.magnify = nil; s.shrink = nil;
    s.player = nil; s.model = nil; s.item = nil;
}
static BOOL ExpansionBindingIsCurrent(DYYYPanelGlass *s) {
    if (!s.expansionActive || !s.expansionPageContext || !s.expansionWindow || !s.expansionShell ||
        !s.expansionList || !s.expansionListController) return NO;
    id currentInnerPage = CommentPage(s.inner);
    id currentListPage = CommentPage(s.expansionListController);
    id currentOuterPage = ReadObject(s.outer, @selector(currentPageContext));
    return s.expansionWindow == s.window && s.expansionShell == s.shell &&
        s.expansionList == s.list && s.expansionListController == s.listController &&
        s.expansionPageContext == s.pageContext && currentInnerPage == s.expansionPageContext &&
        currentListPage == s.expansionPageContext && currentOuterPage == s.expansionPageContext &&
        SelectedListIsCurrent(s);
}

// MARK: - 正文高度字段的版本与类型校验

// 这两个 Swift 高度字段缺少 Objective-C 类型编码，只在已验证的抖音 416027 中读写。
// 通过反射核对声明类中的字段名、可变性、CGFloat 类型和偏移，不能照搬实测偏移。
typedef struct {
    const char *name;
    void (*freeName)(const char *);
    bool isStrong, isVar;
} DYYYGlassFieldInfo;
typedef struct { const char *data; size_t size; } DYYYGlassTypeName;
typedef intptr_t (__attribute__((swiftcall)) *GlassFieldCount)(const void *);
typedef intptr_t (__attribute__((swiftcall)) *GlassFieldOffset)(const void *, intptr_t);
typedef const void *(__attribute__((swiftcall)) *GlassFieldType)(const void *, intptr_t, DYYYGlassFieldInfo *);
typedef DYYYGlassTypeName (*GlassTypeName)(const void *, bool);

static ptrdiff_t HeightOffset(Class cls, const char *key) {
    if (!cls || sizeof(CGFloat) != sizeof(double)) return 0;
    unsigned int count = 0;
    Ivar *fields = class_copyIvarList(cls, &count);
    Ivar field = NULL;
    for (unsigned int i = 0; i < count; i++) {
        const char *name = ivar_getName(fields[i]);
        if (name && !strcmp(name, key)) { field = fields[i]; break; }
    }
    free(fields);
    if (!field) return 0;
    const char *encoding = ivar_getTypeEncoding(field);
    ptrdiff_t offset = ivar_getOffset(field);
    if (!encoding || (*encoding && strcmp(encoding, @encode(CGFloat))) || offset <= 0 ||
        offset % _Alignof(CGFloat) || (size_t)offset < class_getInstanceSize(class_getSuperclass(cls)) ||
        (size_t)offset + sizeof(CGFloat) > class_getInstanceSize(cls)) return 0;

    GlassFieldCount fieldCount = (GlassFieldCount)dlsym(RTLD_DEFAULT, "swift_reflectionMirror_recursiveCount");
    GlassFieldOffset position = (GlassFieldOffset)dlsym(RTLD_DEFAULT, "swift_reflectionMirror_recursiveChildOffset");
    GlassFieldType metadata = (GlassFieldType)dlsym(RTLD_DEFAULT, "swift_reflectionMirror_recursiveChildMetadata");
    GlassTypeName typeName = (GlassTypeName)dlsym(RTLD_DEFAULT, "swift_getTypeName");
    if (!fieldCount || !position || !metadata || !typeName) return 0;
    const void *owner = (__bridge const void *)cls;
    intptr_t n = fieldCount(owner);
    if (n < 1 || n > 320) return 0;
    for (intptr_t i = 0; i < n; i++) {
        if (position(owner, i) != offset) continue;
        DYYYGlassFieldInfo info = {0};
        const void *type = metadata(owner, i, &info);
        BOOL match = type && info.isStrong && info.isVar && info.name && !strcmp(info.name, key);
        if (info.freeName) info.freeName(info.name);
        if (!match) return 0;
        DYYYGlassTypeName name = typeName(type, true);
        const char expected[] = "CoreGraphics.CGFloat";
        return name.data && name.size == sizeof(expected) - 1 && !memcmp(name.data, expected, name.size) ? offset : 0;
    }
    return 0;
}

static ptrdiff_t rootHeightOffset, rowsHeightOffset;
static BOOL HeightInputsAvailable(void) {
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        NSBundle *bundle = NSBundle.mainBundle;
        if (![bundle.bundleIdentifier isEqualToString:@"com.ss.iphone.ugc.Aweme"] ||
            ![[bundle objectForInfoDictionaryKey:@"CFBundleVersion"] isEqual:@"416027"]) return;
        rootHeightOffset = HeightOffset(listHolderClass, "viewHeight");
        rowsHeightOffset = HeightOffset(listClass, "collectionViewHeight");
    });
    return rootHeightOffset && rowsHeightOffset;
}

// MARK: - 列表根视图与正文高度的同步写入

static BOOL ReflowListIsCurrent(DYYYPanelGlass *s, UIViewController *controller,
                                UICollectionView *list, UIView *root, id holder) {
    return NSThread.isMainThread && controller && list && root && s.window && !s.endPending &&
        SameRect(s.host.bounds, s.hostBounds) &&
        ExpansionBindingIsCurrent(s) && Attached(s) && SameMedia(s) &&
        s.listController == controller && s.list == list &&
        controller.viewIfLoaded == root && root.window == s.window && list.window == s.window &&
        list.superview == root && !root.hidden && !list.hidden && OwnList(s, list) &&
        holder && ReadObject(controller, @selector(viewHolder)) == holder;
}

static BOOL NativeStateIsOff(id state, SEL sel) {
    Method method = state ? class_getInstanceMethod(object_getClass(state), sel) : NULL;
    const char *types = method ? method_getTypeEncoding(method) : NULL;
    return types && !strcmp(types, "B16@0:8") && !((BOOL (*)(id, SEL))objc_msgSend)(state, sel);
}

static DYYYListHeights ReadListHeights(id holder, id controller) {
    DYYYListHeights h;
    memcpy(&h.root, (const char *)(__bridge const void *)holder + rootHeightOffset, sizeof(h.root));
    memcpy(&h.rows, (const char *)(__bridge const void *)controller + rowsHeightOffset, sizeof(h.rows));
    return h;
}

// 同步写入期间强持有两个对象，两次写入之间不调用 UIKit，也不缓存字段地址。
static BOOL ChangeListHeights(id holder, id controller, DYYYListHeights from, DYYYListHeights to) {
    char *root = (char *)(__bridge void *)holder + rootHeightOffset;
    char *rows = (char *)(__bridge void *)controller + rowsHeightOffset;
    if (memcmp(root, &from.root, sizeof(from.root)) || memcmp(rows, &from.rows, sizeof(from.rows))) return NO;
    if (memcmp(root, &to.root, sizeof(to.root))) memcpy(root, &to.root, sizeof(to.root));
    if (memcmp(rows, &to.rows, sizeof(to.rows))) memcpy(rows, &to.rows, sizeof(to.rows));
    if (!memcmp(root, &to.root, sizeof(to.root)) && !memcmp(rows, &to.rows, sizeof(to.rows))) return YES;
    if (!memcmp(root, &to.root, sizeof(to.root))) memcpy(root, &from.root, sizeof(from.root));
    if (!memcmp(rows, &to.rows, sizeof(to.rows))) memcpy(rows, &from.rows, sizeof(from.rows));
    return NO;
}

static BOOL BeginListHeights(DYYYPanelGlass *s) {
    if (!NSThread.isMainThread || !s.busy || s.expanded || s.endPending || s.heightHolder ||
        !s.expansionActive || !HeightInputsAvailable()) return NO;
    UIViewController *controller = s.expansionListController;
    id holder = ReadObject(controller, @selector(viewHolder));
    UIView *root = s.expansionListRoot;
    UICollectionView *list = s.expansionList;
    id state = ReadObject(s.outer, @selector(state));
    if (![holder isKindOfClass:listHolderClass] || ![controller isKindOfClass:listClass] ||
        ReadObject(holder, @selector(view)) != root || !CGAffineTransformIsIdentity(root.transform) ||
        !NativeStateIsOff(state, @selector(isCommentVCFullScreen)) ||
        !NativeStateIsOff(state, @selector(isCommentPanelInputViewFullscreen)) ||
        UIApplication.sharedApplication.applicationState != UIApplicationStateActive ||
        list.dragging || list.decelerating || s.expansionTabs.dragging || s.expansionTabs.decelerating ||
        !ReflowListIsCurrent(s, controller, list, root, holder) || s.activeList != list ||
        s.player.viewIfLoaded.window != s.window ||
        !SameRect(root.frame, s.expansionListHost.bounds) || !SameRect(s.root.frame, s.folded) ||
        !SameRect([list convertRect:list.bounds toView:s.root], s.foldedRows) || s.endPending) return NO;
    DYYYListHeights native = ReadListHeights(holder, controller);
    DYYYListHeightChange change;
    if (!DYYYCommentGlassPlanHeights(native, s.foldedBody, s.targetBody, s.foldedRows.size.height, &change) ||
        !ChangeListHeights(holder, controller, change.before, change.applied)) return NO;
    s.heightChange = change;
    s.heightHolder = holder;
    return YES;
}

// MARK: - 高度恢复与分层重排

// 关闭面板或切到后台时，视图可能已离窗。恢复高度仍须核对原页面、模型、控制器和列表，
// 不能把旧高度写给新选中的页面。
static BOOL SameHeightPanel(DYYYPanelGlass *s) {
    id page = s.expansionPageContext;
    return page && s.pageContext == page && State(s.outer) == s && s.root &&
        s.inner.viewIfLoaded == s.root && ReadObject(s.outer, @selector(currentPageContext)) == page &&
        CommentPage(s.inner) == page && s.model && ReadObject(s.outer, @selector(model)) == s.model &&
        [s.item isEqual:ReadObject(s.model, @selector(itemID))] && s.expansionWindow &&
        (!s.root.window || s.root.window == s.expansionWindow);
}

// 两个高度都由插件写入且已恢复，才用原 holder 同步收起；不在回调后重新取值。
static id ReleaseListHeights(DYYYPanelGlass *s) {
    id holder = s.heightHolder;
    UIViewController *controller = s.expansionListController;
    UICollectionView *list = s.expansionList;
    UIView *root = s.expansionListRoot;
    DYYYListHeightChange change = s.heightChange;
    s.heightHolder = nil;
    s.heightChange = (DYYYListHeightChange){0};
    if (!holder || !controller || !root || !list || !SameHeightPanel(s) ||
        s.listController != controller || s.list != list || controller.viewIfLoaded != root ||
        list.superview != root || (list.window && list.window != s.expansionWindow) ||
        objc_getAssociatedObject(list, &listStateKey) != s ||
        objc_getAssociatedObject(controller, &listControllerStateKey) != s ||
        ReadObject(controller, @selector(viewHolder)) != holder || ReadObject(holder, @selector(view)) != root ||
        ReadObject(holder, @selector(pageContext)) != s.expansionPageContext) return nil;
    DYYYListHeights current = ReadListHeights(holder, controller);
    // 逐项恢复仍由插件控制的高度；原生改过任一项就不按旧快照重排。
    BOOL owned = current.root == change.applied.root && current.rows == change.applied.rows;
    if (!ChangeListHeights(holder, controller, current, DYYYCommentGlassReturnHeights(change, current))) return nil;
    return owned ? holder : nil;
}

// 每层布局都可能同步触发换页或解绑，继续重排前须再核对原列表。
static BOOL Reflow(DYYYPanelGlass *s, CGRect frame, id holder) {
    UIViewController *controller = s.listController;
    UICollectionView *list = s.list;
    UIView *listRoot = controller.viewIfLoaded;
    if (!ReflowListIsCurrent(s, controller, list, listRoot, holder)) return NO;
    s.root.frame = frame;
    if (!ReflowListIsCurrent(s, controller, list, listRoot, holder)) return NO;
    [s.root setNeedsLayout]; [s.root layoutIfNeeded];
    if (!ReflowListIsCurrent(s, controller, list, listRoot, holder)) return NO;
    [s.shell.collectionViewLayout invalidateLayout]; [s.shell layoutIfNeeded];
    if (!ReflowListIsCurrent(s, controller, list, listRoot, holder)) return NO;
    UICollectionView *tabs = s.expansionTabs;
    [tabs.collectionViewLayout invalidateLayout]; [tabs layoutIfNeeded];
    if (!ReflowListIsCurrent(s, controller, list, listRoot, holder)) return NO;
    [s.expansionItemCell setNeedsLayout]; [s.expansionItemCell layoutIfNeeded];
    if (!ReflowListIsCurrent(s, controller, list, listRoot, holder)) return NO;
    CGFloat target = s.expanded ? s.targetBody : s.foldedBody;
    CGFloat prior = s.expanded ? s.foldedBody : s.targetBody;
    if (!CGAffineTransformIsIdentity(listRoot.transform) ||
        fabs(s.bodyCell.bounds.size.height - target) > 1 ||
        fabs(s.expansionListHost.bounds.size.height - target) > 1) return NO;
    [listRoot setNeedsLayout]; [listRoot layoutIfNeeded];
    if (!ReflowListIsCurrent(s, controller, list, listRoot, holder)) return NO;
    // 原生通常已按新高度布局，只对仍停在原尺寸的部分补一次刷新。
    if (fabs(listRoot.frame.size.height - prior) <= 1) {
        Method update = [holder isKindOfClass:listHolderClass] && ReadObject(holder, @selector(view)) == listRoot
            ? class_getInstanceMethod(object_getClass(holder), @selector(updateLayout)) : NULL;
        const char *types = update ? method_getTypeEncoding(update) : NULL;
        if (!types || strcmp(types, "v16@0:8")) return NO;
        ((void (*)(id, SEL))objc_msgSend)(holder, @selector(updateLayout));
        if (!ReflowListIsCurrent(s, controller, list, listRoot, holder)) return NO;
    }
    if (!SameRect(listRoot.frame, s.expansionListHost.bounds)) return NO;
    CGFloat delta = s.targetBody - s.foldedBody;
    CGFloat previous = s.foldedRows.size.height + (s.expanded ? 0 : delta);
    if (fabs(list.bounds.size.height - previous) <= 1 && origListCustomLayout) {
        ((void (*)(id, SEL, id))objc_msgSend)(controller, @selector(customLayoutCollectionView:), list);
        if (!ReflowListIsCurrent(s, controller, list, listRoot, holder)) return NO;
    }
    [list.collectionViewLayout invalidateLayout];
    if (!ReflowListIsCurrent(s, controller, list, listRoot, holder)) return NO;
    [list setNeedsLayout]; [list layoutIfNeeded];
    return ReflowListIsCurrent(s, controller, list, listRoot, holder) && SameRect(s.root.frame, frame) &&
        SameRect(listRoot.frame, s.expansionListHost.bounds);
}
static BOOL SamePanel(DYYYPanelGlass *s) {
    return s.expansionWindow && s.expansionWindow == s.window && s.root.window == s.window &&
        s.expansionShell && s.expansionShell == s.shell && s.shell.superview == s.root &&
        s.inner.viewIfLoaded == s.root && s.root.superview == s.host && s.host == s.outer.viewIfLoaded &&
        State(s.outer) == s && s.expansionPageContext && s.expansionPageContext == s.pageContext &&
        CommentPage(s.inner) == s.expansionPageContext &&
        ReadObject(s.outer, @selector(currentPageContext)) == s.expansionPageContext && SameMedia(s);
}

// MARK: - 搜索入口副本的识别与恢复

static char searchLeaseKey;

// 信息流顶栏已隐藏。原搜索入口只作参照，显隐操作只针对核实过的副本。
static UIView *SearchReference(UIViewController *page, UIViewController **feedOut, UIView **topOut) {
    if (![page isKindOfClass:NSClassFromString(@"AWEFeedRootViewController")]) return nil;
    UIViewController *feed = ReadObject(page, sel_registerName("contentViewController"));
    if (![feed isKindOfClass:NSClassFromString(@"AWEFeedContainerViewController")]) return nil;
    UIView *top = ReadObject(feed, sel_registerName("topBarContainer"));
    if (!top || object_getClass(top) != NSClassFromString(@"AWEFeedTopBarContainer")) return nil;
    UIView *home = ReadObject(top, sel_registerName("discoverEntranceView"));
    if (!home || object_getClass(home) != NSClassFromString(@"AWEHPDiscoverFeedEntranceView")) return nil;
    *feedOut = feed; *topOut = top;
    return home;
}

static BOOL SearchIdentity(DYYYPanelGlass *s, UIView *copy, BOOL returning) {
    UIViewController *page = s.searchPage, *feed = nil;
    UIView *base = s.searchBase, *top = nil, *home = SearchReference(page, &feed, &top);
    UIWindow *w = s.searchWindow;
    UIGestureRecognizer *tap = s.searchTap;
    if (!home || home != s.searchHome || top != s.searchTop || feed != s.searchFeed ||
        !base || base != page.viewIfLoaded || !s.searchHost || s.searchHost != s.host ||
        s.host != s.outer.viewIfLoaded || s.host.superview != base || s.outer.parentViewController != page ||
        State(s.outer) != s || !s.searchContext || s.searchContext != s.expansionPageContext ||
        s.searchContext != s.pageContext || ReadObject(s.outer, @selector(currentPageContext)) != s.searchContext ||
        !s.searchModel || s.searchModel != s.model || ReadObject(s.outer, @selector(model)) != s.searchModel ||
        ![s.searchItem isEqual:ReadObject(s.searchModel, @selector(itemID))] ||
        !copy || object_getClass(copy) != UIView.class || copy == home || copy == s.host ||
        copy.superview != base || !tap || tap.view != copy || copy.gestureRecognizers.count != 1 ||
        copy.gestureRecognizers.firstObject != tap || !home.accessibilityLabel.length ||
        ![home.accessibilityLabel isEqualToString:copy.accessibilityLabel] ||
        !w || w != s.expansionWindow || (base.window && base.window != w) ||
        (home.window && home.window != w) || (copy.window && copy.window != w)) return NO;
    // 离窗或列表解绑时仍需恢复原副本；重排后不能重新做命中测试并改写另一视图。
    if (returning) return YES;
    return w == s.window && base.window == w && top.window == w && home.window == w && copy.window == w &&
        top.hidden && !home.hidden && !copy.hidden && copy.userInteractionEnabled && tap.enabled && !tap.delegate &&
        SameRect([home convertRect:home.bounds toView:w], [copy convertRect:copy.bounds toView:w]) &&
        SamePanel(s) && ExpansionBindingIsCurrent(s);
}

static void ReleaseSearchCopy(DYYYPanelGlass *s) {
    if (!NSThread.isMainThread || !s) return;
    UIView *copy = s.searchCopy;
    NSObject *lease = s.searchLease;
    BOOL restore = NO;
    @try {
        restore = lease && copy && copy.hidden && SearchIdentity(s, copy, YES);
    } @catch (NSException *exception) { restore = NO; }
    s.searchLease = nil; s.searchCopy = nil; s.searchTap = nil;
    s.searchPage = nil; s.searchFeed = nil; s.searchBase = nil; s.searchHost = nil;
    s.searchTop = nil; s.searchHome = nil; s.searchWindow = nil;
    s.searchContext = nil; s.searchModel = nil; s.searchItem = nil;
    if (!lease || !copy || objc_getAssociatedObject(copy, &searchLeaseKey) != lease) return;
    objc_setAssociatedObject(copy, &searchLeaseKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    if (restore && copy.hidden) copy.hidden = NO;
}

static void CaptureSearchCopy(DYYYPanelGlass *s) {
    if (!NSThread.isMainThread || !s || s.searchLease || s.searchCopy) return;
    @try {
        if (!SamePanel(s) || !ExpansionBindingIsCurrent(s)) return;
        UIViewController *page = s.outer.parentViewController, *feed = nil;
        UIView *base = s.host.superview, *top = nil, *home = SearchReference(page, &feed, &top);
        UIWindow *w = s.window;
        if (!home || !w || base != page.viewIfLoaded || base.window != w || !top.hidden ||
            home.window != w || home.hidden || top.window != w) return;
        CGRect ref = [home convertRect:home.bounds toView:w];
        if (CGRectIsEmpty(ref) || !CGRectContainsRect(w.bounds, ref)) return;
        CGPoint center = CGPointMake(CGRectGetMidX(ref), CGRectGetMidY(ref));
        UIView *copy = [w hitTest:center withEvent:nil];
        if (object_getClass(copy) != UIView.class || copy == home || copy == s.host ||
            copy.superview != base || copy.hidden || copy.window != w) return;
        UIGestureRecognizer *tap = copy.gestureRecognizers.firstObject;
        if (!tap || object_getClass(tap) != NSClassFromString(@"AWEAlphaTapGesture")) return;
        s.searchPage = page; s.searchFeed = feed; s.searchBase = base; s.searchHost = s.host;
        s.searchTop = top; s.searchHome = home; s.searchWindow = w;
        s.searchContext = s.expansionPageContext; s.searchModel = s.model; s.searchItem = s.item;
        s.searchTap = tap; s.searchCopy = copy;
        if (!SearchIdentity(s, copy, NO)) ReleaseSearchCopy(s);
    } @catch (NSException *exception) { ReleaseSearchCopy(s); }
}

static void HideSearchCopy(DYYYPanelGlass *s) {
    if (!NSThread.isMainThread || !s.expanded || !s.ownsButtons || s.searchLease) return;
    UIView *copy = s.searchCopy;
    @try {
        if (!copy || !SearchIdentity(s, copy, NO) || copy.hidden) return;
        s.searchLease = [NSObject new];
        objc_setAssociatedObject(copy, &searchLeaseKey, s.searchLease, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        copy.hidden = YES;
        if (!copy.hidden) ReleaseSearchCopy(s);
    } @catch (NSException *exception) { ReleaseSearchCopy(s); }
}

// MARK: - 展开状态校验与顶边回弹修正

static DYYYCommentGlassPanelFrameAction PanelPosition(DYYYPanelGlass *s) {
    CGRect frame = s.root.frame, folded = s.folded, target = s.target;
    return DYYYCommentGlassPanelFrame(frame.origin.x, frame.origin.y, frame.size.width, frame.size.height,
        folded.origin.x, folded.origin.y, target.origin.x, target.origin.y, target.size.width, target.size.height);
}

static BOOL CanMoveInlinePanel(DYYYPanelGlass *s) {
    id state = ReadObject(s.outer, @selector(state));
    return !s.endPending && SamePanel(s) && Attached(s) && s.host.window == s.window &&
        CGRectEqualToRect(s.host.bounds, s.hostBounds) && CGAffineTransformIsIdentity(s.host.transform) &&
        CGAffineTransformIsIdentity(s.root.transform) && !s.outer.navigationController.transitionCoordinator &&
        !s.outer.presentedViewController && NativeStateIsOff(state, @selector(isCommentVCFullScreen)) &&
        NativeStateIsOff(state, @selector(isCommentPanelInputViewFullscreen));
}

static BOOL OwnsExpandedButtons(DYYYPanelGlass *s) {
    id buttons = ReadObject(s.inner, @selector(viewHolder));
    return s.ownsButtons && SameHeightPanel(s) && [buttons isKindOfClass:holderClass] &&
        object_getIvar(buttons, holderMagnifyIvar) == s.magnify &&
        object_getIvar(buttons, holderShrinkIvar) == s.shrink && s.magnify.superview == s.root &&
        s.shrink.superview == s.root && s.magnify.hidden && !s.shrink.hidden;
}

static BOOL InlineRowsMatch(DYYYPanelGlass *s) {
    CGRect rows = [s.list convertRect:s.list.bounds toView:s.root];
    return fabs(s.bodyCell.bounds.size.height - s.targetBody) <= 1 &&
        fabs(rows.origin.x - s.foldedRows.origin.x) <= 1 && fabs(rows.size.width - s.foldedRows.size.width) <= 1 &&
        DYYYCommentGlassRowsFit(s.foldedBody, s.targetBody, s.foldedRows.size.height, rows.size.height,
                                 s.folded.size.height - CGRectGetMaxY(s.foldedRows),
                                 s.target.size.height - CGRectGetMaxY(rows));
}

// 仅当正文保持展开尺寸、原生只移回根视图顶边时才修正。允许正文滚动，不允许标签页切换。
static BOOL CanRestoreTop(DYYYPanelGlass *s) {
    if (!s.expanded || !CanMoveInlinePanel(s) || !OwnsExpandedButtons(s) ||
        !DYYYGetBoolCached(@"DYYYEnableFullScreen") || !DYYYGetBoolCached(@"DYYYEnableCommentBlur") ||
        UIApplication.sharedApplication.applicationState != UIApplicationStateActive ||
        s.player.viewIfLoaded.window != s.window || CGRectIsEmpty(s.player.viewIfLoaded.bounds) ||
        s.effect.superview != s.root || s.activeList != s.list || s.expansionTabs.dragging ||
        s.expansionTabs.decelerating || !CGAffineTransformIsIdentity(s.expansionListRoot.transform) ||
        !SameRect(s.shell.frame, s.root.bounds) || !SameRect(s.expansionListRoot.frame, s.expansionListHost.bounds) ||
        !InlineRowsMatch(s)) return NO;
    id holder = s.heightHolder;
    UIViewController *controller = s.expansionListController;
    if (!holder || !ReflowListIsCurrent(s, controller, s.expansionList, s.expansionListRoot, holder) ||
        ReadObject(holder, @selector(view)) != s.expansionListRoot ||
        ReadObject(holder, @selector(pageContext)) != s.expansionPageContext || s.endPending) return NO;
    DYYYListHeights current = ReadListHeights(holder, controller), applied = s.heightChange.applied;
    return current.root == applied.root && current.rows == applied.rows &&
        fabs(s.expansionListRoot.frame.size.height - applied.root) <= 1 &&
        fabs(s.list.bounds.size.height - applied.rows) <= 1;
}

static BOOL MaintainExpansion(DYYYPanelGlass *s) {
    DYYYCommentGlassPanelFrameAction position = PanelPosition(s);
    if (position == DYYYGlassPanelFrameTarget)
        return SameRect(s.host.bounds, s.hostBounds) && DYYYCommentGlassOwnsExpansion(s.inner, s.outer);
    if (position != DYYYGlassPanelFrameFoldedTop) return NO;
    // 只改顶边，不重新展开或打断列表拖动。写入可能同步触发布局，返回后再核对绑定和位置。
    s.busy = YES;
    BOOL restored = NO;
    if (CanRestoreTop(s) && PanelPosition(s) == DYYYGlassPanelFrameFoldedTop) {
        s.root.frame = s.target;
        restored = CanRestoreTop(s) && PanelPosition(s) == DYYYGlassPanelFrameTarget &&
            DYYYCommentGlassOwnsExpansion(s.inner, s.outer);
    }
    s.busy = NO;
    return restored;
}

// MARK: - 原位收起、展开与失败回退

static BOOL Collapse(DYYYPanelGlass *s) {
    if (!s || !s.expanded) return NO;
    BOOL busy = s.busy, restored = NO;
    s.busy = YES;
    ReleaseSearchCopy(s);
    id returnedHolder = ReleaseListHeights(s);
    s.expanded = NO;
    if (CanMoveInlinePanel(s)) {
        DYYYCommentGlassPanelFrameAction position = PanelPosition(s);
        if (returnedHolder && (position == DYYYGlassPanelFrameTarget || position == DYYYGlassPanelFrameFoldedTop)) {
            restored = Reflow(s, s.folded, returnedHolder) && SamePanel(s) &&
                SameRect([s.list convertRect:s.list.bounds toView:s.root], s.foldedRows);
        }
        // 列表解绑后只恢复与本次展开目标完全一致的外框。回弹、原生转场或换页时不补写。
        if (!restored && position == DYYYGlassPanelFrameTarget && (returnedHolder || OwnsExpandedButtons(s)) &&
            CanMoveInlinePanel(s) && PanelPosition(s) == DYYYGlassPanelFrameTarget) {
            s.root.frame = s.folded; [s.root setNeedsLayout];
        }
    }
    if (OwnsExpandedButtons(s)) {
        s.magnify.hidden = NO; s.shrink.hidden = YES;
        restored = restored && !s.magnify.hidden && s.shrink.hidden && SameRect(s.root.frame, s.folded);
    } else restored = NO;
    s.ownsButtons = NO;
    ClearExpansionBinding(s);
    s.busy = busy;
    if (!busy && s.endPending) DYYYCommentGlassEnd(s.outer);
    return restored;
}
static BOOL Expand(DYYYPanelGlass *s) {
    if (!expansionReady || !Attached(s) || s.busy || s.expanded || !s.effect || s.effect.superview != s.root ||
        !DYYYGetBool(@"DYYYEnableFullScreen") || !DYYYGetBool(@"DYYYEnableCommentBlur") ||
        !OwnList(s, s.list) || s.activeList != s.list || s.host.window != s.window ||
        !CGAffineTransformIsIdentity(s.root.transform) || !CGAffineTransformIsIdentity(s.host.transform)) return NO;
    UIViewController *player = ReadObject(s.outer, @selector(videoPlayer));
    id model = ReadObject(s.outer, @selector(model));
    NSString *item = ReadObject(model, @selector(itemID));
    if (![player isKindOfClass:UIViewController.class] || player.viewIfLoaded.window != s.window ||
        ![item isKindOfClass:NSString.class] || !item.length || ReadObject(player, @selector(model)) != model ||
        s.outer.navigationController.transitionCoordinator || s.outer.presentedViewController) return NO;
    UIButton *grow = s.magnify, *shrink = s.shrink;
    if (!grow || !shrink || grow.superview != s.root || shrink.superview != s.root ||
        ![grow.accessibilityIdentifier isEqualToString:@"CommentPanelMagnifyButton"] ||
        ![shrink.accessibilityIdentifier isEqualToString:@"CommentPanelShrinkButton"] ||
        !shrink.enabled || !shrink.userInteractionEnabled || grow.hidden || !shrink.hidden ||
        !SameRect(grow.frame, shrink.frame)) return NO;
    CGRect original = s.root.frame, host = s.host.bounds;
    CGFloat top = [s.host convertPoint:CGPointMake(0, s.window.safeAreaInsets.top) fromView:s.window].y;
    CGFloat delta = CGRectGetMinY(original) - top;
    if (!isfinite(delta) || top < 0 || delta <= 1 || CGRectGetWidth(host) >= CGRectGetHeight(host) ||
        fabs(CGRectGetMaxY(original)-CGRectGetMaxY(host)) > 1 ||
        fabs(CGRectGetWidth(original)-CGRectGetWidth(host)) > 1 || !SameRect(s.shell.frame, s.root.bounds)) return NO;
    if (!CaptureExpansionBinding(s)) { ClearExpansionBinding(s); return NO; }
    CGFloat bodyHeight = s.bodyCell.bounds.size.height;
    s.foldedRows = [s.list convertRect:s.list.bounds toView:s.root];
    if (!isfinite(bodyHeight) || bodyHeight <= 0 || CGRectIsEmpty(s.foldedRows) ||
        fabs(s.expansionListRoot.frame.size.height - bodyHeight) > 1) {
        ClearExpansionBinding(s); return NO;
    }
    s.folded = original; s.hostBounds = host;
    s.target = CGRectMake(original.origin.x, top, original.size.width, original.size.height + delta);
    s.foldedBody = bodyHeight; s.targetBody = bodyHeight + delta;
    s.player = player; s.model = model; s.item = item;
    s.busy = YES;
    CaptureSearchCopy(s);
    if (!BeginListHeights(s)) {
        ReleaseSearchCopy(s);
        ClearExpansionBinding(s);
        s.busy = NO;
        if (s.endPending) DYYYCommentGlassEnd(s.outer);
        return NO;
    }
    s.expanded = YES;
    BOOL laidOut = Reflow(s, s.target, s.heightHolder);
    if (!laidOut || !DYYYCommentGlassOwnsExpansion(s.inner, s.outer) || !OwnList(s, s.list) ||
        !SamePanel(s) || !SameRect(s.host.bounds, s.hostBounds) || !InlineRowsMatch(s) ||
        grow.superview != s.root || shrink.superview != s.root || grow.hidden || !shrink.hidden) {
        s.busy = NO;
        Collapse(s);
        return NO;
    }
    grow.hidden = YES; shrink.hidden = NO; s.ownsButtons = YES;
    HideSearchCopy(s);
    s.busy = NO;
    if (s.endPending) { DYYYCommentGlassEnd(s.outer); return NO; }
    return YES;
}

// MARK: - 面板关闭、布局刷新与列表配色

void DYYYCommentGlassEnd(UIViewController *outer) {
    if (!NSThread.isMainThread) return;
    DYYYPanelGlass *s = State(outer);
    if (!s) return;
    if (s.busy) { if (s.expansionActive) s.endPending = YES; return; }
    s.endPending = NO;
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
    if (s.expanded && !MaintainExpansion(s)) {
        if (s.endPending) { DYYYCommentGlassEnd(outer); return; }
        Collapse(s);
    }
    if (State(outer) != s || !s.root.window || s.root.hidden || CGRectIsEmpty(s.root.bounds) ||
        !s.shell || s.shell.superview != s.root) return;
    s.window = s.root.window;
    s.busy = YES;
    ClearPlate(s, s.root);
    float alpha = DYYYGetFloat(@"DYYYCommentBlurTransparent");
    if (!isfinite(alpha) || alpha <= 0 || alpha > 1) alpha = .9f;
    EnsurePanelEffect(s, alpha, [DYYYUtils isDarkMode]);
    ClearPlate(s, s.shell);
    BindPanelPage(s);
    // 若列表先于毛玻璃激活，这里只补处理本面板登记的空态单元格。
    UICollectionViewCell *pending = s.pendingEmptyCell;
    s.pendingEmptyCell = nil;
    if (pending && pending.superview == s.list && pending.window == s.window) ApplyCell(s, pending);
    s.busy = NO;
    if (s.endPending) DYYYCommentGlassEnd(outer);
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
    // 页面绑定只允许配色。调用方调整列表尺寸前还须核对分区。
    // 原位收放时由正文控制器处理高度，不能再铺满父视图或设置固定的 166 点底部留白。
    if (s.expansionActive) return NO;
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

// MARK: - 原生布局回调与单元格复用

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
static double SectionHeight(UIViewController *inner, SEL cmd, id section) {
    double native = ((double (*)(id, SEL, id))origSectionHeight)(inner, cmd, section);
    if (!NSThread.isMainThread) return native;
    DYYYPanelGlass *s = State(inner.parentViewController);
    if (!s.expanded || s.inner != inner || section != s.expansionSectionController ||
        !ExpansionBindingIsCurrent(s) || !SameMedia(s) || !Attached(s)) return native;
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
}

// MARK: - 原生按钮点击与面板关闭

static DYYYPanelGlass *ForHolder(id holder) {
    if (!NSThread.isMainThread || !expansionReady || !holderClass || ![holder isKindOfClass:holderClass]) return nil;
    UIView *root = ReadObject(holder, @selector(view));
    DYYYPanelGlass *s = root ? objc_getAssociatedObject(root, &rootStateKey) : nil;
    return s && s.root == root && s.inner.viewIfLoaded == root ? s : nil;
}
static BOOL HandlePanelTap(id action, UITapGestureRecognizer *gesture) {
    // 抖音 416027 的展开和收起按钮由手势代理执行闭包，不经过 holder 的进出全屏方法。
    if (!expansionReady || !NSThread.isMainThread || object_getClass(action) != tapActionClass ||
        object_getClass(gesture) != tapGestureClass || gesture.delegate != action ||
        gesture.state != UIGestureRecognizerStateRecognized) return NO;
    UIView *button = gesture.view;
    if (object_getClass(button) != buttonsClass || button.hidden) return NO;
    UIView *root = button.superview;
    DYYYPanelGlass *s = root ? objc_getAssociatedObject(root, &rootStateKey) : nil;
    if (!s || s.root != root || s.busy) return NO;
    id holder = ReadObject(s.inner, @selector(viewHolder));
    if (ForHolder(holder) != s) return NO;
    UIButton *grow = object_getIvar(holder, holderMagnifyIvar);
    UIButton *shrink = object_getIvar(holder, holderShrinkIvar);
    if (object_getClass(grow) != buttonsClass || object_getClass(shrink) != buttonsClass ||
        grow == shrink || grow.superview != root || shrink.superview != root) return NO;
    if (s.expanded) {
        if (button != shrink || shrink != s.shrink || grow != s.magnify) return NO;
        return Collapse(s);
    }
    if (button != grow || !shrink.hidden) return NO;
    s.magnify = grow; s.shrink = shrink;
    if (Expand(s)) return YES;
    s.magnify = nil; s.shrink = nil;
    return NO;
}
static void PanelTap(id action, SEL cmd, UITapGestureRecognizer *gesture) {
    if (HandlePanelTap(action, gesture)) return;
    ((void (*)(id, SEL, id))origTapAction)(action, cmd, gesture);
}
static void Close(id holder, SEL cmd) {
    DYYYPanelGlass *s = ForHolder(holder);
    if (s && s.expanded && !s.busy) Collapse(s);
    ((void (*)(id, SEL))origClose)(holder, cmd);
}

// MARK: - 字段校验与回调安装

static BOOL Install(Class cls, const char *key, const char *selector, const char *abi,
                    IMP replacement, IMP *original) {
    DYYYRuntimeHookRequest request = {key, cls, sel_registerName(selector), NO,
                                      replacement, &abi, 1, original};
    return cls && DYYYInstallRuntimeHook(request).status == DYYYRuntimeHookInstallStatusInstalled && *original;
}
// 仅在抖音 416027 实测该 Swift 字段的编码为空串。字段缺失、编码缺失或类型非对象时均拒绝。
static BOOL EmptyLabelEncodingAllowed(const char *encoding, BOOL verifiedBuild) {
    return encoding && (encoding[0] ? encoding[0] == '@' : verifiedBuild);
}
static void InstallEmptyCell(const char *abi) {
    if (emptyReady) return;
    Class cls = NSClassFromString(@"AWECommentPanelListSwiftImpl.EmptyCell");
    if (!cls || ![cls isSubclassOfClass:UICollectionViewCell.class]) return;
    // 只读取 EmptyCell 自己声明的懒加载字段，不沿父类查找同名字段。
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
    // 先安装复用回调；继承的 prepareForReuse 只在 EmptyCell 上单独替换。
    emptyReady = Install(cls, "comment.glass.empty.reuse", "prepareForReuse", abi,
                         (IMP)EmptyCellReuse, &origEmptyCellReuse) &&
                 Install(cls, "comment.glass.empty.layout", "layoutSubviews", abi,
                         (IMP)EmptyCellLayout, &origEmptyCellLayout);
}
// 只从已核实的两个字段识别按钮，不按文案、位置或布局顺序猜测。
static BOOL ResolvePanelControls(void) {
    if (!holderClass || ![buttonsClass isSubclassOfClass:UIButton.class] ||
        ![tapGestureClass isSubclassOfClass:UITapGestureRecognizer.class]) return NO;
    NSBundle *app = NSBundle.mainBundle;
    BOOL known = [app.bundleIdentifier isEqualToString:@"com.ss.iphone.ugc.Aweme"] &&
        [[app objectForInfoDictionaryKey:@"CFBundleVersion"] isEqual:@"416027"];
    unsigned int count = 0;
    Ivar *fields = class_copyIvarList(holderClass, &count);
    Ivar grow = NULL, shrink = NULL;
    for (unsigned int i = 0; i < count; ++i) {
        const char *name = ivar_getName(fields[i]);
        if (!name || (strcmp(name, "fullScreenBtn") && strcmp(name, "fullScreenLeaveBtn"))) continue;
        const char *types = ivar_getTypeEncoding(fields[i]);
        if (!types || (types[0] ? types[0] != '@' : !known)) continue;
        if (!strcmp(name, "fullScreenBtn")) grow = fields[i]; else shrink = fields[i];
    }
    free(fields);
    if (!grow || !shrink) return NO;
    holderMagnifyIvar = grow; holderShrinkIvar = shrink;
    return YES;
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
    tapActionClass = NSClassFromString(@"AWECommentSwiftBizUI.CommentInteractionBaseViewTapGestureAction");
    tapGestureClass = NSClassFromString(@"AWECommentSwiftBizUI.CommentInteractionBaseViewTapGesture");
    tabContentListClass = NSClassFromString(@"AWEListKitTabContentCollectionView");
    itemContainerCellClass = NSClassFromString(@"AWETabContentItemContainerCell");
    tabControllerClass = NSClassFromString(@"AWETabContentViewController");
    adapterClass = NSClassFromString(@"IGListAdapter");
    const char *v32 = "v32@0:8@16@24";
    // 空态处理可选，安装失败不影响面板和普通评论。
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
    expansionReady = innerReady && sectionItem && listCustom && metadataReady &&
        listHolderClass && buttonReady && nativeFullClass && bodyClass && sectionClass &&
        tabControllerClass && tabContentListClass && itemContainerCellClass && adapterClass &&
        tapActionClass && ResolvePanelControls() &&
        Install(innerClass, "comment.glass.body.height", "heightForSectionController:", "d24@0:8@16",
                (IMP)SectionHeight, &origSectionHeight) &&
        Install(holderClass, "comment.glass.close", "closeBtnClicked", v16, (IMP)Close, &origClose) &&
        Install(tapActionClass, "comment.glass.tap", "tapActionWithGes:", v24, (IMP)PanelTap, &origTapAction);
    if (innerReady && buttonReady && (listSetup || listCustom))
        DYYYCommentReplyGlassInstall();
}

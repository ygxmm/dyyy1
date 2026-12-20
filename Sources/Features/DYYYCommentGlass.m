#import "DYYYCommentGlass.h"
#import "DYYYCommentGlassPolicy.h"
#import "DYYYCommentMetadataGlass.h"
#import "DYYYFullscreenCoordinator.h"
#import "DYYYRuntimeHookInstaller.h"
#import "DYYYUtils.h"
#import "AwemeHeaders.h"
#import <objc/message.h>

// 41.6: the inner panel owns the blur. A scrollable child and the nested
// CommentViewController list cover it. Neither the player nor the tab host
// is a background surface owned by this feature.
static Class innerClass, outerClass, listClass, magicClass, bodyClass, cellClass;
static Class nativeFullClass, buttonsClass, tabListClass;
static char stateKey;
static IMP origLayout, origReuse, origEnter, origExit, origClose, origHeight;
static BOOL metadataReady, expansionReady;

@interface DYYYPanelGlass : NSObject
@property(nonatomic, weak) UIViewController *outer, *inner;
@property(nonatomic, weak) UIView *root, *host;
@property(nonatomic, weak) UIWindow *window;
@property(nonatomic, weak) UICollectionView *shell, *list;
@property(nonatomic, weak) UIVisualEffectView *effect;
@property(nonatomic, strong) NSMapTable<UIView *, UIColor *> *colors;
@property(nonatomic, strong) NSHashTable<UICollectionViewCell *> *cells;
@property(nonatomic, weak) id model;
@property(nonatomic, copy) NSString *item;
@property(nonatomic, weak) UIViewController *player;
@property(nonatomic, weak) UIButton *magnify, *shrink;
@property(nonatomic) CGRect folded, target, hostBounds;
@property(nonatomic) CGFloat foldedBody, targetBody;
@property(nonatomic) BOOL expanded, busy, dark;
@property(nonatomic) float alpha;
@end
@implementation DYYYPanelGlass
@end

static id ReadObject(id obj, SEL sel) {
    if (!obj) return nil;
    Method m = class_getInstanceMethod(object_getClass(obj), sel);
    const char *types = m ? method_getTypeEncoding(m) : NULL;
    if (!types || strcmp(types, "@16@0:8")) return nil;
    return ((id (*)(id, SEL))objc_msgSend)(obj, sel);
}
static UIViewController *Owner(UIResponder *obj, Class cls) {
    if (!cls) return nil;
    for (int n = 0; obj && n < 32; ++n, obj = obj.nextResponder)
        if ([obj isKindOfClass:cls]) return (UIViewController *)obj;
    return nil;
}
static DYYYPanelGlass *State(UIViewController *outer) {
    return outer ? objc_getAssociatedObject(outer, &stateKey) : nil;
}
static BOOL Attached(DYYYPanelGlass *s) {
    return s.window && s.root && s.host && s.root.window == s.window &&
           s.root == s.inner.viewIfLoaded && s.inner.parentViewController == s.outer &&
           s.root.superview == s.host && s.outer.viewIfLoaded == s.host &&
           s.shell && s.shell.superview == s.root && !s.root.hidden && !s.shell.hidden &&
           ![s.outer.parentViewController isKindOfClass:nativeFullClass];
}
static BOOL Clear(UIColor *c) { return c && CGColorGetAlpha(c.CGColor) == 0; }
static UIColor *PanelColor(DYYYPanelGlass *s) {
    UIColor *base = [s.colors objectForKey:s.root] ?: [s.colors objectForKey:s.shell];
    return base ?: (s.list ? [s.colors objectForKey:s.list] : nil);
}
static void ClearPlate(DYYYPanelGlass *s, UIView *v) {
    UIColor *native = v.backgroundColor;
    if (!native || Clear(native)) return;
    [s.colors setObject:native forKey:v];
    v.backgroundColor = UIColor.clearColor;
}
static void ReturnPlate(DYYYPanelGlass *s, UIView *v) {
    if (!v) return;
    UIColor *color = [s.colors objectForKey:v];
    [s.colors removeObjectForKey:v];
    if (color && Clear(v.backgroundColor)) v.backgroundColor = color;
}
static void ReleaseCells(DYYYPanelGlass *s) {
    for (UICollectionViewCell *c in s.cells.allObjects) {
        if (s.list && [c isDescendantOfView:s.list]) DYYYCommentMetadataRelease(c);
    }
    [s.cells removeAllObjects];
}
static BOOL OwnList(DYYYPanelGlass *s, UICollectionView *list) {
    return list && [list isKindOfClass:magicClass] && list.window == s.window &&
        [list isDescendantOfView:s.shell] && Owner(list, listClass) && Owner(list, innerClass) == s.inner;
}
static void ApplyCell(DYYYPanelGlass *s, UICollectionViewCell *c) {
    if (!metadataReady || ![c isKindOfClass:cellClass] || !c.window || c.window != s.window ||
        ![c isDescendantOfView:s.list]) return;
    UIColor *color = PanelColor(s);
    if (color && CGColorGetAlpha(color.CGColor) >= 0.99) {
        [s.cells addObject:c];
        DYYYCommentMetadataApply(c, color);
    }
}
static void ReconcileList(DYYYPanelGlass *s, UICollectionView *list) {
    if (!OwnList(s, list) || list.hidden || list.alpha < 0.01) return;
    if (s.list != list) {
        ReleaseCells(s);
        if ([s.list isDescendantOfView:s.shell]) ReturnPlate(s, s.list);
        s.list = list;
    }
    ClearPlate(s, list);
}

// Search the active tab path only at panel attachment/replacement. No global
// UIView setter or recursive clearing of cells, badges or input controls.
static UIView *FindBodyView(UIView *v, Class cls, NSUInteger depth) {
    if (!cls || !depth || v.hidden || v.alpha < 0.01) return nil;
    if ([v isKindOfClass:cls]) return v;
    if ([v isKindOfClass:magicClass] || [v isKindOfClass:UIVisualEffectView.class]) return nil;
    NSArray *children = [v isKindOfClass:UICollectionView.class] ? [(UICollectionView *)v visibleCells] : v.subviews;
    for (UIView *child in children) {
        UIView *match = FindBodyView(child, cls, depth - 1);
        if (match) return match;
    }
    return nil;
}

static BOOL SameRect(CGRect a, CGRect b) {
    return fabs(a.origin.x - b.origin.x) < .5 && fabs(a.origin.y - b.origin.y) < .5 &&
           fabs(a.size.width - b.size.width) < .5 && fabs(a.size.height - b.size.height) < .5;
}
static BOOL SameMedia(DYYYPanelGlass *s) {
    if (!s.model || !s.player || !s.item.length) return NO;
    return ReadObject(s.outer, @selector(model)) == s.model &&
           ReadObject(s.outer, @selector(videoPlayer)) == s.player &&
           ReadObject(s.player, @selector(model)) == s.model &&
           [s.item isEqual:ReadObject(s.model, @selector(itemID))];
}
BOOL DYYYCommentGlassOwnsExpansion(UIViewController *inner, UIViewController *outer) {
    if (!NSThread.isMainThread) return NO;
    DYYYPanelGlass *s = State(outer);
    return s.expanded && s.inner == inner && Attached(s) && SameMedia(s) &&
           s.player.viewIfLoaded.window == s.window && SameRect(s.root.frame,s.target) &&
           DYYYGetBoolCached(@"DYYYEnableFullScreen") && DYYYGetBoolCached(@"DYYYEnableCommentBlur");
}
static void Reflow(DYYYPanelGlass *s, CGRect frame) {
    // The shell and each tab cache item heights independently. Recalculate
    // their own layouts once, without changing data, offsets or cell frames.
    UIView *root = s.root;
    root.frame = frame;
    [root setNeedsLayout];
    [root layoutIfNeeded];
    [s.shell.collectionViewLayout invalidateLayout];
    [s.shell layoutIfNeeded];
    UICollectionView *tabs = (id)FindBodyView(s.shell, tabListClass, 7);
    [tabs.collectionViewLayout invalidateLayout];
    [tabs layoutIfNeeded];
    if (s.list && [s.list isDescendantOfView:tabs]) {
        [s.list.superview setNeedsLayout];
        [s.list.superview layoutIfNeeded];
        [s.list setNeedsLayout];
        [s.list layoutIfNeeded];
    }
}
static void Collapse(DYYYPanelGlass *s) {
    if (!s.expanded) return;
    BOOL bound = s.root && s.inner.viewIfLoaded == s.root && s.root.superview == s.host &&
         s.host == s.outer.viewIfLoaded && s.shell.superview == s.root && SameMedia(s);
    s.expanded = NO;
    BOOL busy = s.busy;
    s.busy = YES;
    if (bound) {
        if (s.magnify.superview == s.root && s.magnify.hidden) s.magnify.hidden = NO;
        if (s.shrink.superview == s.root && !s.shrink.hidden) s.shrink.hidden = YES;
        if (SameRect(s.root.frame,s.target) && SameRect(s.host.bounds,s.hostBounds)) Reflow(s,s.folded);
    }
    s.magnify = nil; s.shrink = nil; s.player = nil; s.model = nil; s.item = nil;
    s.busy = busy;
}
static BOOL Expand(DYYYPanelGlass *s) {
    if (!expansionReady || !Attached(s) || s.busy || s.expanded || !s.effect ||
        !DYYYGetBool(@"DYYYEnableFullScreen") || !DYYYGetBool(@"DYYYEnableCommentBlur") ||
        !OwnList(s,s.list) || s.host.window != s.window ||
        !CGAffineTransformIsIdentity(s.root.transform) || !CGAffineTransformIsIdentity(s.host.transform)) return NO;
    UIViewController *player = ReadObject(s.outer,@selector(videoPlayer));
    id model = ReadObject(s.outer,@selector(model));
    NSString *item = ReadObject(model,@selector(itemID));
    if (![player isKindOfClass:UIViewController.class] || player.viewIfLoaded.window != s.window ||
        ![item isKindOfClass:NSString.class] || !item.length || ReadObject(player,@selector(model)) != model ||
        s.outer.navigationController.transitionCoordinator || s.outer.presentedViewController) return NO;
    UIButton *grow = nil, *shrink = nil;
    for (UIView *v in s.root.subviews) {
        if (![v isKindOfClass:buttonsClass]) continue;
        if ([v.accessibilityIdentifier isEqualToString:@"CommentPanelMagnifyButton"]) grow = (id)v;
        if ([v.accessibilityIdentifier isEqualToString:@"CommentPanelShrinkButton"]) shrink = (id)v;
    }
    if (!grow || !shrink || grow.hidden || !shrink.hidden || !SameRect(grow.frame,shrink.frame)) return NO;
    UIView *body = FindBodyView(s.shell, bodyClass, 2);
    if (!body || ![s.list isDescendantOfView:body]) return NO;
    CGRect original = s.root.frame, host = s.host.bounds;
    CGFloat top = [s.host convertPoint:CGPointMake(0,s.window.safeAreaInsets.top) fromView:s.window].y;
    CGFloat delta = CGRectGetMinY(original) - top;
    if (!isfinite(delta) || top < 0 || delta <= 1 || CGRectGetWidth(host) >= CGRectGetHeight(host) ||
        fabs(CGRectGetMaxY(original) - CGRectGetMaxY(host)) > 1 ||
        fabs(CGRectGetWidth(original) - CGRectGetWidth(host)) > 1 ||
        !SameRect(s.shell.frame,s.root.bounds) || CGRectGetHeight(body.bounds) <= 0 ||
        fabs(CGRectGetMaxY(body.frame)-CGRectGetHeight(original)) > 1) return NO;
    s.folded = original; s.hostBounds = host;
    s.target = CGRectMake(original.origin.x,top,original.size.width,original.size.height+delta);
    s.foldedBody = body.bounds.size.height; s.targetBody = s.foldedBody + delta;
    s.magnify = grow; s.shrink = shrink;
    s.player = player; s.model = model; s.item = item;
    s.busy = YES; s.expanded = YES;
    Reflow(s,s.target);
    // An outer shell can grow while the inner tab still uses cached heights.
    // Do not swallow native navigation if the actual comments did not fit.
    CGRect rows = [s.list convertRect:s.list.bounds toView:s.root];
    if (!DYYYCommentGlassOwnsExpansion(s.inner,s.outer) || !OwnList(s,s.list) ||
        fabs(body.bounds.size.height - s.targetBody) > 1 ||
        fabs(CGRectGetMaxY(rows) - CGRectGetMaxY(s.root.bounds)) > 1 ||
        CGRectGetHeight(rows) < s.targetBody - 1) {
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
    ReleaseCells(s);
    if (s.effect.superview == s.root) [s.effect removeFromSuperview];
    if ([s.list isDescendantOfView:s.shell]) ReturnPlate(s, s.list);
    if (s.shell.superview == s.root) ReturnPlate(s, s.shell);
    if (s.root == s.inner.viewIfLoaded) ReturnPlate(s, s.root);
    objc_setAssociatedObject(outer,&stateKey,nil,OBJC_ASSOCIATION_RETAIN_NONATOMIC);
}
static UICollectionView *PanelShell(UIView *root) {
    UICollectionView *match = nil;
    for (UIView *child in root.subviews) {
        if (child.hidden || ![child isKindOfClass:UICollectionView.class]) continue;
        if (match) return nil;
        match = (UICollectionView *)child;
    }
    return match;
}
static UIVisualEffectView *PanelEffect(UIView *root) {
    for (UIView *child in root.subviews)
        if (child.tag == 999 && [child isKindOfClass:UIVisualEffectView.class]) return (id)child;
    return nil;
}
void DYYYCommentGlassLayout(UIViewController *inner) {
    if (!NSThread.isMainThread || ![inner isKindOfClass:innerClass]) return;
    UIViewController *outer = inner.parentViewController;
    if (![outer isKindOfClass:outerClass]) return;
    DYYYPanelGlass *s = State(outer);
    if (s.busy) return;
    UIView *root = inner.viewIfLoaded;
    if (!DYYYGetBool(@"DYYYEnableCommentBlur") || [outer.parentViewController isKindOfClass:nativeFullClass]) {
        DYYYCommentGlassEnd(outer); return;
    }
    if (!root.window || root.hidden || root.superview != outer.viewIfLoaded || CGRectIsEmpty(root.bounds)) return;
    UICollectionView *shell = PanelShell(root);
    if (s && (s.inner != inner || s.root != root || s.shell != shell || !Attached(s))) {
        DYYYCommentGlassEnd(outer); s = nil;
    }
    if (!shell) return;
    UIVisualEffectView *existing = PanelEffect(root);
    if (existing && existing != s.effect) { DYYYCommentGlassEnd(outer); return; }
    if (!s) {
        s = [DYYYPanelGlass new]; s.outer = outer; s.inner = inner; s.root = root;
        s.window = root.window; s.host = root.superview; s.shell = shell;
        s.colors = [NSMapTable weakToStrongObjectsMapTable]; s.cells = [NSHashTable weakObjectsHashTable];
        objc_setAssociatedObject(outer,&stateKey,s,OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    }
    if (s.expanded && (!DYYYCommentGlassOwnsExpansion(inner,outer) || !SameRect(s.host.bounds,s.hostBounds))) Collapse(s);
    s.busy = YES;
    ClearPlate(s,root);
    float alpha = DYYYGetFloat(@"DYYYCommentBlurTransparent");
    if (!isfinite(alpha) || alpha <= 0 || alpha > 1) alpha = 0.9f;
    BOOL dark = [DYYYUtils isDarkMode];
    if (!existing || !existing.effect || s.alpha != alpha || s.dark != dark) {
        [DYYYUtils applyBlurEffectToView:root transparency:alpha blurViewTag:999];
        s.alpha = alpha; s.dark = dark; s.effect = PanelEffect(root);
        s.effect.userInteractionEnabled = NO;
    }
    if (!s.effect) { s.busy = NO; DYYYCommentGlassEnd(outer); return; }
    if (s.effect != root.subviews.firstObject) [root sendSubviewToBack:s.effect];
    if (!SameRect(s.effect.frame,root.bounds)) s.effect.frame = root.bounds;
    ClearPlate(s,shell);
    UICollectionView *body = s.list;
    if (!OwnList(s,body) || body.hidden) body = (id)FindBodyView(shell,magicClass,12);
    if (body) {
        ReconcileList(s,body);
        if (s.list == body) for (UICollectionViewCell *c in body.visibleCells) ApplyCell(s,c);
    }
    s.busy = NO;
}
void DYYYCommentGlassRefresh(UIViewController *outer) {
    if (!NSThread.isMainThread) return;
    if (!DYYYGetBool(@"DYYYEnableCommentBlur")) { DYYYCommentGlassEnd(outer); return; }
    for (UIViewController *vc in outer.childViewControllers) {
        if ([vc isKindOfClass:innerClass] && vc.viewIfLoaded.window && !vc.viewIfLoaded.hidden) {
            DYYYCommentGlassLayout(vc); return;
        }
    }
}
BOOL DYYYCommentGlassListLayout(UICollectionView *list) {
    if (!NSThread.isMainThread || !DYYYGetBoolCached(@"DYYYEnableCommentBlur") || !list.window) return NO;
    UIViewController *inner = Owner(list,innerClass);
    DYYYPanelGlass *s = State(inner.parentViewController);
    if (!s || !Attached(s) || s.inner != inner || !OwnList(s,list)) return NO;
    if (!s.busy) ReconcileList(s,list);
    return list == s.list;
}

static void CellLayout(UICollectionViewCell *cell, SEL cmd) {
    ((void (*)(id,SEL))origLayout)(cell,cmd);
    if (!metadataReady || !NSThread.isMainThread) return;
    UIViewController *inner = Owner(cell,innerClass);
    DYYYPanelGlass *s = State(inner.parentViewController);
    if (s.list && Attached(s) && s.inner == inner && DYYYGetBoolCached(@"DYYYEnableCommentBlur") &&
        cell.window == s.window && [cell isDescendantOfView:s.list]) ApplyCell(s,cell);
    else DYYYCommentMetadataRelease(cell);
}
static void CellReuse(UICollectionViewCell *cell, SEL cmd) {
    if (metadataReady && NSThread.isMainThread) {
        DYYYPanelGlass *s = State(Owner(cell,innerClass).parentViewController);
        [s.cells removeObject:cell];
        DYYYCommentMetadataRelease(cell);
    }
    ((void (*)(id,SEL))origReuse)(cell,cmd);
}
static DYYYPanelGlass *ForHolder(id holder) {
    if (!NSThread.isMainThread || !expansionReady) return nil;
    UIView *root = ReadObject(holder, @selector(view));
    if (![root isKindOfClass:UIView.class]) return nil;
    UIViewController *inner = Owner(root,innerClass);
    DYYYPanelGlass *s = State(inner.parentViewController);
    return s && s.inner == inner && s.root == root && ReadObject(inner,@selector(viewHolder)) == holder ? s : nil;
}
static void Enter(id holder, SEL cmd) {
    DYYYPanelGlass *s = ForHolder(holder);
    if (s && !s.busy && (s.expanded || Expand(s))) return;
    ((void (*)(id,SEL))origEnter)(holder,cmd);
}
static void Exit(id holder, SEL cmd) {
    DYYYPanelGlass *s = ForHolder(holder);
    if (s.expanded && !s.busy) { Collapse(s); return; }
    ((void (*)(id,SEL))origExit)(holder,cmd);
}
static void Close(id holder, SEL cmd) {
    DYYYPanelGlass *s = ForHolder(holder);
    if (s.expanded && !s.busy) Collapse(s);
    ((void (*)(id,SEL))origClose)(holder,cmd);
}
static double SectionHeight(UIViewController *inner, SEL cmd, id section) {
    double native = ((double (*)(id,SEL,id))origHeight)(inner,cmd,section);
    if (!NSThread.isMainThread || ![section isKindOfClass:NSClassFromString(@"AWETabContainerSectionController")]) return native;
    DYYYPanelGlass *s = State(inner.parentViewController);
    if (!s.expanded || s.inner != inner || !SameMedia(s) || !Attached(s)) return native;
    return DYYYCommentGlassSectionHeight(native,s.foldedBody,s.targetBody);
}
static BOOL Install(Class c, const char *key, const char *sel, const char *abi, IMP replacement, IMP *old) {
    DYYYRuntimeHookRequest req = {key,c,sel_registerName(sel),NO,replacement,&abi,1,old};
    return c && DYYYInstallRuntimeHook(req).status == DYYYRuntimeHookInstallStatusInstalled && *old;
}
void DYYYCommentGlassInstall(void) {
    innerClass = NSClassFromString(@"AWECommentPanelContainerSwiftImpl.CommentContainerInnerViewController");
    outerClass = NSClassFromString(@"AWECommentContainerViewController");
    listClass = NSClassFromString(@"AWECommentPanelListSwiftImpl.CommentViewController");
    cellClass = NSClassFromString(@"AWECommentPanelListSwiftImpl.CommentNewCell");
    magicClass = NSClassFromString(@"AWEListKitMagicCollectionView");
    nativeFullClass = NSClassFromString(@"AWECommentFullScreenContainerViewController");
    tabListClass = NSClassFromString(@"AWEListKitTabContentCollectionView");
    bodyClass = NSClassFromString(@"AWETabContainerSectionCell");
    buttonsClass = NSClassFromString(@"AWECommentSwiftBizUI.CommentInteractionBaseButton");
    Class holder = NSClassFromString(@"AWECommentPanelContainerSwiftImpl.CommentContainerInnerViewHolder");
    const char *v = "v16@0:8";
    metadataReady = Install(cellClass,"comment.glass.reuse","prepareForReuse",v,(IMP)CellReuse,&origReuse) &&
                    Install(cellClass,"comment.glass.cell","layoutSubviews",v,(IMP)CellLayout,&origLayout);
    // Do not intercept entry unless both the height and all exits are usable.
    expansionReady = nativeFullClass && bodyClass && tabListClass && buttonsClass &&
        Install(innerClass,"comment.glass.body","heightForSectionController:","d24@0:8@16",(IMP)SectionHeight,&origHeight) &&
        Install(holder,"comment.glass.exit","exitFullScreen",v,(IMP)Exit,&origExit) &&
        Install(holder,"comment.glass.close","closeBtnClicked",v,(IMP)Close,&origClose) &&
        Install(holder,"comment.glass.enter","enterFullScreen",v,(IMP)Enter,&origEnter);
}

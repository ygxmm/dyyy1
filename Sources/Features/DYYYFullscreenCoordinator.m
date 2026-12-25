#import "DYYYFullscreenCoordinator.h"
#import "DYYYCommentGlass.h"
#import "DYYYFullscreenGeometry.h"
#import "DYYYUtils.h"
#import "AwemeHeaders.h"
#import <objc/runtime.h>
#import <math.h>

// MARK: - 原生接口与布局状态

// 用宿主已声明的接口核对评论归属，避免读取 innerVC 触发 Swift 懒加载。
@interface AWECommentContainerViewController (DYYYFullscreenBinding)
- (id)interactionViewController;
- (id)videoPlayer;
- (AWEAwemeModel *)model;
@end

@interface AFDSlidesView (DYYYFullscreenBinding)
- (AWEAwemeModel *)model;
@end

// 从当前详情行的现有接口逐层确认绑定，不能假定可反向调用 superCell。
@interface AWEAwemeDetailTableViewController (DYYYDetailHost)
- (UITableViewCell *)currentCell;
@end
@interface AWEAwemeDetailTableViewCell (DYYYDetailHost)
- (UIViewController *)viewController;
@end
@interface AWEAwemeDetailCellViewController (DYYYDetailHost)
- (UIViewController *)videoController;
@end

@class DYYYFullscreenPlayerState;
@interface DYYYFullscreenCoordinator ()
+ (void)yieldMediaHost:(UIView *)host state:(DYYYFullscreenPlayerState *)state frame:(CGRect)frame;
@end

@interface DYYYFullscreenCommentState : NSObject
@property(nonatomic, weak) UIWindow *window;
@property(nonatomic, weak) UIView *outerView;
@property(nonatomic, weak) UIViewController *inner;
@property(nonatomic, assign) CGRect windowBounds;
@property(nonatomic, assign) UIEdgeInsets safeArea;
@property(nonatomic, assign) CGRect lastPanel;
@property(nonatomic, assign) BOOL fullscreen;
@property(nonatomic, assign) BOOL blur;
@end
@implementation DYYYFullscreenCommentState
@end

@interface DYYYFullscreenImageState : NSObject
@property(nonatomic, weak) UIViewController *owner;
@property(nonatomic, weak) UIView *cell;
@property(nonatomic, weak) UIWindow *window;
@property(nonatomic, weak) UIView *host;
@property(nonatomic, weak) AWEAwemeModel *model;
@property(nonatomic, copy) NSString *itemID;
@property(nonatomic, weak) UIImageView *artView;
@property(nonatomic, weak) UIImage *artwork;
@property(nonatomic, assign) CGRect artRect;
@property(nonatomic, assign) CGRect bounds;
@property(nonatomic, assign) CGRect hostBounds;
@property(nonatomic, assign) CGSize cellSize;
@property(nonatomic, assign) CGRect windowBounds;
@property(nonatomic, assign) UIEdgeInsets safeArea;
@property(nonatomic, assign) CGAffineTransform nativeTransform;
@property(nonatomic, assign) CGAffineTransform closedTransform;
@property(nonatomic, assign) CGAffineTransform lastAppliedTransform;
@property(nonatomic, assign) BOOL hasClosedTransform;
@property(nonatomic, assign) BOOL awaitingNativeTransform;
@property(nonatomic, assign) BOOL adjusted;
@property(nonatomic, assign) BOOL applying;
@end
@implementation DYYYFullscreenImageState
@end

@interface AWENormalModeTabBar (DYYYFullscreenChrome)
- (UIView *)backgroundView;
- (UIImageView *)darkBackgroundImageView;
- (UIImageView *)lightBackgroundImageView;
- (UIView *)compactModeBackgroundView;
- (UIView *)awe_blurView;
- (UIView *)separatorLine;
@end

@interface DYYYFullscreenBarBackdrop : NSObject
@property(nonatomic, strong) UIColor *nativeColor;
@property(nonatomic, assign) BOOL ownsColor;
@property(nonatomic, assign) BOOL ownsOpacity;
@property(nonatomic, assign) BOOL ownsHidden;
@end
@implementation DYYYFullscreenBarBackdrop
@end

@interface DYYYFullscreenPlayerState : NSObject
@property(nonatomic, weak) UIViewController *owner;
@property(nonatomic, assign) CGSize layoutWindowSize;
@property(nonatomic, assign) UIEdgeInsets layoutSafeArea;
@property(nonatomic, assign) CGRect nativeFrame;
@property(nonatomic, assign) CGRect lastAppliedFrame;
@property(nonatomic, assign) BOOL hasNativeFrame;
@property(nonatomic, assign) CGSize closedInteractionSize;
@property(nonatomic, assign) CGRect captionWindowFrame;
@property(nonatomic, assign) BOOL hasCaptionFrame;
@property(nonatomic, assign) BOOL captionAdjusted;
@property(nonatomic, assign) CGPoint captionNativeCenter;
@property(nonatomic, assign) CGPoint captionAppliedCenter;
@property(nonatomic, assign) BOOL applying;
@property(nonatomic, assign) BOOL adjusted;
@property(nonatomic, weak) UIViewController *playerOwner;
@property(nonatomic, weak) AWEAwemeModel *playerModel;
@property(nonatomic, weak) id playerContent;
@property(nonatomic, copy) NSString *playerItemID;
@property(nonatomic, weak) UIView *playerSuperview;
@property(nonatomic, weak) UIView *playerCell;
@property(nonatomic, weak) UIWindow *playerWindow;
@property(nonatomic, assign) CGRect playerSuperviewBounds;
@property(nonatomic, assign) CGSize playerCellSize;
@property(nonatomic, assign) BOOL playerCanCache;
@property(nonatomic, assign) BOOL awaitingNativeFrame;
@property(nonatomic, assign) CGRect normalWindowFrame;
@property(nonatomic, assign) BOOL hasNormalWindowFrame;
@property(nonatomic, assign) CGSize normalRenderSize;
@property(nonatomic, weak) UIWindow *normalWindow;
@property(nonatomic, weak) UIView *normalCell;
@property(nonatomic, assign) CGRect normalCellWindowFrame;
@property(nonatomic, assign) BOOL mediaHost;
@property(nonatomic, weak) UIView *mediaHostParent;
@property(nonatomic, weak) UIViewController *mediaHostController;
@property(nonatomic, weak) UIWindow *mediaHostWindow;
@property(nonatomic, assign) CGRect mediaHostParentBounds;
@property(nonatomic, assign) CGRect nativeHostFrame;
@property(nonatomic, assign) CGRect fullscreenHostFrame;
@property(nonatomic, weak) UIView *yieldedMediaHostParent;
@property(nonatomic, weak) UIViewController *yieldedMediaHostController;
@property(nonatomic, weak) UIWindow *yieldedMediaHostWindow;
@property(nonatomic, assign) CGRect yieldedMediaHostFrame;
@property(nonatomic, strong) NSMapTable<UIView *, DYYYFullscreenBarBackdrop *> *bottomBackgrounds;
@property(nonatomic, assign) BOOL updatingBottomBar;
@end
@implementation DYYYFullscreenPlayerState
@end

@implementation DYYYFullscreenCoordinator
+ (NSString *)buildIdentifier { return @"fullscreen-panel-owner-20261123.1"; }

// MARK: - 页面来源与全屏适配范围

+ (NSString *)contentSourceForController:(UIViewController *)controller {
    // 以当前内容来源为准，不能只看控制器是否仍在首页导航栈。
    for (NSUInteger depth = 0; controller && depth < 8; depth++, controller = controller.parentViewController) {
        if (![controller respondsToSelector:@selector(referString)]) continue;
        NSString *refer = [(AWEPlayInteractionViewController *)controller referString];
        if (refer.length > 0) return refer;
    }
    return nil;
}
+ (BOOL)isHomeFeedSource:(NSString *)source includeNearby:(BOOL)includeNearby {
    return [source isEqualToString:@"homepage_hot"] || [source isEqualToString:@"homepage_follow"] ||
        (includeNearby && [source isEqualToString:@"homepage_fresh"]);
}
+ (BOOL)usesRecommendedLayoutForController:(UIViewController *)controller {
    return [[self contentSourceForController:controller] isEqualToString:@"homepage_hot"];
}
+ (BOOL)usesHomeFeedLayoutForController:(UIViewController *)controller {
    return [self isHomeFeedSource:[self contentSourceForController:controller] includeNearby:NO];
}
+ (AWEAwemeDetailTableViewController *)detailPageForController:(UIViewController *)controller {
    Class detailClass = NSClassFromString(@"AWEAwemeDetailTableViewController");
    Class remoteClass = NSClassFromString(@"AFDPlayRemoteFeedTableViewController");
    AWEAwemeDetailTableViewController *page = nil;
    for (NSUInteger depth = 0; controller && depth < 8; depth++, controller = controller.parentViewController) {
        if (remoteClass && [controller isKindOfClass:remoteClass]) return nil;
        if (!page && [controller isKindOfClass:detailClass]) page = (AWEAwemeDetailTableViewController *)controller;
    }
    return page;
}
+ (BOOL)usesDetailLayoutForController:(UIViewController *)controller {
    return [self detailPageForController:controller] != nil;
}
+ (UIScrollView *)pagingViewForCell:(UIView *)cell {
    for (UIView *view = cell.superview; view; view = view.superview) {
        if ([view isKindOfClass:[UITableView class]] || [view isKindOfClass:[UICollectionView class]]) return (UIScrollView *)view;
    }
    return nil;
}
+ (BOOL)view:(UIView *)view spansWidthOf:(UIView *)container {
    return view && container && container.bounds.size.width > 0 && fabs(view.bounds.size.width - container.bounds.size.width) <= 1;
}
+ (BOOL)usesFullscreenLayoutForController:(UIViewController *)controller {
    Class remoteClass = NSClassFromString(@"AFDPlayRemoteFeedTableViewController");
    BOOL pureMode = NO;
    for (UIViewController *parent = controller; parent; parent = parent.parentViewController) {
        if (remoteClass && [parent isKindOfClass:remoteClass]) return NO;
        if ([parent respondsToSelector:@selector(getPureModeContainerFrame)]) pureMode = YES;
    }
    if (pureMode || [self usesHomeFeedLayoutForController:controller] || [self usesDetailLayoutForController:controller]) return YES;
    UIView *view = controller.viewIfLoaded;
    if (!view.window) return NO;
    UIView *cell = [self cellForPlayer:view owner:controller];
    if (![cell isKindOfClass:[UITableViewCell class]] && ![cell isKindOfClass:[UICollectionViewCell class]]) return NO;
    UIScrollView *pager = [self pagingViewForCell:cell];
    if (![self view:cell spansWidthOf:pager] || pager.bounds.size.height <= 0) return NO;
    // 分页能力和实际容器决定是否适配，窗口大小、设备型号不参与分类。
    if (pager.pagingEnabled) return YES;
    for (UIViewController *parent = controller; parent; parent = parent.parentViewController) {
        if ([parent respondsToSelector:@selector(currentVisibleCellIndex)]) return YES;
    }
    return NO;
}
+ (CGRect)frameForPureModeContainer:(UIViewController *)controller proposed:(CGRect)frame {
    if (![NSThread isMainThread] || !DYYYGetBool(@"DYYYEnableFullScreen")) return frame;
    UIView *view = controller.viewIfLoaded;
    if (!view) return frame;
    if (CGRectIsEmpty(frame) || CGRectIsNull(frame) || CGRectIsInfinite(frame) || fabs(frame.size.width - view.bounds.size.width) > 1) return frame;
    CGFloat height = CGRectGetMaxY(view.bounds) - frame.origin.y;
    // 交给原生列表同步计算行高和分页，媒体可延伸到底部清屏控制栏下方。
    if (height > 0) frame.size.height = height;
    return frame;
}
+ (CGFloat)bottomInsetForDetail:(CGFloat)inset controller:(UIViewController *)controller {
    if (![NSThread isMainThread] || !DYYYGetBool(@"DYYYEnableFullScreen") || ![self usesDetailLayoutForController:controller]) return inset;
    UIView *view = controller.viewIfLoaded;
    if (!view.window || CGRectIsEmpty(view.bounds)) return inset;
    // 本页视口就绪后只移除大于零的底部留白；未就绪时沿用原生值。
    return inset > 0 ? 0 : inset;
}

// MARK: - 底栏背景与原生样式恢复

+ (void)restoreBackdrop:(DYYYFullscreenBarBackdrop *)saved inView:(UIView *)view {
    // 只恢复仍由本模块控制的属性，避免覆盖切页时原生重设的底色或显隐状态。
    if (saved.ownsColor && [view.backgroundColor isEqual:UIColor.clearColor]) view.backgroundColor = saved.nativeColor;
    if (saved.ownsOpacity && !view.opaque) view.opaque = YES;
    if (saved.ownsHidden && view.hidden) view.hidden = NO;
}
+ (NSArray<UIView *> *)bottomBackgroundViews:(UIView *)bar {
    NSMutableOrderedSet<UIView *> *views = [NSMutableOrderedSet orderedSetWithObject:bar];
    if ([bar isKindOfClass:NSClassFromString(@"AWENormalModeTabBar")]) {
        AWENormalModeTabBar *rootBar = (AWENormalModeTabBar *)bar;
        NSArray *native = @[[rootBar respondsToSelector:@selector(backgroundView)] ? rootBar.backgroundView ?: NSNull.null : NSNull.null,
            [rootBar respondsToSelector:@selector(darkBackgroundImageView)] ? rootBar.darkBackgroundImageView ?: NSNull.null : NSNull.null,
            [rootBar respondsToSelector:@selector(lightBackgroundImageView)] ? rootBar.lightBackgroundImageView ?: NSNull.null : NSNull.null,
            [rootBar respondsToSelector:@selector(compactModeBackgroundView)] ? rootBar.compactModeBackgroundView ?: NSNull.null : NSNull.null,
            [rootBar respondsToSelector:@selector(awe_blurView)] ? rootBar.awe_blurView ?: NSNull.null : NSNull.null,
            [rootBar respondsToSelector:@selector(separatorLine)] ? rootBar.separatorLine ?: NSNull.null : NSNull.null,
            [rootBar respondsToSelector:@selector(skinContainerView)] ? rootBar.skinContainerView ?: NSNull.null : NSNull.null];
        for (id candidate in native) {
            if ([candidate isKindOfClass:UIView.class] && candidate != bar && [candidate isDescendantOfView:bar]) [views addObject:candidate];
        }
    }
    // 只取底栏的背景，不遍历按钮、输入框、图片内容或转场覆盖层。
    for (UIView *view in bar.subviews) {
        if ([view isKindOfClass:UIControl.class] || [view isKindOfClass:UILabel.class]) continue;
        BOOL backdrop = [view isKindOfClass:UIVisualEffectView.class] || [NSStringFromClass(view.class) containsString:@"Background"];
        CGRect rect = [view convertRect:view.bounds toView:bar];
        if (backdrop && rect.size.width >= bar.bounds.size.width - 1 && rect.size.height >= bar.bounds.size.height - 1) [views addObject:view];
    }
    return views.array;
}
+ (void)layoutBottomBar:(UIView *)bar enabled:(BOOL)enabled {
    DYYYFullscreenPlayerState *state = objc_getAssociatedObject(bar, @selector(state:));
    enabled = enabled && bar.window && !CGRectIsEmpty(bar.bounds);
    if ((!enabled && !state.bottomBackgrounds) || state.updatingBottomBar) return;
    state = [self state:bar];
    state.updatingBottomBar = YES;
    @try {
        NSArray<UIView *> *views = enabled ? [self bottomBackgroundViews:bar] : @[];
        for (UIView *view in state.bottomBackgrounds.keyEnumerator.allObjects) {
            if ([views containsObject:view]) continue;
            [self restoreBackdrop:[state.bottomBackgrounds objectForKey:view] inView:view];
            [state.bottomBackgrounds removeObjectForKey:view];
        }
        if (!enabled) { state.bottomBackgrounds = nil; return; }
        if (!state.bottomBackgrounds) state.bottomBackgrounds = [NSMapTable weakToStrongObjectsMapTable];
        for (UIView *view in views) {
            DYYYFullscreenBarBackdrop *saved = [state.bottomBackgrounds objectForKey:view];
            if (!saved) {
                saved = [DYYYFullscreenBarBackdrop new];
                [state.bottomBackgrounds setObject:saved forKey:view];
            }
            if (view == bar) {
                if (view.backgroundColor && ![view.backgroundColor isEqual:UIColor.clearColor]) {
                    saved.nativeColor = view.backgroundColor;
                    saved.ownsColor = YES;
                    view.backgroundColor = UIColor.clearColor;
                }
                if (view.opaque) { saved.ownsOpacity = YES; view.opaque = NO; }
            } else if (!view.hidden) {
                saved.ownsHidden = YES;
                view.hidden = YES;
            }
        }
    } @finally {
        state.updatingBottomBar = NO;
    }
}

// MARK: - 底栏占位与分页坐标换算

+ (CGFloat)bottomOccupiedHeightForView:(UIView *)view {
    UIWindow *window = view.window;
    if (!window) return 0;
    UIViewController *controller = [DYYYUtils firstAvailableViewControllerFromView:view];
    for (UIViewController *owner = controller; owner; owner = owner.parentViewController) {
        if (![owner respondsToSelector:@selector(activeBottomBar)]) continue;
        UIView *bar = [(AWEAwemeDetailTableViewController *)owner activeBottomBar];
        if (bar.window == window && bar.bounds.size.height > 0) return bar.bounds.size.height;
    }
    // 评论展开时底栏可能隐藏，仍按同一窗口内底栏的实际高度留位。
    for (UIView *bar in [self tabBars].allObjects) if (bar.window == window && bar.bounds.size.height > 0) return bar.bounds.size.height;
    return 0;
}
+ (CGRect)rect:(CGRect)rect followingView:(UIView *)view controller:(UIViewController *)controller anchor:(UIView *)anchor {
    UIWindow *window = view.window;
    UIView *cell = [self cellForPlayer:view owner:controller];
    UIScrollView *pager = [self pagingViewForCell:cell];
    if (window && pager.window == window && [self view:cell spansWidthOf:pager] && ![anchor isDescendantOfView:cell]) {
        // 固定底栏先按分页单元格的位置换算，再映射到文案容器。
        // 预加载、复用和翻页都以分页视口为基准，避免屏幕坐标变化影响文案区高度。
        CGRect cellRect = [cell convertRect:cell.bounds toView:window];
        CGRect viewport = [pager convertRect:pager.bounds toView:window];
        rect.origin.y += CGRectGetMinY(cellRect) - CGRectGetMinY(viewport);
    }
    return rect;
}
+ (CGRect)bottomBarRect:(UIView *)bar followingView:(UIView *)view controller:(UIViewController *)controller {
    if (!view.window || bar.window != view.window) return CGRectNull;
    return [self rect:[bar convertRect:bar.bounds toView:view.window] followingView:view controller:controller anchor:bar];
}
+ (BOOL)layoutNativeInteraction:(UIViewController *)controller {
    if (![NSThread isMainThread]) return NO;
    UIView *view = controller.viewIfLoaded;
    UIView *parent = view.superview;
    if (view.window) [[self interactions] addObject:controller];
    if (!view.window || ![self view:view spansWidthOf:parent]) return NO;
    BOOL enabled = DYYYGetBool(@"DYYYEnableFullScreen");
    BOOL legacy = [[self contentSourceForController:controller] isEqualToString:@"co_play_watch"];
    for (UIViewController *owner = controller; owner; owner = owner.parentViewController) {
        if (![owner respondsToSelector:@selector(activeBottomBar)]) continue;
        UIView *bar = [(AWEAwemeDetailTableViewController *)owner activeBottomBar];
        if (![bar isKindOfClass:[UIView class]]) continue;
        if (!enabled) { [self layoutBottomBar:bar enabled:NO]; continue; }
        if (bar.window != view.window || ![self visible:bar]) continue;
        CGRect barRect = [bar convertRect:bar.bounds toView:view.window];
        UIView *root = owner.viewIfLoaded;
        CGRect rootRect = [root convertRect:root.bounds toView:view.window];
        if (!root || barRect.size.height <= 0 || barRect.size.height >= rootRect.size.height ||
            fabs(barRect.size.width - rootRect.size.width) > 1 || fabs(CGRectGetMaxY(barRect) - CGRectGetMaxY(rootRect)) > 1) continue;
        [self layoutBottomBar:bar enabled:YES];
        if (legacy) return NO;
        CGRect frame = view.frame;
        barRect = [self bottomBarRect:bar followingView:view controller:controller];
        CGFloat bottom = CGRectGetMinY([parent convertRect:barRect fromView:view.window]);
        CGFloat height = MIN(CGRectGetMaxY(parent.bounds), bottom) - frame.origin.y;
        if (height <= 0) return NO;
        if (fabs(frame.size.height - height) > 0.25) { frame.size.height = height; view.frame = frame; }
        return YES;
    }
    // 没有可用的原生底栏时，沿用 referString 规则，保留合集、一起看等例外。
    return NO;
}
// 实况图文也有 TTPlayerView 和有效视频尺寸，不能仅凭播放器判断内容类型。
+ (BOOL)isImageContentController:(UIViewController *)controller {
    for (NSUInteger depth = 0; controller && depth < 5; depth++, controller = controller.parentViewController) {
        if (![controller respondsToSelector:@selector(model)]) continue;
        AWEAwemeModel *model = [(AWEPlayInteractionViewController *)controller model];
        if (![model isKindOfClass:NSClassFromString(@"AWEAwemeModel")]) continue;
        if ([model respondsToSelector:@selector(awemeType)] && model.awemeType == 68) return YES;
        if ([model respondsToSelector:@selector(albumImages)] && model.albumImages.count > 0) return YES;
        if ([model respondsToSelector:@selector(isLivePhoto)] && model.isLivePhoto) return YES;
        if ([model respondsToSelector:@selector(animatedImageVideoInfo)] && model.animatedImageVideoInfo) return YES;
        return NO;
    }
    return NO;
}

// MARK: - 弱引用登记与底栏更新

+ (NSHashTable<UIView *> *)players {
    static NSHashTable *players;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ players = [NSHashTable weakObjectsHashTable]; });
    return players;
}
+ (NSHashTable<UIView *> *)images {
    static NSHashTable *images;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ images = [NSHashTable weakObjectsHashTable]; });
    return images;
}
+ (NSHashTable<UIView *> *)tabBars {
    static NSHashTable *views;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ views = [NSHashTable weakObjectsHashTable]; });
    return views;
}
+ (NSHashTable<UIViewController *> *)interactions {
    static NSHashTable *controllers;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ controllers = [NSHashTable weakObjectsHashTable]; });
    return controllers;
}
+ (void)invalidateGuides {
    static BOOL scheduled = NO;
    if (scheduled) return;
    scheduled = YES;
    dispatch_async(dispatch_get_main_queue(), ^{
        scheduled = NO;
        for (UIViewController *controller in [self interactions].allObjects) [controller.viewIfLoaded setNeedsLayout];
        for (UIView *player in [self players].allObjects) if (player.window) [player setNeedsLayout];
        for (UIView *image in [self images].allObjects) if (image.window) [image setNeedsLayout];
    });
}
+ (void)layoutRootTabBar:(UIView *)bar {
    BOOL fullscreen = DYYYGetBool(@"DYYYEnableFullScreen");
    BOOL hide = DYYYGetBool(@"DYYYHideBottomBg");
    BOOL playback = NO;
    if (fullscreen && !hide && bar.window) {
        // 只看根底栏当前选中项，避免后台播放控制器误清除“我”“消息”等页面的底栏背景。
        Class buttonClass = NSClassFromString(@"AWENormalModeTabBarGeneralButton");
        for (UIView *view in bar.subviews) {
            if (![view isKindOfClass:buttonClass] || view.hidden || [(AWENormalModeTabBarGeneralButton *)view status] != 2) continue;
            NSString *label = view.accessibilityLabel;
            if ([label isEqualToString:@"首页"] || [label isEqualToString:@"朋友"]) { playback = YES; break; }
        }
    }
    [self layoutBottomBar:bar enabled:hide || playback];
}
+ (void)registerTabBar:(UIView *)tabBar {
    if (![NSThread isMainThread]) return;
    [[self tabBars] addObject:tabBar];
    [self layoutRootTabBar:tabBar];
    CGRect rect = tabBar.window ? [tabBar convertRect:tabBar.bounds toView:tabBar.window] : CGRectNull;
    NSString *signature = [NSString stringWithFormat:@"%p/%@/%d", tabBar.window, NSStringFromCGRect(rect), [self visible:tabBar]];
    NSString *previous = objc_getAssociatedObject(tabBar, @selector(registerTabBar:));
    if (![signature isEqualToString:previous]) {
        objc_setAssociatedObject(tabBar, @selector(registerTabBar:), signature, OBJC_ASSOCIATION_COPY_NONATOMIC);
        [self invalidateGuides];
    }
}

// MARK: - 首页与详情页的互动层和文案布局

// 同城页的头像、点赞等控件以互动层底边为锚点。若按推荐页铺满，整组控件会下移一个底栏高度。
+ (BOOL)isInsideNearbyPage:(UIViewController *)controller {
    Class container = NSClassFromString(@"AWENearbyContainerViewController");
    Class fullscreen = NSClassFromString(@"AWENearbyFullScreenViewController");
    Class skylight = NSClassFromString(@"AWENearbySkyLightViewController");
    for (NSUInteger depth = 0; controller && depth < 12; depth++, controller = controller.parentViewController) {
        if ([controller isKindOfClass:container] || [controller isKindOfClass:fullscreen] || [controller isKindOfClass:skylight]) return YES;
    }
    return NO;
}

+ (DYYYFullscreenInteractionLayoutResult)layoutInteraction:(UIViewController *)controller {
    // 推荐和关注共用首页布局；搜索等详情页按详情容器判断。
    BOOL supported = [self usesHomeFeedLayoutForController:controller] ||
                     [self usesDetailLayoutForController:controller];
    if (![NSThread isMainThread] || !supported) return DYYYFullscreenInteractionLayoutNotHandled;
    if ([self isInsideNearbyPage:controller]) return DYYYFullscreenInteractionLayoutNotHandled;   // 同城保留原生底栏占位。
    UIView *view = controller.viewIfLoaded;
    UIView *parent = view.superview;
    if (!view.window || ![self view:view spansWidthOf:parent]) return DYYYFullscreenInteractionLayoutNotHandled;
    [[self interactions] addObject:controller];
    for (UIView *bar in [self tabBars].allObjects) if (bar.window == view.window) [self layoutRootTabBar:bar];
    if ([self isImageContentController:controller]) return DYYYFullscreenInteractionLayoutImage;
    DYYYFullscreenPlayerState *state = [self state:view];
    state.owner = controller;
    CGRect current = view.frame;
    if (!state.hasNativeFrame || !CGRectEqualToRect(current, state.lastAppliedFrame)) state.nativeFrame = current;
    state.hasNativeFrame = YES;
    CGRect target = state.nativeFrame;
    target.size.height = MIN(target.size.height, MAX(0, CGRectGetMaxY(parent.bounds) - target.origin.y));
    if (DYYYGetBool(@"DYYYEnableFullScreen")) {
        target.size.height = MAX(0, CGRectGetMaxY(parent.bounds) - target.origin.y);
        CGRect guide = [parent convertRect:target toView:view.window];
        for (UIView *tabBar in [self tabBars].allObjects) {
            // 清屏只隐藏底栏，不释放占位。文案沿用原边界，退出时不必等待底栏动画结束。
            if (tabBar.window != view.window || CGRectIsEmpty(tabBar.bounds)) continue;
            CGRect tabRect = [self bottomBarRect:tabBar followingView:view controller:controller];
            if (CGRectIsNull(tabRect)) continue;
            if (CGRectGetMinY(tabRect) < CGRectGetMidY(guide)) continue;
            CGRect available = [DYYYFullscreenGeometry unoccludedViewport:guide top:CGRectGetMinY(guide) panel:tabRect gap:0];
            if (!CGRectIsNull(available)) guide = available;
        }
        target = [parent convertRect:guide fromView:view.window];
    }
    BOOL activeComment = [self hasCommentForInteractionController:controller];
    if (DYYYGetBool(@"DYYYEnableFullScreen")) {
        if (activeComment && state.normalWindow == view.window && state.closedInteractionSize.height > 0) {
            // 评论打开后即使底栏隐藏，信息区也沿用打开前的高度，避免文案下跳。
            target.size.height = state.closedInteractionSize.height;
        } else if (!activeComment) {
            state.closedInteractionSize = target.size;
            state.normalWindow = view.window;
        }
    } else {
        state.closedInteractionSize = CGSizeZero;
    }
    state.lastAppliedFrame = target;
    if (fabs(current.size.height - target.size.height) > 0.25 || fabs(current.origin.y - target.origin.y) > 0.25) {
        view.frame = target;
    }
    NSString *signature = [NSString stringWithFormat:@"%@/%d/%d", NSStringFromCGRect(target),
                           DYYYGetBool(@"DYYYEnableFullScreen"), DYYYGetBool(@"DYYYEnableCommentBlur")];
    NSString *previous = objc_getAssociatedObject(controller, @selector(layoutInteraction:));
    if (![signature isEqualToString:previous]) {
        objc_setAssociatedObject(controller, @selector(layoutInteraction:), signature, OBJC_ASSOCIATION_COPY_NONATOMIC);
        // 仅在布局或开关变化时通知同一窗口的播放器，避免每次布局都触发重排。
        for (UIView *player in [self players].allObjects) if (player.window == view.window) [player setNeedsLayout];
    }
    return DYYYFullscreenInteractionLayoutVideo;
}
+ (NSHashTable<UIView *> *)informationLabels {
    static NSHashTable *labels;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ labels = [NSHashTable weakObjectsHashTable]; });
    return labels;
}
+ (void)layoutInformationLabel:(UIView *)label {
    if (![NSThread isMainThread] || !label.window || !label.superview) return;
    UIViewController *owner = [DYYYUtils firstAvailableViewControllerFromView:label];
    if (![self usesHomeFeedLayoutForController:owner]) return;
    DYYYFullscreenPlayerState *state = [self state:label];
    [[self informationLabels] addObject:label];
    BOOL active = DYYYGetBool(@"DYYYEnableFullScreen") && [self hasCommentInWindow:label.window];
    if (!active) {
        if (state.captionAdjusted && CGPointEqualToPoint(label.center, state.captionAppliedCenter)) label.center = state.captionNativeCenter;
        state.captionAdjusted = NO;
        state.captionWindowFrame = [label convertRect:label.bounds toView:label.window];
        state.hasCaptionFrame = DYYYGetBool(@"DYYYEnableFullScreen");
        state.normalWindow = label.window;
        return;
    }
    if (!state.hasCaptionFrame || state.normalWindow != label.window) return;
    CGRect current = [label convertRect:label.bounds toView:label.window];
    CGFloat shift = CGRectGetMaxY(current) - CGRectGetMaxY(state.captionWindowFrame);
    if (shift > 0.25) {
        if (!state.captionAdjusted || !CGPointEqualToPoint(label.center, state.captionAppliedCenter)) state.captionNativeCenter = label.center;
        // 只限制文案下移越过评论关闭时的底边，保留原生上移和缩放。
        CGRect target = current;
        target.origin.y -= shift;
        CGPoint center = label.center;
        center.y += CGRectGetMidY([label.superview convertRect:target fromView:label.window]) - CGRectGetMidY(label.frame);
        state.captionAppliedCenter = center;
        state.captionAdjusted = YES;
        label.center = center;
    }
}
+ (void)rememberInteractionGuide:(UIViewController *)controller {
    UIView *view = controller.viewIfLoaded;
    if (![NSThread isMainThread] || ![self usesHomeFeedLayoutForController:controller] || !view.window || !DYYYGetBool(@"DYYYEnableFullScreen") || [self hasCommentInWindow:view.window]) return;
    DYYYFullscreenPlayerState *state = [self state:view];
    state.owner = controller;
    state.closedInteractionSize = view.frame.size;
    state.normalWindow = view.window;
}
// 仅在没有原生底栏布局、且未由首页视频接管时使用。保留图文与其他来源的原有占位。
+ (BOOL)layoutFallbackInteraction:(UIViewController *)controller {
    UIView *view = controller.viewIfLoaded;
    UIView *container = view.superview;
    if (!container || !view.window) return NO;
    CGRect frame = view.frame;
    CGFloat height = CGRectGetMaxY(container.bounds) - frame.origin.y;
    if (fabs(frame.size.width - container.bounds.size.width) > 1 || height <= 0) return NO;
    CGFloat occupied = [self bottomOccupiedHeightForView:view];
    if (occupied <= 0.5) occupied = 49.0 + view.window.safeAreaInsets.bottom;
    frame.size.height = MAX(0, height - occupied);
    if (fabs(frame.size.height - view.frame.size.height) > 0.5) view.frame = frame;
    [self rememberInteractionGuide:controller];
    return YES;
}

// MARK: - 媒体容器与互动层的原生布局输入

+ (BOOL)keepsMediaHostFullscreen:(UIView *)view state:(DYYYFullscreenPlayerState *)state {
    if (!state.mediaHost || state.applying) return NO;
    UIView *parent = view.superview;
    return parent && state.mediaHostParent == parent && state.mediaHostWindow &&
        state.mediaHostController && state.mediaHostWindow == view.window &&
        CGRectEqualToRect(state.mediaHostParentBounds, parent.bounds) &&
        CGAffineTransformIsIdentity(view.transform) && CGAffineTransformIsIdentity(parent.transform) &&
        DYYYGetBool(@"DYYYEnableFullScreen") && [self usesFullscreenLayoutForController:state.mediaHostController];
}
+ (CGRect)boundsForMediaHost:(UIView *)view proposed:(CGRect)bounds {
    DYYYFullscreenPlayerState *state = objc_getAssociatedObject(view, @selector(state:));
    if (![self keepsMediaHostFullscreen:view state:state]) return bounds;
    if (!isfinite(bounds.size.width) || !isfinite(bounds.size.height) ||
        bounds.size.width <= 0 || bounds.size.height <= 0) return bounds;
    CGRect native = state.nativeHostFrame;
    native.origin.x += (native.size.width - bounds.size.width) * 0.5;
    native.origin.y += (native.size.height - bounds.size.height) * 0.5;
    native.size = bounds.size;
    state.nativeHostFrame = native;
    return (CGRect){CGPointZero, state.fullscreenHostFrame.size};
}
+ (CGPoint)centerForMediaHost:(UIView *)view proposed:(CGPoint)center {
    DYYYFullscreenPlayerState *state = objc_getAssociatedObject(view, @selector(state:));
    if (![self keepsMediaHostFullscreen:view state:state]) return center;
    if (!isfinite(center.x) || !isfinite(center.y)) return center;
    CGRect native = state.nativeHostFrame;
    native.origin = CGPointMake(center.x - native.size.width * 0.5, center.y - native.size.height * 0.5);
    state.nativeHostFrame = native;
    return CGPointMake(CGRectGetMidX(state.fullscreenHostFrame), CGRectGetMidY(state.fullscreenHostFrame));
}
+ (CGRect)frameForInteractionView:(UIView *)view proposed:(CGRect)frame {
    // 只读取已登记的互动根视图和媒体容器状态，不遍历普通视图的响应链。
    DYYYFullscreenPlayerState *state = objc_getAssociatedObject(view, @selector(state:));
    if ([self keepsMediaHostFullscreen:view state:state]) {
        // 此处只记录原生建议值。只有绕过此入口且实际生效的新值才表示原生已接管布局。
        if (![DYYYFullscreenGeometry isUsablePlayerFrame:frame]) return frame;
        state.nativeHostFrame = frame;
        return state.fullscreenHostFrame;
    }
    if (state.closedInteractionSize.height > 0 && [self usesHomeFeedLayoutForController:state.owner] && state.normalWindow == view.window &&
        fabs(frame.size.width - state.closedInteractionSize.width) <= 1 &&
        DYYYGetBool(@"DYYYEnableFullScreen") && [self hasCommentForInteractionController:state.owner]) {
        frame.size.height = state.closedInteractionSize.height;
    }
    return frame;
}

// MARK: - 评论登记与播放单元格定位

+ (NSMapTable<AWECommentContainerViewController *, DYYYFullscreenCommentState *> *)comments {
    static NSMapTable *comments;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ comments = [NSMapTable weakToStrongObjectsMapTable]; });
    return comments;
}
+ (void)beginCommentInWindow:(UIWindow *)window {
    if (![NSThread isMainThread] || !window || !DYYYGetBool(@"DYYYEnableFullScreen") || [self hasCommentInWindow:window]) return;
    // 点击时只预存评论关闭时的布局，不能据此认定面板已显示。
    for (UIView *label in [self informationLabels].allObjects) {
        if (label.window == window && [self visible:label]) [self layoutInformationLabel:label];
    }
}
+ (DYYYFullscreenPlayerState *)state:(UIView *)player {
    DYYYFullscreenPlayerState *state = objc_getAssociatedObject(player, @selector(state:));
    if (!state) {
        state = [DYYYFullscreenPlayerState new];
        objc_setAssociatedObject(player, @selector(state:), state, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    }
    UIWindow *window = player.window;
    if (window && (!CGSizeEqualToSize(state.layoutWindowSize, window.bounds.size) || !UIEdgeInsetsEqualToEdgeInsets(state.layoutSafeArea, window.safeAreaInsets))) {
        state.layoutWindowSize = window.bounds.size;
        state.layoutSafeArea = window.safeAreaInsets;
        state.awaitingNativeFrame = [DYYYFullscreenGeometry awaitsNativePlayerFrame:state.awaitingNativeFrame
            adjusted:state.adjusted current:player.frame lastApplied:state.lastAppliedFrame];
        state.hasNativeFrame = NO;
        state.adjusted = NO;
        state.hasNormalWindowFrame = NO;
        state.normalRenderSize = CGSizeZero;
        state.closedInteractionSize = CGSizeZero;
        state.hasCaptionFrame = NO;
        state.captionAdjusted = NO;
    }
    return state;
}
+ (BOOL)visible:(UIView *)view {
    if (!view.window) return NO;
    CGFloat alpha = 1;
    for (UIView *v = view; v; v = v.superview) {
        alpha *= v.alpha;
        if (v.hidden || alpha < 0.01) return NO;
    }
    return CGRectIntersectsRect([view convertRect:view.bounds toView:view.window], view.window.bounds);
}
+ (UIViewController *)owner:(UIView *)player state:(DYYYFullscreenPlayerState *)state {
    // 复用后原控制器可能仍在祖先层级，须重新查找最近的播放控制器，不能只验证从属关系。
    state.owner = nil;
    UIResponder *responder = player;
    for (NSUInteger i = 0; responder && i < 16; i++, responder = responder.nextResponder) {
        if ([responder isKindOfClass:[UIViewController class]]) {
            NSString *name = NSStringFromClass(responder.class);
            if ([name containsString:@"PlayVideoViewController"] || [self isImageContentController:(UIViewController *)responder]) {
                state.owner = (UIViewController *)responder;
                return state.owner;
            }
        }
    }
    return nil;
}
+ (UIView *)cellForPlayer:(UIView *)player owner:(UIViewController *)owner {
    UIView *cell = nil;
    for (UIView *view = player.superview; view && ![view isKindOfClass:[UIWindow class]]; view = view.superview) {
        if (([view isKindOfClass:[UITableViewCell class]] || [view isKindOfClass:[UICollectionViewCell class]]) &&
            [self view:view spansWidthOf:[self pagingViewForCell:view]]) cell = view;
    }
    return cell ?: owner.parentViewController.viewIfLoaded.superview ?: owner.viewIfLoaded.superview;
}
+ (CGRect)visibleRect:(CGRect)rect ofView:(UIView *)view inWindow:(UIWindow *)window {
    if (!window || view.window != window || ![DYYYFullscreenGeometry isUsablePlayerFrame:rect]) return CGRectNull;
    rect = [view convertRect:rect toView:window];
    CGFloat alpha = 1;
    for (UIView *ancestor = view; ancestor; ancestor = ancestor.superview) {
        alpha *= ancestor.alpha;
        if (ancestor.hidden || alpha < 0.01) return CGRectNull;
        if (ancestor == window) return CGRectIntersection(rect, window.bounds);
        if (ancestor != view && ancestor.clipsToBounds) {
            rect = CGRectIntersection(rect, [ancestor convertRect:ancestor.bounds toView:window]);
            if (CGRectIsEmpty(rect)) return CGRectNull;
        }
    }
    return CGRectNull;
}

// MARK: - 评论可见区域与作品归属

+ (CGRect)partialPanelForInner:(UIViewController *)inner outer:(UIViewController *)outer state:(DYYYFullscreenCommentState *)state {
    if (!inner) return CGRectNull;
    UIView *view = inner.viewIfLoaded;
    UIWindow *window = state.window;
    if (!window || view.window != window || ![view isDescendantOfView:state.outerView]) return CGRectNull;
    UIViewController *parent = inner.parentViewController;
    for (NSUInteger i = 0; parent && parent != outer && i < 32; i++) parent = parent.parentViewController;
    if (parent != outer) return CGRectNull;
    CGRect raw = [view convertRect:view.bounds toView:window];
    // 排除原生独立全屏；同页同作品的原位展开仍按评论面板处理，防止画面缩小。
    if (![DYYYFullscreenGeometry isUsablePlayerFrame:raw]) return CGRectNull;
    if (CGRectGetMinY(raw) <= CGRectGetMinY(window.bounds) + window.safeAreaInsets.top + 1 &&
        !DYYYCommentGlassOwnsExpansion(inner, outer)) return CGRectNull;
    CGRect rect = [self visibleRect:view.bounds ofView:view inWindow:window];
    return [DYYYFullscreenGeometry isUsablePlayerFrame:rect] ? rect : CGRectNull;
}
+ (BOOL)validCommentAttachment:(DYYYFullscreenCommentState *)state outer:(UIViewController *)outer window:(UIWindow *)window {
    UIView *root = outer.viewIfLoaded;
    return window && state.window == window && state.outerView == root && root.window == window &&
        CGRectEqualToRect(state.windowBounds, window.bounds) && UIEdgeInsetsEqualToEdgeInsets(state.safeArea, window.safeAreaInsets);
}
+ (CGRect)registeredPanel:(AWECommentContainerViewController *)outer state:(DYYYFullscreenCommentState *)state window:(UIWindow *)window {
    if (![self validCommentAttachment:state outer:outer window:window]) return CGRectNull;
    return [self partialPanelForInner:state.inner outer:outer state:state];
}
+ (CGRect)resolvePanelForComment:(AWECommentContainerViewController *)outer state:(DYYYFullscreenCommentState *)state {
    CGRect rect = [self registeredPanel:outer state:state window:state.window];
    if (!CGRectIsNull(rect)) return rect;
    state.inner = nil;
    if (!state.window) return CGRectNull;
    Class innerClass = NSClassFromString(@"AWECommentPanelContainerSwiftImpl.CommentContainerInnerViewController");
    if (!innerClass) return CGRectNull;
    // 只在外层生命周期或布局回调中查找子控制器。日常布局只核对弱引用，不遍历窗口。
    const NSUInteger limit = 32;
    NSMutableArray<UIViewController *> *queue = [NSMutableArray arrayWithObject:outer];
    for (NSUInteger i = 0; i < queue.count; i++) {
        UIViewController *child = queue[i];
        if (child != outer && [child isKindOfClass:innerClass]) {
            rect = [self partialPanelForInner:child outer:outer state:state];
            if (!CGRectIsNull(rect)) { state.inner = child; return rect; }
        }
        if (queue.count == limit) continue;
        for (UIViewController *nested in child.childViewControllers) {
            [queue addObject:nested];
            if (queue.count == limit) break;
        }
    }
    return CGRectNull;
}
+ (NSString *)itemIDForModel:(AWEAwemeModel *)model {
    if (![model isKindOfClass:NSClassFromString(@"AWEAwemeModel")] || ![model respondsToSelector:@selector(itemID)]) return nil;
    id identifier = model.itemID;
    return [identifier isKindOfClass:NSString.class] ? identifier : nil;
}
+ (BOOL)controller:(UIViewController *)controller descendsFrom:(UIViewController *)ancestor {
    if (!ancestor) return NO;
    for (NSUInteger i = 0; controller && i < 16; i++, controller = controller.parentViewController) {
        if (controller == ancestor) return YES;
    }
    return NO;
}
+ (BOOL)comment:(AWECommentContainerViewController *)outer ownsMedia:(UIView *)media owner:(UIViewController *)owner model:(AWEAwemeModel *)model cell:(UIView *)cell {
    NSString *itemID = [self itemIDForModel:model];
    if (!itemID.length || !owner || !cell || ![media isDescendantOfView:cell]) return NO;
    id interaction = [outer respondsToSelector:@selector(interactionViewController)] ? outer.interactionViewController : nil;
    AWEAwemeModel *panelModel = [outer respondsToSelector:@selector(model)] ? outer.model : nil;
    NSString *panelItem = [self itemIDForModel:panelModel];
    if (panelItem.length && ![panelItem isEqualToString:itemID]) return NO;
    id nativePlayer = [outer respondsToSelector:@selector(videoPlayer)] ? outer.videoPlayer : nil;
    if (nativePlayer == media || nativePlayer == owner) return YES;
    if ([interaction isKindOfClass:UIViewController.class]) {
        UIViewController *hud = interaction;
        UIView *hudView = hud.viewIfLoaded;
        if (hudView.window != media.window) return NO;
        NSString *hudItem = [hud respondsToSelector:@selector(model)] ? [self itemIDForModel:[(AWEPlayInteractionViewController *)hud model]] : nil;
        if (hudItem.length && ![hudItem isEqualToString:itemID]) return NO;
        if ([hudView isDescendantOfView:cell] || [self controller:owner descendsFrom:hud]) return YES;
        // 互动层已绑定另一单元格时，即使同一窗口中有相同作品标识也不匹配。
        UIView *hudCell = [self cellForPlayer:hudView owner:hud];
        if ([hudCell isKindOfClass:UITableViewCell.class] || [hudCell isKindOfClass:UICollectionViewCell.class]) return NO;
    }
    UIViewController *host = outer.parentViewController;
    return panelItem.length && host && host != media.window.rootViewController &&
        ![host isKindOfClass:UINavigationController.class] && ![host isKindOfClass:UITabBarController.class] &&
        [self controller:owner descendsFrom:host];
}
+ (CGRect)panelInWindow:(UIWindow *)window viewport:(CGRect)viewport media:(UIView *)media owner:(UIViewController *)owner model:(AWEAwemeModel *)model cell:(UIView *)cell {
    if (![DYYYFullscreenGeometry isUsablePlayerFrame:viewport]) return CGRectNull;
    CGRect result = CGRectNull;
    NSMapTable *comments = [self comments];
    for (AWECommentContainerViewController *outer in comments) {
        CGRect rect = [self registeredPanel:outer state:[comments objectForKey:outer] window:window];
        if (CGRectIsNull(rect) || CGRectGetMinY(rect) <= CGRectGetMinY(viewport) + 1 || !CGRectIntersectsRect(rect, viewport) ||
            CGRectGetMinX(rect) > CGRectGetMinX(viewport) + 1 || CGRectGetMaxX(rect) < CGRectGetMaxX(viewport) - 1 ||
            ![self comment:outer ownsMedia:media owner:owner model:model cell:cell]) continue;
        if (CGRectIsNull(result) || CGRectGetMinY(rect) < CGRectGetMinY(result)) result = rect;
    }
    return result;
}
+ (BOOL)hasCommentInWindow:(UIWindow *)window {
    if (![NSThread isMainThread] || !window) return NO;
    NSMapTable *comments = [self comments];
    for (AWECommentContainerViewController *outer in comments) {
        if (!CGRectIsNull([self registeredPanel:outer state:[comments objectForKey:outer] window:window])) return YES;
    }
    return NO;
}
+ (BOOL)hasCommentForInteractionController:(UIViewController *)controller {
    if (![NSThread isMainThread] || !controller.viewIfLoaded.window) return NO;
    UIWindow *window = controller.viewIfLoaded.window;
    NSMapTable *comments = [self comments];
    for (AWECommentContainerViewController *outer in comments) {
        if (![outer respondsToSelector:@selector(interactionViewController)] || outer.interactionViewController != controller) continue;
        if (!CGRectIsNull([self registeredPanel:outer state:[comments objectForKey:outer] window:window])) return YES;
    }
    return NO;
}

// MARK: - 播放器换绑与原生位置记录

+ (UIViewController *)synchronizePlayer:(UIView *)player state:(DYYYFullscreenPlayerState *)state {
    UIViewController *owner = [self owner:player state:state];
    AWEAwemeModel *model = [owner respondsToSelector:@selector(model)] ? [(AWEPlayVideoViewController *)owner model] : nil;
    id content = [model respondsToSelector:@selector(video)] ? model.video : nil;
    id identifier = [model respondsToSelector:@selector(itemID)] ? model.itemID : nil;
    NSString *itemID = [identifier isKindOfClass:NSString.class] ? identifier : nil;
    content = content ?: model;
    UIView *cell = [self cellForPlayer:player owner:owner];
    BOOL canCache = model && content && itemID.length && player.window && player.superview && cell && cell.window == player.window &&
        CGAffineTransformIsIdentity(player.transform) && CGAffineTransformIsIdentity(player.superview.transform) &&
        CGAffineTransformIsIdentity(cell.transform);
    BOOL sameItem = state.playerItemID == itemID || [state.playerItemID isEqualToString:itemID];
    // 作品标识、绑定对象和坐标系都须一致。换绑后不能把旧视图上的避让结果当成新作品的原生位置。
    if (!canCache || state.playerOwner != owner || state.playerModel != model || state.playerContent != content || !sameItem ||
        state.playerCell != cell || state.playerSuperview != player.superview || state.playerWindow != player.window ||
        !CGRectEqualToRect(state.playerSuperviewBounds, player.superview.bounds) || !CGSizeEqualToSize(state.playerCellSize, cell.bounds.size)) {
        state.awaitingNativeFrame = [DYYYFullscreenGeometry awaitsNativePlayerFrame:state.awaitingNativeFrame
            adjusted:state.adjusted current:player.frame lastApplied:state.lastAppliedFrame];
        state.hasNativeFrame = NO;
        state.adjusted = NO;
        state.hasNormalWindowFrame = NO;
        state.normalRenderSize = CGSizeZero;
        state.normalWindow = nil;
        state.normalCell = nil;
    }
    state.awaitingNativeFrame = [DYYYFullscreenGeometry awaitsNativePlayerFrame:state.awaitingNativeFrame
        adjusted:NO current:player.frame lastApplied:state.lastAppliedFrame];
    state.playerOwner = owner;
    state.playerModel = model;
    state.playerContent = content;
    state.playerItemID = itemID;
    state.playerCell = cell;
    state.playerSuperview = player.superview;
    state.playerWindow = player.window;
    state.playerSuperviewBounds = player.superview.bounds;
    state.playerCellSize = cell.bounds.size;
    state.playerCanCache = canCache;
    return owner;
}
+ (void)rememberNativeFrame:(CGRect)frame forPlayer:(UIView *)player state:(DYYYFullscreenPlayerState *)state {
    UIView *cell = state.playerCell;
    UIWindow *window = player.window;
    BOOL valid = state.playerCanCache && !state.awaitingNativeFrame && cell && cell.window == window &&
        window && player.superview && [DYYYFullscreenGeometry isUsablePlayerFrame:frame];
    if (!valid) {
        state.hasNormalWindowFrame = NO;
        return;
    }
    CGRect normal = [player.superview convertRect:frame toView:window];
    CGRect reference = [cell convertRect:cell.bounds toView:window];
    if (![DYYYFullscreenGeometry isUsablePlayerFrame:normal] || ![DYYYFullscreenGeometry isUsablePlayerFrame:reference]) {
        state.hasNormalWindowFrame = NO;
        return;
    }
    state.normalWindowFrame = normal;
    state.normalCell = cell;
    state.normalCellWindowFrame = reference;
    state.hasNormalWindowFrame = YES;
    state.normalWindow = window;
}
+ (CGRect)normalFrameForPlayer:(UIView *)player state:(DYYYFullscreenPlayerState *)state {
    UIView *cell = state.playerCell;
    UIWindow *window = player.window;
    if (!state.hasNormalWindowFrame || !window || state.normalWindow != window || state.normalCell != cell ||
        cell.window != window || !player.superview) return CGRectNull;
    CGRect reference = [cell convertRect:cell.bounds toView:window];
    CGRect normal = [DYYYFullscreenGeometry translateRect:state.normalWindowFrame fromReference:state.normalCellWindowFrame toReference:reference];
    if (CGRectIsNull(normal)) return CGRectNull;
    CGRect local = [player.superview convertRect:normal fromView:window];
    return [DYYYFullscreenGeometry isUsablePlayerFrame:local] ? local : CGRectNull;
}

// MARK: - 视频避让评论面板与关闭后恢复

+ (CGRect)viewportForCell:(UIView *)cell window:(UIWindow *)window {
    return [self visibleRect:cell.bounds ofView:cell inWindow:window];
}
+ (CGRect)viewport:(CGRect)viewport abovePanel:(CGRect)panel inWindow:(UIWindow *)window {
    if (CGRectIsNull(panel)) return CGRectNull;
    CGRect safe = UIEdgeInsetsInsetRect(window.bounds, UIEdgeInsetsMake(window.safeAreaInsets.top, window.safeAreaInsets.left, 0, window.safeAreaInsets.right));
    viewport = CGRectIntersection(viewport, safe);
    return [DYYYFullscreenGeometry unoccludedViewport:viewport top:CGRectGetMinY(viewport) panel:panel gap:0];
}
+ (BOOL)playerHasComment:(UIView *)player state:(DYYYFullscreenPlayerState *)state {
    if (![self comments].count) return NO;
    UIWindow *window = player.window;
    UIView *cell = state.playerCell;
    return !CGRectIsNull([self panelInWindow:window viewport:[self viewportForCell:cell window:window]
        media:player owner:state.playerOwner model:state.playerModel cell:cell]);
}
+ (CGRect)targetForPlayer:(UIView *)player native:(CGRect)native state:(DYYYFullscreenPlayerState *)state {
    if (!DYYYGetBool(@"DYYYEnableFullScreen") || ![self visible:player] ||
        !state.playerCanCache || state.awaitingNativeFrame || !state.hasNativeFrame) return native;
    UIWindow *window = player.window;
    UIViewController *owner = state.playerOwner;
    if (![self usesFullscreenLayoutForController:owner]) return native;
    if ([self isImageContentController:owner]) {
        state.hasNormalWindowFrame = NO;
        state.normalRenderSize = CGSizeZero;
        return native;
    }
    UIView *cell = state.playerCell;
    if (!owner || !cell || cell.window != window || !player.superview) return native;
    CGRect viewport = [self viewportForCell:cell window:window];
    CGRect panel = [self panelInWindow:window viewport:viewport media:player owner:owner model:state.playerModel cell:cell];
    BOOL activeComment = !CGRectIsNull(panel);
    if (!activeComment) {
        // 普通播放只记录当前作品的原生布局，不按容器尺寸、互动层高度或画面比例改写。
        [self rememberNativeFrame:native forPlayer:player state:state];
        return native;
    }
    if (DYYYGetBool(@"DYYYEnableCommentBlur")) {
        CGRect normal = [self normalFrameForPlayer:player state:state];
        return CGRectIsNull(normal) ? native : normal;
    }
    CGSize media = CGSizeZero;
    if ([owner respondsToSelector:@selector(getPlayerVideoSize)]) media = [(AWEPlayVideoViewController *)owner getPlayerVideoSize];
    if (media.width <= 0 || media.height <= 0) return native;
    // 按实际渲染比例适配状态栏下沿至评论面板的可用区，不改渲染层。
    CGSize rendered = state.normalRenderSize;
    if (state.hasNormalWindowFrame && state.normalWindow == window && rendered.width > 0 && rendered.height > 0) media = rendered;
    CGRect available = [self viewport:viewport abovePanel:panel inWindow:window];
    CGRect fit = [DYYYFullscreenGeometry aspectFit:media inRect:available];
    return CGRectIsNull(fit) ? native : [player.superview convertRect:fit fromView:window];
}
+ (CGRect)frameForPlayer:(UIView *)player proposed:(CGRect)frame {
    if (![NSThread isMainThread]) return frame;
    DYYYFullscreenPlayerState *state = [self state:player];
    if (state.applying) return frame;
    [self synchronizePlayer:player state:state];
    if (!state.playerCanCache || ![DYYYFullscreenGeometry isUsablePlayerFrame:frame]) {
        state.hasNativeFrame = NO;
        state.adjusted = NO;
        state.hasNormalWindowFrame = NO;
        state.normalRenderSize = CGSizeZero;
        return frame;
    }
    // 当前作品已通过原生设置方法传入新布局，复用后无需再等待原生值。
    state.awaitingNativeFrame = NO;
    state.nativeFrame = frame;
    state.hasNativeFrame = YES;
    CGRect target = [self targetForPlayer:player native:frame state:state];
    state.lastAppliedFrame = target;
    state.adjusted = !CGRectEqualToRect(target, frame);
    return target;
}
+ (void)preparePlayer:(UIView *)player {
    if (![NSThread isMainThread]) return;
    DYYYFullscreenPlayerState *state = [self state:player];
    if (state.applying) return;
    [[self players] addObject:player];
    UIViewController *owner = [self owner:player state:state];
    [self layoutPlayerContainer:owner.parentViewController];
    owner = [self synchronizePlayer:player state:state];
    if ([self isImageContentController:owner]) {
        state.hasNativeFrame = NO;
        state.adjusted = NO;
        state.hasNormalWindowFrame = NO;
        state.normalRenderSize = CGSizeZero;
        return;
    }
    if (!state.playerCanCache || state.awaitingNativeFrame) return;
    CGRect current = player.frame;
    if (![DYYYFullscreenGeometry isUsablePlayerFrame:current]) {
        state.hasNativeFrame = NO;
        state.adjusted = NO;
        state.hasNormalWindowFrame = NO;
        state.normalRenderSize = CGSizeZero;
        return;
    }
    CGRect savedNative = state.nativeFrame;
    BOOL canRestore = state.hasNativeFrame && state.adjusted && CGRectEqualToRect(current, state.lastAppliedFrame);
    if (canRestore && DYYYGetBool(@"DYYYEnableFullScreen") && ![self playerHasComment:player state:state]) {
        savedNative = [self normalFrameForPlayer:player state:state];
        // 坐标系已不可比时，等待新的原生布局，不把避让结果当成原生值。
        canRestore = [DYYYFullscreenGeometry isUsablePlayerFrame:savedNative];
        if (!canRestore) {
            state.awaitingNativeFrame = YES;
            state.adjusted = NO;
            return;
        }
    }
    // 只有当前 frame 仍等于本模块最后写入的值，才可撤销避让。
    // 若原生已通过 bounds、center 或转场更新布局，以实际 frame 为准。
    CGRect native = [DYYYFullscreenGeometry nativePlayerFrameForLayout:current savedNative:savedNative
        lastApplied:state.lastAppliedFrame adjusted:canRestore];
    state.nativeFrame = native;
    state.hasNativeFrame = YES;
    CGRect target = [self targetForPlayer:player native:native state:state];
    state.lastAppliedFrame = target;
    state.adjusted = !CGRectEqualToRect(target, native);
    if (!CGRectEqualToRect(current, target)) {
        state.applying = YES;
        @try {
            player.frame = target;
        } @finally {
            state.applying = NO;
        }
    }
}
+ (UIView *)renderView:(UIView *)player {
    for (UIView *view in player.subviews) {
        NSString *name = NSStringFromClass(view.class);
        if ([name hasPrefix:@"TTMetal"] || [name containsString:@"RenderView"]) return view;
    }
    return nil;
}
#pragma mark - 媒体容器

+ (BOOL)isDetailVideoContainerController:(UIViewController *)controller {
    if (!controller || ![self usesDetailLayoutForController:controller]) return NO;
    UIViewController *detailCell = controller.parentViewController;
    Class detailCellClass = NSClassFromString(@"AWEAwemeDetailCellViewController");
    if (!detailCell || (detailCellClass ? ![detailCell isKindOfClass:detailCellClass] :
        ![NSStringFromClass(detailCell.class) containsString:@"AwemeDetailCellViewController"])) return NO;
    NSString *name = NSStringFromClass(controller.class);
    BOOL videoController = [name containsString:@"PlayVideoViewController"] ||
        [name containsString:@"PlayerViewController_Merge"];
    UIView *root = controller.viewIfLoaded;
    UIView *detailRoot = detailCell.viewIfLoaded;
    return videoController && root && root.window && detailRoot &&
        (root == detailRoot || [root isDescendantOfView:detailRoot]);
}
+ (void)yieldMediaHost:(UIView *)host state:(DYYYFullscreenPlayerState *)state frame:(CGRect)frame {
    state.mediaHost = NO;
    state.yieldedMediaHostParent = host.superview;
    state.yieldedMediaHostController = state.mediaHostController;
    state.yieldedMediaHostWindow = host.window;
    state.yieldedMediaHostFrame = frame;
}
+ (UIViewController *)currentDetailCellForPage:(AWEAwemeDetailTableViewController *)page window:(UIWindow *)window {
    if (!window || page.viewIfLoaded.window != window || [self hasCommentInWindow:window] ||
        ![page respondsToSelector:@selector(currentCell)]) return nil;
    UITableViewCell *cell = page.currentCell;
    if (![cell isKindOfClass:UITableViewCell.class] || cell.window != window ||
        ![cell respondsToSelector:@selector(viewController)]) return nil;
    UIViewController *detailCell = [(AWEAwemeDetailTableViewCell *)cell viewController];
    if (![detailCell isKindOfClass:UIViewController.class] || detailCell.viewIfLoaded.window != window) return nil;
    id interaction = [detailCell respondsToSelector:@selector(interactionController)] ?
        [(AWEAwemeDetailCellViewController *)detailCell interactionController] : nil;
    for (NSString *name in @[@"isCommentVCShowing", @"isCommentListShowing"]) {
        SEL selector = NSSelectorFromString(name);
        if (![interaction respondsToSelector:selector]) continue;
        BOOL (*showing)(id, SEL) = (BOOL (*)(id, SEL))[interaction methodForSelector:selector];
        if (showing(interaction, selector)) return nil;
    }
    return detailCell;
}
+ (BOOL)detailZoomPreservesParent:(UIView *)parent controller:(UIViewController *)controller window:(UIWindow *)window {
    AWEAwemeDetailTableViewController *page = [self detailPageForController:controller];
    UIView *root = page.viewIfLoaded;
    if (!root || CGAffineTransformIsIdentity(root.transform) ||
        ![page respondsToSelector:@selector(activeBottomBar)] || page.activeBottomBar) return NO;
    UIViewController *cell = [self currentDetailCellForPage:page window:window];
    if (!cell || cell != controller.parentViewController || ![cell respondsToSelector:@selector(videoController)] ||
        [(AWEAwemeDetailCellViewController *)cell videoController] != controller ||
        [self isImageContentController:cell]) return NO;

    // 转场容器可能抵消页面缩放。按父视图四角在窗口中的实际位置判断，不使用缩放中的 page.frame。
    CGRect local = parent.bounds;
    if (![DYYYFullscreenGeometry isUsablePlayerFrame:local]) return NO;
    CGFloat x0 = CGRectGetMinX(local), x1 = CGRectGetMaxX(local);
    CGFloat y0 = CGRectGetMinY(local), y1 = CGRectGetMaxY(local);
    return [DYYYFullscreenGeometry isCompensatedDetailZoom:root.transform local:local viewport:window.bounds
        topLeft:[parent convertPoint:CGPointMake(x0, y0) toView:window]
        topRight:[parent convertPoint:CGPointMake(x1, y0) toView:window]
        bottomLeft:[parent convertPoint:CGPointMake(x0, y1) toView:window]
        bottomRight:[parent convertPoint:CGPointMake(x1, y1) toView:window]];
}
+ (void)applyMediaHost:(UIView *)host controller:(UIViewController *)controller
                window:(UIWindow *)window target:(CGRect)target enabled:(BOOL)enabled detail:(BOOL)detail {
    UIView *parent = host.superview;
    if (![NSThread isMainThread] || !host || !controller || !window || host.window != window || !parent) return;
    DYYYFullscreenPlayerState *state = objc_getAssociatedObject(host, @selector(state:));
    if (state.applying || (!enabled && !state.mediaHost)) return;
    if (!state) state = [self state:host];
    CGRect current = host.frame;
    BOOL finiteTarget = !CGRectIsEmpty(target) && !CGRectIsNull(target) && !CGRectIsInfinite(target) &&
        isfinite(target.origin.x) && isfinite(target.origin.y) && isfinite(target.size.width) && isfinite(target.size.height);
    BOOL finiteParent = !CGRectIsEmpty(parent.bounds) && !CGRectIsNull(parent.bounds) && !CGRectIsInfinite(parent.bounds) &&
        isfinite(parent.bounds.origin.x) && isfinite(parent.bounds.origin.y) &&
        isfinite(parent.bounds.size.width) && isfinite(parent.bounds.size.height);
    BOOL sameBinding = state.mediaHostParent == parent && state.mediaHostController == controller &&
        state.mediaHostWindow == window && CGRectEqualToRect(state.mediaHostParentBounds, parent.bounds);
    BOOL sameYieldedBinding = state.yieldedMediaHostParent == parent &&
        state.yieldedMediaHostController == controller && state.yieldedMediaHostWindow == window;
    if (detail) {
        // 宿主或直接父视图正在变换时不改布局。仅当转场容器抵消了外层页面缩放，
        // 且父视图坐标仍稳定时，才可按原路径设置尺寸。
        for (UIView *ancestor = host; ancestor && ancestor != window; ancestor = ancestor.superview) {
            if (CGAffineTransformIsIdentity(ancestor.transform)) continue;
            BOOL stable = ancestor != host && ancestor != parent &&
                [self detailZoomPreservesParent:parent controller:controller window:window];
            if (!stable) {
                if (state.mediaHost) [self yieldMediaHost:host state:state frame:current];
                return;
            }
            break;
        }
    }
    if (state.mediaHost) {
        if (sameBinding) {
            if (!enabled) {
                BOOL owns = CGRectEqualToRect(current, state.fullscreenHostFrame);
                CGRect restore = state.nativeHostFrame;
                state.mediaHost = NO;
                if (owns) {
                    state.applying = YES;
                    @try { host.frame = restore; } @finally { state.applying = NO; }
                }
                return;
            }
            if (CGRectEqualToRect(current, state.fullscreenHostFrame)) return;
            // 原生已在设置方法之外改动布局，保留实际值，不覆盖为旧全屏位置。
            [self yieldMediaHost:host state:state frame:current];
            return;
        }
        if (CGRectEqualToRect(current, state.fullscreenHostFrame)) {
            [self yieldMediaHost:host state:state frame:current];
            return; // 换绑后不能把旧全屏位置当作新绑定的原生值。
        }
        state.mediaHost = NO; // 已有不同于旧全屏结果的原生值，可据此建立新绑定。
    }
    if (sameYieldedBinding && CGRectEqualToRect(current, state.yieldedMediaHostFrame)) {
        // 本次保留原生布局，等下一次布局再判断是否接管。
        state.yieldedMediaHostParent = nil;
        state.yieldedMediaHostController = nil;
        state.yieldedMediaHostWindow = nil;
        state.yieldedMediaHostFrame = CGRectNull;
        return;
    }
    if (state.yieldedMediaHostParent || state.yieldedMediaHostController || state.yieldedMediaHostWindow) {
        // 重新判断绑定时，旧全屏结果不能当作新的原生输入。
        if (CGRectEqualToRect(current, state.fullscreenHostFrame)) return;
        state.yieldedMediaHostParent = nil;
        state.yieldedMediaHostController = nil;
        state.yieldedMediaHostWindow = nil;
        state.yieldedMediaHostFrame = CGRectNull;
    }
    if (!enabled || !finiteTarget || !finiteParent || !CGAffineTransformIsIdentity(host.transform) ||
        !CGAffineTransformIsIdentity(parent.transform) || ![self view:host spansWidthOf:parent] ||
        ![DYYYFullscreenGeometry isUsablePlayerFrame:current]) return;
    if (detail) {
        CGSize windowSize = window.bounds.size;
        if (!windowSize.width || !windowSize.height || target.size.width > windowSize.width * 1.25 + 2 ||
            target.size.height > windowSize.height * 1.25 + 2 ||
            fabs(current.origin.x - target.origin.x) > 1 || fabs(current.origin.y - target.origin.y) > 1 ||
            fabs(current.size.width - target.size.width) > 1 ||
            current.size.height < target.size.height * 0.5 || current.size.height > target.size.height + 1 ||
            target.size.height - current.size.height > windowSize.height) return;
    }
    state.nativeHostFrame = current;
    state.fullscreenHostFrame = target;
    state.mediaHostParent = parent;
    state.mediaHostController = controller;
    state.mediaHostWindow = window;
    state.mediaHostParentBounds = parent.bounds;
    state.mediaHost = YES;
    state.owner = controller;
    state.normalWindow = window;
    if (!CGRectEqualToRect(current, target)) {
        state.applying = YES;
        @try { host.frame = target; } @finally { state.applying = NO; }
    }
}
+ (void)detailPageDidAppear:(UIViewController *)controller {
    if (![NSThread isMainThread] || !controller || !DYYYGetBool(@"DYYYEnableFullScreen") ||
        ![self usesDetailLayoutForController:controller]) return;
    UIWindow *window = controller.viewIfLoaded.window;
    UIViewController *detailCell = [self currentDetailCellForPage:(AWEAwemeDetailTableViewController *)controller window:window];
    if (!detailCell) return;

    // 复用当前详情单元格的直接播放子控制器入口，不遍历视图树，也不直接改写播放器 frame。
    for (UIViewController *child in detailCell.childViewControllers) {
        NSString *className = NSStringFromClass(child.class);
        if (![className containsString:@"Merge"] && ![className containsString:@"PlayVideoViewController"]) continue;
        if (child.viewIfLoaded.window != window) continue;
        [self layoutDetailVideoContainer:child];
    }
}
+ (void)layoutDetailVideoContainer:(UIViewController *)controller {
    if (![NSThread isMainThread] || ![self isDetailVideoContainerController:controller]) return;
    [self layoutPlayerContainer:controller];
}
+ (void)layoutPlayerContainer:(UIViewController *)controller {
    if (!NSThread.isMainThread || !controller) return;
    Class pureListClass = NSClassFromString(@"AFDPureModePageListViewController");
    BOOL pureModeList = pureListClass && [controller isKindOfClass:pureListClass];
    BOOL detailVideo = [self isDetailVideoContainerController:controller];
    if (!pureModeList && !detailVideo && ![controller respondsToSelector:@selector(contentView)]) return;
    UIView *view = controller.viewIfLoaded;
    if (!view || !view.window || !view.superview) return;
    UIWindow *window = view.window;
    BOOL enabled = DYYYGetBool(@"DYYYEnableFullScreen") && [self usesFullscreenLayoutForController:controller];
    UIView *content = nil;
    if (!pureModeList && [controller respondsToSelector:@selector(contentView)])
        content = [(AWEDPlayerViewController_Merge *)controller contentView];
    // 仅处理当前控制器下的视图，避免通过旧 contentView 引用改写其他宿主。
    if (content && (content == view || ![content isDescendantOfView:view])) content = nil;
    for (NSUInteger index = 0; index < (content ? 2u : 1u); ++index) {
        UIView *host = index == 0 ? view : content;
        UIView *parent = host.superview;
        if (!parent || CGRectIsEmpty(parent.bounds)) continue;
        if (!detailVideo && !pureModeList && ![self view:host spansWidthOf:parent]) continue;
        CGRect target = parent.bounds;
        [self applyMediaHost:host controller:controller window:window target:target enabled:enabled detail:detailVideo];
    }
}

// 渲染布局完成后记录画面尺寸，供评论避让使用。
+ (void)finishPlayer:(UIView *)player {
    if (![NSThread isMainThread]) return;
    DYYYFullscreenPlayerState *state = [self state:player];
    UIViewController *owner = [self owner:player state:state];
    [self layoutPlayerContainer:owner.parentViewController];
    owner = [self synchronizePlayer:player state:state];
    if (!state.playerCanCache || state.awaitingNativeFrame) return;
    if (![self usesFullscreenLayoutForController:owner] || [self isImageContentController:owner]) return;
    BOOL fullscreen = DYYYGetBool(@"DYYYEnableFullScreen");
    BOOL activeComment = fullscreen && [self playerHasComment:player state:state];
    if (activeComment && DYYYGetBool(@"DYYYEnableCommentBlur")) [self preparePlayer:player];
    UIView *render = [self renderView:player];
    if (fullscreen && !activeComment && state.hasNormalWindowFrame && render.bounds.size.width > 0 && render.bounds.size.height > 0) {
        state.normalRenderSize = render.bounds.size;
    }
}

// MARK: - 图文画面识别与换绑

+ (DYYYFullscreenImageState *)imageState:(UIView *)view {
    DYYYFullscreenImageState *state = objc_getAssociatedObject(view, @selector(imageState:));
    if (!state) {
        state = [DYYYFullscreenImageState new];
        objc_setAssociatedObject(view, @selector(imageState:), state, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    }
    return state;
}
+ (UIImageView *)artworkViewForImage:(UIView *)view {
    static Class imageClass;
    static Ivar artworkIvar;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        imageClass = NSClassFromString(@"BDMultiContentContainer.ImageContentView");
        Ivar ivar = imageClass ? class_getInstanceVariable(imageClass, "imageContentView") : NULL;
        const char *type = ivar ? ivar_getTypeEncoding(ivar) : NULL;
        if (type && *type == '@') artworkIvar = ivar;
    });
    // 加载图、装饰层和封面可能同时存在，不能直接选第一个 UIImageView。
    id art = artworkIvar && [view isKindOfClass:imageClass] ? object_getIvar(view, artworkIvar) : nil;
    return [art isKindOfClass:UIImageView.class] && [art isDescendantOfView:view] ? art : nil;
}
+ (BOOL)usableImageTransform:(CGAffineTransform)transform {
    // 保留原生旋转、镜像和非等比缩放。
    return isfinite(transform.a) && transform.a > 0 && transform.a == transform.d &&
        transform.b == 0 && transform.c == 0 && isfinite(transform.tx) && isfinite(transform.ty);
}
+ (CGRect)artRectForImage:(UIImageView *)art inView:(UIView *)view {
    if (!art.image || ![DYYYFullscreenGeometry isUsablePlayerFrame:art.bounds]) return CGRectNull;
    CGRect rect = art.bounds;
    switch (art.contentMode) {
        case UIViewContentModeScaleAspectFit:
            rect = [DYYYFullscreenGeometry aspectFit:art.image.size inRect:rect];
            break;
        case UIViewContentModeScaleToFill:
            break;
        case UIViewContentModeScaleAspectFill:
            if (art.clipsToBounds) break;
            return CGRectNull;
        default:
            return CGRectNull;
    }
    if (CGRectIsNull(rect)) return CGRectNull;
    rect = [art convertRect:rect toView:view];
    for (UIView *ancestor = art; ancestor && ancestor != view; ancestor = ancestor.superview) {
        if (ancestor.hidden || ancestor.alpha < 0.01 || ![self usableImageTransform:ancestor.transform]) return CGRectNull;
        if ([ancestor isKindOfClass:UIScrollView.class]) {
            UIScrollView *scroll = (UIScrollView *)ancestor;
            if (scroll.isZooming || fabs(scroll.zoomScale - 1) > 0.001) return CGRectNull;
        }
        if (ancestor.clipsToBounds) rect = CGRectIntersection(rect, [ancestor convertRect:ancestor.bounds toView:view]);
    }
    if (view.clipsToBounds) rect = CGRectIntersection(rect, view.bounds);
    return [DYYYFullscreenGeometry isUsablePlayerFrame:rect] ? rect : CGRectNull;
}
+ (BOOL)synchronizeImage:(UIView *)view state:(DYYYFullscreenImageState *)state {
    UIWindow *window = view.window;
    UIView *host = view.superview;
    UIViewController *owner = window ? [DYYYUtils firstAvailableViewControllerFromView:view] : nil;
    UIView *cell = [self cellForPlayer:view owner:owner];
    UIImageView *art = [self artworkViewForImage:view];
    UIImage *artwork = art.image;
    CGRect artRect = [self artRectForImage:art inView:view];
    AWEAwemeModel *model = nil;
    Class slidesClass = NSClassFromString(@"AFDSlidesView");
    for (UIView *ancestor = host; ancestor && ancestor != cell; ancestor = ancestor.superview) {
        if (slidesClass && [ancestor isKindOfClass:slidesClass] && [ancestor respondsToSelector:@selector(model)]) {
            model = [(AFDSlidesView *)ancestor model];
            break;
        }
    }
    if (![self itemIDForModel:model].length) {
        for (UIViewController *controller = owner; controller && [controller.viewIfLoaded isDescendantOfView:cell]; controller = controller.parentViewController) {
            if (![controller respondsToSelector:@selector(model)]) continue;
            AWEAwemeModel *candidate = [(AWEPlayInteractionViewController *)controller model];
            if ([self itemIDForModel:candidate].length) { model = candidate; break; }
        }
    }
    NSString *itemID = [self itemIDForModel:model];
    CGPoint anchor = view.layer.anchorPoint;
    BOOL valid = owner && cell && cell.window == window && [view isDescendantOfView:cell] && window && host && artwork && itemID.length &&
        !CGRectIsNull(artRect) && anchor.x == 0.5 && anchor.y == 0.5 && [DYYYFullscreenGeometry isUsablePlayerFrame:view.bounds];
    if (!valid || state.owner != owner || state.model != model || ![state.itemID isEqualToString:itemID] || state.artView != art ||
        state.artwork != artwork || state.cell != cell || state.host != host || state.window != window ||
        !CGRectEqualToRect(state.artRect, artRect) || !CGRectEqualToRect(state.bounds, view.bounds) ||
        !CGRectEqualToRect(state.hostBounds, host.bounds) || !CGSizeEqualToSize(state.cellSize, cell.bounds.size) ||
        !CGRectEqualToRect(state.windowBounds, window.bounds) || !UIEdgeInsetsEqualToEdgeInsets(state.safeArea, window.safeAreaInsets)) {
        // 复用时不能把上个作品残留的避让变换当成新作品关闭评论时的原生变换。
        state.awaitingNativeTransform = state.awaitingNativeTransform || state.adjusted;
        state.adjusted = NO;
        state.hasClosedTransform = NO;
    }
    state.awaitingNativeTransform = state.awaitingNativeTransform && CGAffineTransformEqualToTransform(view.transform, state.lastAppliedTransform);
    state.owner = owner;
    state.model = model;
    state.itemID = itemID;
    state.artView = art;
    state.artwork = artwork;
    state.artRect = artRect;
    state.cell = cell;
    state.host = host;
    state.window = window;
    state.bounds = view.bounds;
    state.hostBounds = host.bounds;
    state.cellSize = cell.bounds.size;
    state.windowBounds = window.bounds;
    state.safeArea = window.safeAreaInsets;
    return valid;
}

// MARK: - 图文避让与原生变换恢复

+ (CGAffineTransform)targetForImageView:(UIView *)view native:(CGAffineTransform)native state:(DYYYFullscreenImageState *)state restoring:(BOOL)restoring {
    if (!DYYYGetBool(@"DYYYEnableFullScreen") || ![self usesFullscreenLayoutForController:state.owner]) {
        state.hasClosedTransform = NO;
        return native;
    }
    if (![self usableImageTransform:native] || ![self visible:view]) {
        state.hasClosedTransform = NO;
        return native;
    }
    UIWindow *window = state.window;
    CGRect viewport = [self comments].count ? [self viewportForCell:state.cell window:window] : CGRectNull;
    CGRect panel = [self panelInWindow:window viewport:viewport media:view owner:state.owner model:state.model cell:state.cell];
    if (CGRectIsNull(panel)) {
        if (restoring && state.hasClosedTransform) return state.closedTransform;
        state.closedTransform = native;
        state.hasClosedTransform = YES;
        return native;
    }
    if (DYYYGetBool(@"DYYYEnableCommentBlur")) return state.hasClosedTransform ? state.closedTransform : native;
    CGRect available = [self viewport:viewport abovePanel:panel inWindow:window];
    if (CGRectIsNull(available)) return native;
    CGRect local = [state.host convertRect:available fromView:window];
    if (![DYYYFullscreenGeometry isUsablePlayerFrame:local]) return native;
    CGAffineTransform fit = [DYYYFullscreenGeometry aspectFitTransformForBounds:view.bounds contentRect:state.artRect center:view.center inRect:local];
    return [self usableImageTransform:fit] ? fit : native;
}
+ (CGAffineTransform)transformForImageView:(UIView *)view proposed:(CGAffineTransform)transform {
    if (![NSThread isMainThread]) return transform;
    DYYYFullscreenImageState *state = [self imageState:view];
    if (state.applying) return transform;
    BOOL valid = [self synchronizeImage:view state:state];
    state.awaitingNativeTransform = NO; // 当前绑定已收到原生设置方法传入的变换。
    state.nativeTransform = transform;
    CGAffineTransform target = valid ? [self targetForImageView:view native:transform state:state restoring:NO] : transform;
    state.lastAppliedTransform = target;
    state.adjusted = !CGAffineTransformEqualToTransform(target, transform);
    return target;
}
+ (void)layoutImageView:(UIView *)view {
    if (![NSThread isMainThread]) return;
    DYYYFullscreenImageState *state = [self imageState:view];
    if (state.applying || ![self synchronizeImage:view state:state] || state.awaitingNativeTransform) return;
    [[self images] addObject:view];
    CGAffineTransform current = view.transform;
    BOOL owns = state.adjusted && CGAffineTransformEqualToTransform(current, state.lastAppliedTransform);
    CGAffineTransform native = owns ? state.nativeTransform : current;
    CGAffineTransform target = [self targetForImageView:view native:native state:state restoring:owns];
    state.nativeTransform = native;
    state.lastAppliedTransform = target;
    state.adjusted = !CGAffineTransformEqualToTransform(target, native);
    if (!CGAffineTransformEqualToTransform(current, target)) {
        state.applying = YES;
        @try {
            view.transform = target;
        } @finally {
            state.applying = NO;
        }
    }
}

// MARK: - 评论显隐与跨窗口刷新

+ (void)invalidateCommentMediaInWindow:(UIWindow *)window {
    // 按窗口合并同一轮刷新。面板换窗时，旧窗口也要重排，才能撤销原有避让。
    if (!window) return;
    static NSHashTable<UIWindow *> *windows;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ windows = [NSHashTable weakObjectsHashTable]; });
    BOOL scheduled = windows.count > 0;
    [windows addObject:window];
    if (scheduled) return;
    dispatch_async(dispatch_get_main_queue(), ^{
        NSArray<UIWindow *> *affected = windows.allObjects;
        [windows removeAllObjects];
        for (UIView *player in [self players].allObjects) if (player.window && [affected containsObject:player.window]) [player setNeedsLayout];
        for (UIView *image in [self images].allObjects) if (image.window && [affected containsObject:image.window]) [image setNeedsLayout];
    });
}
+ (void)commentController:(UIViewController *)controller visible:(BOOL)visible {
    if (![NSThread isMainThread] || ![controller isKindOfClass:NSClassFromString(@"AWECommentContainerViewController")]) return;
    AWECommentContainerViewController *outer = (AWECommentContainerViewController *)controller;
    NSMapTable *comments = [self comments];
    DYYYFullscreenCommentState *state = [comments objectForKey:outer];
    UIWindow *previous = state.window;
    UIView *view = visible ? outer.viewIfLoaded : nil;
    UIWindow *window = view.window;
    if (!window || outer.isBeingDismissed || outer.isMovingFromParentViewController) {
        [comments removeObjectForKey:outer];
        [self invalidateCommentMediaInWindow:previous];
        return;
    }
    if (!state) {
        state = [DYYYFullscreenCommentState new];
        state.lastPanel = CGRectNull;
        [comments setObject:state forKey:outer];
    }
    UIViewController *previousInner = state.inner;
    BOOL geometryChanged = ![self validCommentAttachment:state outer:outer window:window];
    if (geometryChanged) state.inner = nil;
    state.window = window;
    state.outerView = view;
    state.windowBounds = window.bounds;
    state.safeArea = window.safeAreaInsets;
    CGRect panel = [self resolvePanelForComment:outer state:state];
    BOOL fullscreen = DYYYGetBool(@"DYYYEnableFullScreen");
    BOOL blur = DYYYGetBool(@"DYYYEnableCommentBlur");
    BOOL changed = geometryChanged || previousInner != state.inner || !CGRectEqualToRect(panel, state.lastPanel) ||
        fullscreen != state.fullscreen || blur != state.blur;
    state.lastPanel = panel;
    state.fullscreen = fullscreen;
    state.blur = blur;
    if (previous != window) [self invalidateCommentMediaInWindow:previous];
    if (changed) [self invalidateCommentMediaInWindow:window];
}
@end

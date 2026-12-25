#import "DYYYFloatClearButton.h"
#import "DYYYConstants.h"
#import "DYYYFloatSpeedButton.h"
#import "DYYYUtils.h"
#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>
#import <float.h>
#import <math.h>
#import <objc/runtime.h>
#import <signal.h>

// MARK: - 清屏状态与嵌套操作

void updateClearButtonVisibility(void);
void initTargetClassNames(void);
BOOL isPureViewVisible = NO;
BOOL isAppActive = YES;
BOOL dyyyIsPerformingFloatClearOperation = NO;

// 清屏操作可能嵌套，最外层结束后才能取消操作标记。
static NSInteger dyyyClearButtonMutationDepth = 0;

static inline void DYYYBeginClearButtonMutation(void) {
    dyyyClearButtonMutationDepth++;
    dyyyIsPerformingFloatClearOperation = YES;
}

static inline void DYYYEndClearButtonMutation(void) {
    if (dyyyClearButtonMutationDepth > 0) {
        dyyyClearButtonMutationDepth--;
    }
    dyyyIsPerformingFloatClearOperation = dyyyClearButtonMutationDepth > 0;
}

static void DYYYPerformClearButtonMutation(dispatch_block_t block) {
    if (!block) {
        return;
    }
    DYYYBeginClearButtonMutation();
    @try {
        block();
    } @finally {
        DYYYEndClearButtonMutation();
    }
}

// MARK: - 清屏目标类型与状态栏刷新

HideUIButton *hideButton = nil;
NSArray *targetClassNames;
static NSArray<Class> *dyyyTargetClasses;
static BOOL dyyyTargetClassesHaveUnresolvedNames = NO;
static NSArray<Class> *dyyyClearProgressClasses;
static BOOL dyyyClearProgressClassesHaveUnresolvedNames = YES;
static NSUInteger dyyyTargetClassConfiguration = NSUIntegerMax;
static const CGFloat kDYYYClearButtonEdgeInset = 8.0;
static const CGFloat kDYYYClearButtonDefaultYFromBottomPercent = 0.75;

typedef NS_ENUM(NSInteger, DYYYClearButtonEdge) {
    DYYYClearButtonEdgeLeft = 0,
    DYYYClearButtonEdgeRight,
    DYYYClearButtonEdgeTop,
    DYYYClearButtonEdgeBottom,
};

typedef NS_ENUM(NSInteger, DYYYClearProgressMode) {
    DYYYClearProgressModeNone = 0,
    DYYYClearProgressModeRemove,
    DYYYClearProgressModeHide,
};

// 遍历视图前统一解析类名，尚未加载的类留到下次重试。
static NSArray<Class> *DYYYResolveClearClasses(NSArray<NSString *> *classNames, BOOL *hasUnresolvedNames) {
    NSMutableArray<Class> *classes = [NSMutableArray arrayWithCapacity:classNames.count];
    BOOL unresolved = NO;
    for (NSString *className in classNames) {
        Class viewClass = NSClassFromString(className);
        if (!viewClass) {
            unresolved = YES;
        } else if (![classes containsObject:viewClass]) {
            [classes addObject:viewClass];
        }
    }
    if (hasUnresolvedNames) {
        *hasUnresolvedNames = unresolved;
    }
    return [classes copy];
}

static BOOL DYYYClearViewMatchesClasses(UIView *view, NSArray<Class> *classes) {
    for (Class viewClass in classes) {
        if ([view isKindOfClass:viewClass]) {
            return YES;
        }
    }
    return NO;
}

@interface HideUIButton ()
@property(nonatomic, assign) DYYYClearButtonEdge dyyyActiveDragEdge;
@property(nonatomic, assign) BOOL dyyyApplyingClearViews;
@property(nonatomic, strong) NSHashTable<UIView *> *dyyyTrackedClearViews;
- (void)dyyyRestoreTrackedClearViews;
@end

// 仅当状态栏随清屏切换显隐时，才通知各窗口的根控制器及其直接子控制器刷新。
static void DYYYRefreshStatusBarVisibility(void) {
    if (![[NSUserDefaults standardUserDefaults] boolForKey:@"DYYYHideStatusBarOnClear"] ||
        [[NSUserDefaults standardUserDefaults] boolForKey:@"DYYYHideStatusbar"]) {
        return;
    }
    for (UIWindow *window in [UIApplication sharedApplication].windows) {
        UIViewController *rootVC = window.rootViewController;
        if (!rootVC) continue;
        [rootVC setNeedsStatusBarAppearanceUpdate];
        for (UIViewController *child in rootVC.childViewControllers) {
            [child setNeedsStatusBarAppearanceUpdate];
        }
    }
}

// MARK: - 目标视图登记、隐藏与恢复

static char dyyyProgressModeKey;
static char dyyyProgressOriginalHiddenKey;
static char dyyyProgressOriginalInteractionKey;
static char dyyyProgressOriginalLayerOpacityKey;
char dyyyClearOriginalAlphaKey;
static char dyyyClearOriginalHiddenKey;
static char dyyyClearStateCapturedKey;
static char dyyyClearForcesZeroAlphaKey;
static NSString *const kDYYYClearAlphaWriteViewKey = @"DYYYClearAlphaWriteView";

static void DYYYTrackClearView(UIView *view, BOOL pending) {
    NSHashTable<UIView *> *views = hideButton.dyyyTrackedClearViews;
    // 创建视图时也可能在布局回调之外登记，访问集合时统一加锁。
    @synchronized (views) {
        if (pending) [views addObject:view];
        else [views removeObject:view];
    }
}

// AWEAwemePlayVideoPauseIcon 的 alpha 随播放状态变化。清屏时只设 hidden，避免覆盖原生透明度。
BOOL DYYYIsDynamicAlphaView(UIView *view) {
    static Class pauseIconClass = nil;
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        pauseIconClass = NSClassFromString(@"AWEAwemePlayVideoPauseIcon");
    });
    return pauseIconClass && [view isKindOfClass:pauseIconClass];
}

static BOOL DYYYHasCapturedClearTargetViewState(UIView *view) {
    return view && objc_getAssociatedObject(view, &dyyyClearStateCapturedKey) != nil;
}

BOOL DYYYClearForcesZeroAlpha(UIView *view) {
    return view && [objc_getAssociatedObject(view, &dyyyClearForcesZeroAlphaKey) boolValue];
}

BOOL DYYYClearWritingAlpha(UIView *view) {
    if (!view) {
        return NO;
    }
    NSValue *writingValue = [NSThread currentThread].threadDictionary[kDYYYClearAlphaWriteViewKey];
    return writingValue && writingValue.nonretainedObjectValue == view;
}

static void DYYYWriteClearZeroAlpha(UIView *view) {
    if (!view || view.alpha == 0.0) {
        return;
    }
    NSMutableDictionary *threadDictionary = [NSThread currentThread].threadDictionary;
    id previousValue = threadDictionary[kDYYYClearAlphaWriteViewKey];
    threadDictionary[kDYYYClearAlphaWriteViewKey] = [NSValue valueWithNonretainedObject:view];
    @try {
        view.alpha = 0.0;
    } @finally {
        if (previousValue) {
            threadDictionary[kDYYYClearAlphaWriteViewKey] = previousValue;
        } else {
            [threadDictionary removeObjectForKey:kDYYYClearAlphaWriteViewKey];
        }
    }
}

static void DYYYCaptureClearTargetViewStateIfNeeded(UIView *view) {
    if (!view || DYYYHasCapturedClearTargetViewState(view)) {
        return;
    }

    objc_setAssociatedObject(view, &dyyyClearStateCapturedKey, @YES, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    objc_setAssociatedObject(view, &dyyyClearOriginalAlphaKey, @(DYYYClearNativeAlpha(view, view.alpha)), OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    objc_setAssociatedObject(view, &dyyyClearOriginalHiddenKey, @(view.hidden), OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    if (!DYYYIsDynamicAlphaView(view)) {
        objc_setAssociatedObject(view, &dyyyClearForcesZeroAlphaKey, @YES, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    }
    DYYYTrackClearView(view, YES);
}

BOOL DYYYShouldExemptClearTargetView(UIView *view) {
    if (!view) {
        return NO;
    }

    NSInteger depth = 0;
    for (UIView *current = view.superview; current && depth < 16; current = current.superview, depth++) {
        NSString *className = NSStringFromClass([current class]);
        if ([className containsString:@"PlayInteraction"]) {
            continue;
        }
        if ([className containsString:@"Comment"]) {
            return YES;
        }
    }
    return NO;
}

void DYYYApplyClearTargetViewHiddenState(UIView *view) {
    if (!view) {
        return;
    }
    if (DYYYShouldExemptClearTargetView(view)) {
        DYYYRestoreClearTargetViewStateIfNeeded(view);
        return;
    }

    DYYYCaptureClearTargetViewStateIfNeeded(view);
    if (DYYYIsDynamicAlphaView(view)) {
        if (!view.hidden) {
            view.hidden = YES;
        }
    } else {
        DYYYWriteClearZeroAlpha(view);
    }
}

void DYYYRestoreClearTargetViewStateIfNeeded(UIView *view) {
    if (!view || !DYYYHasCapturedClearTargetViewState(view)) {
        return;
    }

    NSNumber *originalHidden = objc_getAssociatedObject(view, &dyyyClearOriginalHiddenKey);
    NSNumber *originalAlpha = objc_getAssociatedObject(view, &dyyyClearOriginalAlphaKey);
    // 恢复 hidden 可能同步触发 alpha 写入，因此先解除本视图的强制归零。
    objc_setAssociatedObject(view, &dyyyClearForcesZeroAlphaKey, nil, OBJC_ASSOCIATION_ASSIGN);
    if (originalHidden) {
        view.hidden = originalHidden.boolValue;
    }
    if (originalAlpha) {
        view.alpha = DYYYClearNativeAlpha(view, originalAlpha.floatValue);
    }

    objc_setAssociatedObject(view, &dyyyClearOriginalHiddenKey, nil, OBJC_ASSOCIATION_ASSIGN);
    objc_setAssociatedObject(view, &dyyyClearOriginalAlphaKey, nil, OBJC_ASSOCIATION_ASSIGN);
    objc_setAssociatedObject(view, &dyyyClearStateCapturedKey, nil, OBJC_ASSOCIATION_ASSIGN);
    if (!objc_getAssociatedObject(view, &dyyyProgressModeKey)) DYYYTrackClearView(view, NO);
}

// MARK: - 进度条的隐藏、移除与恢复

static DYYYClearProgressMode DYYYCurrentClearProgressMode(void) {
    NSUserDefaults *defaults = [NSUserDefaults standardUserDefaults];
    if ([defaults boolForKey:@"DYYYRemoveTimeProgress"]) {
        return DYYYClearProgressModeRemove;
    }
    if ([defaults boolForKey:@"DYYYHideTimeProgress"]) {
        return DYYYClearProgressModeHide;
    }
    return DYYYClearProgressModeNone;
}

static NSArray<Class> *DYYYClearProgressClasses(void) {
    static NSArray<NSString *> *classNames;
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        classNames = @[
            @"AWEPlayInteractionProgressContainerView",
            @"AWEDPlayerProgressContainerView",
            @"AWEFeedProgressSlider",
            @"AWEFeedProgressSliderForLongPress",
            @"AWEFakeProgressSliderView",
            @"AWEProgressContainerView",
            @"AWEProgressPlayBackSlider",
        ];
    });

    if (!dyyyClearProgressClasses || dyyyClearProgressClassesHaveUnresolvedNames) {
        dyyyClearProgressClasses = DYYYResolveClearClasses(classNames, &dyyyClearProgressClassesHaveUnresolvedNames);
    }
    return dyyyClearProgressClasses ?: @[];
}

static BOOL DYYYIsClearProgressView(UIView *view) {
    return view && DYYYClearViewMatchesClasses(view, DYYYClearProgressClasses());
}

static void DYYYRestoreClearProgressViewState(UIView *view) {
    NSNumber *appliedMode = objc_getAssociatedObject(view, &dyyyProgressModeKey);
    if (!appliedMode) {
        return;
    }

    NSNumber *originalLayerOpacity = objc_getAssociatedObject(view, &dyyyProgressOriginalLayerOpacityKey);
    if (originalLayerOpacity) {
        view.layer.opacity = originalLayerOpacity.floatValue;
    }

    if (appliedMode.integerValue == DYYYClearProgressModeRemove) {
        NSNumber *originalHidden = objc_getAssociatedObject(view, &dyyyProgressOriginalHiddenKey);
        NSNumber *originalInteraction = objc_getAssociatedObject(view, &dyyyProgressOriginalInteractionKey);
        if (originalHidden) {
            view.hidden = originalHidden.boolValue;
        }
        if (originalInteraction) {
            view.userInteractionEnabled = originalInteraction.boolValue;
        }
    }

    objc_setAssociatedObject(view, &dyyyProgressModeKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    objc_setAssociatedObject(view, &dyyyProgressOriginalHiddenKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    objc_setAssociatedObject(view, &dyyyProgressOriginalInteractionKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    objc_setAssociatedObject(view, &dyyyProgressOriginalLayerOpacityKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    if (!DYYYHasCapturedClearTargetViewState(view)) DYYYTrackClearView(view, NO);
}

static void DYYYApplyClearProgressViewState(UIView *view, DYYYClearProgressMode mode) {
    // 隐藏只改图层透明度，移除还会禁用交互。切换模式前先按旧模式恢复，避免记录到已修改的值。
    NSNumber *appliedMode = objc_getAssociatedObject(view, &dyyyProgressModeKey);
    if (appliedMode && appliedMode.integerValue != mode) {
        DYYYRestoreClearProgressViewState(view);
        appliedMode = nil;
    }

    if (mode == DYYYClearProgressModeNone) {
        DYYYRestoreClearProgressViewState(view);
        return;
    }

    if (!appliedMode) {
        objc_setAssociatedObject(view, &dyyyProgressModeKey, @(mode), OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        objc_setAssociatedObject(view, &dyyyProgressOriginalLayerOpacityKey, @(view.layer.opacity), OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        if (mode == DYYYClearProgressModeRemove) {
            objc_setAssociatedObject(view, &dyyyProgressOriginalHiddenKey, @(view.hidden), OBJC_ASSOCIATION_RETAIN_NONATOMIC);
            objc_setAssociatedObject(view, &dyyyProgressOriginalInteractionKey, @(view.userInteractionEnabled), OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        }
        DYYYTrackClearView(view, YES);
    }

    if (view.layer.opacity != 0.0f) {
        view.layer.opacity = 0.0f;
    }
    if (mode == DYYYClearProgressModeRemove) {
        if (!view.hidden) {
            view.hidden = YES;
        }
        if (view.userInteractionEnabled) {
            view.userInteractionEnabled = NO;
        }
    }
}

void DYYYApplyFloatClearProgressStateToView(UIView *view) {
    if (!view || !DYYYIsClearProgressView(view)) {
        return;
    }
    DYYYClearProgressMode mode = hideButton.isElementsHidden ? DYYYCurrentClearProgressMode() : DYYYClearProgressModeNone;
    DYYYApplyClearProgressViewState(view, mode);
}

// MARK: - 按视图层级应用清屏设置

static void DYYYApplyClearViewsInHierarchy(UIView *view,
                                           NSArray<Class> *targetClasses,
                                           NSArray<Class> *progressClasses,
                                           DYYYClearProgressMode progressMode,
                                           HideUIButton *button,
                                           Class leftSideBarClass,
                                           Class feedContainerClass) {
    if (!view) {
        return;
    }

    if (DYYYClearViewMatchesClasses(view, targetClasses) && view != button) {
        BOOL shouldApply = YES;
        if (leftSideBarClass && [view isKindOfClass:leftSideBarClass]) {
            UIViewController *controller = [button findViewController:view];
            shouldApply = feedContainerClass && [controller isKindOfClass:feedContainerClass];
        }
        if (shouldApply) {
            DYYYApplyClearTargetViewHiddenState(view);
        }
    }

    if (DYYYClearViewMatchesClasses(view, progressClasses)) {
        DYYYApplyClearProgressViewState(view, progressMode);
    }

    for (UIView *subview in [view.subviews copy]) {
        DYYYApplyClearViewsInHierarchy(subview, targetClasses, progressClasses,
                                       progressMode, button, leftSideBarClass,
                                       feedContainerClass);
    }
}

// MARK: - 按钮显隐与清屏配置更新

static void DYYYApplyClearButtonHiddenState(HideUIButton *button, BOOL hidden) {
    if (!button) {
        return;
    }
    void (^applyBlock)(HideUIButton *) = ^(HideUIButton *target) {
        if (!target) {
            return;
        }
        if (target.hidden != hidden) {
            target.hidden = hidden;
        }
    };

    if ([NSThread isMainThread]) {
        applyBlock(button);
    } else {
        __weak HideUIButton *weakButton = button;
        dispatch_async(dispatch_get_main_queue(), ^{
            applyBlock(weakButton);
        });
    }
}

static BOOL DYYYShouldHideClearButton(void) {
    BOOL clearModeActive = (hideButton && hideButton.isElementsHidden);
    if (clearModeActive) {
        return !isAppActive;
    }
    if (!isAppActive) {
        return YES;
    }
    if (!dyyyInteractionViewVisible) {
        return YES;
    }
    if (dyyyCommentViewVisible) {
        return YES;
    }
    if (isPureViewVisible) {
        return YES;
    }
    return NO;
}

void updateClearButtonVisibility() {
    if (!hideButton) {
        return;
    }
    DYYYApplyClearButtonHiddenState(hideButton, DYYYShouldHideClearButton());
}

void initTargetClassNames(void) {
    NSUserDefaults *defaults = [NSUserDefaults standardUserDefaults];
    NSUInteger configuration = 0;
    configuration |= [defaults boolForKey:@"DYYYHideTabBar"] ? (1U << 0) : 0;
    configuration |= [defaults boolForKey:@"DYYYHideDanmaku"] ? (1U << 1) : 0;
    configuration |= [defaults boolForKey:@"DYYYHideSlider"] ? (1U << 2) : 0;
    configuration |= [defaults boolForKey:@"DYYYHideChapter"] ? (1U << 3) : 0;
    configuration |= [defaults boolForKey:@"DYYYHidePauseVideoIcon"] ? (1U << 4) : 0;
    if (targetClassNames && dyyyTargetClassConfiguration == configuration &&
        dyyyTargetClasses && !dyyyTargetClassesHaveUnresolvedNames) {
        return;
    }

    NSMutableArray<NSString *> *list = [@[
        @"AWEHPTopBarCTAContainer", @"AWEHPDiscoverFeedEntranceView", @"AWELeftSideBarEntranceView", @"DUXBadge", @"AWEBaseElementView", @"AWEElementStackView", @"AWEPlayInteractionDescriptionLabel",
        @"AWEUserNameLabel", @"ACCEditTagStickerView", @"AWEFeedTemplateAnchorView", @"AWESearchFeedTagView", @"AWEPlayInteractionSearchAnchorView", @"AFDRecommendToFriendTagView",
        @"AWELandscapeFeedEntryView", @"AWEFeedAnchorContainerView", @"AFDAIbumFolioView", @"DUXPopover", @"AWEMixVideoPanelMoreView", @"AWEHotSearchInnerBottomView", @"AWEHPSegmentControlScrollView"
    ] mutableCopy];
    if (configuration & (1U << 0)) {
        [list addObject:@"AWENormalModeTabBar"];
    }
    if (configuration & (1U << 1)) {
        [list addObject:@"AWEVideoPlayDanmakuContainerView"];
        [list addObject:@"AWEDanmakuContainerView"];
    }
    if (configuration & (1U << 2)) {
        [list addObject:@"AWEStoryProgressSlideView"];
        [list addObject:@"AWEStoryProgressContainerView"];
    }
    if (configuration & (1U << 3)) {
        [list addObject:@"AWEDemaciaChapterProgressSlider"];
    }
    if (configuration & (1U << 4)) {
        [list addObject:@"AWEAwemePlayVideoPauseIcon"];
    }

    targetClassNames = [list copy];
    dyyyTargetClasses = DYYYResolveClearClasses(targetClassNames, &dyyyTargetClassesHaveUnresolvedNames);
    dyyyTargetClassConfiguration = configuration;
}

void reloadClearButtonConfiguration(void) {
    if (![NSThread isMainThread]) {
        dispatch_async(dispatch_get_main_queue(), ^{
          reloadClearButtonConfiguration();
        });
        return;
    }

    NSUserDefaults *defaults = [NSUserDefaults standardUserDefaults];
    BOOL isEnabled = [defaults boolForKey:@"DYYYEnableFloatClearButton"];
    if (!isEnabled) {
        if (hideButton) {
            if (hideButton.isElementsHidden) {
                [hideButton safeResetState];
            } else {
                [hideButton dyyyRestoreTrackedClearViews];
            }
            [hideButton removeFromSuperview];
            hideButton = nil;
        }
        return;
    }

    initTargetClassNames();

    UIWindow *activeWindow = [DYYYUtils getActiveWindow];
    if (!activeWindow) {
        return;
    }

    CGFloat buttonSize = [defaults floatForKey:@"DYYYEnableFloatClearButtonSize"];
    if (buttonSize <= 0.0) {
        buttonSize = 40.0;
    }
    buttonSize = MIN(MAX(buttonSize, 20.0), 60.0);

    if (!hideButton) {
        hideButton = [[HideUIButton alloc] initWithFrame:CGRectMake(0, 0, buttonSize, buttonSize)];
    } else if (fabs(hideButton.bounds.size.width - buttonSize) > FLT_EPSILON) {
        hideButton.bounds = CGRectMake(0, 0, buttonSize, buttonSize);
        hideButton.layer.cornerRadius = buttonSize / 2.0;
        [hideButton loadSavedPosition];
    }

    if (![hideButton isDescendantOfView:activeWindow]) {
        [activeWindow addSubview:hideButton];
        [hideButton loadSavedPosition];
    }

    [activeWindow bringSubviewToFront:hideButton];
    [hideButton loadSavedPosition];
    if (hideButton.isElementsHidden) {
        [hideButton hideUIElements];
    }
    updateClearButtonVisibility();
}

// MARK: - 按钮初始化、窗口切换与计时器

@implementation HideUIButton
- (instancetype)initWithFrame:(CGRect)frame {
    self = [super initWithFrame:frame];
    if (self) {
        self.accessibilityLabel = @"DYYYClearScreenButton";
        self.backgroundColor = [UIColor clearColor];
        self.layer.cornerRadius = frame.size.width / 2;
        self.layer.masksToBounds = YES;
        self.isElementsHidden = NO;
        self.dyyyTrackedClearViews = [NSHashTable hashTableWithOptions:
            NSPointerFunctionsWeakMemory | NSPointerFunctionsObjectPointerPersonality];

        self.originalAlpha = 1.0;
        self.alpha = 0.5;

        [self loadLockState];
        [self loadIcons];

        UIPanGestureRecognizer *panGesture = [[UIPanGestureRecognizer alloc] initWithTarget:self action:@selector(handlePan:)];
        [self addGestureRecognizer:panGesture];

        [self addTarget:self action:@selector(handleTap) forControlEvents:UIControlEventTouchUpInside];
        [self addTarget:self action:@selector(handleTouchDown) forControlEvents:UIControlEventTouchDown];
        [self addTarget:self action:@selector(handleTouchUpOutside) forControlEvents:UIControlEventTouchUpOutside];

        UILongPressGestureRecognizer *longPressGesture = [[UILongPressGestureRecognizer alloc] initWithTarget:self action:@selector(handleLongPress:)];
        [self addGestureRecognizer:longPressGesture];

        [self startPeriodicCheck];
        [self resetFadeTimer];

        // Start as hidden, will be shown by updateClearButtonVisibility if conditions are met
        self.hidden = YES;
    }
    return self;
}

- (void)didMoveToSuperview {
    [super didMoveToSuperview];
    if (self.superview) {
        [self loadSavedPosition];
    }
}

- (void)didMoveToWindow {
    [super didMoveToWindow];
    if (!self.window) {
        [self stopTimers];
        return;
    }
    [self startPeriodicCheck];
    [self resetFadeTimer];
}

- (void)startPeriodicCheck {
    if (self.checkTimer) {
        [self.checkTimer invalidate];
        self.checkTimer = nil;
    }
    __weak __typeof(self) weakSelf = self;
    NSTimer *timer = [NSTimer scheduledTimerWithTimeInterval:0.2
                                                    repeats:YES
                                                      block:^(NSTimer *timer) {
                                                        __strong __typeof(weakSelf) strongSelf = weakSelf;
                                                        if (!strongSelf) {
                                                            return;
                                                        }
                                                        if (strongSelf.isElementsHidden) {
                                                            [strongSelf hideUIElements];
                                                        }
                                                      }];
    self.checkTimer = timer;
}

- (void)resetFadeTimer {
    if (self.fadeTimer) {
        [self.fadeTimer invalidate];
        self.fadeTimer = nil;
    }
    __weak __typeof(self) weakSelf = self;
    NSTimer *fadeTimer = [NSTimer scheduledTimerWithTimeInterval:3.0
                                                         repeats:NO
                                                           block:^(NSTimer *timer) {
                                                             __strong __typeof(weakSelf) strongSelf = weakSelf;
                                                             if (!strongSelf) {
                                                                 return;
                                                             }
                                                             [UIView animateWithDuration:0.3
                                                                              animations:^{
                                                                                strongSelf.alpha = 0.5;
                                                                              }];
                                                             strongSelf.fadeTimer = nil;
                                                           }];
    self.fadeTimer = fadeTimer;
    if (self.alpha != self.originalAlpha) {
        [UIView animateWithDuration:0.2
                         animations:^{
                           self.alpha = self.originalAlpha;
                         }];
    }
}

- (void)stopTimers {
    if (self.checkTimer) {
        [self.checkTimer invalidate];
        self.checkTimer = nil;
    }
    if (self.fadeTimer) {
        [self.fadeTimer invalidate];
        self.fadeTimer = nil;
    }
}

// MARK: - 贴边范围与位置保存

- (BOOL)dyyyEdgeMetricsWithLeftX:(CGFloat *)leftX
                          rightX:(CGFloat *)rightX
                            topY:(CGFloat *)topY
                         bottomY:(CGFloat *)bottomY
                            minX:(CGFloat *)minX
                            maxX:(CGFloat *)maxX
                            minY:(CGFloat *)minY
                            maxY:(CGFloat *)maxY {
    if (!self.superview) {
        return NO;
    }

    CGSize size = self.superview.bounds.size;
    CGFloat halfWidth = CGRectGetWidth(self.bounds) * 0.5;
    CGFloat halfHeight = CGRectGetHeight(self.bounds) * 0.5;
    *leftX = halfWidth + kDYYYClearButtonEdgeInset;
    *rightX = size.width - halfWidth - kDYYYClearButtonEdgeInset;
    *topY = halfHeight + kDYYYClearButtonEdgeInset;
    *bottomY = size.height - halfHeight - kDYYYClearButtonEdgeInset;
    *minX = halfWidth + kDYYYClearButtonEdgeInset;
    *maxX = size.width - halfWidth - kDYYYClearButtonEdgeInset;
    *minY = halfHeight + kDYYYClearButtonEdgeInset;
    *maxY = size.height - halfHeight - kDYYYClearButtonEdgeInset;
    return YES;
}

- (CGFloat)dyyyDistanceFromPoint:(CGPoint)point toEdge:(DYYYClearButtonEdge)edge {
    CGFloat leftX, rightX, topY, bottomY, minX, maxX, minY, maxY;
    if (![self dyyyEdgeMetricsWithLeftX:&leftX rightX:&rightX topY:&topY bottomY:&bottomY minX:&minX maxX:&maxX minY:&minY maxY:&maxY]) {
        return CGFLOAT_MAX;
    }

    switch (edge) {
        case DYYYClearButtonEdgeLeft:
            return fabs(point.x - leftX);
        case DYYYClearButtonEdgeRight:
            return fabs(point.x - rightX);
        case DYYYClearButtonEdgeTop:
            return fabs(point.y - topY);
        case DYYYClearButtonEdgeBottom:
            return fabs(point.y - bottomY);
    }
}

- (DYYYClearButtonEdge)dyyyNearestEdgeForPoint:(CGPoint)point {
    DYYYClearButtonEdge edge = DYYYClearButtonEdgeLeft;
    CGFloat minDistance = [self dyyyDistanceFromPoint:point toEdge:edge];
    for (NSInteger rawEdge = DYYYClearButtonEdgeRight; rawEdge <= DYYYClearButtonEdgeBottom; rawEdge++) {
        DYYYClearButtonEdge candidate = (DYYYClearButtonEdge)rawEdge;
        CGFloat distance = [self dyyyDistanceFromPoint:point toEdge:candidate];
        if (distance < minDistance) {
            minDistance = distance;
            edge = candidate;
        }
    }
    return edge;
}

- (CGPoint)dyyyCenterOnEdge:(DYYYClearButtonEdge)edge forPoint:(CGPoint)point {
    CGFloat leftX, rightX, topY, bottomY, minX, maxX, minY, maxY;
    if (![self dyyyEdgeMetricsWithLeftX:&leftX rightX:&rightX topY:&topY bottomY:&bottomY minX:&minX maxX:&maxX minY:&minY maxY:&maxY]) {
        return point;
    }

    switch (edge) {
        case DYYYClearButtonEdgeLeft:
            return CGPointMake(leftX, MIN(MAX(point.y, minY), maxY));
        case DYYYClearButtonEdgeRight:
            return CGPointMake(rightX, MIN(MAX(point.y, minY), maxY));
        case DYYYClearButtonEdgeTop:
            return CGPointMake(MIN(MAX(point.x, minX), maxX), topY);
        case DYYYClearButtonEdgeBottom:
            return CGPointMake(MIN(MAX(point.x, minX), maxX), bottomY);
    }
}

- (CGPoint)dyyySnappedCenterForProposedCenter:(CGPoint)center {
    return [self dyyyCenterOnEdge:[self dyyyNearestEdgeForPoint:center] forPoint:center];
}

- (CGPoint)dyyyClampedCenterForProposedCenter:(CGPoint)center {
    CGFloat minX, maxX, minY, maxY;
    CGFloat unusedLeft, unusedRight, unusedTop, unusedBottom;
    if (![self dyyyEdgeMetricsWithLeftX:&unusedLeft rightX:&unusedRight topY:&unusedTop bottomY:&unusedBottom minX:&minX maxX:&maxX minY:&minY maxY:&maxY]) {
        return center;
    }
    return CGPointMake(MIN(MAX(center.x, minX), maxX), MIN(MAX(center.y, minY), maxY));
}

- (BOOL)dyyyStickToEdgeEnabled {
    return [[NSUserDefaults standardUserDefaults] boolForKey:DYYY_CLEAR_BUTTON_STICK_TO_EDGE_KEY];
}

- (CGPoint)dyyyConstrainedCenterForProposedCenter:(CGPoint)center {
    if ([self dyyyStickToEdgeEnabled]) {
        return [self dyyySnappedCenterForProposedCenter:center];
    }
    return [self dyyyClampedCenterForProposedCenter:center];
}

- (BOOL)dyyyHasSavedPosition {
    NSUserDefaults *defaults = [NSUserDefaults standardUserDefaults];
    return [defaults objectForKey:@"DYYYHideButtonCenterXPercent"] != nil &&
           [defaults objectForKey:@"DYYYHideButtonCenterYPercent"] != nil;
}

- (CGPoint)dyyyDefaultCenter {
    CGFloat leftX, rightX, topY, bottomY, minX, maxX, minY, maxY;
    if (![self dyyyEdgeMetricsWithLeftX:&leftX rightX:&rightX topY:&topY bottomY:&bottomY minX:&minX maxX:&maxX minY:&minY maxY:&maxY]) {
        return self.center;
    }
    CGFloat defaultY = MIN(MAX(self.superview.bounds.size.height * (1.0 - kDYYYClearButtonDefaultYFromBottomPercent), minY), maxY);
    return CGPointMake(rightX, defaultY);
}

- (void)saveButtonPosition {
    if (self.superview) {
        NSUserDefaults *defaults = [NSUserDefaults standardUserDefaults];
        CGFloat centerXPercent = self.center.x / self.superview.bounds.size.width;
        CGFloat centerYPercent = self.center.y / self.superview.bounds.size.height;

        [defaults setFloat:centerXPercent forKey:@"DYYYHideButtonCenterXPercent"];
        [defaults setFloat:centerYPercent forKey:@"DYYYHideButtonCenterYPercent"];
    }
}

- (void)loadSavedPosition {
    if (!self.superview) {
        return;
    }

    NSUserDefaults *defaults = [NSUserDefaults standardUserDefaults];
    CGPoint targetCenter;
    if ([self dyyyHasSavedPosition]) {
        targetCenter = CGPointMake([defaults floatForKey:@"DYYYHideButtonCenterXPercent"] * self.superview.bounds.size.width,
                                   [defaults floatForKey:@"DYYYHideButtonCenterYPercent"] * self.superview.bounds.size.height);
    } else {
        targetCenter = [self dyyyDefaultCenter];
    }
    self.center = [self dyyyConstrainedCenterForProposedCenter:targetCenter];
}

- (void)resetToDefaultPosition {
    if (!self.superview) {
        return;
    }

    NSUserDefaults *defaults = [NSUserDefaults standardUserDefaults];
    [defaults removeObjectForKey:@"DYYYHideButtonCenterXPercent"];
    [defaults removeObjectForKey:@"DYYYHideButtonCenterYPercent"];
    self.center = [self dyyyDefaultCenter];
    [self resetFadeTimer];
}

- (void)saveLockState {
    [[NSUserDefaults standardUserDefaults] setBool:self.isLocked forKey:@"DYYYHideUIButtonLockState"];
}

- (void)loadLockState {
    self.isLocked = [[NSUserDefaults standardUserDefaults] boolForKey:@"DYYYHideUIButtonLockState"];
}

// MARK: - 图标加载、按压与拖动

- (void)loadIcons {
    NSString *documentsPath = NSSearchPathForDirectoriesInDomains(NSDocumentDirectory, NSUserDomainMask, YES).firstObject;
    NSString *iconPath = [documentsPath stringByAppendingPathComponent:@"DYYY/qingping.gif"];
    NSData *gifData = [NSData dataWithContentsOfFile:iconPath];

    NSArray<UIImage *> *frames = nil;
    CGFloat totalDuration = 0.0;
    BOOL hasFrames = gifData.length > 0 &&
                     [DYYYUtils framesFromAnimatedData:gifData
                                                scale:[UIScreen mainScreen].scale
                                               images:&frames
                                        totalDuration:&totalDuration];

    if (hasFrames && frames.count > 0) {
        UIImageView *animatedImageView = [[UIImageView alloc] initWithFrame:self.bounds];
        animatedImageView.animationImages = frames;
        animatedImageView.animationDuration = totalDuration;
        animatedImageView.animationRepeatCount = 0;
        [self addSubview:animatedImageView];

        animatedImageView.translatesAutoresizingMaskIntoConstraints = NO;
        [NSLayoutConstraint activateConstraints:@[
            [animatedImageView.centerXAnchor constraintEqualToAnchor:self.centerXAnchor], [animatedImageView.centerYAnchor constraintEqualToAnchor:self.centerYAnchor],
            [animatedImageView.widthAnchor constraintEqualToAnchor:self.widthAnchor], [animatedImageView.heightAnchor constraintEqualToAnchor:self.heightAnchor]
        ]];

        [animatedImageView startAnimating];
        return;
    }

    [self setTitle:@"隐藏" forState:UIControlStateNormal];
    [self setTitle:@"显示" forState:UIControlStateSelected];
    self.titleLabel.font = [UIFont systemFontOfSize:10];
}

- (void)handleTouchDown {
    if ([self dyyy_isInSelfHiddenState]) {
        return;
    }
    [self resetFadeTimer];
}

- (void)handleTouchUpOutside {
    if ([self dyyy_isInSelfHiddenState]) {
        return;
    }
    [self resetFadeTimer];
}

- (UIViewController *)findViewController:(UIView *)view {
    __weak UIResponder *responder = view;
    while (responder) {
        if ([responder isKindOfClass:[UIViewController class]]) {
            return (UIViewController *)responder;
        }
        responder = [responder nextResponder];
        if (!responder)
            break;
    }
    return nil;
}

- (void)handlePan:(UIPanGestureRecognizer *)gesture {
    if (self.isLocked)
        return;

    [self resetFadeTimer];
    if (gesture.state == UIGestureRecognizerStateBegan) {
        if ([self dyyyStickToEdgeEnabled]) {
            self.dyyyActiveDragEdge = [self dyyyNearestEdgeForPoint:self.center];
            self.center = [self dyyyCenterOnEdge:self.dyyyActiveDragEdge forPoint:self.center];
        }
    } else if (gesture.state == UIGestureRecognizerStateChanged) {
        CGPoint touchPoint = [gesture locationInView:self.superview];
        if ([self dyyyStickToEdgeEnabled]) {
            DYYYClearButtonEdge nearestEdge = [self dyyyNearestEdgeForPoint:touchPoint];
            CGFloat currentDistance = [self dyyyDistanceFromPoint:touchPoint toEdge:self.dyyyActiveDragEdge];
            CGFloat nearestDistance = [self dyyyDistanceFromPoint:touchPoint toEdge:nearestEdge];
            if (nearestEdge != self.dyyyActiveDragEdge && nearestDistance + 12.0 < currentDistance) {
                self.dyyyActiveDragEdge = nearestEdge;
            }
            self.center = [self dyyyCenterOnEdge:self.dyyyActiveDragEdge forPoint:touchPoint];
        } else {
            self.center = [self dyyyClampedCenterForProposedCenter:touchPoint];
        }
    }

    if (gesture.state == UIGestureRecognizerStateEnded || gesture.state == UIGestureRecognizerStateCancelled) {
        self.center = [self dyyyConstrainedCenterForProposedCenter:self.center];
        [self saveButtonPosition];
        if ([self dyyy_isInSelfHiddenState]) {
            [self dyyy_showEdgeIndicator];
        }
    }
}

// MARK: - 按钮自隐藏与边缘提示

- (BOOL)dyyy_shouldSelfHideOnClear {
    return [[NSUserDefaults standardUserDefaults] boolForKey:@"DYYYHideClearButtonOnTap"];
}

- (BOOL)dyyy_isInSelfHiddenState {
    return self.isElementsHidden && [self dyyy_shouldSelfHideOnClear];
}

- (void)dyyy_applySelfHiddenAlpha {
    if (self.fadeTimer) {
        [self.fadeTimer invalidate];
        self.fadeTimer = nil;
    }
    // alpha 必须大于 0.01 才能参与触摸命中测试；取 0.02 让按钮几乎不可见但仍可点击。
    self.alpha = 0.02;
    [self dyyy_showEdgeIndicator];
}

- (void)dyyy_showEdgeIndicator {
    if (!self.superview) {
        return;
    }

    if (!self.edgeIndicatorView) {
        self.edgeIndicatorView = [[UIView alloc] init];
        self.edgeIndicatorView.backgroundColor = [UIColor systemGrayColor];
        self.edgeIndicatorView.layer.masksToBounds = YES;
        self.edgeIndicatorView.userInteractionEnabled = NO;
    }

    CGFloat indicatorThickness = 2.0;
    CGFloat centerX = self.center.x;
    CGFloat centerY = self.center.y;
    CGSize size = self.superview.bounds.size;
    CGRect frame = CGRectZero;
    CACornerMask maskedCorners = 0;
    switch ([self dyyyNearestEdgeForPoint:self.center]) {
        case DYYYClearButtonEdgeLeft:
            frame = CGRectMake(0.0, centerY - CGRectGetHeight(self.bounds) * 0.5, indicatorThickness, CGRectGetHeight(self.bounds));
            maskedCorners = kCALayerMaxXMinYCorner | kCALayerMaxXMaxYCorner;
            break;
        case DYYYClearButtonEdgeRight:
            frame = CGRectMake(size.width - indicatorThickness, centerY - CGRectGetHeight(self.bounds) * 0.5, indicatorThickness, CGRectGetHeight(self.bounds));
            maskedCorners = kCALayerMinXMinYCorner | kCALayerMinXMaxYCorner;
            break;
        case DYYYClearButtonEdgeTop:
            frame = CGRectMake(centerX - CGRectGetWidth(self.bounds) * 0.5, 0.0, CGRectGetWidth(self.bounds), indicatorThickness);
            maskedCorners = kCALayerMinXMaxYCorner | kCALayerMaxXMaxYCorner;
            break;
        case DYYYClearButtonEdgeBottom:
            frame = CGRectMake(centerX - CGRectGetWidth(self.bounds) * 0.5, size.height - indicatorThickness, CGRectGetWidth(self.bounds), indicatorThickness);
            maskedCorners = kCALayerMinXMinYCorner | kCALayerMaxXMinYCorner;
            break;
    }
    self.edgeIndicatorView.frame = frame;
    self.edgeIndicatorView.layer.cornerRadius = indicatorThickness;
    self.edgeIndicatorView.layer.maskedCorners = maskedCorners;
    self.edgeIndicatorView.alpha = 1.0;
    self.edgeIndicatorView.hidden = NO;

    if (![self.edgeIndicatorView isDescendantOfView:self.superview]) {
        [self.superview addSubview:self.edgeIndicatorView];
    }
}

- (void)dyyy_hideEdgeIndicator {
    if (self.edgeIndicatorView) {
        self.edgeIndicatorView.hidden = YES;
    }
}

// MARK: - 清屏切换与视图恢复

- (void)handleTap {
    if (DYYYClearTransitionInProgress())
        return;

    BOOL selfHide = [self dyyy_shouldSelfHideOnClear];
    BOOL willEnterHidden = !self.isElementsHidden;
    // 即将自隐藏时不重启淡出，避免定时器把按钮重新点亮。
    if (!(selfHide && willEnterHidden)) {
        [self resetFadeTimer];
    }

    if (!self.isElementsHidden) {
        initTargetClassNames();
        [self hideUIElements];
        self.isElementsHidden = YES;
        self.selected = YES;
        updateSpeedButtonVisibility();

        if (selfHide) {
            [self dyyy_applySelfHiddenAlpha];
        }

        DYYYRefreshStatusBarVisibility();
    } else {
        self.isElementsHidden = NO;
        [self dyyyRestoreTrackedClearViews];
        self.selected = NO;
        updateSpeedButtonVisibility();

        self.alpha = self.originalAlpha;
        [self resetFadeTimer];
        [self dyyy_hideEdgeIndicator];

        DYYYRefreshStatusBarVisibility();
    }
}

- (void)dyyyRestoreTrackedClearViews {
    // 退出时只处理登记过的视图；同一视图可能同时保存了普通清屏和进度条的状态。
    DYYYPerformClearButtonMutation(^{
        NSArray<UIView *> *views;
        @synchronized (self.dyyyTrackedClearViews) {
            views = self.dyyyTrackedClearViews.allObjects;
            [self.dyyyTrackedClearViews removeAllObjects];
        }
        for (UIView *view in views) {
            DYYYRestoreClearTargetViewStateIfNeeded(view);
        }
        for (UIView *view in views) {
            DYYYRestoreClearProgressViewState(view);
        }
    });
}

- (void)handleLongPress:(UILongPressGestureRecognizer *)gesture {
    if (gesture.state == UIGestureRecognizerStateBegan) {
        [self resetFadeTimer];
        self.isLocked = !self.isLocked;
        [self saveLockState];
        NSString *toastMessage = self.isLocked ? @"按钮已锁定" : @"按钮已解锁";
        [DYYYUtils showToast:toastMessage];
        if (@available(iOS 10.0, *)) {
            UIImpactFeedbackGenerator *generator = [[UIImpactFeedbackGenerator alloc] initWithStyle:UIImpactFeedbackStyleLight];
            [generator prepare];
            [generator impactOccurred];
        }
    }
}

// MARK: - 清屏重入保护与场景重置

- (void)hideUIElements {
    if (self.dyyyApplyingClearViews) {
        return;
    }

    self.dyyyApplyingClearViews = YES;
    @try {
        DYYYPerformClearButtonMutation(^{
            [self findAndHideViews:targetClassNames];
            self.isElementsHidden = YES;
            updateClearButtonVisibility();
            if (self.superview) {
                [self.superview bringSubviewToFront:self];
            }
        });
    } @finally {
        self.dyyyApplyingClearViews = NO;
    }
}

- (void)findAndHideViews:(NSArray *)classNames {
    initTargetClassNames();
    NSArray<Class> *targetClasses = dyyyTargetClasses;
    if (!targetClasses && classNames) {
        targetClasses = DYYYResolveClearClasses(classNames, NULL);
    }
    NSArray<Class> *progressClasses = DYYYClearProgressClasses();
    DYYYClearProgressMode progressMode = DYYYCurrentClearProgressMode();
    Class leftSideBarClass = NSClassFromString(@"AWELeftSideBarEntranceView");
    Class feedContainerClass = NSClassFromString(@"AWEFeedContainerViewController");

    for (UIWindow *window in [UIApplication sharedApplication].windows) {
        DYYYApplyClearViewsInHierarchy(window, targetClasses ?: @[], progressClasses,
                                       progressMode, self, leftSideBarClass,
                                       feedContainerClass);
    }
}
- (void)safeResetState {
    self.isElementsHidden = NO;
    [self dyyyRestoreTrackedClearViews];
    self.selected = NO;
    updateSpeedButtonVisibility();

    if (self.superview) {
        [self.superview bringSubviewToFront:self];
    }

    // 切换场景时也要恢复自隐藏按钮的透明度，避免下一页只剩透明的点击区域。
    if (self.alpha < 0.1) {
        self.alpha = self.originalAlpha;
        [self resetFadeTimer];
    }
    [self dyyy_hideEdgeIndicator];

    DYYYRefreshStatusBarVisibility();
}
- (void)dealloc {
    [self stopTimers];
    [self.edgeIndicatorView removeFromSuperview];
}
@end

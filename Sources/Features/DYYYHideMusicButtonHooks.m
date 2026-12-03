#import "DYYYHideMusicButtonHooks.h"

#import "AwemeHeaders.h"

#import <UIKit/UIKit.h>
#import <mach-o/dyld.h>
#import <objc/runtime.h>
#import <stdatomic.h>

static NSString *const kDYYYHideMusicButtonKey = @"DYYYHideMusicButton";
static NSString *const kDYYYHideCancelMuteKey = @"DYYYHideCancelMute";

typedef void (*DYYYVoidLayoutIMP)(id, SEL);

typedef struct {
    const char *className;
    DYYYVoidLayoutIMP *originalSlot;
    DYYYVoidLayoutIMP replacement;
    BOOL required;
} DYYYHideMusicLayoutHookSpec;

typedef NS_OPTIONS(NSUInteger, DYYYMusicVisibilityReason) {
    DYYYMusicVisibilityReasonMusic = 1 << 0,
    DYYYMusicVisibilityReasonCancelMute = 1 << 1,
};

@interface DYYYMusicVisibilityState : NSObject
@property(nonatomic, assign) BOOL originalHidden;
@property(nonatomic, assign) BOOL pluginAppliedHidden;
@property(nonatomic, assign) NSUInteger reasons;
@end

@implementation DYYYMusicVisibilityState
@end

static NSMapTable<UIView *, DYYYMusicVisibilityState *> *gDYYYMusicVisibilityStates;
static NSUInteger gDYYYMusicVisibilityMutationDepth = 0;
static atomic_bool gDYYYMusicButtonAttemptScheduled = false;
static atomic_bool gDYYYMusicButtonMissingTargetClasses = false;
static atomic_bool gDYYYMusicButtonInstallInProgress = false;
static atomic_bool gDYYYMusicButtonRetryObserversRegistered = false;

static DYYYVoidLayoutIMP gOrigMusicCoverButtonLayout = NULL;
static DYYYVoidLayoutIMP gOrigListenFeedViewLayout = NULL;
static DYYYVoidLayoutIMP gOrigClassicMusicViewLayout = NULL;
static DYYYVoidLayoutIMP gOrigStyleOneMusicViewLayout = NULL;
static DYYYVoidLayoutIMP gOrigStyleTwoMusicViewLayout = NULL;
static DYYYVoidLayoutIMP gOrigCancelMuteAwemeViewLayout = NULL;
static DYYYVoidLayoutIMP gOrigLiveCancelMuteAwemeViewLayout = NULL;

static BOOL DYYYHideMusicButtonEnabled(void) {
    return DYYYGetBool(kDYYYHideMusicButtonKey);
}

static BOOL DYYYShouldHideCancelMuteChrome(void) {
    // 隐藏音乐按钮时，默认静音场景下占同一右下角位的「取消静音」也应一并收掉。
    return DYYYHideMusicButtonEnabled() || DYYYGetBool(kDYYYHideCancelMuteKey);
}

static BOOL DYYYMusicVisibilityStateShouldHide(DYYYMusicVisibilityState *state) {
    return ((state.reasons & DYYYMusicVisibilityReasonMusic) != 0 && DYYYHideMusicButtonEnabled()) ||
           ((state.reasons & DYYYMusicVisibilityReasonCancelMute) != 0 && DYYYShouldHideCancelMuteChrome());
}

static void DYYYApplyMusicVisibilityState(UIView *view, DYYYMusicVisibilityState *state) {
    if (DYYYMusicVisibilityStateShouldHide(state)) {
        gDYYYMusicVisibilityMutationDepth++;
        view.hidden = YES;
        gDYYYMusicVisibilityMutationDepth--;
        state.pluginAppliedHidden = YES;
    } else if (state.pluginAppliedHidden) {
        gDYYYMusicVisibilityMutationDepth++;
        view.hidden = state.originalHidden;
        gDYYYMusicVisibilityMutationDepth--;
        state.pluginAppliedHidden = NO;
    } else {
        // Keep the host's current state as the restoration value while our change is inactive.
        state.originalHidden = view.hidden;
    }
}

static void DYYYSetMusicVisibilityReason(UIView *view, DYYYMusicVisibilityReason reason) {
    if (![view isKindOfClass:[UIView class]]) {
        return;
    }
    if (!NSThread.isMainThread) {
        dispatch_async(dispatch_get_main_queue(), ^{
          DYYYSetMusicVisibilityReason(view, reason);
        });
        return;
    }

    if (!gDYYYMusicVisibilityStates) {
        gDYYYMusicVisibilityStates = [NSMapTable weakToStrongObjectsMapTable];
    }
    DYYYMusicVisibilityState *state = [gDYYYMusicVisibilityStates objectForKey:view];
    if (!state) {
        state = [DYYYMusicVisibilityState new];
        state.originalHidden = view.hidden;
        [gDYYYMusicVisibilityStates setObject:state forKey:view];
    }
    state.reasons |= reason;
    DYYYApplyMusicVisibilityState(view, state);
}

static void DYYYRefreshMusicButtonVisibilityOnMainThread(void) {
    if (!gDYYYMusicVisibilityStates) {
        return;
    }
    NSArray<UIView *> *views = [[gDYYYMusicVisibilityStates keyEnumerator] allObjects];
    for (UIView *view in views) {
        DYYYMusicVisibilityState *state = [gDYYYMusicVisibilityStates objectForKey:view];
        if (state) {
            DYYYApplyMusicVisibilityState(view, state);
        }
    }
}

void DYYYRefreshMusicButtonVisibilityForCurrentViews(void) {
    if (NSThread.isMainThread) {
        DYYYRefreshMusicButtonVisibilityOnMainThread();
    } else {
        dispatch_async(dispatch_get_main_queue(), ^{
          DYYYRefreshMusicButtonVisibilityOnMainThread();
        });
    }
}

// Called by the shared UIView.setHidden hook to preserve host visibility intent
// while this module temporarily masks the same registered instance.
BOOL DYYYMusicButtonApplyHostHiddenIntent(UIView *view, BOOL hidden) {
    if (!view || !NSThread.isMainThread || gDYYYMusicVisibilityMutationDepth > 0 ||
        !gDYYYMusicVisibilityStates) {
        return NO;
    }
    DYYYMusicVisibilityState *state = [gDYYYMusicVisibilityStates objectForKey:view];
    if (!state || !state.pluginAppliedHidden) {
        return NO;
    }
    state.originalHidden = hidden;
    return DYYYMusicVisibilityStateShouldHide(state);
}

static BOOL DYYYClassNameMatchesMusicContainer(NSString *className) {
    if (className.length == 0) {
        return NO;
    }
    return [className isEqualToString:@"AWEPlayInteractionMusicView"] ||
           [className isEqualToString:@"AWEPlayInteractionStyleOneMusicView"] ||
           [className isEqualToString:@"AWEPlayInteractionStyleTwoMusicView"] ||
           [className isEqualToString:@"AWEPlayInteractionListenFeedView"];
}

static UIView *DYYYNearestMusicContainerView(UIView *view) {
    UIView *current = view;
    while (current) {
        NSString *className = NSStringFromClass(object_getClass(current));
        if (DYYYClassNameMatchesMusicContainer(className)) {
            return current;
        }
        current = current.superview;
    }
    return nil;
}

static BOOL DYYYMusicCoverAccessibilityShouldHide(NSString *accessibilityLabel) {
    if (accessibilityLabel.length == 0) {
        return NO;
    }
    if ([accessibilityLabel isEqualToString:@"音乐详情"]) {
        return YES;
    }
    // 跟拍/模板视频会把右下角音乐位改成「拍同款」文案
    if ([accessibilityLabel isEqualToString:@"拍同款"] || [accessibilityLabel containsString:@"拍同款"]) {
        return YES;
    }
    return NO;
}

static void DYYYHideMusicCoverButtonIfNeeded(UIView *button) {
    if (![button isKindOfClass:[UIView class]]) {
        return;
    }

    UIView *container = DYYYNearestMusicContainerView(button);
    if (container) {
        DYYYSetMusicVisibilityReason(container, DYYYMusicVisibilityReasonMusic);
        return;
    }

    NSString *accessibilityLabel = nil;
    if ([button respondsToSelector:@selector(accessibilityLabel)]) {
        accessibilityLabel = button.accessibilityLabel;
    }
    if (!DYYYMusicCoverAccessibilityShouldHide(accessibilityLabel)) {
        return;
    }

    UIView *parent = button.superview;
    DYYYSetMusicVisibilityReason(parent ?: button, DYYYMusicVisibilityReasonMusic);
}

static void DYYYHideMusicContainerIfNeeded(UIView *view) {
    DYYYSetMusicVisibilityReason(view, DYYYMusicVisibilityReasonMusic);
}

static void DYYYHideCancelMuteViewIfNeeded(UIView *view) {
    DYYYSetMusicVisibilityReason(view, DYYYMusicVisibilityReasonCancelMute);
}

#pragma mark - Replacements

static void DYYYMusicCoverButtonLayoutSubviews(id self, SEL _cmd) {
    if (gOrigMusicCoverButtonLayout) {
        gOrigMusicCoverButtonLayout(self, _cmd);
    }
    DYYYHideMusicCoverButtonIfNeeded((UIView *)self);
}

static void DYYYListenFeedViewLayoutSubviews(id self, SEL _cmd) {
    if (gOrigListenFeedViewLayout) {
        gOrigListenFeedViewLayout(self, _cmd);
    }
    DYYYHideMusicContainerIfNeeded((UIView *)self);
}

static void DYYYClassicMusicViewLayoutSubviews(id self, SEL _cmd) {
    if (gOrigClassicMusicViewLayout) {
        gOrigClassicMusicViewLayout(self, _cmd);
    }
    DYYYHideMusicContainerIfNeeded((UIView *)self);
}

static void DYYYStyleOneMusicViewLayoutSubviews(id self, SEL _cmd) {
    if (gOrigStyleOneMusicViewLayout) {
        gOrigStyleOneMusicViewLayout(self, _cmd);
    }
    DYYYHideMusicContainerIfNeeded((UIView *)self);
}

static void DYYYStyleTwoMusicViewLayoutSubviews(id self, SEL _cmd) {
    if (gOrigStyleTwoMusicViewLayout) {
        gOrigStyleTwoMusicViewLayout(self, _cmd);
    }
    DYYYHideMusicContainerIfNeeded((UIView *)self);
}

static void DYYYCancelMuteAwemeViewLayoutSubviews(id self, SEL _cmd) {
    if (gOrigCancelMuteAwemeViewLayout) {
        gOrigCancelMuteAwemeViewLayout(self, _cmd);
    }
    DYYYHideCancelMuteViewIfNeeded((UIView *)self);
}

static void DYYYLiveCancelMuteAwemeViewLayoutSubviews(id self, SEL _cmd) {
    if (gOrigLiveCancelMuteAwemeViewLayout) {
        gOrigLiveCancelMuteAwemeViewLayout(self, _cmd);
    }
    DYYYHideCancelMuteViewIfNeeded((UIView *)self);
}

#pragma mark - Install

static BOOL DYYYMethodLooksLikeVoidLayoutSubviews(Method method) {
    if (!method) {
        return NO;
    }
    const char *typeEncoding = method_getTypeEncoding(method);
    if (!typeEncoding) {
        return NO;
    }
    // layoutSubviews -> v16@0:8
    return typeEncoding[0] == 'v';
}

static BOOL DYYYInstallLayoutSubviewsHook(Class cls, DYYYVoidLayoutIMP replacement, DYYYVoidLayoutIMP *originalSlot, BOOL required) {
    if (!cls || !replacement || !originalSlot) {
        return NO;
    }

    SEL selector = @selector(layoutSubviews);
    Method existing = class_getInstanceMethod(cls, selector);
    if (!existing || !DYYYMethodLooksLikeVoidLayoutSubviews(existing)) {
        if (required) {
            NSLog(@"[DYYY][RuntimeHook][HideMusicButton] 缺少 layoutSubviews：%@", NSStringFromClass(cls));
        }
        return NO;
    }

    const char *typeEncoding = method_getTypeEncoding(existing);
    IMP existingIMP = method_getImplementation(existing);
    if (existingIMP == (IMP)replacement) {
        return *originalSlot != NULL;
    }

    // class_getInstanceMethod 会沿继承链查找；用 class_copyMethodList 判断本类是否已有实现。
    BOOL methodDefinedOnClass = NO;
    unsigned int methodCount = 0;
    Method *methods = class_copyMethodList(cls, &methodCount);
    for (unsigned int i = 0; i < methodCount; i++) {
        if (method_getName(methods[i]) == selector) {
            methodDefinedOnClass = YES;
            break;
        }
    }
    free(methods);

    if (!methodDefinedOnClass) {
        IMP superIMP = existingIMP;
        if (!class_addMethod(cls, selector, (IMP)replacement, typeEncoding)) {
            if (required) {
                NSLog(@"[DYYY][RuntimeHook][HideMusicButton] class_addMethod 失败：%@", NSStringFromClass(cls));
            }
            return NO;
        }
        *originalSlot = (DYYYVoidLayoutIMP)superIMP;
        return YES;
    }

    IMP previous = method_setImplementation(existing, (IMP)replacement);
    if (!previous || previous == (IMP)replacement) {
        NSLog(@"[DYYY][RuntimeHook][HideMusicButton] 无法保存原 IMP：%@", NSStringFromClass(cls));
        return NO;
    }
    *originalSlot = (DYYYVoidLayoutIMP)previous;
    return YES;
}

static void DYYYAttemptInstallHideMusicButtonHooks(void);

static void DYYYPerformQueuedMusicHookAttempt(__unused void *context) {
    DYYYAttemptInstallHideMusicButtonHooks();
    atomic_store_explicit(&gDYYYMusicButtonAttemptScheduled, false, memory_order_release);
}

static void DYYYQueueMusicHookAttempt(void) {
    bool expected = false;
    if (atomic_compare_exchange_strong_explicit(&gDYYYMusicButtonAttemptScheduled,
                                               &expected,
                                               true,
                                               memory_order_acq_rel,
                                               memory_order_acquire)) {
        dispatch_async_f(dispatch_get_main_queue(), NULL, DYYYPerformQueuedMusicHookAttempt);
    }
}

static void DYYYMusicButtonImageAdded(__unused const struct mach_header *header,
                                      __unused intptr_t slide) {
    if (atomic_load_explicit(&gDYYYMusicButtonMissingTargetClasses, memory_order_acquire) ||
        atomic_load_explicit(&gDYYYMusicButtonInstallInProgress, memory_order_acquire)) {
        DYYYQueueMusicHookAttempt();
    }
}

static void DYYYRegisterMusicHookRetryObservers(void) {
    bool expected = false;
    if (!atomic_compare_exchange_strong_explicit(&gDYYYMusicButtonRetryObserversRegistered,
                                                 &expected,
                                                 true,
                                                 memory_order_acq_rel,
                                                 memory_order_acquire)) {
        return;
    }

    [NSNotificationCenter.defaultCenter
        addObserverForName:UIApplicationDidBecomeActiveNotification
                    object:nil
                     queue:NSOperationQueue.mainQueue
                usingBlock:^(__unused NSNotification *notification) {
                  if (atomic_load_explicit(&gDYYYMusicButtonMissingTargetClasses, memory_order_acquire) ||
                      atomic_load_explicit(&gDYYYMusicButtonInstallInProgress, memory_order_acquire)) {
                      DYYYQueueMusicHookAttempt();
                  }
                }];
    // dyld callbacks only enqueue a main-thread retry; they never inspect ObjC classes.
    _dyld_register_func_for_add_image(DYYYMusicButtonImageAdded);
}

static void DYYYAttemptInstallHideMusicButtonHooks(void) {
    if (!NSThread.isMainThread) {
        DYYYQueueMusicHookAttempt();
        return;
    }

    bool expected = false;
    if (!atomic_compare_exchange_strong_explicit(&gDYYYMusicButtonInstallInProgress,
                                                 &expected,
                                                 true,
                                                 memory_order_acq_rel,
                                                 memory_order_acquire)) {
        return;
    }

    DYYYHideMusicLayoutHookSpec specs[] = {
        {"AWEMusicCoverButton", &gOrigMusicCoverButtonLayout, DYYYMusicCoverButtonLayoutSubviews, YES},
        {"AWEPlayInteractionListenFeedView", &gOrigListenFeedViewLayout, DYYYListenFeedViewLayoutSubviews, YES},
        {"AWEPlayInteractionMusicView", &gOrigClassicMusicViewLayout, DYYYClassicMusicViewLayoutSubviews, NO},
        {"AWEPlayInteractionStyleOneMusicView", &gOrigStyleOneMusicViewLayout, DYYYStyleOneMusicViewLayoutSubviews, NO},
        {"AWEPlayInteractionStyleTwoMusicView", &gOrigStyleTwoMusicViewLayout, DYYYStyleTwoMusicViewLayoutSubviews, NO},
        {"AFDCancelMuteAwemeView", &gOrigCancelMuteAwemeViewLayout, DYYYCancelMuteAwemeViewLayoutSubviews, YES},
        {"AWELiveCancelMuteAwemeView", &gOrigLiveCancelMuteAwemeViewLayout, DYYYLiveCancelMuteAwemeViewLayoutSubviews, NO},
    };

    atomic_store_explicit(&gDYYYMusicButtonMissingTargetClasses, false, memory_order_release);
    NSUInteger installed = 0;
    for (size_t i = 0; i < sizeof(specs) / sizeof(specs[0]); i++) {
        Class cls = objc_getClass(specs[i].className);
        if (!cls) {
            atomic_store_explicit(&gDYYYMusicButtonMissingTargetClasses, true, memory_order_release);
            if (specs[i].required) {
                NSLog(@"[DYYY][RuntimeHook][HideMusicButton] 类未加载：%s", specs[i].className);
            }
            continue;
        }
        if (DYYYInstallLayoutSubviewsHook(cls, specs[i].replacement, specs[i].originalSlot, specs[i].required)) {
            installed += 1;
        }
    }

    BOOL retryNeeded = atomic_load_explicit(&gDYYYMusicButtonMissingTargetClasses, memory_order_acquire);
    atomic_store_explicit(&gDYYYMusicButtonInstallInProgress, false, memory_order_release);
    NSLog(@"[DYYY][RuntimeHook][HideMusicButton] 安装尝试完成，成功 %lu 个目标，待类加载重试=%@",
          (unsigned long)installed,
          retryNeeded ? @"YES" : @"NO");
    if (retryNeeded) {
        DYYYRegisterMusicHookRetryObservers();
    }
}

void DYYYStartHideMusicButtonHooks(void) {
    if (NSThread.isMainThread) {
        DYYYAttemptInstallHideMusicButtonHooks();
    } else {
        DYYYQueueMusicHookAttempt();
    }
}

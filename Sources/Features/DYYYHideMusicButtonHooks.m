#import "DYYYHideMusicButtonHooks.h"

#import "AwemeHeaders.h"

#import <UIKit/UIKit.h>
#import <objc/runtime.h>
#import <objc/message.h>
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

static atomic_bool gDYYYHideMusicButtonHooksStarted = false;
typedef struct DYYYRightStackReflowContext {
    __unsafe_unretained UIStackView *stack;
    struct DYYYRightStackReflowContext *previous;
} DYYYRightStackReflowContext;
static DYYYRightStackReflowContext *gDYYYRightStackReflowContexts;
static BOOL gDYYYSuppressRightStackRefresh;

static BOOL DYYYRightStackIsReentrant(UIStackView *stack) {
    for (DYYYRightStackReflowContext *context = gDYYYRightStackReflowContexts;
         stack && context; context = context->previous) {
        if (context->stack == stack) return YES;
    }
    return NO;
}

static DYYYVoidLayoutIMP gOrigMusicCoverButtonLayout = NULL;
static DYYYVoidLayoutIMP gOrigListenFeedViewLayout = NULL;
static DYYYVoidLayoutIMP gOrigClassicMusicViewLayout = NULL;
static DYYYVoidLayoutIMP gOrigStyleOneMusicViewLayout = NULL;
static DYYYVoidLayoutIMP gOrigStyleTwoMusicViewLayout = NULL;
static DYYYVoidLayoutIMP gOrigSingleSongMusicStyleViewLayout = NULL;
static DYYYVoidLayoutIMP gOrigCancelMuteAwemeViewLayout = NULL;
static DYYYVoidLayoutIMP gOrigLiveCancelMuteAwemeViewLayout = NULL;

static BOOL DYYYHideMusicButtonEnabled(void) {
    return DYYYGetBool(kDYYYHideMusicButtonKey);
}

static BOOL DYYYShouldHideCancelMuteChrome(void) {
    // 隐藏音乐按钮时，默认静音场景下占同一右下角位的「取消静音」也应一并收掉。
    return DYYYHideMusicButtonEnabled() || DYYYGetBool(kDYYYHideCancelMuteKey);
}

// 只登记确实由本功能改动的实例。弱键不延长视图生命周期，也不按 isEqual: 合并复用对象。
static NSMapTable<UIView *, NSNumber *> *gDYYYMusicOriginalHidden;

// 精确跟踪物理 hidden 增量：借用现有 UIView setter Hook 观察让权，不另加 Hook。
typedef NS_ENUM(NSUInteger, DYYYInteractionHiddenKind) {
    DYYYInteractionHiddenMusic,
    DYYYInteractionHiddenButton,
    DYYYInteractionHiddenRow,
};
static char kDYYYInteractionHiddenLeaseKey;
static __unsafe_unretained UIView *gDYYYInteractionHiddenWritingView;
static atomic_uint gDYYYInteractionHiddenLeaseCount = 0;

@interface DYYYInteractionHiddenLease : NSObject
@property(nonatomic) DYYYInteractionHiddenKind kind;
@property(nonatomic, weak) id owner;
@end
@implementation DYYYInteractionHiddenLease
- (instancetype)init {
    self = [super init];
    if (self) atomic_fetch_add_explicit(&gDYYYInteractionHiddenLeaseCount, 1, memory_order_relaxed);
    return self;
}
- (void)dealloc {
    atomic_fetch_sub_explicit(&gDYYYInteractionHiddenLeaseCount, 1, memory_order_relaxed);
}
@end

static void DYYYWriteInteractionHidden(UIView *view, BOOL hidden) {
    UIView *previous = gDYYYInteractionHiddenWritingView;
    gDYYYInteractionHiddenWritingView = view;
    @try { view.hidden = hidden; }
    @finally { gDYYYInteractionHiddenWritingView = previous; }
}

static void DYYYClaimInteractionHidden(UIView *view, DYYYInteractionHiddenKind kind, id owner) {
    DYYYInteractionHiddenLease *lease = [DYYYInteractionHiddenLease new];
    lease.kind = kind;
    lease.owner = owner;
    objc_setAssociatedObject(view, &kDYYYInteractionHiddenLeaseKey, lease, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    DYYYWriteInteractionHidden(view, YES);
}

static BOOL DYYYReleaseInteractionHidden(UIView *view, DYYYInteractionHiddenKind kind, id owner) {
    DYYYInteractionHiddenLease *lease = objc_getAssociatedObject(view, &kDYYYInteractionHiddenLeaseKey);
    if (!lease || lease.kind != kind || lease.owner != owner) return NO;
    objc_setAssociatedObject(view, &kDYYYInteractionHiddenLeaseKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    if (view.hidden) DYYYWriteInteractionHidden(view, NO);
    return YES;
}

static void DYYYRefreshRightStackContainingView(UIView *view);
static void DYYYRefreshTrackedRightStacks(void);

static BOOL DYYYSetMusicChromeHidden(UIView *view, BOOL hide) {
    if (!NSThread.isMainThread || ![view isKindOfClass:[UIView class]]) return NO;
    NSNumber *original = [gDYYYMusicOriginalHidden objectForKey:view];
    BOOL changed = NO;
    if (!hide) {
        if (original) {
            [gDYYYMusicOriginalHidden removeObjectForKey:view];
            changed = DYYYReleaseInteractionHidden(view, DYYYInteractionHiddenMusic, nil);
        }
    } else if (!view.hidden) {
        // 只认领实际的 NO -> YES，不认领宿主先前的隐藏，也不覆盖首次所有权。
        if (!gDYYYMusicOriginalHidden) {
            gDYYYMusicOriginalHidden = [NSMapTable mapTableWithKeyOptions:NSPointerFunctionsWeakMemory | NSPointerFunctionsObjectPointerPersonality
                                                          valueOptions:NSPointerFunctionsStrongMemory];
        }
        [gDYYYMusicOriginalHidden setObject:@NO forKey:view];
        DYYYClaimInteractionHidden(view, DYYYInteractionHiddenMusic, nil);
        changed = YES;
    }
    if (changed && !gDYYYSuppressRightStackRefresh) DYYYRefreshRightStackContainingView(view);
    return changed;
}

static void DYYYSetMusicChromeHiddenWithoutStackRefresh(UIView *view, BOOL hide) {
    BOOL previous = gDYYYSuppressRightStackRefresh;
    gDYYYSuppressRightStackRefresh = YES;
    @try { DYYYSetMusicChromeHidden(view, hide); }
    @finally { gDYYYSuppressRightStackRefresh = previous; }
}

static BOOL DYYYClassNameMatchesMusicContainer(NSString *className) {
    if (className.length == 0) {
        return NO;
    }
    return [className isEqualToString:@"AWEPlayInteractionMusicView"] ||
           [className isEqualToString:@"AWEPlayInteractionStyleOneMusicView"] ||
           [className isEqualToString:@"AWEPlayInteractionStyleTwoMusicView"] ||
           [className isEqualToString:@"AWEPlayInteractionListenFeedView"] ||
           [className isEqualToString:@"AWEPlayInteractionSingleSongMusicStyleView"];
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
    if (!NSThread.isMainThread || ![button isKindOfClass:[UIView class]]) return;
    BOOL enabled = DYYYHideMusicButtonEnabled() && object_getClass(button) == objc_getClass("AWEMusicCoverButton");
    UIView *container = enabled ? DYYYNearestMusicContainerView(button) : nil;
    // 无已知容器时只处理封面自身。复用后进入容器或标签改变时，释放旧的按钮覆盖。
    BOOL fallback = enabled && !container && DYYYMusicCoverAccessibilityShouldHide(button.accessibilityLabel);
    DYYYSetMusicChromeHidden(button, fallback);
    if (container) DYYYSetMusicChromeHidden(container, YES);
}

static void DYYYHideMusicContainerIfNeeded(UIView *view) {
    DYYYSetMusicChromeHidden(view, DYYYHideMusicButtonEnabled() &&
                            DYYYClassNameMatchesMusicContainer(NSStringFromClass(object_getClass(view))));
}

static BOOL DYYYIsCancelMuteView(UIView *view) {
    Class cls = object_getClass(view);
    return cls == objc_getClass("AFDCancelMuteAwemeView") || cls == objc_getClass("AWELiveCancelMuteAwemeView");
}

static void DYYYHideCancelMuteViewIfNeeded(UIView *view) {
    DYYYSetMusicChromeHidden(view, DYYYShouldHideCancelMuteChrome() && DYYYIsCancelMuteView(view));
}

static void DYYYReleaseDisabledMusicChrome(void) {
    if (!gDYYYMusicOriginalHidden.count || DYYYHideMusicButtonEnabled()) return;
    BOOL keepMute = DYYYShouldHideCancelMuteChrome();
    BOOL previous = gDYYYSuppressRightStackRefresh;
    gDYYYSuppressRightStackRefresh = YES;
    @try {
        for (UIView *view in gDYYYMusicOriginalHidden.keyEnumerator.allObjects) {
            if (keepMute && DYYYIsCancelMuteView(view)) continue;
            DYYYSetMusicChromeHidden(view, NO);
        }
    } @finally {
        gDYYYSuppressRightStackRefresh = previous;
    }
}

#pragma mark - Native right interaction reflow

// 增强层只持有自己写下的 hidden / inactive；不保存 frame，不改 UIStackView 的排列。
@interface DYYYRightBoundaryLease : NSObject
@property(nonatomic, strong) NSLayoutConstraint *constraint;
@property(nonatomic, weak) UIView *row;
@property(nonatomic, weak) id firstItem;
@property(nonatomic, weak) id secondItem;
@property(nonatomic) NSLayoutAttribute firstAttribute;
@property(nonatomic) NSLayoutAttribute secondAttribute;
@property(nonatomic) NSLayoutRelation relation;
@property(nonatomic) CGFloat multiplier;
@property(nonatomic) CGFloat constant;
@property(nonatomic) UILayoutPriority priority;
@property(nonatomic, copy) NSString *identifier;
@end
@implementation DYYYRightBoundaryLease
@end

// 仅在同步检查/提交期间强持有端点；绝不存入长期 row lease。
@interface DYYYRightBoundaryPin : NSObject
@property(nonatomic, strong) UIView *row;
@property(nonatomic, strong) id firstItem;
@property(nonatomic, strong) id secondItem;
@end
@implementation DYYYRightBoundaryPin
@end

@interface DYYYRightRowLease : NSObject
@property(nonatomic, weak) UIView *row;
@property(nonatomic, weak) UIStackView *stack;
@property(nonatomic, weak) id element;
@property(nonatomic) BOOL hadElement;
@property(nonatomic, copy) NSString *elementName;
@property(nonatomic, strong) NSHashTable<UIView *> *children;
@property(nonatomic, strong) NSMutableArray<DYYYRightBoundaryLease *> *boundaries;
@property(nonatomic) BOOL hiddenOwned;
@end
@implementation DYYYRightRowLease
@end

@interface DYYYRightStackState : NSObject
@property(nonatomic, strong) NSMutableArray<DYYYRightRowLease *> *rows;
@property(nonatomic) BOOL updating;
@end
@implementation DYYYRightStackState
@end

@interface DYYYRightButtonLease : NSObject
@property(nonatomic, weak) UIView *row;
@property(nonatomic, weak) id element;
@property(nonatomic) BOOL hadElement;
@property(nonatomic, copy) NSString *elementName;
@property(nonatomic, copy) NSString *settingKey;
@end
@implementation DYYYRightButtonLease
@end

static NSMapTable<UIStackView *, DYYYRightStackState *> *gDYYYRightStacks;
static NSMapTable<UIView *, DYYYRightButtonLease *> *gDYYYRightButtons;
static NSDictionary<NSString *, NSNumber *> *gDYYYRightSettingsSnapshot;
static atomic_bool gDYYYRightSettingsRefreshPending = false;

void DYYYRightInteractionObserveHiddenWrite(UIView *view) {
    if (atomic_load_explicit(&gDYYYInteractionHiddenLeaseCount, memory_order_relaxed) == 0 || !NSThread.isMainThread) return;
    if (gDYYYInteractionHiddenWritingView == view) return;
    DYYYInteractionHiddenLease *lease = objc_getAssociatedObject(view, &kDYYYInteractionHiddenLeaseKey);
    if (!lease) return;
    // 即便宿主再次写 YES（值未变），也是真实的新写者，旧恢复权立即作废。
    objc_setAssociatedObject(view, &kDYYYInteractionHiddenLeaseKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    if (lease.kind == DYYYInteractionHiddenMusic) {
        [gDYYYMusicOriginalHidden removeObjectForKey:view];
    } else if (lease.kind == DYYYInteractionHiddenButton) {
        if ([gDYYYRightButtons objectForKey:view] == lease.owner) [gDYYYRightButtons removeObjectForKey:view];
    } else {
        DYYYRightRowLease *rowLease = lease.owner;
        if (rowLease.row == view) rowLease.hiddenOwned = NO;
    }
}

static NSMapTable *DYYYRightWeakMap(void) {
    return [NSMapTable mapTableWithKeyOptions:NSPointerFunctionsWeakMemory | NSPointerFunctionsObjectPointerPersonality
                               valueOptions:NSPointerFunctionsStrongMemory];
}

static id DYYYRightObjectForSelector(id object, SEL selector) {
    if (![object respondsToSelector:selector]) return nil;
    @try { return ((id (*)(id, SEL))objc_msgSend)(object, selector); }
    @catch (__unused NSException *exception) { return nil; }
}

static NSString *DYYYRightElementName(UIView *row) {
    id name = DYYYRightObjectForSelector(row, NSSelectorFromString(@"elementClassName"));
    return [name isKindOfClass:NSString.class] ? name : nil;
}

static BOOL DYYYIsPlaybackRightStack(UIView *view) {
    Class stackClass = objc_getClass("AWEElementStackView");
    if (!stackClass || ![view isKindOfClass:stackClass] || ![view isKindOfClass:UIStackView.class] ||
        ((UIStackView *)view).axis != UILayoutConstraintAxisVertical || ![view.accessibilityLabel isEqualToString:@"right"]) return NO;
    Class playClass = objc_getClass("AWEPlayInteractionViewController");
    Protocol *playProtocol = NSProtocolFromString(@"AWEPlayInteractionViewControllerProtocol");
    NSUInteger guard = 0;
    for (UIResponder *responder = view.nextResponder; responder && guard++ < 64; responder = responder.nextResponder) {
        if (![responder isKindOfClass:UIViewController.class]) continue;
        if ((playClass && [responder isKindOfClass:playClass]) || (playProtocol && [responder conformsToProtocol:playProtocol])) return YES;
    }
    return NO;
}

static NSString *DYYYRightButtonSettingKey(NSString *name) {
    if ([name isEqualToString:@"AWEPlayInteractionLikeElement"]) return @"DYYYHideLikeButton";
    if ([name isEqualToString:@"AWEPlayInteractionCommentElement"] ||
        [name isEqualToString:@"AWEPlayInteractionStandardCommentElement"]) return @"DYYYHideCommentButton";
    if ([name isEqualToString:@"AWEPlayInteractionFavoriteElement"]) return @"DYYYHideCollectButton";
    if ([name isEqualToString:@"AWEPlayInteractionShareElement"]) return @"DYYYHideShareButton";
    return nil;
}

static BOOL DYYYRightButtonMatchesKey(UIView *button, NSString *key) {
    NSString *label = button.accessibilityLabel;
    if ([key isEqualToString:@"DYYYHideLikeButton"]) return [label isEqualToString:@"点赞"];
    if ([key isEqualToString:@"DYYYHideCommentButton"]) return [label isEqualToString:@"评论"];
    if ([key isEqualToString:@"DYYYHideShareButton"]) return [label isEqualToString:@"分享"];
    if (![key isEqualToString:@"DYYYHideCollectButton"]) return NO;
    NSArray *values = @[label ?: @"", button.accessibilityIdentifier ?: @"",
                        DYYYRightObjectForSelector(button, NSSelectorFromString(@"imageNameString")) ?: @""];
    for (id value in values) {
        if (![value isKindOfClass:NSString.class]) continue;
        NSString *lower = [value lowercaseString];
        if ([lower containsString:@"收藏"] || [lower containsString:@"favorite"] || [lower containsString:@"collect"]) return YES;
    }
    return NO;
}

static BOOL DYYYIsRightMusicRow(NSString *name) {
    return [name isEqualToString:@"AWEPlayInteractionMusicAiRefactorElement"] ||
           [name isEqualToString:@"AWEPlayInteractionMusicElement"];
}

static UIView *DYYYRightStackForContent(UIView *content, UIView **rowOut) {
    UIView *row = content.superview;
    UIStackView *stack = (UIStackView *)row.superview;
    if (!DYYYIsPlaybackRightStack(stack) || ![stack.arrangedSubviews containsObject:row]) return nil;
    if (rowOut) *rowOut = row;
    return stack;
}

static BOOL DYYYRightButtonHasSameBinding(UIView *button, DYYYRightButtonLease *lease) {
    return lease.row && button.superview == lease.row && (!lease.hadElement || lease.element) &&
        [lease.elementName isEqualToString:DYYYRightElementName(lease.row)] &&
        lease.element == DYYYRightObjectForSelector(lease.row, NSSelectorFromString(@"element"));
}

static void DYYYReleaseRightButton(UIView *button) {
    DYYYRightButtonLease *lease = [gDYYYRightButtons objectForKey:button];
    if (!lease) return;
    [gDYYYRightButtons removeObjectForKey:button];
    DYYYReleaseInteractionHidden(button, DYYYInteractionHiddenButton, lease);
}

static void DYYYApplyRightInteractionButtonHiddenForRow(UIView *button, UIView *row, NSString *key, BOOL hide) {
    DYYYRightButtonLease *old = [gDYYYRightButtons objectForKey:button];
    if (old && (!DYYYRightButtonHasSameBinding(button, old) || ![old.settingKey isEqualToString:key])) {
        UIView *previousRow = old.row;
        DYYYReleaseRightButton(button);
        if (previousRow.superview != row.superview) DYYYRefreshRightStackContainingView(previousRow);
    }
    if (!key) return;
    hide = hide && DYYYGetBool(key); // 标签开关不能通过此入口取得整行隐藏权。
    if (hide && !button.hidden) {
        if (!gDYYYRightButtons) gDYYYRightButtons = DYYYRightWeakMap();
        DYYYRightButtonLease *lease = [DYYYRightButtonLease new];
        lease.row = row;
        lease.element = DYYYRightObjectForSelector(row, NSSelectorFromString(@"element"));
        lease.hadElement = lease.element != nil;
        lease.elementName = DYYYRightElementName(row);
        lease.settingKey = key;
        [gDYYYRightButtons setObject:lease forKey:button];
        DYYYClaimInteractionHidden(button, DYYYInteractionHiddenButton, lease);
    } else if (!hide) {
        DYYYReleaseRightButton(button);
    }
}

static BOOL DYYYApplyRightInteractionButtonHiddenInternal(UIView *button, BOOL hide) {
    if (!NSThread.isMainThread || ![button isKindOfClass:UIView.class]) return NO;
    UIView *row = nil;
    UIView *stack = DYYYRightStackForContent(button, &row);
    Class buttonClass = objc_getClass("AWEFeedVideoButton");
    NSString *key = stack && buttonClass && [button isKindOfClass:buttonClass] ? DYYYRightButtonSettingKey(DYYYRightElementName(row)) : nil;
    if (key && !DYYYRightButtonMatchesKey(button, key)) key = nil;
    if (!key) {
        DYYYApplyRightInteractionButtonHiddenForRow(button, row, nil, hide);
        return NO;
    }
    DYYYApplyRightInteractionButtonHiddenForRow(button, row, key, hide);
    if (!DYYYRightStackIsReentrant((UIStackView *)stack)) DYYYUpdateRightInteractionReflow(stack);
    return YES;
}

BOOL DYYYApplyRightInteractionButtonHidden(UIView *button, BOOL hide) {
    return DYYYApplyRightInteractionButtonHiddenInternal(button, hide);
}

static BOOL DYYYRightRowWantsCollapse(UIView *row) {
    NSString *name = DYYYRightElementName(row);
    NSString *buttonKey = DYYYRightButtonSettingKey(name);
    BOOL musicRow = DYYYIsRightMusicRow(name);
    // 按钮可能已有隐藏租约，但行因原生 hidden / 可见兄弟而从未取得收缩租约。
    for (UIView *child in row.subviews) {
        DYYYRightButtonLease *buttonLease = [gDYYYRightButtons objectForKey:child];
        if (buttonLease && !DYYYRightButtonHasSameBinding(child, buttonLease)) DYYYReleaseRightButton(child);
    }
    if (!buttonKey && !musicRow) return NO;
    BOOL explicitWholeItem = NO;
    BOOL visibleSibling = NO;
    Class buttonClass = objc_getClass("AWEFeedVideoButton");
    for (UIView *child in row.subviews) {
        BOOL requested = NO;
        if (buttonKey && buttonClass && [child isKindOfClass:buttonClass] && DYYYRightButtonMatchesKey(child, buttonKey)) {
            requested = DYYYGetBool(buttonKey);
            DYYYApplyRightInteractionButtonHiddenForRow(child, row, buttonKey, requested);
        } else if (musicRow && DYYYIsCancelMuteView(child)) {
            requested = DYYYShouldHideCancelMuteChrome();
            DYYYSetMusicChromeHiddenWithoutStackRefresh(child, requested);
        } else if (musicRow && DYYYClassNameMatchesMusicContainer(NSStringFromClass(object_getClass(child)))) {
            requested = DYYYHideMusicButtonEnabled();
            DYYYSetMusicChromeHiddenWithoutStackRefresh(child, requested);
        } else if (musicRow && object_getClass(child) == objc_getClass("AWEMusicCoverButton") &&
                   DYYYMusicCoverAccessibilityShouldHide(child.accessibilityLabel)) {
            requested = DYYYHideMusicButtonEnabled();
            DYYYSetMusicChromeHiddenWithoutStackRefresh(child, requested);
        }
        DYYYInteractionHiddenLease *hiddenLease = objc_getAssociatedObject(child, &kDYYYInteractionHiddenLeaseKey);
        BOOL ownedWholeItem = (hiddenLease.kind == DYYYInteractionHiddenMusic && hiddenLease &&
                               [gDYYYMusicOriginalHidden objectForKey:child] != nil) ||
                              (hiddenLease.kind == DYYYInteractionHiddenButton && hiddenLease.owner &&
                               [gDYYYRightButtons objectForKey:child] == hiddenLease.owner);
        if (requested && child.hidden && ownedWholeItem) explicitWholeItem = YES;
        else if (!child.hidden && child.alpha > 0.01) visibleSibling = YES;
    }
    // 空 wrapper / 仅原生隐藏的未知内容 / Hide*Label 均不构成整项收缩依据。
    return explicitWholeItem && !visibleSibling;
}

// 存活性只由弱快照提升后的强引用和真实父子关系证明，不能向旧约束询问端点。
static BOOL DYYYRightBoundaryIsLocal(id first, id second, UIView *row) {
    if (!row || !first || !second || first == second) return NO;
    id child = first == row ? second : (second == row ? first : nil);
    return [child isKindOfClass:UIView.class] && ((UIView *)child).superview == row;
}

static DYYYRightBoundaryPin *DYYYRightPinBoundary(DYYYRightBoundaryLease *saved, UIView *expectedRow) {
    DYYYRightBoundaryPin *pin = [DYYYRightBoundaryPin new];
    pin.row = saved.row;
    pin.firstItem = saved.firstItem;
    pin.secondItem = saved.secondItem;
    if (pin.row != expectedRow || !DYYYRightBoundaryIsLocal(pin.firstItem, pin.secondItem, pin.row)) return nil;
    return pin;
}

static BOOL DYYYRightBoundarySnapshotMatches(DYYYRightBoundaryLease *lease) {
    // NSLayoutConstraint 的端点只读、不可重绑；身份由存活的弱快照验证，旧 c 永不读取 item。
    NSLayoutConstraint *c = lease.constraint;
    return c && c.firstAttribute == lease.firstAttribute && c.secondAttribute == lease.secondAttribute &&
        c.relation == lease.relation && c.multiplier == lease.multiplier && c.constant == lease.constant &&
        c.priority == lease.priority && (c.identifier == lease.identifier || [c.identifier isEqualToString:lease.identifier]);
}

static BOOL DYYYRightBoundarySharesAnchors(NSLayoutConstraint *current, DYYYRightBoundaryLease *saved, DYYYRightBoundaryPin *pin) {
    if (!current.active) return NO;
    // 这里只读当前 row.constraints 内仍 active 的约束，绝不把 saved.constraint 传入。
    id first = current.firstItem;
    id second = current.secondItem;
    return (first == pin.firstItem && second == pin.secondItem &&
            current.firstAttribute == saved.firstAttribute && current.secondAttribute == saved.secondAttribute) ||
           (first == pin.secondItem && second == pin.firstItem &&
            current.firstAttribute == saved.secondAttribute && current.secondAttribute == saved.firstAttribute);
}

static BOOL DYYYRightBoundaryHasReplacement(DYYYRightBoundaryLease *saved, DYYYRightBoundaryPin *pin) {
    // inactive 约束从 row.constraints 消失是正常现象；仅新的同 anchors 活跃对象可否决旧恢复。
    for (NSLayoutConstraint *current in [pin.row.constraints copy]) {
        if (current != saved.constraint && current.active &&
            DYYYRightBoundarySharesAnchors(current, saved, pin)) return YES;
    }
    return NO;
}

// 暂停清理与退租恢复共用安全提交门；precise_lifetime 保证引用活到 setActive: 完成。
static BOOL DYYYRightValidateBoundary(DYYYRightBoundaryLease *saved, UIView *row, BOOL restore) {
    __attribute__((objc_precise_lifetime)) DYYYRightBoundaryPin *pin = DYYYRightPinBoundary(saved, row);
    if (!pin) return NO;
    NSLayoutConstraint *c = saved.constraint;
    if (!c || c.active || !DYYYRightBoundarySnapshotMatches(saved) ||
        DYYYRightBoundaryHasReplacement(saved, pin) || !DYYYRightBoundaryIsLocal(pin.firstItem, pin.secondItem, pin.row)) return NO;
    if (restore) c.active = YES;
    return YES;
}

static BOOL DYYYRightBoundaryNeedsSuspension(NSLayoutConstraint *c, DYYYRightBoundaryPin *pin) {
    if (!c.active || c.priority != UILayoutPriorityRequired || c.relation != NSLayoutRelationEqual ||
        [c.identifier hasPrefix:@"UISV-"] || !DYYYRightBoundaryIsLocal(pin.firstItem, pin.secondItem, pin.row)) return NO;
    NSLayoutAttribute rowAttribute = pin.firstItem == pin.row ? c.firstAttribute : c.secondAttribute;
    NSLayoutAttribute contentAttribute = pin.firstItem == pin.row ? c.secondAttribute : c.firstAttribute;
    return (rowAttribute == NSLayoutAttributeTop && contentAttribute == NSLayoutAttributeTop) ||
           (rowAttribute == NSLayoutAttributeBottom && contentAttribute == NSLayoutAttributeBottom);
}

static BOOL DYYYRightSuspendBoundaries(DYYYRightRowLease *lease) {
    BOOL changed = NO;
    __attribute__((objc_precise_lifetime)) UIView *row = lease.row;
    for (DYYYRightBoundaryLease *old in [lease.boundaries copy]) {
        if (!DYYYRightValidateBoundary(old, row, NO)) [lease.boundaries removeObjectIdenticalTo:old];
    }
    // row 及当前直接 children 在整个新约束捕获期间保持存活。
    __attribute__((objc_precise_lifetime)) NSArray<UIView *> *children = [row.subviews copy];
    for (NSLayoutConstraint *c in [row.constraints copy]) {
        if (!c.active) continue;
        __attribute__((objc_precise_lifetime)) DYYYRightBoundaryPin *pin = [DYYYRightBoundaryPin new];
        pin.row = row;
        pin.firstItem = c.firstItem;
        pin.secondItem = c.secondItem;
        if (!DYYYRightBoundaryNeedsSuspension(c, pin)) continue;
        UIView *child = pin.firstItem == row ? pin.secondItem : pin.firstItem;
        if (![children containsObject:child]) continue;
        DYYYRightBoundaryLease *saved = [DYYYRightBoundaryLease new];
        saved.constraint = c;
        saved.row = row;
        saved.firstItem = pin.firstItem;
        saved.secondItem = pin.secondItem;
        saved.firstAttribute = c.firstAttribute;
        saved.secondAttribute = c.secondAttribute;
        saved.relation = c.relation;
        saved.multiplier = c.multiplier;
        saved.constant = c.constant;
        saved.priority = c.priority;
        saved.identifier = c.identifier;
        [lease.boundaries addObject:saved];
        c.active = NO;
        changed = YES;
    }
    return changed;
}

static BOOL DYYYRightRowHasSameElement(DYYYRightRowLease *lease) {
    return lease.row && (!lease.hadElement || lease.element) &&
        [lease.elementName isEqualToString:DYYYRightElementName(lease.row)] &&
        lease.element == DYYYRightObjectForSelector(lease.row, NSSelectorFromString(@"element"));
}

static BOOL DYYYRightRowHasSameBinding(DYYYRightRowLease *lease) {
    UIView *row = lease.row;
    if (row.superview != lease.stack || !DYYYRightRowHasSameElement(lease) || row.subviews.count != lease.children.count) return NO;
    for (UIView *child in row.subviews) if (![lease.children containsObject:child]) return NO;
    return YES;
}

static void DYYYReleaseRightRow(DYYYRightRowLease *lease) {
    UIView *row = lease.row;
    // 仅遍历此租约登记的直接内容，清理已移出/重绑叶子的物理增量，不扫描全局视图。
    for (UIView *child in lease.children.allObjects) {
        DYYYRightButtonLease *buttonLease = [gDYYYRightButtons objectForKey:child];
        if (buttonLease && (!DYYYRightButtonHasSameBinding(child, buttonLease) ||
            !DYYYRightStackForContent(child, NULL) || !DYYYGetBool(buttonLease.settingKey))) DYYYReleaseRightButton(child);
    }
    // hidden 令牌属于这个物理 row 的资源增量；外部 setter（包括 B 再写 YES）已精确撤权。
    // 因而重绑时能撤回仍属于本模块的增量，又不会以 A 的基线覆盖 B 的原生写入。
    if (lease.hiddenOwned) DYYYReleaseInteractionHidden(row, DYYYInteractionHiddenRow, lease);
    lease.hiddenOwned = NO;
    for (DYYYRightBoundaryLease *saved in lease.boundaries) {
        UIView *row = lease.row;
        // 端点可能已经释放；必须先从弱快照强持有并验证物理父子关系，
        // 安全门失败时绝不查询旧 constraint 的 firstItem / secondItem。
        DYYYRightValidateBoundary(saved, row, YES);
    }
    [lease.boundaries removeAllObjects];
    [lease.stack setNeedsLayout];
}

void DYYYUpdateRightInteractionReflow(UIView *view) {
    if (!NSThread.isMainThread || ![view isKindOfClass:UIView.class]) return;
    UIStackView *stack = (UIStackView *)view;
    // One synchronous pass owns its stack. Leaf work in that pass never repeats lookup/apply/reflow.
    if (DYYYRightStackIsReentrant(stack)) return;
    DYYYRightStackState *state = [gDYYYRightStacks objectForKey:stack];
    if (state.updating) return;
    DYYYRightStackReflowContext context = { stack, gDYYYRightStackReflowContexts };
    gDYYYRightStackReflowContexts = &context;
    @try {
        BOOL eligible = DYYYIsPlaybackRightStack(view);
        if (!eligible) {
            if (state) {
                state.updating = YES;
                @try {
                    for (DYYYRightRowLease *lease in [state.rows copy]) DYYYReleaseRightRow(lease);
                    [gDYYYRightStacks removeObjectForKey:stack];
                } @finally {
                    state.updating = NO;
                }
            }
            return;
        }
        if (!state) {
            if (!gDYYYRightStacks) gDYYYRightStacks = DYYYRightWeakMap();
            state = [DYYYRightStackState new];
            state.rows = [NSMutableArray array];
            [gDYYYRightStacks setObject:state forKey:stack];
        }
        state.updating = YES;
        @try {
            NSArray<UIView *> *rows = [stack.arrangedSubviews copy];
            for (DYYYRightRowLease *lease in [state.rows copy]) {
                if (!lease.row || ![rows containsObject:lease.row] || !DYYYRightRowHasSameBinding(lease)) {
                    DYYYReleaseRightRow(lease);
                    [state.rows removeObjectIdenticalTo:lease];
                }
            }
            for (UIView *row in rows) {
                if (row.superview != stack) continue;
                DYYYRightRowLease *lease = nil;
                for (DYYYRightRowLease *candidate in state.rows) if (candidate.row == row) { lease = candidate; break; }
                BOOL collapse = DYYYRightRowWantsCollapse(row);
                if (!collapse) {
                    if (lease) {
                        DYYYReleaseRightRow(lease);
                        [state.rows removeObjectIdenticalTo:lease];
                    }
                    continue;
                }
                if (!lease && row.hidden) continue; // 宿主原本已隐藏的行不认领，也不碰其约束。
                if (!lease) {
                    lease = [DYYYRightRowLease new];
                    lease.row = row;
                    lease.stack = stack;
                    lease.element = DYYYRightObjectForSelector(row, NSSelectorFromString(@"element"));
                    lease.hadElement = lease.element != nil;
                    lease.elementName = DYYYRightElementName(row);
                    lease.children = [NSHashTable hashTableWithOptions:NSPointerFunctionsWeakMemory | NSPointerFunctionsObjectPointerPersonality];
                    for (UIView *child in row.subviews) [lease.children addObject:child];
                    lease.boundaries = [NSMutableArray array];
                    [state.rows addObject:lease];
                }
                BOOL changed = DYYYRightSuspendBoundaries(lease);
                if (!row.hidden) {
                    lease.hiddenOwned = YES;
                    DYYYClaimInteractionHidden(row, DYYYInteractionHiddenRow, lease);
                    changed = YES;
                }
                if (changed) [stack setNeedsLayout];
            }
        } @finally {
            state.updating = NO;
        }
    } @finally {
        gDYYYRightStackReflowContexts = context.previous;
    }
}

static NSArray<NSString *> *DYYYRightSettingsKeys(void) {
    return @[@"DYYYHideMusicButton", @"DYYYHideCancelMute", @"DYYYHideLikeButton",
             @"DYYYHideCommentButton", @"DYYYHideCollectButton", @"DYYYHideShareButton"];
}

static NSDictionary<NSString *, NSNumber *> *DYYYRightSettingsSnapshot(void) {
    NSMutableDictionary<NSString *, NSNumber *> *snapshot = [NSMutableDictionary dictionary];
    for (NSString *key in DYYYRightSettingsKeys()) snapshot[key] = @(DYYYGetBool(key));
    return [snapshot copy];
}

static void DYYYRefreshRightSettingsIfChanged(void) {
    if (!NSThread.isMainThread) return;
    NSDictionary<NSString *, NSNumber *> *previous = gDYYYRightSettingsSnapshot;
    NSDictionary<NSString *, NSNumber *> *current = DYYYRightSettingsSnapshot();
    if ([previous isEqualToDictionary:current]) return;
    gDYYYRightSettingsSnapshot = current;
    BOOL musicChanged = NO;
    for (NSString *key in @[@"DYYYHideMusicButton", @"DYYYHideCancelMute"]) {
        if (![previous[key] isEqual:current[key]]) { musicChanged = YES; break; }
    }
    if (musicChanged) DYYYReleaseDisabledMusicChrome();
    DYYYRefreshTrackedRightStacks();
}

static void DYYYQueueRightSettingsRefresh(void);

static void DYYYRefreshRightStackContainingView(UIView *view) {
    // Music leaves can notify during a stack pass; unrelated stacks retain their refresh.
    if (!NSThread.isMainThread || !view) return;
    // 音乐封面可能位于已知音乐容器内部，但收缩的只能是真实 arranged row。
    Class stackClass = objc_getClass("AWEElementStackView");
    NSUInteger guard = 0;
    for (UIView *parent = view.superview; parent && guard++ < 32; parent = parent.superview) {
        if (stackClass && [parent isKindOfClass:stackClass]) {
            if (!DYYYRightStackIsReentrant((UIStackView *)parent)) DYYYUpdateRightInteractionReflow(parent);
            return;
        }
    }
}

static void DYYYRefreshTrackedRightStacks(void) {
    if (!NSThread.isMainThread) return;
    for (UIView *button in gDYYYRightButtons.keyEnumerator.allObjects) {
        DYYYRightButtonLease *lease = [gDYYYRightButtons objectForKey:button];
        UIView *stack = DYYYRightStackForContent(button, NULL);
        if (!stack || !DYYYRightButtonHasSameBinding(button, lease) || !DYYYGetBool(lease.settingKey)) DYYYReleaseRightButton(button);
    }
    for (UIStackView *stack in gDYYYRightStacks.keyEnumerator.allObjects) {
        DYYYUpdateRightInteractionReflow(stack);
    }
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

static void DYYYSingleSongMusicStyleViewLayoutSubviews(id self, SEL _cmd) {
    if (gOrigSingleSongMusicStyleViewLayout) {
        gOrigSingleSongMusicStyleViewLayout(self, _cmd);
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

void DYYYStartHideMusicButtonHooks(void) {
    bool expected = false;
    if (!atomic_compare_exchange_strong(&gDYYYHideMusicButtonHooksStarted, &expected, true)) {
        return;
    }

    gDYYYRightSettingsSnapshot = DYYYRightSettingsSnapshot();
    [NSNotificationCenter.defaultCenter addObserverForName:NSUserDefaultsDidChangeNotification
                                                    object:NSUserDefaults.standardUserDefaults
                                                     queue:nil usingBlock:^(__unused NSNotification *note) {
        DYYYQueueRightSettingsRefresh();
    }];

    DYYYHideMusicLayoutHookSpec specs[] = {
        {"AWEMusicCoverButton", &gOrigMusicCoverButtonLayout, DYYYMusicCoverButtonLayoutSubviews, YES},
        {"AWEPlayInteractionListenFeedView", &gOrigListenFeedViewLayout, DYYYListenFeedViewLayoutSubviews, YES},
        {"AWEPlayInteractionMusicView", &gOrigClassicMusicViewLayout, DYYYClassicMusicViewLayoutSubviews, NO},
        {"AWEPlayInteractionStyleOneMusicView", &gOrigStyleOneMusicViewLayout, DYYYStyleOneMusicViewLayoutSubviews, NO},
        {"AWEPlayInteractionStyleTwoMusicView", &gOrigStyleTwoMusicViewLayout, DYYYStyleTwoMusicViewLayoutSubviews, NO},
        {"AWEPlayInteractionSingleSongMusicStyleView", &gOrigSingleSongMusicStyleViewLayout, DYYYSingleSongMusicStyleViewLayoutSubviews, NO},
        {"AFDCancelMuteAwemeView", &gOrigCancelMuteAwemeViewLayout, DYYYCancelMuteAwemeViewLayoutSubviews, YES},
        {"AWELiveCancelMuteAwemeView", &gOrigLiveCancelMuteAwemeViewLayout, DYYYLiveCancelMuteAwemeViewLayoutSubviews, NO},
    };

    NSUInteger installed = 0;
    for (size_t i = 0; i < sizeof(specs) / sizeof(specs[0]); i++) {
        Class cls = objc_getClass(specs[i].className);
        if (!cls) {
            if (specs[i].required) {
                NSLog(@"[DYYY][RuntimeHook][HideMusicButton] 类未加载：%s", specs[i].className);
            }
            continue;
        }
        if (DYYYInstallLayoutSubviewsHook(cls, specs[i].replacement, specs[i].originalSlot, specs[i].required)) {
            installed += 1;
        }
    }

    NSLog(@"[DYYY][RuntimeHook][HideMusicButton] 安装完成，成功 %lu 个目标", (unsigned long)installed);
}

static void DYYYQueueRightSettingsRefresh(void) {
    bool expected = false;
    if (!atomic_compare_exchange_strong(&gDYYYRightSettingsRefreshPending, &expected, true)) return;
    dispatch_async(dispatch_get_main_queue(), ^{
        atomic_store(&gDYYYRightSettingsRefreshPending, false);
        DYYYRefreshRightSettingsIfChanged();
    });
}

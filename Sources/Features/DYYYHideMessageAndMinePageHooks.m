#import "DYYYHideMessageAndMinePageHooks.h"

#import "AwemeHeaders.h"

#import <UIKit/UIKit.h>
#import <objc/runtime.h>
#import <stdatomic.h>

static NSString *const kDYYYHideMessageTabStarMallKey = @"DYYYHideMessageTabStarMall";
static NSString *const kDYYYHideMineAvatarPlusKey = @"DYYYHideMineAvatarPlus";
static NSString *const kDYYYHideMineAICreationKey = @"DYYYHideMineAICreation";

typedef BOOL (*DYYYBoolIMP)(id, SEL);
typedef BOOL (*DYYYBoolContextIMP)(id, SEL, id);
typedef CGSize (*DYYYSizeIMP)(id, SEL);
typedef void (*DYYYVoidUpdateUIIMP)(id, SEL, UIView *, UIView *);
typedef void (*DYYYVoidLayoutIMP)(id, SEL);
typedef id (*DYYYIdDataIMP)(id, SEL, id);
typedef void (*DYYYVoidDataIMP)(id, SEL, id);

static atomic_bool gDYYYHideMessageAndMinePageHooksStarted = false;

static DYYYBoolIMP gOrigMessageTabResourceSlotCanShow = NULL;
static DYYYBoolIMP gOrigMessageTabResourceSlotV2CanShow = NULL;
static DYYYBoolIMP gOrigProfileStoryPublishCanShow = NULL;
static DYYYIdDataIMP gOrigGenericOperationBuildVirtualView = NULL;
static DYYYVoidDataIMP gOrigGenericOperationUpdateComponentData = NULL;
static DYYYVoidUpdateUIIMP gOrigProfileStoryPublishUpdateUI = NULL;

static BOOL DYYYHideMessageTabStarMallEnabled(void) {
    return DYYYGetBool(kDYYYHideMessageTabStarMallKey);
}

static BOOL DYYYHideMineAvatarPlusEnabled(void) {
    return DYYYGetBool(kDYYYHideMineAvatarPlusKey);
}

static BOOL DYYYHideMineAICreationEnabled(void) {
    return DYYYGetBool(kDYYYHideMineAICreationKey);
}

@interface DYYYMineChromeBinding : NSObject
@property(nonatomic, weak) id owner;
@property(nonatomic) BOOL avatar;
@property(nonatomic) BOOL originalHidden;
@end
@implementation DYYYMineChromeBinding
@end

// 以目标对象身份登记，owner 不强持有。仅在主线程读写；不缓存宿主数据或容器层级。
static NSMapTable<id, DYYYMineChromeBinding *> *gDYYYMineBindings;

static NSNumber *DYYYMineHidden(id target) {
    if ([target isKindOfClass:UIView.class]) return @([(UIView *)target isHidden]);
    // 虚拟节点也必须可读回真实值，只有 setter 的节点不能安全覆盖。
    if (![target respondsToSelector:@selector(setHidden:)] ||
        (![target respondsToSelector:@selector(isHidden)] && ![target respondsToSelector:@selector(hidden)])) return nil;
    id value = [target valueForKey:@"hidden"];
    return [value isKindOfClass:NSNumber.class] ? value : nil;
}

static void DYYYReleaseMineTarget(id target, DYYYMineChromeBinding *binding) {
    if (!binding || [gDYYYMineBindings objectForKey:target] != binding) return;
    [gDYYYMineBindings removeObjectForKey:target];
    @try {
        if (DYYYMineHidden(target).boolValue) [target setValue:@(binding.originalHidden) forKey:@"hidden"];
    } @catch (__unused NSException *exception) {}
}

static id DYYYMineTarget(id owner, BOOL avatar) {
    @try {
        id target = [owner valueForKey:(avatar ? @"story25PublishButton" : @"containerNode")];
        return avatar && ![target isKindOfClass:UIButton.class] ? nil : target;
    } @catch (__unused NSException *exception) { return nil; }
}

static void DYYYReleaseMineChrome(id owner, BOOL avatar) {
    if (!NSThread.isMainThread || !gDYYYMineBindings.count) return;
    id incoming = owner ? DYYYMineTarget(owner, avatar) : nil;
    for (id target in gDYYYMineBindings.keyEnumerator.allObjects) {
        DYYYMineChromeBinding *binding = [gDYYYMineBindings objectForKey:target];
        if (!binding || binding.avatar != avatar) continue;
        if (owner && binding.owner != owner && target != incoming) continue;
        // 设置通知可能晚于换绑。此时只撤销登记，不改写已归属其他组件的节点。
        if (!owner && DYYYMineTarget(binding.owner, avatar) != target) {
            [gDYYYMineBindings removeObjectForKey:target];
            continue;
        }
        DYYYReleaseMineTarget(target, binding);
    }
}

static void DYYYApplyMineChrome(id owner, BOOL avatar) {
    if (!NSThread.isMainThread || !owner) return;
    @try {
        if (!(avatar ? DYYYHideMineAvatarPlusEnabled() : DYYYHideMineAICreationEnabled())) return;
        id target = DYYYMineTarget(owner, avatar);
        if (!target) return;
        DYYYMineChromeBinding *prior = [gDYYYMineBindings objectForKey:target];
        // 新 owner 已完成原生更新，不能把旧 owner 的快照回放到它身上。
        if (prior && prior.owner != owner) [gDYYYMineBindings removeObjectForKey:target];
        NSNumber *hidden = DYYYMineHidden(target);
        if (!hidden || hidden.boolValue) return;
        if (!gDYYYMineBindings) {
            gDYYYMineBindings = [NSMapTable mapTableWithKeyOptions:NSPointerFunctionsWeakMemory | NSPointerFunctionsObjectPointerPersonality
                                                    valueOptions:NSPointerFunctionsStrongMemory];
        }
        DYYYMineChromeBinding *binding = [DYYYMineChromeBinding new];
        binding.owner = owner;
        binding.avatar = avatar;
        binding.originalHidden = hidden.boolValue;
        [gDYYYMineBindings setObject:binding forKey:target];
        [target setValue:@YES forKey:@"hidden"];
    } @catch (__unused NSException *exception) {}
}

#pragma mark - Replacements

static BOOL DYYYMessageTabResourceSlotCanShowInNaviBar(id self, SEL _cmd) {
    if (DYYYHideMessageTabStarMallEnabled()) {
        return NO;
    }
    if (gOrigMessageTabResourceSlotCanShow) {
        return gOrigMessageTabResourceSlotCanShow(self, _cmd);
    }
    return YES;
}

static BOOL DYYYMessageTabResourceSlotV2CanShowInNaviBar(id self, SEL _cmd) {
    if (DYYYHideMessageTabStarMallEnabled()) {
        return NO;
    }
    if (gOrigMessageTabResourceSlotV2CanShow) {
        return gOrigMessageTabResourceSlotV2CanShow(self, _cmd);
    }
    return YES;
}

static BOOL DYYYProfileStoryPublishCanShow(id self, SEL _cmd) {
    if (DYYYHideMineAvatarPlusEnabled()) {
        return NO;
    }
    if (gOrigProfileStoryPublishCanShow) {
        return gOrigProfileStoryPublishCanShow(self, _cmd);
    }
    return YES;
}

static void DYYYProfileStoryPublishUpdateUI(id self, SEL _cmd, UIView *containerView, UIView *anchorView) {
    DYYYReleaseMineChrome(self, YES);
    if (gOrigProfileStoryPublishUpdateUI) {
        gOrigProfileStoryPublishUpdateUI(self, _cmd, containerView, anchorView);
    }
    DYYYApplyMineChrome(self, YES);
}

static id DYYYGenericOperationBuildVirtualView(id self, SEL _cmd, id data) {
    if (DYYYHideMineAICreationEnabled()) {
        return nil;
    }
    if (gOrigGenericOperationBuildVirtualView) {
        return gOrigGenericOperationBuildVirtualView(self, _cmd, data);
    }
    return nil;
}

static void DYYYGenericOperationUpdateComponentData(id self, SEL _cmd, id data) {
    DYYYReleaseMineChrome(self, NO);
    if (gOrigGenericOperationUpdateComponentData) {
        gOrigGenericOperationUpdateComponentData(self, _cmd, data);
    }
    DYYYApplyMineChrome(self, NO);
}

#pragma mark - Install

static BOOL DYYYInstallInstanceBOOLHook(Class cls,
                                         SEL selector,
                                         IMP replacement,
                                         DYYYBoolIMP *originalSlot,
                                         BOOL required,
                                         const char *logLabel) {
    if (!cls || !replacement || !originalSlot) {
        return NO;
    }

    Method existing = class_getInstanceMethod(cls, selector);
    if (!existing) {
        if (required) {
            NSLog(@"[DYYY][RuntimeHook][HideMessageAndMinePage] %s 缺少 %@：%@",
                  logLabel,
                  NSStringFromSelector(selector),
                  NSStringFromClass(cls));
        }
        return NO;
    }

    const char *typeEncoding = method_getTypeEncoding(existing);
    IMP existingIMP = method_getImplementation(existing);
    if (existingIMP == replacement) {
        return *originalSlot != NULL;
    }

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
        if (!class_addMethod(cls, selector, replacement, typeEncoding)) {
            if (required) {
                NSLog(@"[DYYY][RuntimeHook][HideMessageAndMinePage] %s class_addMethod 失败：%@",
                      logLabel,
                      NSStringFromClass(cls));
            }
            return NO;
        }
        *originalSlot = (DYYYBoolIMP)superIMP;
        return YES;
    }

    IMP previous = method_setImplementation(existing, replacement);
    if (!previous || previous == replacement) {
        NSLog(@"[DYYY][RuntimeHook][HideMessageAndMinePage] %s 无法保存原 IMP：%@",
              logLabel,
              NSStringFromClass(cls));
        return NO;
    }
    *originalSlot = (DYYYBoolIMP)previous;
    return YES;
}

static BOOL DYYYInstallClassBOOLHook(Class cls,
                                     SEL selector,
                                     IMP replacement,
                                     DYYYBoolContextIMP *originalSlot,
                                     BOOL required,
                                     const char *logLabel) {
    if (!cls || !replacement || !originalSlot) {
        return NO;
    }

    Method existing = class_getClassMethod(cls, selector);
    if (!existing) {
        if (required) {
            NSLog(@"[DYYY][RuntimeHook][HideMessageAndMinePage] %s 缺少类方法 %@：%@",
                  logLabel,
                  NSStringFromSelector(selector),
                  NSStringFromClass(cls));
        }
        return NO;
    }

    const char *typeEncoding = method_getTypeEncoding(existing);
    IMP existingIMP = method_getImplementation(existing);
    if (existingIMP == replacement) {
        return *originalSlot != NULL;
    }

    IMP previous = method_setImplementation(existing, replacement);
    if (!previous || previous == replacement) {
        NSLog(@"[DYYY][RuntimeHook][HideMessageAndMinePage] %s 无法保存原类方法 IMP：%@",
              logLabel,
              NSStringFromClass(cls));
        return NO;
    }
    *originalSlot = (DYYYBoolContextIMP)previous;
    return YES;
}

static BOOL DYYYInstallInstanceSizeHook(Class cls,
                                          SEL selector,
                                          IMP replacement,
                                          DYYYSizeIMP *originalSlot,
                                          BOOL required,
                                          const char *logLabel) {
    if (!cls || !replacement || !originalSlot) {
        return NO;
    }

    Method existing = class_getInstanceMethod(cls, selector);
    if (!existing) {
        if (required) {
            NSLog(@"[DYYY][RuntimeHook][HideMessageAndMinePage] %s 缺少 %@：%@",
                  logLabel,
                  NSStringFromSelector(selector),
                  NSStringFromClass(cls));
        }
        return NO;
    }

    const char *typeEncoding = method_getTypeEncoding(existing);
    IMP existingIMP = method_getImplementation(existing);
    if (existingIMP == replacement) {
        return *originalSlot != NULL;
    }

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
        if (!class_addMethod(cls, selector, replacement, typeEncoding)) {
            if (required) {
                NSLog(@"[DYYY][RuntimeHook][HideMessageAndMinePage] %s class_addMethod 失败：%@",
                      logLabel,
                      NSStringFromClass(cls));
            }
            return NO;
        }
        *originalSlot = (DYYYSizeIMP)superIMP;
        return YES;
    }

    IMP previous = method_setImplementation(existing, replacement);
    if (!previous || previous == replacement) {
        NSLog(@"[DYYY][RuntimeHook][HideMessageAndMinePage] %s 无法保存原 IMP：%@",
              logLabel,
              NSStringFromClass(cls));
        return NO;
    }
    *originalSlot = (DYYYSizeIMP)previous;
    return YES;
}

static BOOL DYYYInstallInstanceVoidUpdateUIHook(Class cls,
                                                SEL selector,
                                                IMP replacement,
                                                DYYYVoidUpdateUIIMP *originalSlot,
                                                BOOL required,
                                                const char *logLabel) {
    if (!cls || !replacement || !originalSlot) {
        return NO;
    }

    Method existing = class_getInstanceMethod(cls, selector);
    if (!existing) {
        if (required) {
            NSLog(@"[DYYY][RuntimeHook][HideMessageAndMinePage] %s 缺少 %@：%@",
                  logLabel,
                  NSStringFromSelector(selector),
                  NSStringFromClass(cls));
        }
        return NO;
    }

    const char *typeEncoding = method_getTypeEncoding(existing);
    IMP existingIMP = method_getImplementation(existing);
    if (existingIMP == replacement) {
        return *originalSlot != NULL;
    }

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
        if (!class_addMethod(cls, selector, replacement, typeEncoding)) {
            if (required) {
                NSLog(@"[DYYY][RuntimeHook][HideMessageAndMinePage] %s class_addMethod 失败：%@",
                      logLabel,
                      NSStringFromClass(cls));
            }
            return NO;
        }
        *originalSlot = (DYYYVoidUpdateUIIMP)superIMP;
        return YES;
    }

    IMP previous = method_setImplementation(existing, replacement);
    if (!previous || previous == replacement) {
        NSLog(@"[DYYY][RuntimeHook][HideMessageAndMinePage] %s 无法保存原 IMP：%@",
              logLabel,
              NSStringFromClass(cls));
        return NO;
    }
    *originalSlot = (DYYYVoidUpdateUIIMP)previous;
    return YES;
}

static BOOL DYYYInstallInstanceIMPHook(Class cls,
                                       SEL selector,
                                       IMP replacement,
                                       IMP *originalSlot,
                                       BOOL required,
                                       const char *logLabel) {
    if (!cls || !replacement || !originalSlot) {
        return NO;
    }

    Method existing = class_getInstanceMethod(cls, selector);
    if (!existing) {
        if (required) {
            NSLog(@"[DYYY][RuntimeHook][HideMessageAndMinePage] %s 缺少 %@：%@",
                  logLabel,
                  NSStringFromSelector(selector),
                  NSStringFromClass(cls));
        }
        return NO;
    }

    const char *typeEncoding = method_getTypeEncoding(existing);
    IMP existingIMP = method_getImplementation(existing);
    if (existingIMP == replacement) {
        return *originalSlot != NULL;
    }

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
        if (!class_addMethod(cls, selector, replacement, typeEncoding)) {
            if (required) {
                NSLog(@"[DYYY][RuntimeHook][HideMessageAndMinePage] %s class_addMethod 失败：%@",
                      logLabel,
                      NSStringFromClass(cls));
            }
            return NO;
        }
        *originalSlot = superIMP;
        return YES;
    }

    IMP previous = method_setImplementation(existing, replacement);
    if (!previous || previous == replacement) {
        NSLog(@"[DYYY][RuntimeHook][HideMessageAndMinePage] %s 无法保存原 IMP：%@",
              logLabel,
              NSStringFromClass(cls));
        return NO;
    }
    *originalSlot = previous;
    return YES;
}

static BOOL DYYYInstallLayoutSubviewsHook(Class cls,
                                          DYYYVoidLayoutIMP replacement,
                                          DYYYVoidLayoutIMP *originalSlot,
                                          BOOL required,
                                          const char *logLabel) {
    if (!cls || !replacement || !originalSlot) {
        return NO;
    }

    SEL selector = @selector(layoutSubviews);
    Method existing = class_getInstanceMethod(cls, selector);
    if (!existing) {
        if (required) {
            NSLog(@"[DYYY][RuntimeHook][HideMessageAndMinePage] %s 缺少 layoutSubviews：%@",
                  logLabel,
                  NSStringFromClass(cls));
        }
        return NO;
    }

    const char *typeEncoding = method_getTypeEncoding(existing);
    IMP existingIMP = method_getImplementation(existing);
    if (existingIMP == (IMP)replacement) {
        return *originalSlot != NULL;
    }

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
                NSLog(@"[DYYY][RuntimeHook][HideMessageAndMinePage] %s class_addMethod 失败：%@",
                      logLabel,
                      NSStringFromClass(cls));
            }
            return NO;
        }
        *originalSlot = (DYYYVoidLayoutIMP)superIMP;
        return YES;
    }

    IMP previous = method_setImplementation(existing, (IMP)replacement);
    if (!previous || previous == (IMP)replacement) {
        NSLog(@"[DYYY][RuntimeHook][HideMessageAndMinePage] %s 无法保存原 IMP：%@",
              logLabel,
              NSStringFromClass(cls));
        return NO;
    }
    *originalSlot = (DYYYVoidLayoutIMP)previous;
    return YES;
}

void DYYYStartHideMessageAndMinePageHooks(void) {
    bool expected = false;
    if (!atomic_compare_exchange_strong(&gDYYYHideMessageAndMinePageHooksStarted, &expected, true)) {
        return;
    }

    [NSNotificationCenter.defaultCenter addObserverForName:NSUserDefaultsDidChangeNotification
                                                    object:NSUserDefaults.standardUserDefaults
                                                     queue:nil usingBlock:^(__unused NSNotification *note) {
        dispatch_async(dispatch_get_main_queue(), ^{
            if (!gDYYYMineBindings.count) return;
            if (!DYYYHideMineAvatarPlusEnabled()) DYYYReleaseMineChrome(nil, YES);
            if (!DYYYHideMineAICreationEnabled()) DYYYReleaseMineChrome(nil, NO);
        });
    }];

    NSUInteger installed = 0;

    Class resourceSlotClass = objc_getClass("AWEIMMessageTabNavBarResourceSlotComponent");
    if (resourceSlotClass &&
        DYYYInstallInstanceBOOLHook(resourceSlotClass,
                                    @selector(canShowInNaviBar),
                                    (IMP)DYYYMessageTabResourceSlotCanShowInNaviBar,
                                    &gOrigMessageTabResourceSlotCanShow,
                                    NO,
                                    "MessageTabStarMall")) {
        installed += 1;
    }

    Class resourceSlotV2Class = objc_getClass("AWEIMMessageTabNavBarResourceSlotComponentV2");
    if (resourceSlotV2Class &&
        DYYYInstallInstanceBOOLHook(resourceSlotV2Class,
                                    @selector(canShowInNaviBar),
                                    (IMP)DYYYMessageTabResourceSlotV2CanShowInNaviBar,
                                    &gOrigMessageTabResourceSlotV2CanShow,
                                    YES,
                                    "MessageTabStarMall")) {
        installed += 1;
    }

    Class storyPublishClass = objc_getClass("AWEProfileAvatarStoryPublishController");
    if (storyPublishClass) {
        if (DYYYInstallInstanceBOOLHook(storyPublishClass,
                                        @selector(canShow),
                                        (IMP)DYYYProfileStoryPublishCanShow,
                                        &gOrigProfileStoryPublishCanShow,
                                        YES,
                                        "MineAvatarPlus")) {
            installed += 1;
        }
        if (DYYYInstallInstanceVoidUpdateUIHook(storyPublishClass,
                                                @selector(updateUIWithContainerView:anchorView:),
                                                (IMP)DYYYProfileStoryPublishUpdateUI,
                                                &gOrigProfileStoryPublishUpdateUI,
                                                NO,
                                                "MineAvatarPlus")) {
            installed += 1;
        }
    }

    Class genericOperationClass = objc_getClass("AWEProfileHeaderGenericOperationComponent");
    if (genericOperationClass) {
        if (DYYYInstallInstanceIMPHook(genericOperationClass,
                                       @selector(buildVirtualView:),
                                       (IMP)DYYYGenericOperationBuildVirtualView,
                                       (IMP *)&gOrigGenericOperationBuildVirtualView,
                                       YES,
                                       "MineAICreation")) {
            installed += 1;
        }
        if (DYYYInstallInstanceIMPHook(genericOperationClass,
                                       @selector(updateComponentData:),
                                       (IMP)DYYYGenericOperationUpdateComponentData,
                                       (IMP *)&gOrigGenericOperationUpdateComponentData,
                                       NO,
                                       "MineAICreation")) {
            installed += 1;
        }
    }

    NSLog(@"[DYYY][RuntimeHook][HideMessageAndMinePage] 安装完成，成功 %lu 个目标", (unsigned long)installed);
}

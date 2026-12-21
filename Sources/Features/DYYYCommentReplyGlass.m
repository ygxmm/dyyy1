#import "DYYYCommentReplyGlass.h"

#import "DYYYRuntimeHookInstaller.h"
#import <objc/runtime.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

// Bind only the exact comment-button callback receiver and its direct
// label/button/base-footer/footer/list chain. Never search a view tree.
static Class gDYYYReplyBaseFooterClass;
static Class gDYYYReplyFooterClass;
static Class gDYYYReplyMagicListClass;
static Class gDYYYReplyInteractionButtonClass;
static Ivar gDYYYReplyExpandButtonIvar;
static IMP gDYYYReplyFooterReuseOriginal;
static IMP gDYYYReplyBaseFooterLayoutOriginal;
static NSMutableArray *gDYYYReplyEntries;
static __weak UICollectionView *gDYYYReplyBoundList;
static BOOL gDYYYReplyActive;
static BOOL gDYYYReplyInstalled;
static BOOL gDYYYReplyBusy;

@interface DYYYCommentReplyGlassEntry : NSObject
@property(nonatomic, weak) UILabel *label;
@property(nonatomic, weak) UIButton *button;
@property(nonatomic, weak) UIView *baseFooter;
@property(nonatomic, weak) UIView *footer;
@property(nonatomic, weak) UICollectionView *list;
@property(nonatomic, copy) NSString *actionText;
@property(nonatomic, copy) NSString *buttonActionText;
@property(nonatomic, strong) UIColor *nativeBackgroundColor;
@property(nonatomic, strong) UIColor *appliedClearColor;
@property(nonatomic, assign) BOOL applied;
@end

@implementation DYYYCommentReplyGlassEntry
@end

static BOOL DYYYReplyExactClass(id object, Class expected) {
    return object && expected && object_getClass(object) == expected;
}

static BOOL DYYYReplyIsExpansionText(NSString *text) {
    if (![text isKindOfClass:NSString.class] || text.length == 0) return NO;
    if ([text isEqualToString:@"展开更多"] ||
        [text isEqualToString:@"展开更多回复"] ||
        [text isEqualToString:@"展开更多条回复"] ||
        [text isEqualToString:@"查看更多回复"]) {
        return YES;
    }
    if (![text hasPrefix:@"展开"] || ![text hasSuffix:@"条回复"]) return NO;
    NSUInteger prefixLength = [@"展开" length];
    NSUInteger suffixLength = [@"条回复" length];
    if (text.length <= prefixLength + suffixLength) return NO;
    NSString *count = [text substringWithRange:NSMakeRange(prefixLength,
                                                            text.length - prefixLength - suffixLength)];
    if (count.length > 4) return NO;
    NSCharacterSet *nonDecimal = [NSCharacterSet decimalDigitCharacterSet].invertedSet;
    return [count rangeOfCharacterFromSet:nonDecimal].location == NSNotFound;
}

static BOOL DYYYReplySameString(NSString *left, NSString *right) {
    return left == right || (left && right && [left isEqualToString:right]);
}

static UIColor *DYYYReplyResolvedColor(UIColor *color, UITraitCollection *traits) {
    if (!color) return nil;
    if (@available(iOS 13.0, *)) {
        return [color resolvedColorWithTraitCollection:traits];
    }
    return color;
}

static BOOL DYYYReplyIsMeasuredBackground(UIColor *color, UITraitCollection *traits) {
    UIColor *resolved = DYYYReplyResolvedColor(color, traits);
    CGFloat red = 0.0, green = 0.0, blue = 0.0, alpha = 0.0;
    if (!resolved || ![resolved getRed:&red green:&green blue:&blue alpha:&alpha]) return NO;
    return fabs(red - 0.0862745) < 0.003 &&
           fabs(green - 0.0862745) < 0.003 &&
           fabs(blue - 0.0862745) < 0.003 &&
           fabs(alpha - 1.0) < 0.005;
}

static NSMutableArray<DYYYCommentReplyGlassEntry *> *DYYYReplyEntryList(void) {
    if (!gDYYYReplyEntries) gDYYYReplyEntries = [NSMutableArray array];
    return gDYYYReplyEntries;
}

static void DYYYReplyDropEntry(DYYYCommentReplyGlassEntry *entry, BOOL restore);

static void DYYYReplyPruneDeadEntries(void) {
    if (!gDYYYReplyEntries.count) return;
    for (NSInteger index = (NSInteger)gDYYYReplyEntries.count - 1; index >= 0; index--) {
        DYYYCommentReplyGlassEntry *entry = gDYYYReplyEntries[(NSUInteger)index];
        if (!entry.label || !entry.button || !entry.baseFooter || !entry.footer || !entry.list) {
            DYYYReplyDropEntry(entry, YES);
        }
    }
}

static DYYYCommentReplyGlassEntry *DYYYReplyEntryForLabel(UILabel *label) {
    if (!label || !gDYYYReplyEntries.count) return nil;
    for (DYYYCommentReplyGlassEntry *entry in gDYYYReplyEntries) {
        if (entry.label == label) return entry;
    }
    return nil;
}

static BOOL DYYYReplyEntryIdentityMatches(DYYYCommentReplyGlassEntry *entry) {
    if (!entry) return NO;
    UILabel *label = entry.label;
    UIButton *button = entry.button;
    UIView *baseFooter = entry.baseFooter;
    UIView *footer = entry.footer;
    UICollectionView *list = entry.list;
    if (!label || !button || !baseFooter || !footer || !list ||
        !gDYYYReplyBaseFooterClass || !gDYYYReplyFooterClass || !gDYYYReplyMagicListClass) return NO;
    if (![button isKindOfClass:UIButton.class] ||
        !DYYYReplyExactClass(baseFooter, gDYYYReplyBaseFooterClass) ||
        !DYYYReplyExactClass(footer, gDYYYReplyFooterClass) ||
        ![list isKindOfClass:gDYYYReplyMagicListClass] ||
        ![NSStringFromClass(object_getClass(label)) isEqualToString:@"UIButtonLabel"]) return NO;
    return button.titleLabel == label && label.superview == button &&
           button.superview == baseFooter && baseFooter.superview == footer &&
           footer.superview == list;
}

static BOOL DYYYReplyHasOwnedClearColor(DYYYCommentReplyGlassEntry *entry) {
    UILabel *label = entry.label;
    return entry.appliedClearColor && label &&
           label.backgroundColor == entry.appliedClearColor;
}

static BOOL DYYYReplyCanRestore(DYYYCommentReplyGlassEntry *entry) {
    UILabel *label = entry.label;
    if (!entry || !entry.applied || !entry.nativeBackgroundColor || !label ||
        ![NSStringFromClass(object_getClass(label)) isEqualToString:@"UIButtonLabel"] ||
        !DYYYReplyHasOwnedClearColor(entry)) return NO;
    return YES;
}

static void DYYYReplyDropEntry(DYYYCommentReplyGlassEntry *entry, BOOL restore) {
    if (!entry) return;
    UILabel *label = entry.label;
    if (restore && DYYYReplyCanRestore(entry)) {
        label.backgroundColor = entry.nativeBackgroundColor;
        [label setNeedsDisplay];
    }
    entry.applied = NO;
    entry.appliedClearColor = nil;
    [gDYYYReplyEntries removeObjectIdenticalTo:entry];
}

static void DYYYReplyReleaseAllEntries(void) {
    if (!gDYYYReplyEntries.count) return;
    for (DYYYCommentReplyGlassEntry *entry in [gDYYYReplyEntries copy]) {
        DYYYReplyDropEntry(entry, YES);
    }
}

static void DYYYReplyReleaseEntriesForFooter(UIView *footer) {
    if (!footer || !gDYYYReplyEntries.count) return;
    for (DYYYCommentReplyGlassEntry *entry in [gDYYYReplyEntries copy]) {
        if (entry.footer == footer) DYYYReplyDropEntry(entry, YES);
    }
}

static void DYYYReplyDropEntriesForBaseFooter(UIView *baseFooter) {
    if (!baseFooter || !gDYYYReplyEntries.count) return;
    for (DYYYCommentReplyGlassEntry *entry in [gDYYYReplyEntries copy]) {
        if (entry.baseFooter == baseFooter) DYYYReplyDropEntry(entry, YES);
    }
}

static void DYYYReplyDropEntriesForButton(UIButton *button) {
    if (!button || !gDYYYReplyEntries.count) return;
    for (DYYYCommentReplyGlassEntry *entry in [gDYYYReplyEntries copy]) {
        if (entry.button == button) DYYYReplyDropEntry(entry, YES);
    }
}

static void DYYYReplyDropOtherLabelsForBaseFooter(UIView *baseFooter, UILabel *currentLabel) {
    if (!baseFooter || !currentLabel || !gDYYYReplyEntries.count) return;
    for (DYYYCommentReplyGlassEntry *entry in [gDYYYReplyEntries copy]) {
        if (entry.baseFooter == baseFooter && entry.label != currentLabel)
            DYYYReplyDropEntry(entry, YES);
    }
}

static void DYYYReplyDropEntriesNotForList(UICollectionView *list) {
    if (!list || !gDYYYReplyEntries.count) return;
    for (DYYYCommentReplyGlassEntry *entry in [gDYYYReplyEntries copy]) {
        if (entry.list != list) DYYYReplyDropEntry(entry, YES);
    }
}

static BOOL DYYYReplyBinding(UIButton *button, UIView **baseFooterOut,
                             UILabel **labelOut, UIView **footerOut,
                             UICollectionView **listOut, NSString **textOut) {
    if (!button || ![button isKindOfClass:UIButton.class] ||
        !gDYYYReplyBaseFooterClass || !gDYYYReplyFooterClass || !gDYYYReplyMagicListClass) {
        return NO;
    }
    UILabel *label = button.titleLabel;
    if (![NSStringFromClass(object_getClass(label)) isEqualToString:@"UIButtonLabel"] ||
        label.superview != button) return NO;
    UIView *baseFooter = button.superview;
    if (!DYYYReplyExactClass(baseFooter, gDYYYReplyBaseFooterClass)) return NO;
    UIView *footer = baseFooter.superview;
    if (!DYYYReplyExactClass(footer, gDYYYReplyFooterClass)) return NO;
    UIView *listView = footer.superview;
    if (![listView isKindOfClass:UICollectionView.class] ||
        ![listView isKindOfClass:gDYYYReplyMagicListClass]) return NO;
    NSString *text = label.text;
    NSString *buttonText = button.currentTitle;
    if (!DYYYReplyIsExpansionText(text) ||
        (buttonText.length && !DYYYReplyIsExpansionText(buttonText))) return NO;
    if (baseFooterOut) *baseFooterOut = baseFooter;
    if (labelOut) *labelOut = label;
    if (footerOut) *footerOut = footer;
    if (listOut) *listOut = (UICollectionView *)listView;
    if (textOut) *textOut = text;
    return YES;
}

static BOOL DYYYReplyListIsActive(UICollectionView *list) {
    return gDYYYReplyActive && list && gDYYYReplyBoundList == list &&
           gDYYYReplyMagicListClass && [list isKindOfClass:gDYYYReplyMagicListClass];
}

static BOOL DYYYReplyApplyEntry(DYYYCommentReplyGlassEntry *entry, UICollectionView *list) {
    if (!entry || entry.applied || !DYYYReplyListIsActive(list) ||
        !DYYYReplyEntryIdentityMatches(entry)) return NO;
    UILabel *label = entry.label;
    if (!label || label.hidden || label.alpha < 0.01 ||
        !label.window || !list.window || label.window != list.window ||
        !DYYYReplyIsMeasuredBackground(label.backgroundColor, label.traitCollection)) {
        return NO;
    }
    entry.nativeBackgroundColor = label.backgroundColor;
    entry.actionText = [label.text copy];
    entry.buttonActionText = [entry.button.currentTitle copy];
    entry.appliedClearColor = UIColor.clearColor;
    entry.applied = YES;
    label.backgroundColor = entry.appliedClearColor;
    [label setNeedsDisplay];
    return YES;
}

static void DYYYReplyReconcileEntry(DYYYCommentReplyGlassEntry *entry,
                                    UICollectionView *list) {
    if (!entry || entry.list != list || !DYYYReplyEntryIdentityMatches(entry)) {
        if (entry) DYYYReplyDropEntry(entry, YES);
        return;
    }
    UILabel *label = entry.label;
    UIButton *button = entry.button;
    NSString *text = label.text;
    NSString *buttonText = button.currentTitle;
    BOOL action = DYYYReplyIsExpansionText(text) &&
                  (!buttonText.length || DYYYReplyIsExpansionText(buttonText));
    if (!action) {
        DYYYReplyDropEntry(entry, YES);
        return;
    }
    if (!DYYYReplySameString(entry.actionText, text) ||
        !DYYYReplySameString(entry.buttonActionText, buttonText)) {
        DYYYReplyDropEntry(entry, YES);
        return;
    }
    if (entry.applied && DYYYReplyHasOwnedClearColor(entry)) {
        // Keep the captured native baseline only while both action strings
        // and this label's exact plugin clear-color ownership still match.
        return;
    }
    if (entry.applied) {
        // Native has written a different background.  Do not restore the old
        // baseline over it.  If the new value is the measured native color,
        // it becomes the fresh baseline for the same registered object.
        if (!DYYYReplyIsMeasuredBackground(label.backgroundColor, label.traitCollection)) {
            DYYYReplyDropEntry(entry, NO);
            return;
        }
        entry.applied = NO;
        entry.appliedClearColor = nil;
        entry.nativeBackgroundColor = label.backgroundColor;
        entry.actionText = [text copy];
    }
    if (!DYYYReplyIsMeasuredBackground(label.backgroundColor, label.traitCollection)) {
        DYYYReplyDropEntry(entry, NO);
        return;
    }
    if (DYYYReplyListIsActive(list)) {
        DYYYReplyApplyEntry(entry, list);
    }
}

static void DYYYReplyHandleObservedButton(UIButton *button) {
    DYYYReplyPruneDeadEntries();
    UIView *candidateBaseFooter = button.superview;
    UIView *baseFooter = DYYYReplyExactClass(candidateBaseFooter, gDYYYReplyBaseFooterClass) ?
        candidateBaseFooter : nil;
    UILabel *label = nil;
    UIView *footer = nil;
    UICollectionView *list = nil;
    NSString *text = nil;
    if (!DYYYReplyBinding(button, &baseFooter, &label, &footer, &list, &text)) {
        DYYYReplyDropEntriesForButton(button);
        if (baseFooter) DYYYReplyDropEntriesForBaseFooter(baseFooter);
        return;
    }
    DYYYReplyDropOtherLabelsForBaseFooter(baseFooter, label);
    if (gDYYYReplyActive && list != gDYYYReplyBoundList) {
        DYYYReplyDropEntriesForBaseFooter(baseFooter);
        return;
    }
    DYYYCommentReplyGlassEntry *entry = DYYYReplyEntryForLabel(label);
    if (entry && !DYYYReplyEntryIdentityMatches(entry)) {
        DYYYReplyDropEntry(entry, YES);
        entry = nil;
    }
    if (entry) {
        DYYYReplyReconcileEntry(entry, list);
        entry = DYYYReplyEntryForLabel(label);
        if (entry) return;
    }
    if (!DYYYReplyIsMeasuredBackground(label.backgroundColor, label.traitCollection)) return;
    entry = [DYYYCommentReplyGlassEntry new];
    entry.label = label;
    entry.button = button;
    entry.baseFooter = baseFooter;
    entry.footer = footer;
    entry.list = list;
    entry.actionText = [text copy];
    entry.buttonActionText = [button.currentTitle copy];
    entry.nativeBackgroundColor = label.backgroundColor;
    [DYYYReplyEntryList() addObject:entry];
    if (DYYYReplyListIsActive(list)) DYYYReplyApplyEntry(entry, list);
}

static void DYYYReplyReconcileBoundList(UICollectionView *list) {
    if (!list || !gDYYYReplyEntries.count) return;
    for (DYYYCommentReplyGlassEntry *entry in [gDYYYReplyEntries copy]) {
        if (entry.list == list) DYYYReplyReconcileEntry(entry, list);
    }
}

void DYYYCommentReplyGlassObserveButton(UIButton *button) {
    if (!NSThread.isMainThread || !gDYYYReplyInstalled || !button ||
        !gDYYYReplyInteractionButtonClass ||
        ![button isKindOfClass:gDYYYReplyInteractionButtonClass] || gDYYYReplyBusy) return;
    gDYYYReplyBusy = YES;
    @try {
        DYYYReplyHandleObservedButton(button);
    } @finally {
        gDYYYReplyBusy = NO;
    }
}

static void DYYYReplyFooterPrepareForReuse(id self, SEL cmd) {
    BOOL outermost = !gDYYYReplyBusy;
    if (outermost) gDYYYReplyBusy = YES;
    @try {
        if (outermost && gDYYYReplyInstalled && NSThread.isMainThread &&
            DYYYReplyExactClass(self, gDYYYReplyFooterClass)) {
            DYYYReplyReleaseEntriesForFooter((UIView *)self);
        }
        ((void (*)(id, SEL))gDYYYReplyFooterReuseOriginal)(self, cmd);
    } @finally {
        if (outermost) gDYYYReplyBusy = NO;
    }
}

static Ivar DYYYReplyDeclaredIvar(Class cls, const char *name) {
    if (!cls || !name) return NULL;
    unsigned int count = 0;
    Ivar *ivars = class_copyIvarList(cls, &count);
    Ivar match = NULL;
    for (unsigned int index = 0; index < count; index++) {
        const char *candidate = ivar_getName(ivars[index]);
        if (candidate && strcmp(candidate, name) == 0) { match = ivars[index]; break; }
    }
    free(ivars);
    return match;
}

static BOOL DYYYReplyIvarEncodingIsCompatible(const char *encoding, BOOL verifiedSwiftBuild) {
    // Aweme 416027 exposes this exact Swift lazy UIButton with no ObjC type.
    // Don't infer an object from an untyped slot on an unverified build.
    return encoding && encoding[0] ? encoding[0] == '@' : verifiedSwiftBuild;
}

static void DYYYReplyBaseFooterLayout(id self, SEL cmd) {
    if (gDYYYReplyBaseFooterLayoutOriginal)
        ((void (*)(id, SEL))gDYYYReplyBaseFooterLayoutOriginal)(self, cmd);
    if (!NSThread.isMainThread || !gDYYYReplyInstalled || gDYYYReplyBusy ||
        !DYYYReplyExactClass(self, gDYYYReplyBaseFooterClass) || !gDYYYReplyExpandButtonIvar) return;
    id candidate = object_getIvar(self, gDYYYReplyExpandButtonIvar);
    if (![candidate isKindOfClass:UIButton.class] || ((UIView *)candidate).superview != (UIView *)self) return;
    gDYYYReplyBusy = YES;
    @try { DYYYReplyHandleObservedButton((UIButton *)candidate); }
    @finally { gDYYYReplyBusy = NO; }
}

static BOOL DYYYReplyMethodMatches(Class cls, SEL selector, const char *encoding) {
    Method method = cls ? class_getInstanceMethod(cls, selector) : NULL;
    const char *actual = method ? method_getTypeEncoding(method) : NULL;
    return actual && encoding && strcmp(actual, encoding) == 0;
}

static BOOL DYYYReplyInstallMethod(Class cls, const char *identifier, SEL selector,
                                   const char *encoding, IMP replacement, IMP *original) {
    if (!cls || !original) return NO;
    const char *allowed[] = { encoding };
    DYYYRuntimeHookRequest request = {
        identifier, cls, selector, NO, replacement, allowed, 1, original
    };
    DYYYRuntimeHookInstallResult result = DYYYInstallRuntimeHook(request);
    BOOL installed = result.status == DYYYRuntimeHookInstallStatusInstalled ||
                     result.status == DYYYRuntimeHookInstallStatusAlreadyInstalled;
    return installed && *original;
}

void DYYYCommentReplyGlassInstall(void) {
    if (!NSThread.isMainThread || gDYYYReplyInstalled) return;
    Class baseFooter = NSClassFromString(@"AWECommentPanelListSwiftImpl.CommentBaseFooterView");
    Class footer = NSClassFromString(@"AWECommentPanelListSwiftImpl.CommentFooterView");
    Class magicList = NSClassFromString(@"AWEListKitMagicCollectionView");
    Class button = NSClassFromString(@"AWECommentSwiftBizUI.CommentInteractionBaseButton");
    Ivar expandButton = DYYYReplyDeclaredIvar(baseFooter, "$__lazy_storage_$_expandButton");
    const char *expandButtonType = expandButton ? ivar_getTypeEncoding(expandButton) : NULL;
    NSBundle *app = NSBundle.mainBundle;
    BOOL verifiedSwiftBuild = [app.bundleIdentifier isEqualToString:@"com.ss.iphone.ugc.Aweme"] &&
        [[app objectForInfoDictionaryKey:@"CFBundleVersion"] isEqual:@"416027"];
    const char *layoutABI = "v16@0:8";
    if (!baseFooter || !footer || !magicList || !button || !expandButton ||
        !DYYYReplyIvarEncodingIsCompatible(expandButtonType, verifiedSwiftBuild) ||
        ![button isSubclassOfClass:UIButton.class] ||
        !DYYYReplyMethodMatches(baseFooter, @selector(layoutSubviews), layoutABI) ||
        !DYYYReplyMethodMatches(button, @selector(layoutSubviews), layoutABI) ||
        !DYYYReplyMethodMatches(footer, @selector(prepareForReuse), layoutABI)) return;
    gDYYYReplyBaseFooterClass = baseFooter;
    gDYYYReplyFooterClass = footer;
    gDYYYReplyMagicListClass = magicList;
    gDYYYReplyInteractionButtonClass = button;
    gDYYYReplyExpandButtonIvar = expandButton;
    if (!DYYYReplyInstallMethod(footer, "comment.reply.glass.reuse",
                               @selector(prepareForReuse), layoutABI,
                               (IMP)DYYYReplyFooterPrepareForReuse,
                               &gDYYYReplyFooterReuseOriginal)) return;
    if (!DYYYReplyInstallMethod(baseFooter, "comment.reply.glass.expand-button.layout",
                               @selector(layoutSubviews), layoutABI,
                               (IMP)DYYYReplyBaseFooterLayout,
                               &gDYYYReplyBaseFooterLayoutOriginal)) return;
    DYYYReplyEntryList();
    gDYYYReplyInstalled = YES;
}

void DYYYCommentReplyGlassSetList(UICollectionView *list, BOOL active) {
    if (!NSThread.isMainThread || !gDYYYReplyInstalled || gDYYYReplyBusy) return;
    gDYYYReplyBusy = YES;
    @try {
    DYYYReplyPruneDeadEntries();
    BOOL validList = active && list && gDYYYReplyMagicListClass &&
                     [list isKindOfClass:gDYYYReplyMagicListClass];
    if (!validList) {
        DYYYReplyReleaseAllEntries();
        gDYYYReplyActive = NO;
        gDYYYReplyBoundList = nil;
        return;
    }
    UICollectionView *previous = gDYYYReplyBoundList;
    if (gDYYYReplyActive && previous != list) {
        DYYYReplyReleaseAllEntries();
    } else if (!gDYYYReplyActive) {
        // Layout may have happened before activation.  Keep only the records
        // belonging to the list that is now explicitly bound.
        DYYYReplyDropEntriesNotForList(list);
    }
    gDYYYReplyBoundList = list;
    gDYYYReplyActive = YES;
    DYYYReplyReconcileBoundList(list);
    } @finally {
        gDYYYReplyBusy = NO;
    }
}

void DYYYCommentReplyGlassSuspendList(UICollectionView *list) {
    // Only the currently bound exact list may suspend.  Entries stay registered
    // under that same weak list binding so a later SetList(list, YES) reconciles
    // and reapplies them, while every still-owned label returns to native.
    if (!NSThread.isMainThread || !gDYYYReplyInstalled || gDYYYReplyBusy) return;
    if (!list || !gDYYYReplyMagicListClass || ![list isKindOfClass:gDYYYReplyMagicListClass]) return;
    if (!gDYYYReplyActive || gDYYYReplyBoundList != list) return;
    gDYYYReplyBusy = YES;
    @try {
        for (DYYYCommentReplyGlassEntry *entry in [gDYYYReplyEntries copy]) {
            if (entry.list != list) continue;
            if (DYYYReplyCanRestore(entry)) {
                entry.label.backgroundColor = entry.nativeBackgroundColor;
                [entry.label setNeedsDisplay];
            }
            entry.applied = NO;
            entry.appliedClearColor = nil;
        }
        gDYYYReplyActive = NO;
        gDYYYReplyBoundList = list;
    } @finally {
        gDYYYReplyBusy = NO;
    }
}

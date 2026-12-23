#!/usr/bin/env python3
"""检查视图持有与释放逻辑是否接入生产代码；界面行为仍需真机验证。"""
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[2]
CLEAR = (ROOT / "DYYYFloatClearButton.xm").read_text()
HEADER = (ROOT / "Sources/Features/DYYYFloatClearButton.h").read_text()
XM = (ROOT / "DYYY.xm").read_text()
failures = []


def body(text, signature):
    match = re.search(re.escape(signature) + r"[^\n]*\{(.*?)^\}", text, re.M | re.S)
    return match.group(1) if match else ""


def follows(text, *parts):
    i = 0
    for part in parts:
        i = text.find(part, i)
        if i < 0:
            return False
        i += len(part)
    return True


def check(ok, name):
    print(f"{'PASS' if ok else 'FAIL'} 视图生命周期：{name}")
    if not ok:
        failures.append(name)


normal = body(CLEAR, "static void DYYYCaptureClearTargetViewStateIfNeeded(")
progress = body(CLEAR, "static void DYYYApplyClearProgressViewState(")
track = body(CLEAR, "static void DYYYTrackClearView(")
reset = body(CLEAR, "- (void)dyyyRestoreTrackedClearViews")
tap = body(CLEAR, "- (void)handleTap")
safe = body(CLEAR, "- (void)safeResetState")

check("hiddenViewsList" not in CLEAR + HEADER and
      "NSPointerFunctionsWeakMemory | NSPointerFunctionsObjectPointerPersonality" in CLEAR and
      "NSHashTable<UIView *> *dyyyTrackedClearViews" in CLEAR,
      "按对象身份弱引用登记，不留住已离窗的视图")
check("DYYYTrackClearView(view, YES)" in normal and
      follows(track, "hideButton.dyyyTrackedClearViews", "[views addObject:view]", "[views removeObject:view]") and
      follows(progress, "if (mode == DYYYClearProgressModeNone)", "if (!appliedMode)",
              "DYYYTrackClearView(view, YES)", "view.layer.opacity = 0.0f"),
      "普通控件和进度视图都在记录原状态时登记")
check(follows(reset, "self.dyyyTrackedClearViews.allObjects", "removeAllObjects",
              "DYYYRestoreClearTargetViewStateIfNeeded(view)", "DYYYRestoreClearProgressViewState(view)") and
      follows(tap, "self.isElementsHidden = NO", "[self dyyyRestoreTrackedClearViews]", "self.selected = NO") and
      follows(safe, "self.isElementsHidden = NO", "[self dyyyRestoreTrackedClearViews]", "self.selected = NO") and
      not any(name in CLEAR for name in ("forceResetAllUIElements", "recursivelyRestoreAWEPlayInteractionProgressContainerViewInView:")),
      "退出清屏和禁用功能都恢复仍存活的控件，包括已离窗的视图")
check(follows(progress, "view.layer.opacity = 0.0f", "if (mode == DYYYClearProgressModeRemove)",
              "view.hidden = YES", "view.userInteractionEnabled = NO") and
      follows(body(CLEAR, "static DYYYClearProgressMode DYYYCurrentClearProgressMode("),
              '"DYYYRemoveTimeProgress"', '"DYYYHideTimeProgress"', "DYYYClearProgressModeNone") and
      "DYYYApplyFloatClearProgressStateToView(self)" in XM,
      "进度条保留隐藏和移除两种模式，同时启用时优先移除")

view_hook = re.search(r"^%hook UIView\s*$(.*?)^%end\s*$", XM, re.M | re.S)
ctor = body(view_hook.group(1) if view_hook else "", "- (id)initWithFrame:(CGRect)frame")
check(follows(ctor, "__weak UIView *weakView = view", "dispatch_async(dispatch_get_main_queue()",
              "button != hideButton || !button.isElementsHidden", "DYYYApplyClearTargetViewHiddenState(liveView)"),
      "侧栏回调执行前复核视图是否存活且仍在清屏")

hook_match = re.search(r"^%hook AWECommentContainerViewController\s*$(.*?)^%end\s*$", XM, re.M | re.S)
hook = hook_match.group(1) if hook_match else ""
layout = body(hook, "- (void)viewDidLayoutSubviews")
disappear = body(hook, "- (void)viewDidDisappear:")
reconcile = body(XM, "static void DYYYUpdateDanmuCommentBackdrops(")

check("addSubview:whiteBackgroundView" not in layout and
      follows(reconcile, "[state.backgrounds objectForKey:host]", "if (!background)",
              "[[UIView alloc] initWithFrame:host.bounds]", "[state.backgrounds setObject:background forKey:host]") and
      "weakToWeakObjectsMapTable" in reconcile,
      "同一宿主重复布局时复用一层背景，不额外持有视图")
check("[targets addObject:host]" in layout and
      'containsString:@"弹幕"' in layout and
      "[DYYYUtils applyBlurEffectToView:subview transparency:0.2f blurViewTag:999]" in layout and
      follows(reconcile, "[UIColor whiteColor]", "UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight") and
      "[host bringSubviewToFront:background]" in reconcile,
      "保留弹幕识别、白色背景、置顶层级和普通磨砂")
check(follows(layout, 'if (!DYYYGetBool(@"DYYYEnableCommentBlur"))',
              "DYYYUpdateDanmuCommentBackdrops(self, nil)", "return;") and
      follows(disappear, "if (skipsPanelLifecycle)", "return;", "DYYYUpdateDanmuCommentBackdrops(self, nil)") and
      follows(reconcile, "if ([hosts containsObject:host]) continue;", "removeFromSuperview", "removeObjectForKey:host"),
      "关闭磨砂、更换宿主和真正退场时清理，评论预览不算退场")
check(follows(reconcile, "if ([nativeTargets containsObject:child]) continue;", "[state.hiddenChildren removeObject:child]", "child.hidden = NO") and
      follows(reconcile, "if (child.hidden) continue;", "[state.hiddenChildren addObject:child]", "child.hidden = YES"),
      "清理旧宿主时只恢复本功能主动隐藏的原生子视图")

collector_match = re.search(r"^static void DYYYCollectCommentBlurContainers\(.*?^\}", XM, re.M | re.S)
collector = collector_match.group(0) if collector_match else ""
check(follows(collector,
              "if (!view) return;",
              "if (!containerViewClass && !middleContainerClass) return;",
              "if (containerViewClass && [view isKindOfClass:containerViewClass])",
              "[containerViews addObject:view]",
              "if (middleContainerClass && [view isKindOfClass:middleContainerClass])",
              "[middleContainers addObject:view]",
              "for (UIView *subview in view.subviews)",
              "DYYYCollectCommentBlurContainers(subview") and
      layout.count("DYYYCollectCommentBlurContainers(self.view") == 1 and
      layout.count("findAllSubviewsOfClass:") == 1 and
      follows(layout,
              "DYYYCollectCommentBlurContainers(self.view",
              "BOOL appliedInputBlur = NO;",
              "for (UIView *containerView in containerViews)",
              "[DYYYUtils applyBlurEffectToView:subview transparency:userTransparency blurViewTag:999]",
              "appliedInputBlur = YES;",
              "NSArray<UIView *> *middleContainers = collectedMiddles;",
              "if (appliedInputBlur || !middleContainerClass)",
              "[DYYYUtils findAllSubviewsOfClass:middleContainerClass inContainer:self.view]",
              "for (UIView *middleContainer in middleContainers)",
              'containsString:@"弹幕"',
              "DYYYUpdateDanmuCommentBackdrops(self, targets)"),
      "稳定布局合并枚举；写入输入磨砂或中间类未就绪时，按原时机重新查找")
conditions = re.findall(r"^\s*if\s*\((.*)\)\s*(?:return;|\{)", collector, re.M)
check(conditions == ["!view", "!containerViewClass && !middleContainerClass",
                     "containerViewClass && [view isKindOfClass:containerViewClass]",
                     "middleContainerClass && [view isKindOfClass:middleContainerClass]"] and
      len(re.findall(r"\breturn\b", collector)) == 2 and
      not re.search(r"\b(?:continue|break|hidden|window|isHidden)\b", collector) and
      follows(collector, "DYYYCollectCommentBlurContainers(subview,", "containerViewClass,",
              "containerViews,", "middleContainerClass,", "middleContainers);"),
      "不得因隐藏、离窗或已命中而剪枝；缺一种类型时仍收集另一种")

raise SystemExit(bool(failures))

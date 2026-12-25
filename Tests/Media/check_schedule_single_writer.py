#!/usr/bin/env python3
"""时长单写者：源码合同 + 独立事件模型；不执行 ObjC/UIKit，不是构建或真机验收。

python3 -B Tests/Media/check_schedule_single_writer.py
python3 -B Tests/Media/check_schedule_single_writer.py --source-ref <baseline>
"""
from dataclasses import dataclass, field
from pathlib import Path
import argparse
import math
import re
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]
failures = []


def read_source(path, ref):
    if ref:
        return subprocess.run(["git", "show", f"{ref}:{path}"], cwd=ROOT,
                              check=True, capture_output=True, text=True).stdout
    return (ROOT / path).read_text()


def body(text, signature):
    start = text.find(signature)
    if start < 0:
        return ""
    opening = text.find("{", start)
    if opening < 0:
        return ""
    depth = 0
    for index in range(opening, len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return text[opening + 1:index]
    return ""


def follows(text, *parts):
    offset = 0
    for part in parts:
        offset = text.find(part, offset)
        if offset < 0:
            return False
        offset += len(part)
    return True


def check(ok, name):
    print(f"{'PASS' if ok else 'FAIL'} [源码合同] {name}", flush=True)
    if not ok:
        failures.append(name)


def source_contract(xm, header):
    hooks = {}
    for name in ("AWEPlayInteractionProgressController", "AWEDProgressCoreContainer", "AWEFeedProgressSlider"):
        matches = re.findall(r"^%hook " + name + r"\s*$(.*?)^%end\s*$", xm, re.M | re.S)
        hooks[name] = matches[0] if len(matches) == 1 else ""
    controller_hooks = (hooks["AWEPlayInteractionProgressController"], hooks["AWEDProgressCoreContainer"])
    category = re.search(r'^@implementation UIView \(DYYYProgressSchedule\)\s*$(.*?)^@end\b', xm, re.M | re.S)
    unified = category[1] if category else ""
    render = body(xm, "static void DYYYRenderScheduleLabels(")
    label = body(xm, "static void DYYYRenderScheduleLabel(")
    refresh = body(xm, "static void DYYYRequestScheduleLabelRefresh(")
    apply = body(xm, "static void DYYYApplyScheduleUpdateOnMain(")
    clear = body(xm, "static void DYYYClearScheduleLabels(")
    check(all(h.count("dyyy_updateScheduleLabelsWithCurrentTime:") == 1 and
              follows(h, "%orig;", "dyyy_updateScheduleLabelsWithCurrentTime:") and
              "dyyy_syncScheduleLabels" not in h and
              "dyyy_updateScheduleLabelsLegacy" not in h for h in controller_hooks),
          "两个原生回调各一次统一提交，旧新版/Legacy 双写入口已去掉")
    check(unified.count("- (void)dyyy_updateScheduleLabelsWithCurrentTime:") == 1 and
          "static void DYYYRenderScheduleLabels(" in xm and
          "[progressSlider isKindOfClass:[UIView class]]" in "\n".join(controller_hooks) and
          "AWEFeedProgressSlider" not in unified,
          "所有 UIView 滑块共用唯一渲染器，保留非新版 UIView 支持")
    check("DYYYShowScheduleDisplay" not in "\n".join(controller_hooks) and
          "!DYYYGetBool(@\"DYYYShowScheduleDisplay\")" in apply and
          "DYYYClearScheduleLabels(state)" in apply,
          "关闭路径仍进入统一清理，未用显示开关早退制造旧标签")
    check(not any(token in xm + header for token in (
        "DYYYScheduleSubmit", "dyyy_updateScheduleLabelsLegacyWithCurrentTime",
        "dyyy_syncScheduleLabels", "DYYYProgressLabelLegacy", "%new\n- (void)dyyy_updateSchedule")),
          "删除重复提交函数和旧分类声明，不叠第三套补丁")
    check("viewWithTag:" not in unified and
          all(token in clear for token in ("state.leftLabel", "state.rightLabel", "removeFromSuperview")) and
          "@implementation DYYYScheduleLabelState" in xm and
          "UILabel *leftLabel = _leftLabel;" in xm and "- (void)dealloc" in xm and
          "&state.leftLabel" not in xm and "&state.rightLabel" not in xm,
          "只清理 state 持有的自有 UILabel，属性按值读写并有释放清理")
    schedule_path = unified + render + label + refresh + apply + clear
    check("layoutIfNeeded" not in schedule_path and "setNeedsLayout" not in schedule_path and
          "viewWithTag:" not in schedule_path and "if (created || textChanged || fontChanged)" in label and
          label.count("sizeToFit") == 1 and "CGRectEqualToRect" in label,
          "不强制同步布局；文本/字体变化才测量并仅在 frame 变化时写回")
    limit = body(hooks["AWEFeedProgressSlider"], "- (void)setLimitUpperActionArea:")
    layout = body(hooks["AWEFeedProgressSlider"], "- (void)layoutSubviews")
    check(follows(limit, "%orig;", "dyyy_refreshScheduleLabels") and
          "totalDuration:0" not in limit and "dyyy_refreshScheduleLabels" in layout and
          all(token in refresh for token in ("refreshQueued", "submissionToken", "revision", "dispatch_async")),
          "setLimit 和布局只重排已有最新样本，不会用 0/0 迟到覆盖")
    check(all(token in apply for token in ("DYYYScheduleTokenIsCurrent", "sourceHasModel", "delegateHasModel",
                                           "liveModel != model", "liveDelegateModel != delegateModel")) and
          follows(unified, 'DYYYScheduleStateForSlider(self, enabled && onMain)', 'if (!state) return;',
                  'DYYYScheduleNextSubmissionToken(state)', 'if (!onMain)', 'DYYYScheduleObjectID(model)',
                  'dispatch_async(dispatch_get_main_queue()', 'DYYYScheduleTokenIsCurrent(state, token)',
                  '!enabled || !DYYYGetBool', 'state.source != owner', '!expected || !item.length',
                  'DYYYScheduleObjectID(expected)', 'valueForKey:@"progressSlider"] != slider',
                  'DYYYScheduleBindingMatches(state, slider, slider.superview, owner, expected, delegate, bound)',
                  'DYYYApplyScheduleUpdateOnMain(slider,'),
          "关态不建状态，无可信作品/父视图/委托绑定不提交异步样本")
    check(all(token in xm for token in ("state.source", "state.parent", "state.model", "state.delegateModel",
                                          "DYYYScheduleObjectID", "itemID")) and
          "state.source == source" in apply,
          "同页重用、换绑和 itemID 改变均不会沿用旧绑定")
    check(follows(apply, "DYYYSchedulePositiveDuration(totalDuration)",
                  "DYYYScheduleModelDuration(liveModel)", "DYYYScheduleModelDuration(liveDelegateModel)") and
          "isfinite(currentTime)" in apply and "MIN(current, total)" in apply,
          "实时 total 优先，控制器 model/slider delegate 依次兜底并限制 current")
    check(all(style in render for style in ("进度条右侧剩余", "进度条右侧完整", "进度条左侧剩余", "进度条左侧完整")) and
          "DYYYProgressLabelColor" in render and "applyColorSettingsToLabel:" in label and
          "systemFontOfSize:8" in render and "15.0" in render and
          "DYYYTimelineVerticalPosition" in xm and "-12.5" in xm and
          all(str(tag) in render + xm for tag in (10001, 10002)),
          "保留显示风格、颜色、8pt 字体、15pt 高度、纵向偏移和标签 tag")
    offset = body(hooks["AWEPlayInteractionProgressController"], "- (double)sliderYOffset")
    progress_offset = body(xm, "static double DYYYFullscreenProgressSliderYOffset")
    check("updateSliderFrame:" not in hooks["AWEFeedProgressSlider"] and
          "return DYYYFullscreenProgressSliderYOffset(nativeOffset, fullScreenEnabled);" in offset and
          "if (!fullScreenEnabled) return nativeOffset;" in progress_offset and
          "nativeOffset < -0.5 && nativeOffset > -300.0" in progress_offset and
          "return nativeOffset + 60.0;" in progress_offset and
          xm.count("return nativeOffset + 60.0;") == 1 and
          len(re.findall(r"^%hook AWEDProgressCoreContainer\s*$", xm, re.M)) == 1 and
          "- (double)sliderYOffset" not in hooks["AWEDProgressCoreContainer"] and
          "DYYYApplyFloatClearProgressStateToView(self)" in layout and
          "- (void)setAlpha:" in hooks["AWEFeedProgressSlider"] and "- (void)setHidden:" in hooks["AWEFeedProgressSlider"] and
          "- (id)model;" in header[header.index("@interface AWEDProgressCoreContainer"):],
          "清屏和显隐不变；进度偏移唯一且保留原始严格边界")


# 独立规则模型：只验证下列事件顺序/期望，不冒充生产 ObjC 的执行结果。
@dataclass(eq=False)
class Model:
    item: str
    milliseconds: float = 0


@dataclass(eq=False)
class Source:
    model: object = None
    slider: object = None


@dataclass(eq=False)
class Slider:
    parent: object = field(default_factory=object)
    delegate: object = None


class ScheduleModel:
    def __init__(self):
        self.enabled = True
        self.slider = Slider()
        self.source = Source(Model("A", 120000), self.slider)
        self.slider.delegate = self.source
        self.revision = self.applied = 0
        self.binding = None
        self.sample = None
        self.labels = {}
        self.foreign = {10001: object(), 10002: object()}
        self.style = ""
        self.queue = []
        self.refresh_queued = False
        self.renders = self.measures = 0
        self.width = 100
        self.origin = 0

    def snapshot(self):
        delegate = self.slider.delegate
        model = self.source.model
        delegate_model = delegate.model if delegate else None
        return (self.source, self.slider.parent, model, model.item if model else None,
                delegate, delegate_model, delegate_model.item if delegate_model else None)

    def clear(self):
        self.labels.clear()
        self.binding = self.sample = None

    @staticmethod
    def positive(number):
        return number if math.isfinite(number) and number > 0 else 0

    def prepare(self, current, total):
        self.revision += 1
        revision, binding, enabled = self.revision, self.snapshot(), self.enabled

        def commit():
            if revision != self.revision:
                return
            if not enabled or not self.enabled:
                self.clear()
                return
            if self.source.slider is not self.slider or binding != self.snapshot():
                if self.source.slider is not self.slider or self.binding != self.snapshot():
                    self.clear()
                return
            if self.binding != binding:
                self.clear()
            if self.slider.parent is None:
                self.clear()
                return
            model, delegate_model = binding[2], binding[5]
            duration = (self.positive(total) or
                        (self.positive(model.milliseconds / 1000) if model else 0) or
                        (self.positive(delegate_model.milliseconds / 1000) if delegate_model else 0))
            current_time = max(current, 0) if math.isfinite(current) else 0
            self.sample = (min(current_time, duration) if duration > 0 else current_time, duration)
            self.binding, self.applied = binding, revision
            self.render()
        return commit

    def update(self, current, total):
        self.prepare(current, total)()

    def request_refresh(self):
        if self.refresh_queued:
            return
        self.refresh_queued = True

        def refresh():
            self.refresh_queued = False
            if not self.enabled or self.binding != self.snapshot() or self.source.slider is not self.slider:
                self.clear()
                return
            if self.sample is not None and self.applied == self.revision:
                self.render()
        self.queue.append(refresh)

    def drain(self):
        while self.queue:
            self.queue.pop(0)()

    @staticmethod
    def time_string(seconds):
        total = math.floor(max(seconds, 0)) if math.isfinite(seconds) else 0
        hours, rest = divmod(total, 3600)
        minutes, seconds = divmod(rest, 60)
        return f"{hours:02}:{minutes:02}:{seconds:02}" if hours else f"{minutes:02}:{seconds:02}"

    def render(self):
        self.renders += 1
        current, total = self.sample
        remaining = self.time_string(max(total - current, 0))
        complete = self.time_string(current) + "/" + self.time_string(total)
        styles = {"进度条右侧剩余": (None, remaining), "进度条右侧完整": (None, complete),
                  "进度条左侧剩余": (remaining, None), "进度条左侧完整": (complete, None)}
        texts = styles.get(self.style, (self.time_string(current), self.time_string(total)))
        for tag, text in zip((10001, 10002), texts):
            if text is None:
                self.labels.pop(tag, None)
                continue
            old = self.labels.get(tag)
            if old is None or old[0] != text:
                self.measures += 1
            text_width = len(text) * 4  # 模型几何占位，非 UIKit 字宽证据。
            x = self.origin if tag == 10001 else max(self.origin + self.width - text_width, self.origin)
            self.labels[tag] = (text, x)


class EventRegression(unittest.TestCase):
    def setUp(self):
        self.f = ScheduleModel()

    def test_single_render_for_each_native_callback_and_generic_view(self):
        self.f.update(12, 90)
        self.assertEqual((self.f.renders, self.f.sample), (1, (12, 90)))
        self.assertEqual(self.f.labels[10002][0], "01:30")

    def test_live_total_then_controller_then_delegate_fallback(self):
        f = self.f
        f.slider.delegate = Source(Model("delegate", 70000), f.slider)
        for total, milliseconds, expected in ((90, 120000, 90), (0, 120000, 120), (0, 0, 70)):
            f.source.model.milliseconds = milliseconds
            f.update(3, total)
            self.assertEqual(f.sample, (3, expected))
        f.source.model = None
        f.update(3, 0)
        self.assertEqual(f.sample, (3, 70))

    def test_five_styles_and_hour_format(self):
        f = self.f
        expected = {"": {10001: "00:20", 10002: "01:40"},
                    "进度条右侧剩余": {10002: "01:20"},
                    "进度条右侧完整": {10002: "00:20/01:40"},
                    "进度条左侧剩余": {10001: "01:20"},
                    "进度条左侧完整": {10001: "00:20/01:40"}}
        for style, texts in expected.items():
            f.style = style
            f.update(20, 100)
            self.assertEqual({tag: value[0] for tag, value in f.labels.items()}, texts)
        self.assertEqual(f.time_string(3661.9), "01:01:01")

    def test_second_level_dedup_but_geometry_still_follows(self):
        f = self.f
        f.update(20.1, 100)
        f.origin, f.width = 15, 200
        f.update(20.9, 100)
        self.assertEqual((f.renders, f.measures), (2, 2))
        self.assertEqual(f.labels[10002][1], 195)

    def test_close_removes_only_owned_labels(self):
        f = self.f
        foreign = f.foreign.copy()
        f.update(20, 100)
        f.enabled = False
        f.update(21, 100)
        self.assertEqual(f.labels, {})
        self.assertEqual(f.foreign, foreign)
        self.assertIsNone(f.sample)

    def test_close_submission_cannot_revive_after_reenable(self):
        f = self.f
        f.update(20, 100)
        f.enabled = False
        old = f.prepare(21, 100)
        f.enabled = True
        old()
        self.assertEqual(f.labels, {})

    def test_old_async_loses_to_new_main_update_and_native_reentry(self):
        f = self.f
        old = f.prepare(10, 100)
        f.update(30, 110)  # 也模拟 %orig 内重入的更新。
        old()
        self.assertEqual((f.renders, f.sample), (1, (30, 110)))

    def test_reuse_and_aba_drop_old_async(self):
        f = self.f
        model_a = f.source.model
        old = f.prepare(10, 100)
        f.source.model = Model("B", 40000)
        f.update(2, 0)
        f.source.model = model_a
        f.update(5, 80)
        old()
        self.assertEqual(f.sample, (5, 80))

    def test_mutated_item_id_rejects_old_snapshot(self):
        f = self.f
        f.update(10, 100)
        old = f.prepare(20, 100)
        f.source.model.item = "B"
        old()
        self.assertIsNone(f.sample)
        self.assertEqual(f.labels, {})

    def test_parent_slider_owner_and_delegate_rebind_invalidate(self):
        for change in (lambda f: setattr(f.slider, "parent", object()),
                       lambda f: setattr(f.source, "slider", Slider()),
                       lambda f: setattr(f.slider, "delegate", Source(Model("B"), f.slider)),
                       lambda f: setattr(f.source, "model", Model("B"))):
            f = ScheduleModel()
            f.update(10, 100)
            old = f.prepare(20, 100)
            change(f)
            old()
            self.assertEqual(f.labels, {})

    def test_limit_refresh_uses_latest_values_and_coalesces(self):
        f = self.f
        f.update(20, 100)
        f.request_refresh()
        f.request_refresh()
        f.update(35, 120)
        f.drain()
        self.assertEqual((f.sample, f.renders), ((35, 120), 3))
        self.assertEqual(f.labels[10001][0], "00:35")

    def test_limit_refresh_cannot_replay_before_pending_sample(self):
        f = self.f
        f.update(20, 100)
        f.request_refresh()
        pending = f.prepare(35, 120)
        f.drain()
        self.assertEqual(f.renders, 1)
        pending()
        self.assertEqual((f.renders, f.sample), (2, (35, 120)))

    def test_refresh_after_reuse_or_close_clears_without_zero_render(self):
        for change in (lambda f: setattr(f.source, "model", Model("B")),
                       lambda f: setattr(f, "enabled", False)):
            f = ScheduleModel()
            f.update(20, 100)
            f.request_refresh()
            change(f)
            f.drain()
            self.assertEqual((f.renders, f.labels), (1, {}))

    def test_invalid_times_and_seek_to_zero(self):
        f = self.f
        for current, total, expected in ((-5, 100, (0, 100)), (500, 100, (100, 100)),
                                         (float("nan"), float("inf"), (0, 120)),
                                         (0, 100, (0, 100))):
            f.update(current, total)
            self.assertEqual(f.sample, expected)

    def test_same_page_model_duration_does_not_replace_live_total_on_refresh(self):
        f = self.f
        f.update(23, 135)
        f.source.model.milliseconds = 30000
        f.request_refresh()
        f.drain()
        self.assertEqual(f.sample, (23, 135))

    def test_reparent_cleanup_then_new_sample_rebuilds(self):
        f = self.f
        f.update(23, 135)
        f.slider.parent = object()
        f.request_refresh()
        f.drain()
        self.assertEqual(f.labels, {})
        f.update(2, 40)
        self.assertEqual(f.labels[10002][0], "00:40")

    def test_refresh_before_first_sample_does_not_create_fake_zero_labels(self):
        self.f.request_refresh()
        self.f.drain()
        self.assertEqual((self.f.renders, self.f.labels), (0, {}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-ref", help="只读 git show 指定源码，便于反证基线")
    args = parser.parse_args()
    source_contract(read_source("DYYY.xm", args.source_ref),
                    read_source("Sources/Core/AwemeHeaders.h", args.source_ref))
    print("[独立事件模型] 以下测试不运行生产 ObjC/UIKit。", flush=True)
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(EventRegression))
    print(f"结果：源码合同 {12 - len(failures)}/12；独立事件模型 "
          f"{result.testsRun - len(result.failures) - len(result.errors)}/{result.testsRun}。"
          "未做目标构建、真机显示/交互或性能测量。", flush=True)
    return bool(failures) or not result.wasSuccessful()


if __name__ == "__main__":
    raise SystemExit(main())

# 右栈整项隐藏自动收缩回归

## 行为合同

- 仅在播放页实际 vertical/right `UIStackView` 中，对 DYYY 明确隐藏且仍拥有隐藏令牌的整项收起真实 arranged wrapper；保留其余排列顺序和原生布局。
- `Hide*Label` 只处理数值，不折叠图标行；有可见业务兄弟、未知行或原生预隐藏内容时，不推断整项为空。
- 音乐/静音行只暂停与直接内容之间必要的 required top/top、bottom/bottom 边界，避免 `UISV-hiding` 与内部定高冲突；不改优先级、图标 frame 或整栏位移。
- 关闭、换绑和外部显隐写入按物理令牌安全让权；新活跃同 anchors 约束出现后不恢复旧约束。按钮令牌清理不能依赖已建立 row lease。
- 收藏初始化未挂窗时保留新图，已知 right 路径不走旧清图、移除、延迟强隐藏；兼容容器保留原路径。缩放不再计入隐藏 arranged 行的残留高度，slider 原有行为保持。

## 可运行检查

```sh
python3 -B Tests/Media/check_right_stack_reflow.py
python3 -B Tests/Media/check_fullscreen_frame_stability.py
python3 -B Tests/Media/check_fix_chrome.py
git diff --check
```

`check_fullscreen_frame_stability.py` 已被既有 CI runner 调用，并接入右栈子测试；无需修改 runner。右栈入口包含 27 项源码合同、18 项内存源码变异反例和 20 项独立规格模型。模型由入口调用一次，不将重复执行累加为覆盖数。

## RED 与证据边界

- 基线 `50ed2f1` 的最初 RED 为 arranged wrapper 收缩未接线（当时 5 项合同中 4 过、1 失败）；最终合同已替换早期占位检查，读取实际 helper 和 Hook 接线。
- 最终窄修复另在冻结候选上取得新增绑定清理合同 RED，再验证 GREEN；覆盖原生预隐藏/可见兄弟导致没有 row lease，随后 A→非受管 B 且无 leaf setter/layout 的事件顺序，以及原生同值 YES 已撤权的反例。
- 以上是 **源码合同、内存源码反例和独立 Python 模型**，不是生产 UIKit 代码执行，也不证明私有 override 的真实派发。
- 已有 41.6 临时同绑定试验仅证明原生收缩策略：音乐行本地高度 64→0、栈 429→365，底边、0.8 缩放与前五项顺序保持；试验全部恢复。它不代替最终 DEB 安装后对开关往返、翻页复用、评论与触摸的真机验收。
- 正式编译、原生媒体测试和包产物以对应提交 CI 的实际结果为准。

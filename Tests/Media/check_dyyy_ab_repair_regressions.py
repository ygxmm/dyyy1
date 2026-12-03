#!/usr/bin/env python3
"""Isolated AB repair regressions: source wiring plus bounded-stream behavior fixture."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOOK = (ROOT / "DYYYABTestHook.xm").read_text()
SETTINGS = (ROOT / "DYYYSettings.xm").read_text()
OPTIONS = (ROOT / "Sources/UI/DYYYOptionsSelectionView.m").read_text()
VALIDATION_H = (ROOT / "Sources/Core/DYYYABConfigValidation.h").read_text()
VALIDATION_M = (ROOT / "Sources/Core/DYYYABConfigValidation.m").read_text()
LIMIT = 8 * 1024 * 1024


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print("PASS AB repair: " + message)


def effective_patch(preference, file_mode):
    """Mirror the documented preference-over-file precedence and nil default."""
    if preference == "patch":
        return True
    if preference == "replace":
        return False
    if preference in (None, "remote"):
        return file_mode != "replace"
    # Existing invalid saved values intentionally fall back to patch.
    return True


class BoundedRemoteDownloadFixture:
    """Local delegate-behavior fixture; chunks never accumulate over LIMIT."""
    def __init__(self, expected_length=None):
        self.expected_length = expected_length
        self.body = bytearray()
        self.cancelled = False
        self.finished = False
        self.completion_count = 0
        self.result = None

    def receive_response(self, status=200, https=True):
        if self.finished or self.cancelled:
            return False
        if not https or not 200 <= status < 300 or (self.expected_length is not None and self.expected_length > LIMIT):
            self.cancelled = True
            return False
        return True

    def receive_chunk(self, chunk):
        if self.finished or self.cancelled:
            return False
        if len(self.body) > LIMIT or len(chunk) > LIMIT - len(self.body):
            self.cancelled = True
            return False
        self.body.extend(chunk)
        return True

    def cancel(self):
        self.cancelled = True

    def complete(self, error=None, generation_current=True):
        if self.finished:
            return
        self.finished = True
        self.completion_count += 1
        if not self.cancelled and error is None and generation_current and self.body:
            self.result = bytes(self.body)


def mode_and_selection_regressions():
    # The options sheet highlights optionsArray[0] on nil; AB's first entry is patch.
    check('savedPreference = optionsArray[0]' in OPTIONS and
          'NSArray *modeOptions = @[ @"覆写模式：保留原设置，覆盖同名项"' in SETTINGS,
          "首次未存偏好时高亮项确为覆写")
    check(effective_patch(None, "unspecified") and not effective_patch("replace", "patch") and
          effective_patch("remote", "patch") and not effective_patch("remote", "replace"),
          "未设置默认覆写且显式偏好/远程文件优先级保留")
    check("selectionWillDismiss:" in SETTINGS and "DYYYABTestHook isPatchMode" in SETTINGS and
          "currentMode = [[NSUserDefaults standardUserDefaults] objectForKey:@\"DYYYABTestModeString\"] ?: @\"替换模式" not in SETTINGS,
          "模式变更在写入偏好前捕获真实有效旧模式")
    ab_settings = SETTINGS.split('} else if ([item.identifier isEqualToString:@"DYYYABTestModeString"])', 1)[1].split('} else if ([item.identifier isEqualToString:@"DYYYRemoteConfigURL"])', 1)[0]
    transition = ab_settings.split('selectionWillDismiss:^(NSString *selectedValue)', 1)[1].split('selectionChanged:^(NSString *selectedValue)', 1)[0]
    mode_transaction = HOOK.split('+ (void)selectABTestModePreference:', 1)[1].split('\n}', 1)[0]
    check('selectABTestModePreference:selectedValue' in transition and transition.count('selectABTestModePreference') == 1,
          "选择控件在关闭前只提交一次模式事务")
    check(mode_transaction.count('applyFixedABTestData') == 1 and
          'setBool:newRemote' in mode_transaction and 'DYYYABConfigCancelRemoteRequestAndAdvanceGeneration' in mode_transaction and
          mode_transaction.index('BOOL wasPatch') < mode_transaction.index('setObject:preference'),
          "真实旧模式先读取，偏好/远程标记/取消及单次 apply 串行有序")
    check('if (![selectedValue isEqualToString:currentMode])' not in SETTINGS and
          '__block BOOL didCommitModeChange' in SETTINGS,
          "首次缺省与远程重复选择不依赖字符串回退且提交幂等")
    check("if (commitCallback)" in OPTIONS and "commitCallback(selectedValue)" in OPTIONS and
          "selectionChanged:callback" in OPTIONS,
          "预关闭提交兼容既有选择控件回调")


def remote_stream_regressions():
    check("NSURLSessionDataDelegate" in HOOK and "dataTask:(NSURLSessionDataTask *)dataTask" in HOOK and
          "didReceiveData:(NSData *)data" in HOOK and "didReceiveResponse:(NSURLResponse *)response" in HOOK,
          "远程接收改为逐响应/逐数据块 delegate")
    check("dataTaskWithURL:url\n          completionHandler:" not in HOOK and
          "DYYYABConfigCanAppendBytes" in HOOK and "[dataTask cancel]" in HOOK,
          "移除整份 NSData completion 路径并超限即取消")
    check("s_remoteRequestGeneration" in HOOK and "s_remoteRequestTask" in HOOK and
          "DYYYABConfigCancelRemoteRequestAndAdvanceGeneration" in HOOK and "didCompleteWithError" in HOOK,
          "请求 generation、取消句柄与终态受控")
    check("仅限制接收完成后的提交大小" not in VALIDATION_H and
          "DYYYABConfigCanAppendBytes" in VALIDATION_M,
          "八 MiB 限制契约描述为接收边界")

    for expected in (None, 17):
        exact = BoundedRemoteDownloadFixture(expected)
        chunks_ok = exact.receive_response() and all(
            exact.receive_chunk(b"x" * (LIMIT // 8)) for _ in range(8)
        )
        check(chunks_ok, "未知或虚报较小长度的精确八 MiB 分块可接收")
        exact.complete()
        check(exact.result is not None and len(exact.result) == LIMIT and exact.completion_count == 1,
              "精确八 MiB 成功完成且仅回调一次")

    for expected in (None, 1):
        overflow = BoundedRemoteDownloadFixture(expected)
        check(overflow.receive_response() and overflow.receive_chunk(b"x" * LIMIT),
              "超限行为夹具先接收合法边界")
        check(not overflow.receive_chunk(b"y") and overflow.cancelled and len(overflow.body) == LIMIT,
              "未知或虚报长度超一字节即取消且不追加超量")
        overflow.complete(error="cancelled")
        overflow.complete(error="duplicate")
        check(overflow.result is None and overflow.completion_count == 1,
              "超限取消不提交且重复终态不重复完成")

    declared = BoundedRemoteDownloadFixture(LIMIT + 1)
    check(not declared.receive_response() and declared.cancelled and not declared.body,
          "超大声明长度在接收体之前拒绝")
    stale = BoundedRemoteDownloadFixture(None)
    check(stale.receive_response() and stale.receive_chunk(b"valid"), "有效数据进入有界缓冲")
    stale.complete(generation_current=False)
    check(stale.result is None and stale.completion_count == 1,
          "generation 失效的取消旧请求不能提交")
    explicit = BoundedRemoteDownloadFixture(None)
    explicit.cancel()
    check(not explicit.receive_chunk(b"late") and not explicit.body,
          "显式取消后迟到数据不再累积")


def main():
    mode_and_selection_regressions()
    remote_stream_regressions()
    print("AB repair regression fixture passed")


if __name__ == "__main__":
    main()

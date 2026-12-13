#pragma once
#import "DYYYDownloadLifecycle.h"
#import <AVFoundation/AVFoundation.h>

// 排序后的完整输入必须恰好覆盖每个原始位置。返回首个错误位置，供界面提示。
static inline NSUInteger DYYYCompositionFirstMissingSlot(NSArray<NSDictionary *> *ordered, NSUInteger expected) {
    for (NSUInteger i = 0; i < expected; i++) {
        if (i >= ordered.count || ![ordered[i][@"index"] isEqual:@(i)]) return i;
    }
    return ordered.count == expected ? NSNotFound : expected;
}

// 仅使用真实视频轨道与容器的交集，避免把音频尾部也当作视频插入。
static inline CMTimeRange DYYYCompositionVideoRange(CMTime duration, CMTimeRange track) {
    if (!CMTIME_IS_NUMERIC(duration) || CMTimeCompare(duration, kCMTimeZero) <= 0 ||
        !CMTIMERANGE_IS_VALID(track) || !CMTIME_IS_NUMERIC(track.start) || !CMTIME_IS_NUMERIC(track.duration) ||
        CMTimeCompare(track.duration, kCMTimeZero) <= 0) return kCMTimeRangeInvalid;
    CMTimeRange range = CMTimeRangeGetIntersection(track, CMTimeRangeMake(kCMTimeZero, duration));
    if (!CMTIMERANGE_IS_VALID(range) || !CMTIME_IS_NUMERIC(range.duration) ||
        CMTimeCompare(range.duration, CMTimeMake(1, 30)) < 0) return kCMTimeRangeInvalid; // 输出 30 fps，至少覆盖一帧。
    return range;
}

// 调用者在该 writer 的串行队列上，已经完成所有 append 并释放自己持有的像素缓冲区。
// 每个收尾任务只在这条队列消费一次。cancelWriting 可能阻塞，不能持有 state 锁或占用主队列。
static inline void DYYYCompositionFinishWriter(NSMutableDictionary *state, dispatch_queue_t queue,
                                                AVAssetWriter *writer, void (^completion)(BOOL)) {
    NSString *key = NSUUID.UUID.UUIDString;
    __block BOOL settled = NO;
    void (^settle)(BOOL) = ^(BOOL written) {
        if (settled) return;
        settled = YES;
        @synchronized (state) {
            NSMutableDictionary *entries = state[@"compositionWriters"];
            [entries removeObjectForKey:key];
            if (entries.count == 0) [state removeObjectForKey:@"compositionWriters"];
        }
        if (completion) completion(written && DYYYDownloadStateIsActive(state));
    };
    dispatch_block_t cancel = ^{
        dispatch_async(queue, ^{
            if (settled) return;
            [writer cancelWriting];
            // cancelWriting 返回时已经停写。即便系统不再回调，任务组也能结束。
            settle(NO);
        });
    };
    __weak AVAssetWriter *weakWriter = writer;
    BOOL started = DYYYDownloadPerformIfActive(state, ^{
        NSMutableDictionary *entries = state[@"compositionWriters"];
        if (!entries) state[@"compositionWriters"] = entries = [NSMutableDictionary dictionary];
        entries[key] = [cancel copy];
        [writer finishWritingWithCompletionHandler:^{
            dispatch_async(queue, ^{
                if (!settled) settle(weakWriter.status == AVAssetWriterStatusCompleted);
            });
        }];
    });
    if (!started) {
        [writer cancelWriting];
        settle(NO);
    }
}

// 先用 DYYYDownloadCancelState 关闭新注册。只通知本任务的写入器，晚到的快照仍由 settled 仲裁。
static inline void DYYYCompositionCancelWriters(NSMutableDictionary *state) {
    NSArray *callbacks;
    @synchronized (state) { callbacks = [state[@"compositionWriters"] allValues]; }
    for (dispatch_block_t cancel in callbacks) cancel();
}

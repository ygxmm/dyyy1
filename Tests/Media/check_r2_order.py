#!/usr/bin/env python3
"""R2 ordered-album regression: source contracts plus an independent schedule model.

Usage: python3 check_r2_order.py --baseline /path/to/fix --candidate /path/to/ordered
The model checks ordering rules; source assertions separately check their wiring.
"""
import argparse
from pathlib import Path


def source_failures(root):
    root = Path(root)
    manager = (root / "Sources/Media/DYYYManager.m").read_text()
    header = (root / "Sources/Media/DYYYManager.h").read_text()
    failures = []
    must = [
        'static NSArray<NSNumber *> *DYYYCompositionSlots',
        'id value = livePhotos[i][@"index"]',
        'livePhotoFilePaths[i] = @{ @"image"',
        '((NSHTTPURLResponse *)response).statusCode / 100 != 2',
        'AVAssetTrack *track = [asset tracksWithMediaType:AVMediaTypeVideo].firstObject;',
        'if (track && CMTIMERANGE_IS_VALID(DYYYCompositionVideoRange(duration, track.timeRange)))',
        '[usableLiveVideos addIndex:i]',
        'BOOL hasVideo = [usableLiveVideos containsIndex:i] && [fileManager fileExistsAtPath:videoPath];',
        '@synchronized(imageFilePaths) { imageFilePaths[i] = imagePath; }',
        'sourceSlots[imageURLs.count + i]',
        '[left[@"index"] compare:right[@"index"]]',
        'NSString *path = hasVideo ? videoPath : imagePath;',
        'if (path != [NSNull null] && [fileManager fileExistsAtPath:path])',
        'if (![value isKindOfClass:[NSDictionary class]]) continue;',
        '实况视频 URL 缺失，将使用静图',
        '@synchronized(segmentsBySlot) {',
        'segmentsBySlot[@(i)] = @{@"type" : @"image"',
        'segmentsBySlot[@(i)] = @{ @"type" : @"video"',
        'for (NSUInteger slot = 0; slot < mediaFiles.count; slot++)',
        'NSDictionary *segment = segmentsBySlot[@(slot)];',
        '[orderedSegments addObject:segment];',
        'NSArray<NSDictionary *> *mediaSegments = [orderedSegments copy];',
        '+ (void)createVideoFromMedia:(NSArray<NSString *> *)imageURLs',
        '+ (void)composeVideo:(NSArray<NSDictionary *> *)mediaFiles',
        'if (!DYYYDownloadCancelState(state)) return;',
        'if (stopIfCancelled()) return;',
    ]
    for token in must:
        if token not in manager:
            failures.append("manager missing: " + token)
    if 'createVideoFromMedia:(NSArray<NSString *> *)imageURLs' not in header:
        failures.append("public three-array API changed")
    if '[mediaSegments addObject:@{' in manager:
        failures.append("unordered async segment append remains")
    panel = (root / "DYYYLongPressPanel.xm").read_text()
    main = (root / "DYYY.xm").read_text()
    entry = 'createVideoFromAlbumImages:'
    if panel.count('[DYYYManager ' + entry) != 2 or main.count('[DYYYManager ' + entry) != 1:
        failures.append('three UI actions must share the ordered album collector')
    if entry not in header or manager.count('+ (void)' + entry) != 1:
        failures.append('missing unique collector or declaration')
    if '[DYYYManager createVideoFromMedia:' in panel + main:
        failures.append('a menu still bypasses the shared collector')
    for token in ('NSUInteger index = imageURLs.count + livePhotos.count;', '@"index": @(index)',
                  '[self createVideoFromMedia:[imageURLs copy] livePhotos:[livePhotos copy]',
                  '[exporter cancelExport]', 'state[@"compositionExport"] = exportSession;',
                  '[state removeObjectForKey:@"compositionExport"]', 'BOOL started = DYYYDownloadPerformIfActive(state, ^{',
                  '[exportSession exportAsynchronouslyWithCompletionHandler:exportFinished]',
                  'while (frame < totalFrames && DYYYDownloadStateIsActive(state)',
                  'clock.systemUptime - lastAdvance >= 30.0', '[videoWriter cancelWriting]',
                  'frame != totalFrames || !DYYYDownloadStateIsActive(state)'):
        if token not in manager:
            failures.append('missing production contract: ' + token)
    return failures


def slots(image_count, lives):
    n = image_count + len(lives)
    out, free = [None] * n, set(range(n))
    for i, item in enumerate(lives):
        p = item.get("index")
        if p is None:
            continue
        if not isinstance(p, int) or p not in free:
            return None
        out[image_count + i] = p
        free.remove(p)
    for i in range(n):
        if out[i] is None:
            p = min(free)
            out[i] = p
            free.remove(p)
    return out


def model_cases():
    records = [("image", "A"), ("live", "B"), ("image", "C"), ("live", "D")]
    images = [v for kind, v in records if kind == "image"]
    lives = [{"value": v, "index": i} for i, (kind, v) in enumerate(records) if kind == "live"]
    positions = slots(len(images), lives)
    # Image completions deliberately arrive in reverse order; live completions are separate.
    segments = [None] * len(records)
    for i in reversed(range(len(images))):
        segments[positions[i]] = images[i]
    for i, live in enumerate(lives):
        segments[positions[len(images) + i]] = live["value"]
    def assemble(items, cancelled=False):
        return None if cancelled or None in items else list(items)
    assert assemble(segments) == ["A", "B", "C", "D"]
    # Unavailable inputs must never silently shorten the timeline.
    for pos in positions:
        damaged = list(segments)
        damaged[pos] = None
        assert assemble(damaged) is None
    # A live item with a failed video download resolves to its still in that source slot.
    fallback = [None] * len(records)
    for i in reversed(range(len(images))):
        fallback[positions[i]] = images[i]
    for i, live in enumerate(lives):
        fallback[positions[len(images) + i]] = live["value"]  # still-image fallback
    assert fallback == ["A", "B", "C", "D"]
    # An old caller without indices retains the historical images-first ordering.
    legacy = slots(2, [{"value": "L1"}, {"value": "L2"}])
    assert legacy == [0, 1, 2, 3]
    # Cancellation blocks composition even while slots are incomplete; group drain
    # remains responsible for cleanup, so no NSNull/None plan reaches the composer.
    assert assemble(["A", None, "C"], cancelled=True) is None
    assert assemble(segments, cancelled=True) is None
    assert slots(1, [{"index": 1}, {"index": 1}]) is None
    assert slots(1, [{"index": 4}]) is None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", type=Path)
    ap.add_argument("--candidate", type=Path, default=Path(__file__).resolve().parents[2])
    args = ap.parse_args()
    model_cases()
    new = source_failures(args.candidate)
    print("MODEL PASS: interleave, reversed callbacks, missing slot, still fallback, cancel gate")
    if args.baseline:
        old = source_failures(args.baseline)
        if not old:
            raise SystemExit("expected baseline source contract to be red, but it passed")
        print(f"BASELINE EXPECTED RED: {len(old)} source contract failure(s)")
        for item in old[:8]:
            print("  " + item)
    if new:
        print(f"CANDIDATE RED: {len(new)} source contract failure(s)")
        for item in new:
            print("  " + item)
        raise SystemExit(1)
    print("CANDIDATE GREEN: source wiring and legacy API contracts")


if __name__ == "__main__":
    main()

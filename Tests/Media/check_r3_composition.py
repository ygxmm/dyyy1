#!/usr/bin/env python3
"""成片流程的源码接线。原生时间区间和 writer 仲裁由 macOS 单独执行。"""
import os
from pathlib import Path
import unittest
import re

root = Path(os.getenv('DYYY_TEST_ROOT') or Path(__file__).resolve().parents[2])
media = root / 'Sources/Media'
manager = (media / 'DYYYManager.m').read_text()
header = media / 'DYYYCompositionLifecycle.h'
life = header.read_text() if header.exists() else ''
compose = manager.split('#define DYYYLogVideo')[-1].split('+ (void)saveAnimatedSticker:')[0]
code = ' '.join(re.sub(r'//[^\n]*', '', compose).split())


class Composition(unittest.TestCase):
    def test_no_compacting(self):
        self.assertNotIn('if (!bestURL) continue;', code)
        self.assertIn('DYYYCompositionSlotError(index, @"缺少可用地址")]; return;', code)
        self.assertIn('if (position != slot || ![freeSlots containsIndex:slot]) return nil;', code)
        self.assertIn('if (!sourceSlots)', code)
        self.assertIn('DYYYCompositionFirstMissingSlot(orderedMediaFiles, imageURLs.count + livePhotos.count); if (missing != NSNotFound) { finish(NO, DYYYCompositionSlotError(missing, @"下载失败")); return;', code)
        self.assertLess(code.index('if (missing != NSNotFound)'), code.index('[self composeVideo:'))

    def test_encoding_must_cover_every_position(self):
        self.assertRegex(code, r'for \(NSUInteger slot = 0; slot < mediaFiles.count; slot\+\+\) \{ NSDictionary \*segment = segmentsBySlot\[@\(slot\)\]; if \(!segment\) \{ respond\(NO, DYYYCompositionSlotError\(slot, [^)]+\)\); return; \}')
        self.assertIn('if (track && CMTIMERANGE_IS_VALID(DYYYCompositionVideoRange(duration, track.timeRange)))', code)
        self.assertIn('CMTimeCompare(range.duration, CMTimeMake(1, 30)) < 0', life)

    def test_insertion_requires_bool_and_no_error(self):
        insert = code.split('NSDictionary *segment = mediaSegments[i];')[-1].split('AVAssetExportSession *exportSession')[0]
        self.assertNotIn('continue;', insert)
        self.assertIn('BOOL inserted = [videoTrack insertTimeRange:sourceRange', insert)
        self.assertRegex(insert, r'if \(!inserted \|\| insertError\) \{ [^}]*respond\(NO, [^}]*return; \}')
        self.assertIn('if (!CMTIMERANGE_IS_VALID(sourceRange)) { respond(NO,', insert)
        self.assertIn('instructions.count != mediaFiles.count', insert)
        self.assertLess(insert.index('if (!inserted'), insert.index('[instructions addObject:instruction]'))
        self.assertLess(insert.index('instructions.count != mediaFiles.count'), insert.index('videoComposition.instructions = instructions;'))

    def test_writer_drains_without_callback(self):
        self.assertIn('DYYYCompositionCancelWriters(state);', code)
        self.assertIn('[writerInput markAsFinished]; CVPixelBufferRelease(pixelBuffer); DYYYCompositionFinishWriter(state, queue, videoWriter, completion);', code)
        self.assertNotIn('[videoWriter finishWritingWithCompletionHandler:', code)
        self.assertIn('if (settled) return;', life)
        self.assertIn('[entries removeObjectForKey:key];', life)
        self.assertIn('entries[key] = [cancel copy];', life)
        self.assertIn('DYYYDownloadPerformIfActive(state, ^{', life)
        self.assertIn('[writer cancelWriting];', life)
        self.assertEqual(life.count('settle(NO);'), 2)
        self.assertIn('dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{ [self composeVideo:', code)


if __name__ == '__main__':
    unittest.main()

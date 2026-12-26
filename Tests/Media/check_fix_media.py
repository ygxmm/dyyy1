#!/usr/bin/env python3
"""检查制作视频和评论图片的 Objective-C 源码合同，无需设备或编译。"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
source = (ROOT / 'Sources/Media/DYYYManager.m').read_text()


def method(name):
    body = source.split('+ (void)' + name + ':', 1)[1].split('\n}', 1)[0]
    return ' '.join(re.sub(r'//[^\n]*', '', body).split())


video = method('createVideoFromMedia')
comment = method('saveCommentImages')


class MediaContracts(unittest.TestCase):
    def test_local_cancel(self):
        self.assertNotIn('cancelAllDownloads', video)
        self.assertEqual(video.count('sessionWithConfiguration:'), 1)
        self.assertEqual(video.count('[session dataTaskWithURL:'), 4)
        self.assertIn('NSMutableDictionary *state = DYYYDownloadCreateState()', video)
        self.assertIn('if (!DYYYDownloadCancelState(state)) return; '
                      '[session invalidateAndCancel]; report(NO,', video)
        self.assertIn('[session finishTasksAndInvalidate]', video)

    def test_download_drain(self):
        for group, n in [('imageDownloadGroup', 1), ('livePhotoDownloadGroup', 2),
                         ('bgmDownloadGroup', 1)]:
            leave = f'dispatch_group_leave({group});'
            self.assertEqual(video.count(f'dispatch_group_enter({group})'), n)
            self.assertEqual(video.count(leave), 2 * n)
            self.assertEqual(video.count('if (!DYYYDownloadStateIsActive(state)) { '
                                         + leave + ' return; }'), n)
            self.assertIn(f'dispatch_group_notify({group}, dispatch_get_main_queue(), ^{{ '
                          'if (stopIfCancelled()) return;', video)

    def test_terminal_and_progress(self):
        job = video.split('dispatch_async(dispatch_get_main_queue()', 1)[1]
        self.assertEqual(job.count('completion('), 1)
        self.assertIn('if (DYYYDownloadTakeCallback(state) && completion) completion(', job)
        self.assertIn('if (!DYYYDownloadFinishState(state)) return; progressView.cancelBlock = nil; '
                      '[fileManager removeItemAtPath:mediaPath error:nil]; if (!active) return;', job)
        self.assertEqual(job.count('removeItemAtPath:mediaPath'), 1)
        self.assertRegex(job, r'NSString \*mediaPath = [^;]+UUIDString')
        self.assertIn('tempVideoPath = [outputPath.stringByDeletingLastPathComponent', method('composeVideo'))
        self.assertIn('dispatch_async(dispatch_get_main_queue(), ^{ '
                      'if (!DYYYDownloadStateIsActive(state)) return; completedSteps += advance;', job)
        self.assertEqual(job.count('completedSteps++'), 0)

    def test_photokit_gate(self):
        compose = method('composeVideo')
        self.assertGreater(compose.count('completion('), 0)
        self.assertEqual(compose.count('completion('),
                         compose.count('dispatch_async(dispatch_get_main_queue(), ^{ completion('))
        self.assertIn('completion:^(BOOL success, NSString *reason) { if (stopIfCancelled()) return; '
                      'if (!success) { finish(NO, reason ?: @"视频合成失败"); return; }', video)
        self.assertEqual(video.count('creationRequestForAsset'), 1)
        self.assertIn('performChanges:^{ DYYYDownloadPerformIfActive(state, ^{ requested = '
                      '[PHAssetChangeRequest creationRequestForAssetFromVideoAtFileURL:', video)
        self.assertIn('DYYYDownloadOnMain(^{ if (stopIfCancelled()) return; '
                      'if (saved && requested) { finish(YES,', video)

    def test_no_cancel_after_submission(self):
        self.assertIn('__block BOOL submitting = NO; progressView.cancelBlock = ^{ '
                      'if (submitting) return; if (!DYYYDownloadCancelState(state)) return;', video)
        self.assertIn('submitting = YES; progressView.userInteractionEnabled = NO; '
                      'progressView.cancelBlock = nil; __block BOOL requested = NO; '
                      '[[PHPhotoLibrary sharedPhotoLibrary] performChanges:', video)

    def test_comment_counts(self):
        self.assertIn('NSArray *imagesToSave = [imageModels copy];', comment)
        self.assertNotIn('currentIndex', comment)
        self.assertEqual(comment.count('imagesToSave ='), 1)
        self.assertIn('for (id imageModel in imagesToSave)', comment)
        self.assertIn('completion(0, 0, 0)', comment)
        self.assertIn('completion(0, 0, (NSInteger)imagesToSave.count)', comment)
        self.assertIn('selectedCount = (NSInteger)imagesToSave.count;', comment)
        self.assertIn('normalCount = imgSuccess; dispatch_group_leave(group)', comment)
        self.assertIn('livePhotoCount = lpSuccess; dispatch_group_leave(group)', comment)
        self.assertIn('dispatch_group_notify(group, dispatch_get_main_queue(), ^{ if (completion) { '
                      'NSInteger successCount = normalCount + livePhotoCount; '
                      'completion(successCount, livePhotoCount, selectedCount - successCount);', comment)


if __name__ == '__main__':
    unittest.main()

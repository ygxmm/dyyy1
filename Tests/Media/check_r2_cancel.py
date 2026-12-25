"""Offline source contracts plus an independent event model; not native tests."""
import os
from pathlib import Path
import re
import unittest

ROOT = Path(os.environ.get("DYYY_TEST_ROOT", Path(__file__).resolve().parents[2]))
MANAGER = (ROOT / "Sources/Media/DYYYManager.m").read_text(encoding="utf-8")
TOAST = (ROOT / "Sources/UI/DYYYToast.m").read_text(encoding="utf-8")


def section(source, start, end):
    body = source[source.index(start):]
    return body[:body.index(end, len(start))]


BATCH = section(MANAGER, "- (void)incrementCompletedAndUpdateProgressForBatch:", "- (void)setCompletionBlock:")
LIVE = section(
    MANAGER,
    "+ (void)downloadAllLivePhotosWithProgress:(NSArray<NSDictionary *> *)livePhotos albumDescription:(NSString *)albumDescription progress:(void (^)(NSInteger current, NSInteger total))progressBlock completion:(void (^)(NSInteger successCount, NSInteger totalCount))completion onCancellation:",
    "- (void)addMetadataToVideoWithLocalVars:",
)


class SourceContracts(unittest.TestCase):
    def test_terminal_view_disarms_before_animation_and_callbacks(self):
        dismiss = section(TOAST, "- (void)dismiss {", "- (void)handleTap:")
        tap = section(TOAST, "- (void)handleTap:", "- (UIView *)hitTest:")
        self.assertIn("[self disableCancelTap]", dismiss)
        self.assertLess(dismiss.index("disableCancelTap"), dismiss.index("showCancelAnimation"))
        self.assertIn("self.cancelBlock = nil", TOAST)
        self.assertIn("gesture.enabled = NO", TOAST)
        self.assertRegex(tap, r"if \(!cancel\) return;\s*\[self disableCancelTap\];\s*self\.isCancelled = YES")
        self.assertIn("[NSThread isMainThread]", dismiss)

    def test_ordinary_batch_detaches_before_ui_and_calls_clients_outside_lock(self):
        self.assertRegex(MANAGER, r"(?s)if \(imageURLs\.count == 0\).*?completion\(0, 0\)")
        self.assertIn("if (!self.batchTotalCountMap[batchID]) return", BATCH)
        self.assertIn("if (finished) progressView.cancelBlock = nil;", BATCH)
        end = BATCH.index("\n    }\n\n    if (finished)")
        locked, released = BATCH[:end], BATCH[end:]
        self.assertIn("@synchronized(self)", locked)
        self.assertIn("[self.progressViews removeObjectForKey:batchID]", locked)
        for token in ("[progressView setProgress:", "if (progressBlock) progressBlock",
                      "[progressView dismiss]", "if (completionBlock) completionBlock"):
            self.assertNotIn(token, locked)
            self.assertLess(released.index("cancelBlock = nil"), released.index(token))

    def test_live_batch_counts_only_committed_requests_and_reports_after_cancel(self):
        finish = section(LIVE, "void (^finish)", "progressView.cancelBlock = ^")
        transaction_start = LIVE.find("__block BOOL resourceAdded = NO;")
        if transaction_start >= 0:
            transaction = LIVE[transaction_start:LIVE.index("NSArray *filesToDelete", transaction_start)]
            self.assertIn("DYYYDownloadPerformIfActive(state", transaction)
            self.assertIn("resourceAdded = YES", transaction)
            self.assertRegex(transaction, r"if \(success && resourceAdded\)\s*\{\s*@synchronized \(state\) \{ successCount\+\+;")
        else:
            self.fail("live-photo save does not track whether PhotoKit committed a resource")
        self.assertIn("NSInteger savedCount = successCount;", finish)
        self.assertIn("if (!DYYYDownloadFinishState(state)) return;", finish)
        self.assertIn("if (completion) completion(savedCount, totalCount);", finish)
        self.assertLess(finish.index("cancelBlock = nil"), finish.index("[progressView dismiss]"))
        self.assertIn("finish(successCount, livePhotos.count);", LIVE)
        self.assertNotIn("completion(active ?", finish)
        self.assertIn("NSInteger successCount = normalCount + livePhotoCount", MANAGER)


class IndependentEventModel(unittest.TestCase):
    """Pure Python behavior model; these assertions do not execute Objective-C."""

    def test_cancel_keeps_prior_and_late_commits_and_ignores_duplicate_callbacks(self):
        resolved = set()
        saved = 0

        def settle(item, submitted, committed):
            nonlocal saved
            if item in resolved:
                return
            resolved.add(item)
            if submitted and committed:
                saved += 1

        settle("already-saved", True, True)
        cancelled = True
        settle("late-photo-library-reply", True, True)
        settle("cancelled-before-submit", False, False)
        settle("already-saved", True, True)  # duplicate callback
        self.assertTrue(cancelled)
        self.assertEqual(saved, 2)
        self.assertEqual(len(resolved), 3)

    def test_comment_summary_combines_normal_and_live_successes(self):
        normal_saved, normal_total = 2, 3
        live_saved, live_total = 1, 2
        selected = normal_total + live_total
        self.assertEqual(normal_saved + live_saved, 3)
        self.assertEqual(selected - normal_saved - live_saved, 2)


if __name__ == "__main__":
    unittest.main()

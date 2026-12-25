"""Static source contracts for R3 batch-local cancellation; no iOS runtime claim."""
import os
from pathlib import Path
import unittest

ROOT = Path(os.environ.get("DYYY_TEST_ROOT", Path(__file__).resolve().parents[2]))
MANAGER = (ROOT / "Sources/Media/DYYYManager.m").read_text(encoding="utf-8")


def section(source, start, end):
    try:
        start_index = source.index(start)
        end_index = source.index(end, start_index + len(start))
    except ValueError:
        return ""
    return source[start_index:end_index]


CANCEL_ONE = section(MANAGER, "- (void)cancelDownloadWithID:(NSString *)downloadID {", "+ (void)cancelAllDownloads")
CANCEL_ALL = section(MANAGER, "+ (void)cancelAllDownloads {", "+ (void)downloadAudioAndMergeVideo:")
IMAGES = section(MANAGER, "+ (void)downloadAllImagesWithProgress:(NSMutableArray *)imageURLs albumDescription:(NSString *)albumDescription progress:(void (^)(NSInteger current, NSInteger total))progressBlock completion:(void (^)(NSInteger successCount, NSInteger totalCount))completion onCancellation:", "- (void)setBatchInfo:")
LIVE = section(MANAGER, "+ (void)downloadAllLivePhotosWithProgress:(NSArray<NSDictionary *> *)livePhotos albumDescription:(NSString *)albumDescription progress:(void (^)(NSInteger current, NSInteger total))progressBlock completion:(void (^)(NSInteger successCount, NSInteger totalCount))completion onCancellation:", "- (void)addMetadataToVideoWithLocalVars:")
CHAIN = section(MANAGER, "+ (void)saveGalleryImages:(NSArray<NSString *> *)imageURLs livePhotos:(NSArray<NSDictionary *> *)livePhotos albumDescription:(NSString *)albumDescription {", "+ (void)batchDownloadResources:")
COMPLETE = section(MANAGER, "- (void)completeBatchDownload:(NSString *)downloadID success:(BOOL)success fileURL:(NSURL *)fileURL {", "- (void)URLSession:(NSURLSession *)session downloadTask:")
ASSET = section(MANAGER, "reportResult:(void (^)(BOOL success))reportResult {", "+ (NSURL *)temporaryImageURLByEmbeddingDescription:")


class BatchCancellationContracts(unittest.TestCase):
    def test_local_cancel_does_not_advance_global_epoch(self):
        self.assertNotIn("cancellationGeneration", CANCEL_ONE)
        self.assertIn("manager.cancellationGeneration++", CANCEL_ALL)
        self.assertIn("for (NSString *downloadID in manager.downloadStates.allKeys)", CANCEL_ALL)

    def test_image_batch_has_own_state_and_owned_children(self):
        self.assertIn("manager.downloadStates[batchID] = batchState", IMAGES)
        self.assertIn("[manager cancelDownloadWithID:batchID]", IMAGES)
        self.assertNotIn("[self cancelAllDownloads]", IMAGES)
        self.assertIn("manager.downloadOwnerMap[downloadID] = batchID", IMAGES)
        self.assertIn("!DYYYDownloadStateIsActive(batchState)", IMAGES)

    def test_live_batch_is_scoped_and_all_phases_use_same_owner(self):
        self.assertNotIn("scopedCancellation", MANAGER)
        self.assertIn("[manager cancelDownloadWithID:batchID]", LIVE)
        self.assertNotIn("cancelAllDownloads", LIVE)
        self.assertIn("manager.downloadOwnerMap[taskID] = batchID", LIVE)
        self.assertIn("if (onCancellation) state[@\"cancelCompletion\"]", LIVE)

    def test_serial_gallery_stops_locally_or_on_explicit_global_epoch(self):
        self.assertIn("__block BOOL batchCancelled = NO", CHAIN)
        self.assertGreaterEqual(CHAIN.count("batchCancelled || generation != [self downloadCancellationGeneration]"), 2)
        self.assertIn("onCancellation:^{ batchCancelled = YES; }", CHAIN)

    def test_photo_commit_survives_later_cancel_and_callbacks_are_once(self):
        self.assertIn("success && (isBatchDownload || DYYYDownloadStateIsActive(state))", MANAGER)
        self.assertIn("resourceAdded = YES", ASSET)
        self.assertIn('if (!request) return;', ASSET)
        self.assertLess(ASSET.index('if (!request) return;'), ASSET.index('resourceAdded = YES'))
        self.assertIn('retryAdded = [PHAssetChangeRequest creationRequestForAssetFromImage:image] != nil;', ASSET)
        self.assertIn("reportResult(retrySuccess && retryAdded)", ASSET)
        self.assertIn("reportResult(success && resourceAdded)", ASSET)
        self.assertIn("if (!state || !DYYYDownloadTakeCallback(state)) return;", COMPLETE)
        self.assertNotIn("success = success && DYYYDownloadStateIsActive(state)", COMPLETE)


if __name__ == "__main__":
    unittest.main(verbosity=2)

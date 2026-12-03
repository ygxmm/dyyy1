#!/usr/bin/env python3
"""Source-level regressions for DYYYManager media parsing and saving."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
SOURCE = (ROOT / "Sources/Media/DYYYManager.m").read_text(encoding="utf-8")


def section(start: str, end: str) -> str:
    begin = SOURCE.index(start)
    finish = SOURCE.index(end, begin + len(start))
    return SOURCE[begin:finish]


PARSER = section(
    "+ (void)parseAndDownloadVideoWithShareLink:(NSString *)shareLink apiKey:(NSString *)apiKey albumDescription:",
    "+ (void)saveGalleryImages:",
)
DOWNLOAD_PARSED = section(
    "+ (void)downloadParsedVideos:(NSArray *)videos images:(NSArray *)images albumDescription:(NSString *)albumDescription {",
    "+ (void)handleVideoData:(NSDictionary *)dataDict albumDescription:(NSString *)albumDescription {",
)
HANDLE = section(
    "+ (void)handleVideoData:(NSDictionary *)dataDict albumDescription:",
    "#define DYYYLogVideo",
)
PHOTO_ACCESS_HELPERS = (
    section(
        "static BOOL DYYYResolvePhotoLibraryAccessLevel(PHAccessLevel *accessLevel) {",
        "static NSString *DYYYAuthorProfileURL(AWEUserModel *author) {",
    )
    if "static BOOL DYYYResolvePhotoLibraryAccessLevel(PHAccessLevel *accessLevel) {" in SOURCE
    else ""
)
SAVE_MEDIA = section(
    "+ (void)saveMedia:(NSURL *)mediaURL mediaType:(MediaType)mediaType albumDescription:",
    "+ (void)createAssetAtURL:",
)
SAVE_LIVE_BATCH = section(
    "+ (void)downloadAllLivePhotosWithProgress:(NSArray<NSDictionary *> *)livePhotos albumDescription:(NSString *)albumDescription scopedCancellation:(BOOL)scopedCancellation progress:(void (^)(NSInteger current, NSInteger total))progressBlock completion:(void (^)(NSInteger successCount, NSInteger totalCount))completion {",
    "// 第一阶段：批量下载所有图片",
)
SAVE_COMMENTS = section(
    "+ (void)saveCommentImages:(NSArray *)imageModels",
    "+ (void)downloadAllLivePhotos:(NSArray<NSDictionary *> *)livePhotos",
)


class DYYYManagerRepairRegressionTests(unittest.TestCase):
    def test_response_root_and_data_must_be_dictionaries(self):
        self.assertRegex(PARSER, r"id\s+jsonObject\s*=")
        self.assertRegex(PARSER, r"jsonObject\s+isKindOfClass:\[NSDictionary class\]")
        self.assertRegex(PARSER, r"id\s+dataValue\s*=\s*json\[@\"data\"\]")
        self.assertRegex(PARSER, r"dataValue\s+isKindOfClass:\[NSDictionary class\]")

    def test_untrusted_scalar_urls_are_checked_and_fallbacks_remain_ordered(self):
        self.assertRegex(SOURCE, r"static NSString \*DYYYMediaNonEmptyString\(id value\)")
        helper = section("static NSString *DYYYMediaNonEmptyString", "@interface DYYYManager")
        self.assertRegex(helper, r"isKindOfClass:\[NSString class\]")
        for first, fallback in (("cover", "pics"), ("music", "music_url"), ("url", "video"), ("video", "video_url")):
            first_at = HANDLE.index(f"DYYYMediaNonEmptyString(dataDict[@\"{first}\"])")
            fallback_at = HANDLE.index(f"DYYYMediaNonEmptyString(dataDict[@\"{fallback}\"])")
            self.assertLess(first_at, fallback_at, f"fallback order {first} -> {fallback} changed")
        self.assertIn('DYYYMediaNonEmptyString(videoDict[@"url"])', HANDLE)
        self.assertIn('DYYYMediaNonEmptyString(videoDict[@"level"])', HANDLE)
        self.assertIn("DYYYMediaNonEmptyString(rowImages[i])", HANDLE)
        self.assertIn("DYYYMediaNonEmptyString(liveCandidate)", HANDLE)
        self.assertNotRegex(HANDLE, r"\[dataDict\[@\"(?:cover|pics|music|music_url|url|video|video_url)\"\]\s*length\]")
        self.assertRegex(DOWNLOAD_PARSED, r"id candidate = .*value\[@\"url\"\]")
        self.assertIn("DYYYMediaNonEmptyString(candidate)", DOWNLOAD_PARSED)
        self.assertIn("DYYYAppendValidMediaStrings(validImages, images)", DOWNLOAD_PARSED)
        self.assertIn("DYYYAppendValidMediaStrings(allImages, imgArray)", HANDLE)

    def test_photo_save_uses_declared_access_level_and_correct_statuses(self):
        self.assertIn('objectForInfoDictionaryKey:@"NSPhotoLibraryAddUsageDescription"', PHOTO_ACCESS_HELPERS)
        self.assertIn('objectForInfoDictionaryKey:@"NSPhotoLibraryUsageDescription"', PHOTO_ACCESS_HELPERS)
        self.assertIn("*accessLevel = PHAccessLevelAddOnly", PHOTO_ACCESS_HELPERS)
        self.assertIn("*accessLevel = PHAccessLevelReadWrite", PHOTO_ACCESS_HELPERS)
        self.assertIn("DYYYResolvePhotoLibraryAccessLevel(&accessLevel)", SAVE_MEDIA)
        self.assertIn("DYYYPhotoLibraryCanAddAssets(accessLevel, status)", SAVE_MEDIA)
        self.assertIn("requestAuthorizationForAccessLevel:accessLevel", SAVE_MEDIA)
        self.assertIn("accessLevel == PHAccessLevelReadWrite && status == PHAuthorizationStatusLimited", PHOTO_ACCESS_HELPERS)
        self.assertIn("status == PHAuthorizationStatusAuthorized", PHOTO_ACCESS_HELPERS)
        rejection = SAVE_MEDIA.index("if (!DYYYDownloadStateIsActive(state) || !canAddAssets)")
        accepted = PHOTO_ACCESS_HELPERS.index("status == PHAuthorizationStatusLimited")
        access_gate = SAVE_MEDIA.index("DYYYPhotoLibraryCanAddAssets(accessLevel, status)")
        rejected_cleanup = SAVE_MEDIA.index("removeItemAtURL:mediaURL", rejection)
        self.assertLess(accepted, rejection)
        self.assertLess(access_gate, rejection)
        self.assertLess(rejection, rejected_cleanup)
        self.assertIn("TARGET = iphone:clang:latest:14.0", (ROOT / "Makefile").read_text(encoding="utf-8"))

    def test_batch_live_photo_uses_same_addonly_and_limited_access_policy(self):
        self.assertRegex(SOURCE, r"static BOOL DYYYResolvePhotoLibraryAccessLevel")
        self.assertRegex(SOURCE, r"static BOOL DYYYPhotoLibraryCanAddAssets")
        helper = section("static BOOL DYYYResolvePhotoLibraryAccessLevel", "static BOOL DYYYPhotoLibraryCanAddAssets")
        status_helper = section("static BOOL DYYYPhotoLibraryCanAddAssets", "static NSString *DYYYAuthorProfileURL")
        self.assertIn("PHAccessLevelAddOnly", helper)
        self.assertIn("PHAccessLevelReadWrite", helper)
        self.assertIn("PHAuthorizationStatusAuthorized", status_helper)
        self.assertIn("PHAuthorizationStatusLimited", status_helper)
        self.assertIn("DYYYPhotoLibraryCanAddAssets(accessLevel, status)", SAVE_MEDIA)
        self.assertIn("DYYYPhotoLibraryCanAddAssets(accessLevel, status)", SAVE_LIVE_BATCH)
        self.assertIn("requestAuthorizationForAccessLevel:accessLevel", SAVE_MEDIA)
        self.assertIn("requestAuthorizationForAccessLevel:accessLevel", SAVE_LIVE_BATCH)
        self.assertNotIn("requestAuthorization:^(PHAuthorizationStatus status)", SAVE_LIVE_BATCH)
        self.assertIn("DYYYResolvePhotoLibraryAccessLevel(&accessLevel)", SOURCE)
        self.assertNotRegex(SOURCE, r"PHPhotoLibrary requestAuthorization:\\^\\(PHAuthorizationStatus status\\)")
        self.assertNotIn("[PHPhotoLibrary requestAuthorization:", SOURCE)
        self.assertIn("DYYYPhotoLibraryCanAddAssets(accessLevel, status)", SOURCE)
        self.assertIn("removeItemAtPath:livePhotoPath", SAVE_LIVE_BATCH)

    def test_only_minus_one_selects_all_comment_images(self):
        self.assertIn("currentIndex == -1", SAVE_COMMENTS)
        self.assertRegex(SAVE_COMMENTS, r"currentIndex\s*<\s*-1[^\n]*\|\|[^\n]*currentIndex\s*>=")
        self.assertRegex(SAVE_COMMENTS, r"completion\(0,\s*0,\s*1\)")
        self.assertIn("? imageModels : @[imageModels[currentIndex]]", SAVE_COMMENTS)

    def test_img_alias_joins_deduplicated_static_images_without_shifting_live_pairs(self):
        self.assertRegex(HANDLE, r"for\s*\([^)]*rowImages\.count[^)]*\)")
        self.assertRegex(HANDLE, r"liveURLString\s*=\s*DYYYMediaNonEmptyString\(liveCandidate\)")
        self.assertRegex(HANDLE, r"for\s*\(id candidate in rowImgArray\)")
        self.assertIn("![staticImages containsObject:imageURLString]", HANDLE)
        self.assertIn("![staticImages containsObject:imgURLString]", HANDLE)
        self.assertIn("livePhotoImageURLs containsObject:imgURLString", HANDLE)
        self.assertIn('imageURLString, @"videoURL" : liveURLString', HANDLE)


if __name__ == "__main__":
    unittest.main(verbosity=2)

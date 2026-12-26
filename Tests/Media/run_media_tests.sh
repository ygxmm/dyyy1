#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
FEATURES="$ROOT/Sources/Features"
TESTS="$ROOT/Tests/Media"
BUILD_DIR="$(mktemp -d "${TMPDIR:-/tmp}/dyyy-media-tests.XXXXXX")"
trap 'rm -rf "$BUILD_DIR"' EXIT

for file in \
  "$TESTS/DYYYLikeMediaTests.m" \
  "$TESTS/DYYYMediaSourceSelectionTests.m" \
  "$TESTS/DYYYVideoQualityPolicyTests.m" \
  "$TESTS/DYYYSettingsBackupValidationTests.m" \
  "$TESTS/DYYYABConfigValidationTests.m" \
  "$TESTS/DYYYDownloadLifecycleTests.m" \
  "$TESTS/DYYYHDRMetadataTests.m" \
  "$TESTS/DYYYAvatarSurroundingPolicyTests.m" \
  "$TESTS/DYYYFullscreenGeometryTests.m" \
  "$TESTS/DYYYNowPlayingPolicyTests.m" \
  "$TESTS/check_fullscreen_frame_stability.py" \
  "$TESTS/check_comment_media_paging.py" \
  "$TESTS/check_r2_cancel.py" \
  "$TESTS/check_r2_icons.py" \
  "$TESTS/check_r2_order.py" \
  "$TESTS/check_r2_log_format.py" \
  "$TESTS/check_r3_composition.py" \
  "$ROOT/Sources/Media/DYYYCompositionLifecycle.h" \
  "$ROOT/Sources/Features/DYYYFullscreenGeometry.h" \
  "$ROOT/Sources/Features/DYYYFullscreenGeometry.m" \
  "$FEATURES/DYYYNowPlayingPrivacy.h" \
  "$FEATURES/DYYYNowPlayingPrivacy.m" \
  "$FEATURES/DYYYNowPlayingPolicy.h" \
  "$FEATURES/DYYYNowPlayingPolicy.m" \
  "$ROOT/Sources/Media/DYYYVideoQualityPolicy.h" \
  "$ROOT/Sources/Media/DYYYVideoQualityPolicy.m" \
  "$ROOT/Sources/Core/DYYYABConfigValidation.m" \
  "$ROOT/Sources/Settings/DYYYSettingsBackupValidation.m" \
  "$FEATURES/DYYYAvatarSurroundingPolicy.h" \
  "$ROOT/Sources/Media/DYYYMediaSourceSelection.h" \
  "$ROOT/Sources/Media/DYYYMediaSourceSelection.m" \
  "$FEATURES/DYYYLikeLivePhotoBuilder.h" \
  "$FEATURES/DYYYLikeLivePhotoBuilder.m" \
  "$FEATURES/DYYYLikeAnimatedImage.h" \
  "$FEATURES/DYYYLikeAnimatedImage.m" \
  "$ROOT/Sources/Media/DYYYAlbumImageDescription.h" \
  "$ROOT/Sources/Media/DYYYAlbumImageDescription.m"; do
  if [[ ! -f "$file" ]]; then
    echo "FAIL missing required media test/helper file: $file" >&2
    exit 2
  fi
done

python3 "$TESTS/check_video_quality_integration.py"
python3 "$TESTS/check_maintenance_integration.py"
python3 "$TESTS/check_story_layout_integration.py"
python3 "$TESTS/check_fullscreen_frame_stability.py"
python3 "$TESTS/check_comment_media_paging.py"
python3 "$TESTS/check_view_lifecycle_integration.py"
python3 -B "$TESTS/check_schedule_single_writer.py"
python3 -B "$TESTS/check_comment_header_registration.py"
python3 -B "$TESTS/check_comment_exact_time_regex_cache.py"
python3 -B "$TESTS/check_comment_panel_glass.py"
python3 -B "$TESTS/check_comment_metadata_glass.py"
python3 -B "$TESTS/check_comment_reply_glass.py"
python3 -B "$TESTS/check_comment_save_scope.py"
python3 -B "$TESTS/check_swift_ivar_type.py"
python3 -B "$TESTS/check_ab_remote_source.py"
python3 -B "$TESTS/check_clear_efficiency.py"
python3 -B "$TESTS/check_feed_performance.py"
python3 -B "$TESTS/check_media_host_owner.py"
python3 -B "$TESTS/check_detail_ui_owners.py"
python3 "$TESTS/check_fix_ui.py"
python3 "$TESTS/check_fix_icons.py"
python3 "$TESTS/check_fix_chrome.py"
python3 "$TESTS/check_fix_media.py"
python3 "$TESTS/check_r2_cancel.py"
python3 "$TESTS/check_r2_icons.py"
python3 "$TESTS/check_r2_order.py"
python3 "$TESTS/check_r2_log_format.py"
python3 "$TESTS/check_r3_batch.py"
python3 "$TESTS/check_r3_composition.py"

if ! command -v xcrun >/dev/null 2>&1; then
  echo "FAIL xcrun is required; run this test on macOS (e.g. GitHub Actions macos-latest)." >&2
  exit 2
fi

set -x
xcrun --sdk macosx clang \
  -fobjc-arc -fblocks -O1 -g \
  -I"$FEATURES" \
  -I"$ROOT/Sources/Core" \
  -I"$ROOT/Sources/Media" \
  -I"$ROOT/Sources/Settings" \
  "$TESTS/DYYYLikeMediaTests.m" \
  "$TESTS/DYYYMediaSourceSelectionTests.m" \
  "$TESTS/DYYYVideoQualityPolicyTests.m" \
  "$TESTS/DYYYSettingsBackupValidationTests.m" \
  "$TESTS/DYYYABConfigValidationTests.m" \
  "$TESTS/DYYYDownloadLifecycleTests.m" \
  "$TESTS/DYYYHDRMetadataTests.m" \
  "$TESTS/DYYYAvatarSurroundingPolicyTests.m" \
  "$TESTS/DYYYFullscreenGeometryTests.m" \
  "$FEATURES/DYYYFullscreenGeometry.m" \
  "$TESTS/DYYYNowPlayingPolicyTests.m" \
  "$FEATURES/DYYYNowPlayingPolicy.m" \
  "$ROOT/Sources/Media/DYYYVideoQualityPolicy.m" \
  "$ROOT/Sources/Core/DYYYABConfigValidation.m" \
  "$ROOT/Sources/Settings/DYYYSettingsBackupValidation.m" \
  "$ROOT/Sources/Media/DYYYMediaSourceSelection.m" \
  "$FEATURES/DYYYLikeLivePhotoBuilder.m" \
  "$FEATURES/DYYYLikeAnimatedImage.m" \
  "$ROOT/Sources/Media/DYYYAlbumImageDescription.m" \
  -framework Foundation \
  -framework AVFoundation \
  -framework CoreMedia \
  -framework CoreVideo \
  -framework CoreGraphics \
  -framework ImageIO \
  -framework AudioToolbox \
  -o "$BUILD_DIR/DYYYLikeMediaTests"
set +x
"$BUILD_DIR/DYYYLikeMediaTests"

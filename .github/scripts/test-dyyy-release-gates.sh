#!/usr/bin/env bash
set -euo pipefail

repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
failures=0

require_pattern() {
  local file=$1 pattern=$2 description=$3
  if ! rg -q -- "$pattern" "$repo_root/$file"; then
    printf 'FAIL: %s (%s)\n' "$description" "$file" >&2
    failures=$((failures + 1))
  fi
}

reject_pattern() {
  local file=$1 pattern=$2 description=$3
  if rg -q -- "$pattern" "$repo_root/$file"; then
    printf 'FAIL: %s (%s)\n' "$description" "$file" >&2
    failures=$((failures + 1))
  fi
}

workflow=.github/workflows/build.yml
require_pattern "$workflow" 'actions/checkout@[0-9a-f]{40}' 'checkout action must be pinned to a commit'
require_pattern "$workflow" 'fetch-depth:[[:space:]]*0' 'release tests require complete Git history'
require_pattern "$workflow" 'bash Tests/Media/run_media_tests\.sh' 'media regression runner must run in CI'
require_pattern "$workflow" 'python3 -B Tests/Media/check_dyyy_xm_repair_regressions\.py' 'DYYY.xm repair regressions must run in CI'
require_pattern "$workflow" 'python3 -B Tests/Media/check_dyyy_ab_repair_regressions\.py' 'AB repair regressions must run in CI'
require_pattern "$workflow" 'python3 -B Tests/Media/check_dyyy_manager_repair_regressions\.py' 'media manager repair regressions must run in CI'
require_pattern "$workflow" 'python3 -B Tests/Media/check_dyyy_settings_schema_regressions\.py' 'backup schema regressions must run in CI'
require_pattern "$workflow" 'python3 -B Tests/Media/check_dyyy_hook_lifecycle_regressions\.py' 'hook lifecycle regressions must run in CI'
require_pattern "$workflow" 'bash \.github/scripts/test-release-notes\.sh' 'release-note regression suite must run in CI'
require_pattern "$workflow" 'bash \.github/scripts/test-dyyy-release-gates\.sh' 'packaging gate self-tests must run in CI'
require_pattern "$workflow" 'bash \.github/scripts/verify-toolchain\.sh' 'toolchain must be verified in CI'
require_pattern "$workflow" 'bash \.github/scripts/verify-deb-artifact\.sh' 'DEB metadata and payload must be verified in CI'
require_pattern "$workflow" 'actions/upload-artifact@[0-9a-f]{40}' 'artifact action must be pinned to a commit'
require_pattern "$workflow" 'if-no-files-found:[[:space:]]*error' 'missing DEB artifact must fail upload'
require_pattern "$workflow" 'THEOS_COMMIT:[[:space:]]*"?[0-9a-f]{40}' 'Theos must use a pinned upstream commit'
require_pattern "$workflow" 'THEOS_SDKS_COMMIT:[[:space:]]*"?[0-9a-f]{40}' 'Theos SDKs must use a pinned upstream commit'
require_pattern "$workflow" 'EXPECTED_LDID_VERSION:[[:space:]]*"?2\.1\.5_2"?$' 'ldid package version and Homebrew revision must be explicit'
require_pattern "$workflow" 'EXPECTED_DPKG_VERSION:[[:space:]]*"?1\.23\.12' 'dpkg version lock must be explicit'
require_pattern "$workflow" 'EXPECTED_MAKE_VERSION:[[:space:]]*"?4\.4\.1' 'GNU make version lock must be explicit'
require_pattern "$workflow" 'EXPECTED_RIPGREP_VERSION:[[:space:]]*"?16\.0\.0' 'ripgrep version lock must be explicit'
require_pattern "$workflow" 'macos-15' 'runner image must avoid floating macos-latest'

require_pattern .github/scripts/extract-release-dylib.sh 'command -v lipo' 'release extraction must fail when lipo is unavailable'
require_pattern .github/scripts/extract-release-dylib.sh 'lipo "\$\{dylib_paths\[0\]\}" -verify_arch "\$required_arch"' 'release architecture verification must pass the input file before architecture flags'
require_pattern .github/scripts/extract-release-dylib.sh 'arm64e' 'release extraction must require arm64e'
require_pattern .github/scripts/extract-release-dylib.sh 'arm64' 'release extraction must require arm64'
reject_pattern .github/scripts/extract-release-dylib.sh 'if command -v lipo' 'architecture validation must not be silently skipped'

require_pattern .github/scripts/verify-toolchain.sh 'brew list --versions' 'installed Homebrew versions must be checked'
require_pattern .github/scripts/verify-toolchain.sh 'xcodebuild -version' 'Xcode version must be checked'
require_pattern .github/scripts/verify-toolchain.sh 'make --version' 'actual GNU make binary must be checked'
require_pattern .github/scripts/verify-toolchain.sh 'dpkg-deb --version' 'actual dpkg-deb binary must be checked'
require_pattern .github/scripts/verify-toolchain.sh 'rg --version' 'actual ripgrep binary must be checked'
require_pattern .github/scripts/verify-toolchain.sh 'git -C .* rev-parse HEAD' 'checked-out Theos commit must be verified'

require_pattern .github/scripts/verify-deb-artifact.sh 'packages/\*\.deb' 'DEB validator must enumerate package artifacts'
require_pattern .github/scripts/verify-deb-artifact.sh '!= 1' 'DEB validator must reject missing or duplicate packages'
require_pattern .github/scripts/verify-deb-artifact.sh 'dpkg-deb -f' 'DEB validator must inspect package metadata'
require_pattern .github/scripts/verify-deb-artifact.sh 'iphoneos-arm|iphoneos-arm64' 'DEB validator must accept Theos package architecture identifiers'
require_pattern .github/scripts/verify-deb-artifact.sh 'firmware' 'DEB validator must enforce firmware metadata'
require_pattern .github/scripts/verify-deb-artifact.sh '14\.0' 'DEB validator must enforce iOS 14 minimum'
require_pattern .github/scripts/verify-deb-artifact.sh 'command -v lipo' 'DEB validator must fail if lipo is missing'
require_pattern .github/scripts/verify-deb-artifact.sh 'rg --files' 'DEB validator must locate the packaged dylib'
require_pattern .github/scripts/verify-deb-artifact.sh 'lipo "\$\{dylib_paths\[0\]\}" -verify_arch "\$arch"' 'DEB architecture verification must pass the input file before architecture flags'
require_pattern control 'firmware \(>= 14\.0\)' 'package minimum firmware must match deployment target'
require_pattern Makefile '^TARGET = iphone:clang:latest:14\.0$' 'test contract expects iOS 14 deployment target'

fixture_dir=$(mktemp -d "${TMPDIR:-/tmp}/dyyy-release-gates.XXXXXX")
trap 'rm -rf "$fixture_dir"' EXIT
mkdir -p "$fixture_dir/empty/packages" "$fixture_dir/duplicate/packages"
fixture_output="$fixture_dir/output.log"
if (cd "$fixture_dir/empty" && bash "$repo_root/.github/scripts/verify-deb-artifact.sh") >"$fixture_output" 2>&1; then
  printf 'FAIL: absent DEB fixture unexpectedly passed\n' >&2
  failures=$((failures + 1))
elif ! rg -q 'found 0' "$fixture_output"; then
  printf 'FAIL: absent DEB fixture failed for the wrong reason\n' >&2
  failures=$((failures + 1))
fi
: > "$fixture_dir/duplicate/packages/first.deb"
: > "$fixture_dir/duplicate/packages/second.deb"
if (cd "$fixture_dir/duplicate" && bash "$repo_root/.github/scripts/verify-deb-artifact.sh") >"$fixture_output" 2>&1; then
  printf 'FAIL: duplicate DEB fixture unexpectedly passed\n' >&2
  failures=$((failures + 1))
elif ! rg -q 'found 2' "$fixture_output"; then
  printf 'FAIL: duplicate DEB fixture failed for the wrong reason\n' >&2
  failures=$((failures + 1))
fi

if (( failures != 0 )); then
  printf 'DYYY release gate regression checks failed: %d issue(s)\n' "$failures" >&2
  exit 1
fi
printf 'DYYY release gate regression checks passed\n'

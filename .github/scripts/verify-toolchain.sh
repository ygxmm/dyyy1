#!/usr/bin/env bash
set -euo pipefail

: "${THEOS:?THEOS must identify the checked-out Theos tree}"
: "${THEOS_COMMIT:?THEOS_COMMIT must be pinned}"
: "${THEOS_SDKS_COMMIT:?THEOS_SDKS_COMMIT must be pinned}"
: "${THEOS_SDKS_SOURCE:?THEOS_SDKS_SOURCE must identify the pinned SDK archive tree}"
: "${EXPECTED_XCODE_VERSION:?EXPECTED_XCODE_VERSION must be pinned}"
: "${EXPECTED_XCODE_BUILD:?EXPECTED_XCODE_BUILD must be pinned}"
: "${EXPECTED_MACOS_SDK_VERSION:?EXPECTED_MACOS_SDK_VERSION must be pinned}"
: "${EXPECTED_IPHONEOS_SDK_VERSION:?EXPECTED_IPHONEOS_SDK_VERSION must be pinned}"
: "${EXPECTED_LDID_VERSION:?EXPECTED_LDID_VERSION must be pinned}"
: "${EXPECTED_DPKG_VERSION:?EXPECTED_DPKG_VERSION must be pinned}"
: "${EXPECTED_MAKE_VERSION:?EXPECTED_MAKE_VERSION must be pinned}"
: "${EXPECTED_RIPGREP_VERSION:?EXPECTED_RIPGREP_VERSION must be pinned}"

fail() {
  printf 'Toolchain verification failed: %s\n' "$*" >&2
  exit 1
}

require_formula_version() {
  local formula=$1 expected=$2 actual name version
  actual=$(brew list --versions "$formula") || fail "Homebrew formula $formula is not installed"
  read -r name version <<< "$actual"
  if [[ "$name" != "$formula" || "$version" != "$expected" || "$actual" != "$formula $expected" ]]; then
    fail "$formula expected $expected, installed: ${actual:-<none>}"
  fi
  printf '%s\n' "$actual"
}

actual_theos_commit=$(git -C "$THEOS" rev-parse HEAD) || fail 'cannot read Theos revision'
[[ "$actual_theos_commit" == "$THEOS_COMMIT" ]] || fail "Theos expected $THEOS_COMMIT, checked out $actual_theos_commit"
[[ -d "$THEOS_SDKS_SOURCE/iPhoneOS15.6.sdk" ]] || fail "pinned SDK source is missing iPhoneOS15.6.sdk ($THEOS_SDKS_COMMIT)"
[[ -d "$THEOS/sdks/iPhoneOS15.6.sdk" ]] || fail 'iPhoneOS15.6.sdk was not installed into Theos'

actual_xcode=$(xcodebuild -version) || fail 'xcodebuild is unavailable'
expected_xcode=$(printf 'Xcode %s\nBuild version %s' "$EXPECTED_XCODE_VERSION" "$EXPECTED_XCODE_BUILD")
[[ "$actual_xcode" == "$expected_xcode" ]] || fail "expected Xcode $EXPECTED_XCODE_VERSION build $EXPECTED_XCODE_BUILD; got: $actual_xcode"
actual_macos_sdk=$(xcrun --sdk macosx --show-sdk-version) || fail 'cannot read macOS SDK version'
[[ "$actual_macos_sdk" == "$EXPECTED_MACOS_SDK_VERSION" ]] || fail "expected macOS SDK $EXPECTED_MACOS_SDK_VERSION, got $actual_macos_sdk"
actual_iphoneos_sdk=$(xcrun --sdk iphoneos --show-sdk-version) || fail 'cannot read iPhoneOS SDK version'
[[ "$actual_iphoneos_sdk" == "$EXPECTED_IPHONEOS_SDK_VERSION" ]] || fail "expected iPhoneOS SDK $EXPECTED_IPHONEOS_SDK_VERSION, got $actual_iphoneos_sdk"

require_formula_version ldid "$EXPECTED_LDID_VERSION"
require_formula_version dpkg "$EXPECTED_DPKG_VERSION"
require_formula_version make "$EXPECTED_MAKE_VERSION"
require_formula_version ripgrep "$EXPECTED_RIPGREP_VERSION"

case "$(make --version)" in
  "GNU Make $EXPECTED_MAKE_VERSION"*) ;;
  *) fail "make binary does not report GNU Make $EXPECTED_MAKE_VERSION" ;;
esac
case "$(dpkg-deb --version)" in
  *"version $EXPECTED_DPKG_VERSION"*) ;;
  *) fail "dpkg-deb binary does not report version $EXPECTED_DPKG_VERSION" ;;
esac
case "$(rg --version)" in
  "ripgrep $EXPECTED_RIPGREP_VERSION"*) ;;
  *) fail "rg binary does not report ripgrep $EXPECTED_RIPGREP_VERSION" ;;
esac

printf 'Theos commit: %s\n' "$actual_theos_commit"
printf 'Theos SDKs commit: %s\n' "$THEOS_SDKS_COMMIT"
printf '%s\n' "$actual_xcode"
printf 'macOS SDK: %s; iPhoneOS SDK: %s\n' "$actual_macos_sdk" "$actual_iphoneos_sdk"
printf 'Homebrew version:\n'
brew --version
clang_path=$(xcrun --find clang)
printf 'Apple clang path: %s\n' "$clang_path"
"$clang_path" --version
printf 'Pinned toolchain verification passed.\n'

#!/usr/bin/env bash
set -euo pipefail
shopt -s nullglob

package_glob='packages/*.deb'
deb_files=(packages/*.deb)
if (( ${#deb_files[@]} != 1 )); then
  printf 'Expected exactly one DEB matching %s; found %d\n' "$package_glob" "${#deb_files[@]}" >&2
  printf '  %s\n' "${deb_files[@]}" >&2
  exit 1
fi

deb=${deb_files[0]}
package=$(dpkg-deb -f "$deb" Package)
version=$(dpkg-deb -f "$deb" Version)
architecture=$(dpkg-deb -f "$deb" Architecture)
depends=$(dpkg-deb -f "$deb" Depends)

[[ "$package" == 'com.huami.dyyy' ]] || { printf 'Unexpected package name: %s\n' "$package" >&2; exit 1; }
[[ -n "$version" ]] || { printf 'DEB has no Version field: %s\n' "$deb" >&2; exit 1; }
case "$architecture" in
  iphoneos-arm|iphoneos-arm64) ;;
  *) printf 'Unexpected DEB architecture: %s\n' "$architecture" >&2; exit 1 ;;
esac

firmware_prefix='firmware (>= '
if [[ "$depends" != *"$firmware_prefix"* ]]; then
  printf 'DEB Depends field must require firmware >= 14.0: %s\n' "$depends" >&2
  exit 1
fi
firmware_version=${depends#*"$firmware_prefix"}
firmware_version=${firmware_version%%)*}
if ! dpkg --compare-versions "$firmware_version" ge 14.0; then
  printf 'DEB firmware minimum is below 14.0: %s\n' "$firmware_version" >&2
  exit 1
fi

if ! command -v lipo >/dev/null 2>&1; then
  printf 'lipo is required to verify the packaged DYYY.dylib architectures\n' >&2
  exit 1
fi
if ! command -v rg >/dev/null 2>&1; then
  printf 'ripgrep (rg) is required to locate the packaged DYYY.dylib\n' >&2
  exit 1
fi

verify_dir=$(mktemp -d "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/dyyy-deb-verify.XXXXXX")
trap 'rm -rf "$verify_dir"' EXIT
dpkg-deb --extract "$deb" "$verify_dir/data"

dylib_paths=()
while IFS= read -r dylib_path; do
  dylib_paths+=("$dylib_path")
done < <(rg --files --hidden --no-ignore -g 'DYYY.dylib' "$verify_dir/data")
if (( ${#dylib_paths[@]} != 1 )); then
  printf 'Expected exactly one packaged DYYY.dylib; found %d\n' "${#dylib_paths[@]}" >&2
  printf '  %s\n' "${dylib_paths[@]}" >&2
  exit 1
fi

for arch in arm64 arm64e; do
  if ! lipo -verify_arch "$arch" "${dylib_paths[0]}"; then
    printf 'Packaged dylib is missing required architecture: %s\n' "$arch" >&2
    exit 1
  fi
done

printf 'Verified DEB: %s (%s; %s; firmware >= %s)\n' "$deb" "$package" "$version" "$firmware_version"
printf 'Verified dylib slices: arm64 arm64e\n'

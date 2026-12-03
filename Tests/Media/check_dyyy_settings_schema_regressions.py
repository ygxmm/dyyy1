#!/usr/bin/env python3
"""Regression checks for known setting types and restore preflight ordering.

This is a source-level test because the host has no Apple Foundation/Xcode SDK.
It also reproduces the pre-repair generic-plist acceptance path from the pinned baseline.
"""
from __future__ import annotations

import math
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VALIDATION = ROOT / "Sources/Settings/DYYYSettingsBackupValidation.m"
HELPER = ROOT / "Sources/Settings/DYYYSettingsHelper.m"
UI_SETTINGS = ROOT / "DYYYSettings.xm"
VALIDATION_REL = "Sources/Settings/DYYYSettingsBackupValidation.m"
BASELINE_COMMIT = "7a08ee97bb8a7cfd88faed811f6330dd6a40efa3"


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print(f"PASS settings schema: {message}")


def function_body(source: str, signature: str, next_marker: str) -> str:
    start = source.index(signature)
    end = source.index(next_marker, start)
    return source[start:end]


def plist_value_is_valid(value: object) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return True
    if isinstance(value, bool):
        return True
    if isinstance(value, (int, float)):
        return math.isfinite(float(value))
    if isinstance(value, list):
        return all(plist_value_is_valid(item) for item in value)
    if isinstance(value, dict):
        return all(isinstance(k, str) and plist_value_is_valid(v) for k, v in value.items())
    return False


def baseline_source() -> str:
    return subprocess.check_output(
        ["git", "show", f"{BASELINE_COMMIT}:{VALIDATION_REL}"], cwd=ROOT, text=True
    )


def string_schema_accepts(key: str, value: object, schema: set[str], numeric_schema: set[str]) -> bool:
    if key in schema:
        return isinstance(value, str)
    if key in numeric_schema:
        return isinstance(value, str) or (
            isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))
        )
    return plist_value_is_valid(value)


def main() -> None:
    current = VALIDATION.read_text(encoding="utf-8")
    helper = HELPER.read_text(encoding="utf-8")
    old = baseline_source()
    old_known = function_body(
        old, "static BOOL DYYYBackupValidateKnownValue(",
        "DYYYValidatedSettingsBackup *DYYYValidateSettingsBackupData(",
    )
    old_generic = function_body(
        old, "static BOOL DYYYBackupValidateValue(",
        "static BOOL DYYYBackupValidateIcon(",
    )
    check("isKindOfClass:NSNumber.class" in old_generic
          and "isKindOfClass:NSArray.class" in old_generic
          and "isKindOfClass:NSDictionary.class" in old_generic
          and "NSPropertyListSerialization propertyList:settings isValidForFormat:" in old,
          "baseline generic validation admits plist scalars and containers")

    string_keys = {
        "DYYYCommentContent", "DYYYFriendsTitle", "DYYYGeonamesUsername", "DYYYIndexTitle",
        "DYYYInterfaceDownload", "DYYYMsgTitle", "DYYYRemoteConfigURL", "DYYYSelfTitle",
        "DYYYVideoBGColor", "DYYYDanmuColor", "DYYYLabelColor", "DYYYProgressLabelColor",
        "DYYYSpeedSettings", "DYYYHidePanelItems", "DYYYScheduleStyle",
    }
    numeric_keys = {
        "DYYYAvatarViewTransparency", "DYYYCommentBlurTransparent", "DYYYElementScale",
        "DYYYFilterLowLikes", "DYYYFilterTimeLimit", "DYYYNearbyFilterTimeLimit",
        "DYYYGlobalTransparency", "DYYYIPLabelVerticalOffset", "DYYYNotificationCornerRadius",
        "DYYYSheetBlurTransparent", "DYYYTabBarHeight", "DYYYTimelineVerticalPosition",
        "DYYYTopBarTransparent", "DYYYEnableFloatClearButtonSize", "DYYYAutoHideSpeedButtonTime",
        "DYYYSpeedButtonSize", "DYYYNicknameScale", "DYYYDescriptionScale", "DYYYIPLabelScale",
        "DYYYNicknameVerticalOffset", "DYYYDescriptionVerticalOffset",
    }
    inline = function_body(
        UI_SETTINGS.read_text(encoding="utf-8"),
        "static NSSet<NSString *> *DYYYInlineTextInputIdentifiers(void)",
        "static NSString *DYYYInlineTextInputPlaceholder(",
    )
    mixed_legacy_keys = {
        "DYYYNicknameScale", "DYYYDescriptionScale", "DYYYIPLabelScale",
        "DYYYNicknameVerticalOffset", "DYYYDescriptionVerticalOffset",
    }
    ui_text_keys = set(re.findall(r'@"(DYYY[^" ]+)"', inline)) - mixed_legacy_keys - numeric_keys
    ui_text_keys.update({"DYYYHidePanelItems", "DYYYScheduleStyle"})
    check(string_keys == ui_text_keys,
          "test type inventory matches string-only UI text keys")
    check(string_keys.isdisjoint(numeric_keys),
          "numeric text inputs are modeled separately from strict string keys")

    bad_values = ([], {"nested": "value"}, 7)
    vulnerable = ("DYYYInterfaceDownload", "DYYYRemoteConfigURL", "DYYYCommentContent")
    for key in vulnerable:
        check(key not in old_known, f"baseline had no exact type rule for {key}")
        for bad in bad_values:
            check(plist_value_is_valid(bad), f"generic plist accepts {key}={type(bad).__name__}")
            check(key not in old_known and plist_value_is_valid(bad),
                  f"baseline would accept malformed {key}={type(bad).__name__}")

    schema_match = re.search(
        r"static NSSet<NSString \*> \*DYYYBackupKnownStringKeys\(void\)\s*\{(.*?)\n\}",
        current, re.S,
    )
    check(schema_match is not None, "explicit known-string schema exists")
    actual_keys = set(re.findall(r'@"(DYYY[^" ]+)"', schema_match.group(1)))
    numeric_match = re.search(
        r"static NSSet<NSString \*> \*DYYYBackupKnownNumericTextKeys\(void\)\s*\{(.*?)\n\}",
        current, re.S,
    )
    check(numeric_match is not None, "numeric text schema exists")
    actual_numeric = set(re.findall(r'@"(DYYY[^" ]+)"', numeric_match.group(1)))
    check(string_keys == actual_keys, "schema includes exactly the string-only key set")
    check(numeric_keys == actual_numeric, "schema includes all number-compatible numeric text keys")
    check(string_keys.isdisjoint(actual_numeric), "strict and numeric schemas are disjoint")
    known = function_body(
        current, "static BOOL DYYYBackupValidateKnownValue(",
        "DYYYValidatedSettingsBackup *DYYYValidateSettingsBackupData(",
    )
    check(
        known.count("[DYYYBackupKnownStringKeys() containsObject:key]") == 1
        and "![value isKindOfClass:NSString.class]" in known,
        "known text values reject arrays, dictionaries, and numbers",
    )
    for key in string_keys:
        check(string_schema_accepts(key, "saved text", actual_keys, actual_numeric),
              f"known text key accepts string: {key}")
    for key in numeric_keys:
        check(string_schema_accepts(key, "35", actual_keys, actual_numeric) and
              string_schema_accepts(key, 35, actual_keys, actual_numeric),
              f"numeric text key accepts string/number: {key}")
        check(not string_schema_accepts(key, [], actual_keys, actual_numeric) and
              not string_schema_accepts(key, {"bad": 1}, actual_keys, actual_numeric) and
              not string_schema_accepts(key, True, actual_keys, actual_numeric),
              f"numeric text key rejects containers and booleans: {key}")
    check("DYYYSpeed" not in actual_keys and "DYYYUnknownLegal" not in actual_keys,
          "unknown legal backup keys remain outside strict schema")
    check("[value isKindOfClass:NSNumber.class]" in known
          and "isfinite([value doubleValue])" in known
          and '@"true"' in known and "containsObject:text" in known,
          "existing finite numeric and boolean values remain compatible")
    check("DYYYBackupNormalizeKnownSettings" in current and
          "settings[key] = DYYYBackupNormalizeKnownValue(key, value);" in current,
          "parsed NSNumber numeric text values normalize to strings")
    check("DYYYBackupIsFiniteNonBooleanNumber" in current and "CFBooleanGetTypeID()" in current,
          "boolean NSNumber values are excluded from numeric compatibility")
    check("DYYYBackupValidateValue(value, 0, &nodes, error)" in current,
          "generic plist validation remains for unknown legal values")

    for key in vulnerable:
        check(key in actual_keys, f"current schema rejects malformed {key} values")
        for bad in bad_values:
            check(not string_schema_accepts(key, bad, actual_keys, actual_numeric),
                  f"schema rejects {key}={type(bad).__name__}")
        check(string_schema_accepts(key, "https://example.invalid/value", actual_keys, actual_numeric),
              f"schema keeps valid {key} text")
    check(string_schema_accepts("DYYYUnknownLegal", {"kept": [1]}, actual_keys, actual_numeric),
          "unknown legal dictionary backup value remains compatible")
    check(string_schema_accepts("DYYYUnknownLegal", 12.5, actual_keys, actual_numeric),
          "unknown legal numeric backup value remains compatible")
    check("DYYYNicknameScale" not in actual_keys and "DYYYNicknameScale" in known
          and "![value isKindOfClass:NSNumber.class]" in known
          and mixed_legacy_keys <= actual_numeric and mixed_legacy_keys.isdisjoint(actual_keys)
          and known.count("[DYYYBackupKnownNumericTextKeys() containsObject:key]") == 1
          and all(string_schema_accepts(key, 1.25, actual_keys, actual_numeric)
                  for key in mixed_legacy_keys),
          "legacy numeric scale values remain permitted via one numeric compatibility rule")

    helper_start = helper.index("static BOOL settingActive(")
    helper_end = helper.index("static void collectSettingsVCs(", helper_start)
    active = helper[helper_start:helper_end]
    check("[val isKindOfClass:[NSString class]]" in active,
          "boolean dependency path checks NSString before length")
    dependency = function_body(
        helper, "NSArray<NSDictionary *> *valueRules =", "NSArray<NSString *> *exclusiveSources =",
    )
    check(
        "id sourceValue = [[NSUserDefaults standardUserDefaults] objectForKey:sourceKey]" in dependency
        and "[sourceValue isKindOfClass:NSString.class]" in dependency
        and "[(NSString *)sourceValue length]" in dependency,
        "value dependency guards NSString before reading length",
    )

    commit = function_body(
        current, "BOOL DYYYCommitSettingsBackup(",
        "NSDictionary<NSString *, NSData *> *DYYYReadSettingsBackupIcons(",
    )
    check("settings = DYYYBackupNormalizeKnownSettings(settings);" in commit,
          "direct transaction normalizes NSNumber text settings before persistence")
    type_check = commit.index("DYYYBackupValidateKnownValue(key, settings[key], error)")
    reject = commit.index("if (!valid) break;", type_check)
    preference_touch = commit.index("preferencesTouched = YES;")
    preference_write = commit.index("[defaults setObject:settings[key] forKey:key]")
    filesystem_write = min(
        p for p in (commit.find("mkdirat("), commit.find("renameat(")) if p >= 0
    )
    bad_transaction = {"DYYYInterfaceDownload": []}
    key, bad_value = next(iter(bad_transaction.items()))
    check(plist_value_is_valid(bad_value), "invalid transaction value passes generic plist test")
    check(not string_schema_accepts(key, bad_value, actual_keys, actual_numeric),
          "invalid transaction value fails known-key schema")
    check(type_check < reject < min(preference_touch, preference_write, filesystem_write),
          "invalid imports exit before preference or icon filesystem writes")
    check(preference_touch < preference_write,
          "preference writes only begin after transaction preflight")


if __name__ == "__main__":
    main()

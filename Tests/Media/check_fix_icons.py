#!/usr/bin/env python3
"""Source contracts only. ImageIO and filesystem behavior need Apple runtime tests."""
from pathlib import Path

root = Path(__file__).resolve().parents[2] / 'Sources/Settings'
helper = (root / 'DYYYSettingsHelper.m').read_text()
validation = (root / 'DYYYSettingsBackupValidation.m').read_text()
header = (root / 'DYYYSettingsBackupValidation.h').read_text()
picker = helper.split('static UIImagePickerController *DYYYCreateIconImagePicker', 1)[1].split('static void showIconOptionsDialog', 1)[0]
assert 'writeToFile:' not in picker and 'writeToURL:' not in picker, 'picker bypasses validation'
assert 'DYYYSaveSettingsIcon(' in header
assert picker.index('if (!isGIF)') < picker.index('UIImagePNGRepresentation') < picker.index('DYYYSaveSettingsIcon(') < picker.index('if (writeSuccess)') < picker.index('strongItem.detail')
assert 'error.localizedDescription' in picker

# The final bytes, including converted PNGs, must pass the same decoder and budgets.
check = validation.split('static BOOL DYYYBackupValidateIcon(', 1)[1].split('static BOOL DYYYBackupPreflightJSON', 1)[0]
for token in ('DYYYSettingsBackupMaximumIconBytes', '24 * 1024 * 1024', '64 * 1024 * 1024',
              'count <= 256', 'width <= 4096', 'height <= 4096', '16 * 1024 * 1024',
              'public.png', 'com.compuserve.gif', 'CGImageSourceCreateImageAtIndex', 'CGImageSourceGetStatusAtIndex'):
    assert token in check, token
assert 'if (!DYYYBackupValidateIcon(image, &totalIconBytes, &pixelBudget, error)) return nil;' in validation
scan = validation.split('static BOOL DYYYScanSettingsIcons(', 1)[1].split('NSDictionary<NSString *, NSData *> *DYYYReadSettingsBackupIcons(', 1)[0]
assert scan.index('DYYYBackupValidateIcon(replacement, &total, &pixels, error)') < scan.index('for (NSString *name in DYYYSettingsBackupIconFileNames())')
assert scan.index('S_ISREG') < scan.index('if ([name isEqualToString:target]) continue;') < scan.index('openat(') < scan.index('DYYYBackupValidateIcon(data, &total, &pixels, &iconError)) { valid = NO; break; }')
assert 'return valid;' in scan
assert 'AT_SYMLINK_NOFOLLOW' in scan and 'O_NOFOLLOW' in scan
assert 'DYYYScanSettingsIcons(folderFD, nil, nil, icons, error)' in validation
save = validation.split('BOOL DYYYSaveSettingsIcon(', 1)[1].split('static NSString *DYYYBackupLegacyString', 1)[0]
assert save.index('@synchronized') < save.index('containsObject:target') < save.index('DYYYScanSettingsIcons(') < save.index('DYYYWriteStagedIcon(') < save.index('renameat(')
assert 'unlinkat(folderFD, target' not in save and 'O_NOFOLLOW' in save
print('PASS icon picker, shared backup budgets, replacement and atomic write source contracts')

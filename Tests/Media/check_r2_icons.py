#!/usr/bin/env python3
"""Source contracts and independent models. Does not execute UIKit or ImageIO."""
import argparse
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

parser = argparse.ArgumentParser()
parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
args, remaining = parser.parse_known_args()
root = args.root.resolve()
validation = (root/'Sources/Settings/DYYYSettingsBackupValidation.m').read_text()
reader = (root/'DYYY.xm').read_text()
helper = (root/'Sources/Settings/DYYYSettingsHelper.m').read_text()
commit = validation.split('static BOOL DYYYCommitSettingsBackupLocked(', 1)[1].split('\nBOOL DYYYCommitSettingsBackup(', 1)[0]
loader = reader.split('static UIImage *DYYYLoadCustomImage(', 1)[1].split('\n}', 1)[0]


class ProductionContracts(unittest.TestCase):
    def test_merged_budget_before_staging_and_defaults(self):
        scan = 'DYYYScanSettingsIcons(folderFD, icons, nil, &mergeError)'
        self.assertIn(scan, commit)
        for earlier in ['if (icons.count)', 'initWithDictionary:icons copyItems:YES']:
            self.assertLess(commit.index(earlier), commit.index(scan))
        for later in ['mkdirat(folderFD, stageFileName', 'DYYYWriteStagedIcon(', 'renameat(', 'preferencesTouched = YES;']:
            self.assertLess(commit.index(scan), commit.index(later))
        self.assertIn('if (!rollbackOK || !error || !*error)', commit)
        self.assertIn('if (!success)', commit)

    def test_shared_scan(self):
        self.assertEqual(validation.count('static BOOL DYYYScanSettingsIcons('), 1)
        self.assertIn('for (NSString *name in replacements)', validation)
        scan = validation.split('static BOOL DYYYScanSettingsIcons(', 1)[1].split('\n}', 1)[0]
        ordered = ['NSUInteger total = 0, pixels = 0;', 'DYYYBackupValidateIcon(replacement, &total, &pixels',
                   'AT_SYMLINK_NOFOLLOW', 'S_ISREG', 'if (replacements[name]) continue;', 'openat(',
                   'DYYYBackupValidateIcon(data, &total, &pixels']
        positions = [scan.index(entry) for entry in ordered]
        self.assertEqual(positions, sorted(positions))
        self.assertIn('DYYYScanSettingsIcons(folderFD, @{target: data}, nil, error)', validation)
        self.assertIn('DYYYScanSettingsIcons(folderFD, nil, icons, error)', validation)

    def test_cache_reader(self):
        self.assertIn('static NSString *DYYYIconFileVersion(', reader)
        version = reader.split('static NSString *DYYYIconFileVersion(', 1)[1].split('\n}', 1)[0]
        for entry in ['lstat(', 'S_ISREG', 'st_dev', 'st_ino', 'st_size', 'st_mtimespec', 'st_ctimespec']:
            self.assertIn(entry, version)
        stages = ['version = DYYYIconFileVersion(fullPath)', 'if (!version) return nil', 'fileName, version,',
                  'targetSize.width', 'targetSize.height', 'imageCache objectForKey:cacheKey',
                  'imageWithContentsOfFile:fullPath', 'isEqualToString:DYYYIconFileVersion(fullPath)',
                  'imageCache setObject:result forKey:cacheKey']
        self.assertEqual([loader.index(t) for t in stages], sorted(loader.index(t) for t in stages))
        self.assertEqual(loader.count('imageCache setObject:'), 1)
        self.assertIn('imageCache.countLimit', loader)
        self.assertIn('DYYYLoadCustomImage(@"tab_plus.png", CGSizeZero)', reader)
        self.assertIn('DYYYLoadCustomImage(customFileName, CGSizeMake(44.0, 44.0))', reader)
        self.assertNotIn('method_exchangeImplementations', validation + loader)
        self.assertIn('DYYYSaveSettingsIcon(', helper)


class Models(unittest.TestCase):
    def test_budget(self):
        def fits(old, new):
            if not new:
                return True
            merged = {**old, **new}
            return (sum(b for b, p in merged.values()) <= 24 and
                    sum(p for b, p in merged.values()) <= 64)
        local = {'like': (6.5, 15), 'comment': (6.5, 15)}
        self.assertFalse(fits(local, {'share': (6.5, 15), 'plus': (6.5, 15)}))
        self.assertTrue(fits(local, {'like': (6.5, 15), 'plus': (6.5, 15)}))
        self.assertTrue(fits(local, {'share': (6, 16), 'plus': (5, 18)}))
        self.assertFalse(fits(local, {'share': (6, 16), 'plus': (5, 19)}))
        self.assertTrue(fits({'invalid': (99, 99)}, {}))

    def test_host_atomic_replace_and_delete(self):
        def key(path, size):
            try:
                st = path.lstat()
            except FileNotFoundError:
                return None
            return (path.name, size, st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
        with TemporaryDirectory() as tmp:
            icon, new, other = (Path(tmp)/n for n in ('share.png', 'stage', 'comment.png'))
            icon.write_bytes(b'old')
            new.write_bytes(b'new')
            other.write_bytes(b'unchanged')
            original = key(other, 44)
            prior = {key(icon, s) for s in [0, 44]}
            self.assertEqual(len(prior), 2)
            os.replace(new, icon)
            for s in (0, 44):
                self.assertNotIn(key(icon, s), prior)
            icon.unlink()
            self.assertIsNone(key(icon, 44))
            self.assertEqual(key(other, 44), original)


if __name__ == '__main__':
    unittest.main(argv=['check_r2_icons.py', *remaining])

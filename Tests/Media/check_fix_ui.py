"""Source contracts for DYYY UI fixes. No UIKit emulation."""
from pathlib import Path
import unittest,re
root=Path(__file__).resolve().parents[2]
x=(root/'DYYY.xm').read_text()
s=(root/'DYYYSettings.xm').read_text()
v=(root/'Sources/Settings/DYYYSettingViewController.m').read_text()
class Contracts(unittest.TestCase):
    def test_badge(self):
        badge=x.split('%hook AWEHPTopTabItemBadgeContentView\n')[1].split('%end')[0]
        self.assertEqual(badge.count('%orig'),1)
        self.assertNotIn('HideConcernCapsuleView',badge)
        self.assertIn('DYYYGetBool(@"DYYYHideTopBarBadge")',badge)
        self.assertIn('DYYYUpdateOwnedHidden',badge)
    def test_video_switches(self):
        for title,key in [('精选','Medium'),('长视频','Long')]:
            name='DYYYHide'+key+'Video'
            self.assertEqual(s.count('@"'+name+'"'),1)
            self.assertRegex(s,'@"'+name+'",\\s*@"title" : @"移除'+title+'"')
            self.assertIn('itemWithTitle:@"移除'+title+'" key:@"'+name+'"',v)
            self.assertEqual(x.count('boolForKey:@"'+name+'"'),1)
    def test_channel_filter(self):
        f=x.split('%hook AWEFeedChannelManager\n')[1].split('%end')[0]
        self.assertRegex(f,r'isEqualToString:@"长视频"\]\) \{\s*isHideChannel = hideLongVideo;')
        self.assertRegex(f,r'isEqualToString:@"精选"\].*homepage_mediumvideo.*\n\s*isHideChannel = hideSelectedVideo;')
        self.assertLess(f.index('isKindOfClass:[NSArray class]'),f.index('mutableCopy'))
        self.assertIn('removeObject:channelID',f)
    def test_danmu(self):
        self.assertRegex(x,r'DYYYGetBool\(@"DYYYHideDanmuButton"\);\s*DYYYUpdateOwnedHidden\(\(UIView \*\)self, hideDanmu\);')
    def test_button_reuse(self):
        self.assertNotIn('kDYLabelCacheKey',x)
        self.assertIn('DYYYUpdateButtonLabels(self, hideLabel, isCollectButton);',x)
        self.assertIn('DYYYUpdateButtonLabels(button, DYYYGetBool(@"DYYYHideCollectLabel"), YES);',x)
        self.assertIn('if (hide && !view.hidden)',x)
        self.assertIn('else if (!hide && owned)',x)
        self.assertNotIn('if (!hideBtn && !hideLabel)',x)
    def test_backup_fallback(self):
        self.assertIn('exportBackup(rawIcons);',s)
        self.assertIn('actionWithTitle:@"仅备份设置"',s)
        self.assertEqual(s.count('exportBackup(nil);'),1)
        self.assertIn('DYYYValidateSettingsBackupData(sortedJsonData, &error)',s)
        self.assertIn('@"SettingsOnly"',s)
if __name__=='__main__': unittest.main()

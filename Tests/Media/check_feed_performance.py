#!/usr/bin/env python3
"""信息流性能回归：检查调用关系，并编译执行生产调度器（不依赖 UIKit）。"""
from pathlib import Path
import subprocess, sys, tempfile, unittest

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / 'Sources/Core'
FEATURES = ROOT / 'Sources/Features'
XM = (ROOT / 'DYYY.xm').read_text()


def body(text, name):
    begin = text.index('{', text.index(name)) + 1
    return text[begin:text.index('\n}', begin)]


class FeedPerformance(unittest.TestCase):
    def test_model_does_not_create_interaction_view(self):
        hook = XM.split('%hook AWEPlayInteractionViewController\n', 1)[1].split('%end', 1)[0]
        model = body(hook, '- (void)setModel:')
        self.assertEqual(model.count('%orig'), 1)
        self.assertNotRegex(model, r'self\.view\b|\[self view\]')
        self.assertRegex(model, r'%orig\(model\);\s*[^;]*?if \(!NSThread.isMainThread\) return;\s*'
                                r'UIView \*view = self.viewIfLoaded;\s*if \(view.window && !view.hidden\)')
        self.assertIn('DYYYScheduleCurrentAwemeTracking(self, model);', model)
        self.assertIn('DYYYScheduleCurrentAwemeTracking(self, self.model);', body(hook, '- (void)viewWillAppear:'))

    def test_playback_preserves_order_without_subtree_arrays(self):
        walk = body(XM, 'static void DYYYAppendPlaybackControllers(')
        self.assertNotIn('arrayWithObject:', walk)
        self.assertRegex(walk, r'\[controllers addObject:controller\];\s*for .*controller.childViewControllers\)\s*\{\s*'
                               r'DYYYAppendPlaybackControllers\(child, controllers\);')
        top = body(XM, 'static NSArray<UIViewController *> *DYYYViewControllersInActiveWindowHierarchy(')
        self.assertIn('NSMutableOrderedSet', top)
        self.assertIn('guard++ < 50', top)
        self.assertLess(top.index('DYYYAppendPlaybackControllers('), top.index('rootViewController.presentedViewController'))
        self.assertNotIn('DYYYViewControllersInHierarchy(', XM)

    def test_collect_avoids_second_pass_only_when_off(self):
        retry = body(XM, 'static void DYYYApplyFeedVideoCollectButtonSettingsWithRetry(')
        prefix = retry.split('dispatch_async(', 1)[0]
        self.assertEqual(prefix.count('DYYYIsFeedVideoCollectButton('), 1)
        self.assertRegex(prefix, r'BOOL initialHide = DYYYFeedVideoCollectButtonHideEnabled\(\);\s*'
                                  r'DYYYApplyFeedVideoCollectButtonSettings\(button, initialHide\);')
        self.assertRegex(prefix, r'if \(!button.window\) return;\s*BOOL hide = DYYYFeedVideoCollectButtonHideEnabled\(\);\s*'
                                  r'if \(\(!initialHide && !hide\) \|\| DYYYApplyRightInteractionButtonHidden\(button, hide\) \|\|\s*'
                                  r'!DYYYFeedVideoCollectButtonHideEnabled\(\)')
        for var in ('strongButton', 'delayedButton'):
            self.assertRegex(retry, rf'if \(DYYYIsFeedVideoCollectButton\({var}\)\)\s*\{{\s*'
                                   rf'DYYYApplyFeedVideoCollectButtonSettings\({var}, DYYYFeedVideoCollectButtonHideEnabled\(\)\);')
        self.assertIn('objc_setAssociatedObject(delayedButton, &kDYYYFeedVideoCollectButtonDeferredApplyKey, nil', retry)

    def test_refreshes_are_independent_and_latest_value_wins(self):
        for unit, refresh in [('HighFPSHooks','[weakSelf dyyy_updateFramePolicy]'),
                              ('FPSOverlay','DYYYFPSReadPreference()'),
                              ('NowPlayingPrivacy','DYYYApplyCurrentNowPlayingPolicy()')]:
            text = (FEATURES / ('DYYY'+unit+'.m')).read_text()
            self.assertEqual(text.count('NSUserDefaultsDidChangeNotification'), 1)
            listener = text.split('NSUserDefaultsDidChangeNotification', 1)[1].split('}];', 1)[0]
            self.assertIn('object:NSUserDefaults.standardUserDefaults queue:nil', listener)
            self.assertNotIn('dispatch_async(', listener)
            self.assertEqual(text.count('static atomic_bool ' + 'pending = false;'), 1)
            if unit == 'NowPlayingPrivacy':
                self.assertIn('DYYYQueueNowPlayingRefresh();', listener)
                self.assertIn('DYYYQueueNowPlayingRefresh();', body(text, 'void DYYYApplyNowPlayingPrivacySettingChange('))
                # 只合并读偏好的请求，不改变首次注册、回前台及限次重试的执行顺序。
                start = body(text, 'void DYYYStartNowPlayingPrivacy(')
                self.assertLess(start.index('DYYYInstallNowPlayingHooks();'), start.index('addObserverForName:'))
                for branch in ('UIApplicationDidBecomeActiveNotification', 'retry = ^{'):
                    self.assertRegex(start.split(branch, 1)[1],
                                     r'^[^}]*?DYYYInstallNowPlayingHooks\(\);\s*DYYYApplyCurrentNowPlayingPolicy\(\);')
                self.assertIn('++attempts < 20 && DYYYNowPlayingHookPending()', start)
                self.assertIn('DYYYInstallNowPlayingHooks();', body(text, 'static void DYYYApplyCurrentNowPlayingPolicy('))
            else:
                self.assertIn('DYYYQueuePreferenceRefresh(&pending,', listener)
            self.assertIn('DYYYQueuePreferenceRefresh(&pending, ^{ '+refresh+'; });', text)
            self.assertIn('UIApplicationDidBecomeActiveNotification', text)
        fps = (FEATURES/'DYYYHighFPSHooks.m').read_text()
        self.assertIn('info.thermalState < NSProcessInfoThermalStateFair', fps)
        self.assertIn('!info.isLowPowerModeEnabled', fps)
        self.assertIn('if (elapsed < 0.6) return;', fps)

    def test_atomic_queue_under_reentry(self):
        # 编译实际 inline 函数。用同步假队列在投递点插入第二批通知，消费中再模拟一次变更。
        # 同步试验不依赖 UIKit 或真实主队列；Clang 在 Linux 需另链 BlocksRuntime。
        header = r'''
#pragma once
typedef void (^dispatch_block_t)(void);
#define dispatch_get_main_queue() 1
static void dispatch_async(int queue, dispatch_block_t job);
'''
        test = r'''
#include <assert.h>
#include "DYYYPreferenceRefresh.h"
static atomic_bool first, second;
static int jobs, reads, value, observed, other;
static void post(void);
static void dispatch_async(int queue, dispatch_block_t job) {
    assert(queue == 1 && ++jobs <= 3);
    if (jobs == 1) {
        for (int i = 0; i < 1000; ++i) { ++value; post(); }
        DYYYQueuePreferenceRefresh(&second, ^{ ++other; });
        assert(jobs == 2 && !reads && other == 1);
    }
    job();
}
static void post(void) {
    DYYYQueuePreferenceRefresh(&first, ^{
        ++reads;
        observed = value;
        if (reads == 1) { assert(value == 1000); ++value; post(); }
    });
}
int main(void) {
    post();
    assert(jobs == 3 && reads == 2 && observed == 1001 && other == 1);
    assert(!atomic_load(&first) && !atomic_load(&second));
}
'''
        with tempfile.TemporaryDirectory() as d:
            inc = Path(d) / 'dispatch'
            inc.mkdir()
            (inc / 'dispatch.h').write_text(header)
            exe = str(Path(d) / 'gate')
            libs = ['-lBlocksRuntime'] if sys.platform.startswith('linux') else []
            subprocess.run(['clang', '-std=c11', '-fblocks', '-O2', '-Werror', '-I', d,
                            '-I', str(CORE), '-x', 'c', '-', '-o', exe, *libs], input=test, text=True, check=True)
            subprocess.run([exe], check=True, timeout=10)


if __name__ == '__main__':
    unittest.main()

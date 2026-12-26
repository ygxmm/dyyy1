#!/usr/bin/env python3
"""AB remote updates: exercise the production request gate and check actual writers."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
hook = (ROOT / 'DYYYABTestHook.xm').read_text()
settings = (ROOT / 'DYYYSettings.xm').read_text()
helper = (ROOT / 'Sources/Settings/DYYYSettingsHelper.m').read_text()
picker = (ROOT / 'Sources/UI/DYYYOptionsSelectionView.m').read_text()
request = hook.split('+ (void)checkForRemoteConfigUpdate:', 1)[1].split('\n@end', 1)[0]
commit = request.split('completionHandler:', 1)[1]
assert 'DYYYRemoteRequestCurrent(' in commit.split('DYYYABConfigPersistJSON(', 1)[0], \
    'An old response can reach persistence with a generation-only check after the source changes'

import subprocess
import sys
import tempfile


def between(source, start, stop):
    return source[source.index(start):source.index(stop, source.index(start))]


# Check the real UI writer, not the late animation callback or the row label.
mode = between(settings, '[DYYYOptionsSelectionView showWithPreferenceKey:@"DYYYABTestModeString"',
               'else if ([item.identifier isEqualToString:@"DYYYRemoteConfigURL"])')
assert mode.index('selectionWillDismiss:') < mode.index('performRemoteSourceChange:') < mode.index(
    'setObject:selectedValue forKey:@"DYYYABTestModeString"') < mode.index('selectionChanged:')
assert 'setBool:' not in mode.split('selectionChanged:')[1]
assert picker.index('commitCallback(selectedValue)') < picker.index('[contentSheet dismissViewControllerAnimated:YES')
inline = between(settings, 'static NSString *DYYYCommitInlineTextInput(', 'static void DYYYRemoveInlineTextField(')
assert '[DYYYSettingsHelper setUserDefaults:value forKey:identifier]' in inline.rsplit('} else {', 1)[1]
assert 'DYYYCommitInlineTextInput(itemModel, textField.text)' in settings
url_write = between(helper, 'if ([key isEqualToString:@"DYYYRemoteConfigURL"])', '    [[NSUserDefaults')
assert url_write.index('performRemoteSourceChange:') < url_write.index('setObject:object forKey:key')
assert 'if (!value || ([value isKindOfClass:[NSString class]] && [value length] == 0)) value = kDefaultRemoteConfigURL;' in hook
assert 'return DYYYABConfigHTTPSURL(value);' in hook
backup = between(settings, 'static BOOL DYYYCommitValidatedBackup(', 'static id dyyyRemoteConfigChangedToken')
assert all(k in backup for k in ('settings[@"DYYYABTestModeString"]', 'settings[@"DYYYRemoteConfigURL"]',
    'settings[DYYY_REMOTE_CONFIG_FLAG_KEY]', 'performRemoteSourceChange:commit', 'committed = DYYYCommitSettingsBackup('))
for writer in ('removeItemAtPath:plistPath', '[defaults removeObjectForKey:key]'):
    assert 'performRemoteSourceChange:^{' in settings[:settings.index(writer)].rsplit('}];', 1)[-1]
assert 'checkForRemoteConfigUpdate:YES' in settings and 'checkForRemoteConfigUpdate:NO' in hook
for operation in ('cleanLocalABTestData', 'importLocalABTestConfigFromURL:', 'deleteLocalABTestConfigWithCompletion:'):
    assert '++s_remoteRequestGeneration' in between(hook, '+ (void)' + operation, '\n}')
assert 'dispatch_sync(dispatch_get_main_queue()' not in hook
assert 'dispatch_get_specific(s_queueSpecificKey)' in between(hook, 'static void DYYYQueueSync(', 'static void DYYYQueueAsync(')
assert 'DYYYQueueSync(' in request.split('dataTaskWithURL:', 1)[0]
print('PASS AB source writers, backup/reset, local cancellation, default URL and queue wiring', flush=True)

# Compile the production ObjC++ transaction, network callback, gate and main completion.
# Only effects and inputs are doubles; callbacks run in deliberately chosen orders.
gate = between(hook, 'static BOOL DYYYRemoteRequestCurrent(', 'static void DYYYABConfigFinishLocalOperation(')
change = between(hook, '+ (void)performRemoteSourceChange:', '/** 当前是否处于远程模式')
program = r'''
#include <assert.h>
#include <stddef.h>
#ifdef __APPLE__
// Cocoa copies blocks capturing the mock class. Use the real runtime root and its object lifetime methods.
#import <objc/NSObject.h>
#else
typedef bool BOOL;
typedef unsigned long NSUInteger;
#define YES true
#define NO false
#define nil ((id)0)
#endif
#define NSLog(...)
#define DYYY_REMOTE_CONFIG_FLAG_KEY nil
#define DYYY_REMOTE_CONFIG_CHANGED_NOTIFICATION nil
#define NSUserDefaults ABEffects
#define NSNotificationCenter ABEffects
#define NSURLSession ABEffects
#define DYYYUtils ABEffects
#define NSURLSessionDataTask ABEffects
#define NSData ABEffects
#define NSURL ABEffects
@class NSString, NSDictionary, NSError, NSURLResponse, ABEffects;
typedef int DYYYABConfigMode;
enum { DYYYABConfigModeUnspecified, Patch, Replace, DYYYABConfigModeRemote };
typedef void (^Block)(void);
typedef void (^Reply)(NSData *, NSURLResponse *, NSError *);
extern "C" void *_Block_copy(const void *);
static Block ui;
static Reply replies[16];
static int started, persisted, applied, flags, posts, toasts;
static bool onQueue, saveOK = true, s_localConfigLoaded;
static NSUInteger s_remoteRequestGeneration, s_remoteSourceChangeDepth;
static NSDictionary *s_localABTestData;
static DYYYABConfigMode s_fileMode, source = DYYYABConfigModeRemote;
static NSURL *address;
static DYYYABConfigMode DYYYRemoteSourceMode() { return source; }
static NSURL *DYYYRemoteSourceURL() { return address; }
static BOOL DYYYABConfigAcceptsResponse(NSURLResponse *) { return YES; }
static BOOL DYYYABConfigCanAppendBytes(int, int) { return YES; }
static id DYYYABConfigFilePath() { return nil; }
static BOOL DYYYABConfigPersistJSON(NSData *data, id, NSDictionary **out, DYYYABConfigMode *mode, BOOL *updated, NSError **) {
    assert(onQueue); if (!saveOK) return NO;
    ++persisted; *out = (NSDictionary *)data; *mode = Patch; *updated = YES; return YES;
}
static void DYYYQueueSync(Block block) { bool old = onQueue; onQueue = true; block(); onQueue = old; }
static void DYYYQueueAsync(Block block) { DYYYQueueSync(block); }
static int dispatch_get_main_queue() { return 0; }
static void dispatch_async(int, Block block) { assert(!ui); ui = (Block)_Block_copy(block); }
static void drain() { if (ui) { Block block = ui; ui = 0; block(); } }
'''
program += r'''
#ifdef __APPLE__
@interface ABEffects : NSObject
#else
__attribute__((objc_root_class)) @interface ABEffects
#endif
@property(readonly) int length;
- (BOOL)isEqual:(id)other;
- (void)resume;
- (void)setBool:(BOOL)value forKey:(id)key;
- (void)postNotificationName:(id)name object:(id)object;
- (id)dataTaskWithURL:(NSURL *)url completionHandler:(Reply)callback;
@end
@implementation ABEffects
@dynamic length;
+ (id)sharedSession { return self; }
+ (id)standardUserDefaults { return self; }
+ (id)defaultCenter { return self; }
+ (BOOL)isEqual:(id)other { return self == other; }
+ (int)length { return 1; }
+ (void)resume { assert(onQueue); }
+ (void)setBool:(BOOL)value forKey:(id)key { assert(!onQueue && value); ++flags; }
+ (void)postNotificationName:(id)name object:(id)object { assert(!onQueue); ++posts; }
+ (void)showToast:(NSString *)message { assert(!onQueue); ++toasts; }
+ (id)dataTaskWithURL:(NSURL *)url completionHandler:(Reply)callback {
    assert(onQueue && url == address && started < 16);
    replies[started++] = (Reply)_Block_copy(callback); return self;
}
@end
@interface Other : ABEffects @end
@implementation Other @end
''' + gate + r'''
@interface Hook : ABEffects @end
@implementation Hook
+ (void)applyFixedABTestData { assert(onQueue && s_localConfigLoaded && s_localABTestData); ++applied; }
''' + change + '+ (void)checkForRemoteConfigUpdate:' + request + r'''
@end
static int start(bool manual = true) {
    int n = started; [Hook checkForRemoteConfigUpdate:manual]; return n;
}
static void reply(int n, bool error = false) {
    assert(n < started);
    replies[n]([ABEffects sharedSession], nil, error ? (NSError *)[Other sharedSession] : nil);
}
static void expect(int files, int notices, int messages) {
    assert(persisted == files && applied == files && flags == notices && posts == notices && toasts == messages);
}
int main() {
    NSURL *a = [ABEffects sharedSession], *b = [Other sharedSession]; address = a;
    int old = start(false);
    [Hook performRemoteSourceChange:^{
        assert(!onQueue); source = Patch;
        [Hook performRemoteSourceChange:^{ address = b; }];
        source = DYYYABConfigModeRemote; address = a;
        int n = started; start(); assert(n == started);
    }];
    reply(old); drain(); expect(0,0,0); // Nested A -> B -> A before the old callback.
    old = start(); source = Replace; reply(old); drain(); expect(0,0,0); // Independent mode check.
    source = DYYYABConfigModeRemote; old = start(); address = b; reply(old); drain(); expect(0,0,0);
    old = start(); int latest = start(); reply(latest); drain(); reply(old); drain(); expect(1,1,1);
    old = start(); latest = start(false); reply(old); drain(); expect(1,1,1);
    reply(latest); drain(); expect(2,2,1);
    reply(start()); [Hook performRemoteSourceChange:^{ address = a; }]; drain(); expect(3,2,1);
    reply(start(), true); [Hook performRemoteSourceChange:^{ source = Patch; }]; drain(); expect(3,2,1);
    int n = started; start(); assert(n == started); // Do not overwrite a loaded local file.
    s_localConfigLoaded = NO; start(false); assert(n == started); // No automatic local update.
    reply(start()); drain(); expect(4,2,2); // Explicit refresh is still legal without a loaded file.
    source = DYYYABConfigModeRemote; saveOK = false; reply(start()); drain(); expect(4,2,3);
    address = nil; n = start(); drain(); assert(n == started); expect(4,2,4);
}
'''
libs = ['-framework', 'Foundation'] if sys.platform == 'darwin' else ['-l:libobjc.so.4', '-lBlocksRuntime']
with tempfile.TemporaryDirectory() as build:
    exe = str(Path(build) / 'ab-source')
    subprocess.run(['clang++', '-x', 'objective-c++', '-std=c++11', '-fblocks', '-Wno-incomplete-implementation',
                    '-', '-o', exe, *libs], input=program, text=True, check=True)
    subprocess.run([exe], check=True, timeout=10)
print('PASS AB production ObjC++ request, source changes, stale completions, manual/automatic updates')

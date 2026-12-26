#!/usr/bin/env python3
"""评论图片：精确验证原入口、显式选择及下游范围；macOS 直接回放生产选择代码。"""
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
xm = (ROOT / 'DYYY.xm').read_text()
mg = (ROOT / 'Sources/Media/DYYYManager.m').read_text()
header = (ROOT / 'Sources/Media/DYYYManager.h').read_text()
start = xm.index('static AWECommentModel *DYYYSelectedMenuComment(')
scope = xm[start:xm.index('%group EnableStickerSaveMenu', start)]
entry = xm.split('37CommentLongPressPanelSaveImageElement\n', 1)[1].split('%end', 1)[0]
manager = mg.split('+ (void)saveCommentImages:', 1)[1].split('\n}', 1)[0]
assert 'if (hasImages && DYYYGetBool(@"DYYYForceDownloadCommentImage"))' in entry
assert entry.count('DYYYRequestCommentImages(comment, imageList, params);') == 1
assert entry.index('downloadAndShareCommentAudio:') < entry.index('DYYYRequestCommentImages(') < entry.rindex('%orig;')
assert xm.count('[DYYYManager saveCommentImages:') == 1
for bad in ('currentIndexInMultiImageList', 'findViewControllerOfClass:', 'ivar_getOffset', 'currentIndex:', 'integerValue'):
    assert bad not in scope + entry + manager, bad
assert 'currentIndex:' not in header.split('+ (void)saveCommentImages:',1)[1].split(';',1)[0]
assert 'NSArray *imagesToSave = [imageModels copy];' in manager
assert '[source isKindOfClass:NSNumber.class]' in scope and 'isEqualToNumber:@0' in scope
assert '[source isKindOfClass:NSString.class]' in scope and 'isEqualToString:@"0"' in scope
assert 'snapshot.count == 1 || DYYYCommentIsExplicitList(source)' in scope
assert scope.count('save(snapshot);') == 1 and scope.count('save(@[image]);') == 1
assert 'current[i] != snapshot[i]' in scope and 'bound != comment' in scope
assert scope.index('DYYYGetBool(') < scope.index('saveCommentImages:selected')
assert 'DYYYMediaChooserSheet showWithItems:items' in scope
print('PASS comment selection: typed source, single call site, no raw offset or sentinel, snapshot only')

if sys.platform != 'darwin':
    sys.exit(0)

# Foundation 运行真实的取图和闭包；只用替身记录选择、提示和下载调用，不接相册。
program = r'''
#import <Foundation/Foundation.h>
#include <assert.h>
static BOOL enabled = YES;
#define DYYYGetBool(key) enabled
@interface AWECommentModel : NSObject
@property(nonatomic,strong) NSArray *imageList;
@end
@implementation AWECommentModel @end
@interface AWECommentLongPressPanelParam : NSObject
@property(nonatomic,strong) AWECommentModel *selectdComment;
@property(nonatomic,copy) NSDictionary *extraParams;
@end
@implementation AWECommentLongPressPanelParam @end
@interface AWECommentLongPressPanelContext : AWECommentLongPressPanelParam @end
@implementation AWECommentLongPressPanelContext @end
@interface DYYYUtils : NSObject @end
@implementation DYYYUtils
+ (void)showToast:(NSString *)msg { assert(msg.length > 0); }
@end
static NSArray *saved;
static int requests;
@interface DYYYManager : NSObject @end
@implementation DYYYManager
+ (void)saveCommentImages:(NSArray *)value completion:(void (^)(NSInteger,NSInteger,NSInteger))done {
    saved = value; ++requests; done(value.count,0,0);
}
@end
@interface DYYYMediaChooserItem : NSObject
@property(nonatomic,copy) void (^handler)(void);
@end
@implementation DYYYMediaChooserItem
+ (instancetype)itemWithTitle:(NSString *)title handler:(void (^)(void))action {
    DYYYMediaChooserItem *obj = [self new]; obj.handler = action; return obj;
}
@end
static NSArray<DYYYMediaChooserItem *> *sheet;
@interface DYYYMediaChooserSheet : NSObject @end
@implementation DYYYMediaChooserSheet
+ (void)showWithItems:(NSArray *)items { assert(!sheet); sheet = [items copy]; }
@end
''' + scope + r'''
int main(void) { @autoreleasepool {
    AWECommentModel *c = [AWECommentModel new];
    AWECommentLongPressPanelParam *p = [AWECommentLongPressPanelParam new];
    p.selectdComment = c;
    NSArray *images = @[[NSObject new], [NSObject new], [NSObject new]];
    assert(DYYYSelectedMenuComment(nil,p) == c);
    void (^run)(id) = ^(id marker) {
        requests = 0; saved = nil; sheet = nil; p.selectdComment = c;
        p.extraParams = marker ? @{@"is_pic_inflow":marker} : @{};
        DYYYRequestCommentImages(c, c.imageList, p);
    };
    c.imageList = @[]; run(@1); assert(!requests && !sheet);
    c.imageList = @[images[0]]; run(nil); assert(requests == 1 && saved[0] == images[0] && !sheet);
    c.imageList = images;
    for(id marker in @[@0, @"0"]) { run(marker); assert(requests == 1 && [saved isEqual:images] && !sheet); }
    for(id marker in @[@1, @"1", @(-1), @2, @0.5, @"", @"0x", [NSNull null], @[]]) {
        for(NSUInteger i=0;i<images.count;i++) {
            run(marker); assert(!requests && sheet.count == 3);
            sheet[i].handler(); assert(requests == 1 && saved.count == 1 && saved[0] == images[i]);
        }
    }
    run(nil); assert(!requests && sheet.count == 3); sheet = nil; assert(!requests);
    run(@1); c.imageList = @[images[2], images[1], images[0]]; sheet[0].handler(); assert(!requests);
    c.imageList = images; run(@1); c.imageList = @[]; sheet[1].handler(); assert(!requests);
    c.imageList = images; run(@1); p.selectdComment = [AWECommentModel new]; sheet[0].handler(); assert(!requests);
    run(@1); enabled = NO; sheet[2].handler(); assert(!requests);
} return 0; }
'''
with tempfile.TemporaryDirectory() as work:
    exe = Path(work) / 'scope'
    subprocess.run(['xcrun','--sdk','macosx','clang++','-x','objective-c++','-std=c++11',
                    '-fobjc-arc','-fblocks','-','-framework','Foundation','-o',str(exe)],
                   input=program, text=True, check=True)
    subprocess.run([str(exe)], check=True, timeout=15)
print('PASS comment selection Foundation: first/middle/last, list, malformed/missing source, cancel, rebind, disabled')

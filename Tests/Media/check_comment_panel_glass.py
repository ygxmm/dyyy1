#!/usr/bin/env python3
"""Source contracts plus portable tests of the production comment sizing policy."""
from pathlib import Path
import os, re, subprocess, tempfile, unittest
R = Path(__file__).resolve().parents[2]
F = R / 'Sources/Features'
X = (R/'DYYY.xm').read_text()
M = (R/'Makefile').read_text()
G = (F/'DYYYCommentGlass.m').read_text() if (F/'DYYYCommentGlass.m').exists() else ''
C = (F/'DYYYFullscreenCoordinator.m').read_text()

def hook(name):
    blocks = re.findall(r'(?ms)^%hook '+name+r'\s*$(.*?)^%end\s*$', X)
    assert len(blocks) == 1, name
    return blocks[0]

class Panel(unittest.TestCase):
    def test_no_v714_solid_writeback(self):
        b = hook('AWEBaseListViewController')
        self.assertNotIn('self.view.backgroundColor = originalBackground', b)
        self.assertIn('DYYYCommentGlassLayout(self)', b)
        self.assertEqual(G.count('applyBlurEffectToView:'),1)
        self.assertIn('DYYYCommentBlurTransparent',G)
        for unit in ('DYYYCommentGlass.m','DYYYCommentMetadataGlass.m'):
            self.assertEqual(M.count('Sources/Features/'+unit),1)
    def test_bound_surfaces(self):
        for token in ('CommentContainerInnerViewController','AWECommentPanelListSwiftImpl.CommentViewController',
                      'AWEListKitMagicCollectionView','root.subviews','isDescendantOfView:',
                      'DYYYCommentMetadataApply','DYYYCommentMetadataRelease','prepareForReuse',
                      'DYYYEnableCommentBlur','NSThread.isMainThread','removeFromSuperview'):
            self.assertIn(token,G)
        self.assertIn('DYYYCommentGlassListLayout',hook('AWEListKitMagicCollectionView'))
        self.assertIn('DYYYCommentGlassEnd',hook('AWECommentContainerViewController'))
        self.assertNotIn('DYYYCommentGlass',hook('UIView'))
    def test_native_expansion_only(self):
        for token in ('CommentContainerInnerViewHolder','enterFullScreen','exitFullScreen','heightForSectionController:',
                      'AWETabContainerSectionController','DYYYEnableFullScreen','safeAreaInsets.top','invalidateLayout',
                      'CommentPanelMagnifyButton','CommentPanelShrinkButton','d24@0:8@16','v16@0:8',
                      'DYYYCommentGlassSectionHeight','AWECommentFullScreenContainerViewController'):
            self.assertIn(token,G)
        self.assertIn('DYYYCommentGlassOwnsExpansion',C)
        for token in ('currentVideoFrameImage','getVideoScreenShot','snapshotView','UIImageView',
                      'renderInContext','drawViewHierarchy','pushViewController','setViewControllers:',
                      'dispatch_after','NSTimer','clearBackgroundRecursively','player.frame =', 'player.transform ='):
            self.assertNotIn(token,G)
    def test_real_policy(self):
        self.assertTrue((F/'DYYYCommentGlassPolicy.h').exists())
        code = '''#include "DYYYCommentGlassPolicy.h"
#include <assert.h>
int main(void){
#define H DYYYCommentGlassSectionHeight
assert(H(539.36,539.36,753)==753);
assert(H(753,539.36,753)==753);
assert(H(88,539.36,753)==88);
assert(H(438,438,438)==438);
assert(H(438,438,420)==438);
assert(H(438,438,NAN)==438);
assert(H(438,INFINITY,760)==438);
assert(H(0,0,760)==0);
assert(H(533.3333,533.34,726)==726);
assert(H(645,645,785)==785);
assert(H(521,523,753)==521);
assert(isnan(H(NAN,500,600)));
return 0;}'''
        with tempfile.TemporaryDirectory() as temp:
            path = str(Path(temp)/'policy')
            subprocess.run([os.environ.get('CC','cc'),'-std=c11','-x','c','-I',str(F),'-','-o',path,'-lm'],input=code,text=True,check=True)
            subprocess.run([path],check=True)

if __name__=='__main__':unittest.main()

#import "DYYYFullscreenGeometry.h"
#import <math.h>

@implementation DYYYFullscreenGeometry
+ (CGRect)translateRect:(CGRect)rect fromReference:(CGRect)previous toReference:(CGRect)current {
    if (CGRectIsNull(rect) || CGRectIsInfinite(rect) || CGRectIsEmpty(previous) || CGRectIsInfinite(previous) ||
        CGRectIsEmpty(current) || CGRectIsInfinite(current) ||
        fabs(previous.size.width - current.size.width) > 0.5 || fabs(previous.size.height - current.size.height) > 0.5) return CGRectNull;
    // 基准来自稳定的 Feed cell，只抵消翻页位移，不继承评论内部宿主的缩放。
    return CGRectOffset(rect, current.origin.x - previous.origin.x, current.origin.y - previous.origin.y);
}
+ (BOOL)isUsablePlayerFrame:(CGRect)frame {
    return !CGRectIsNull(frame) && !CGRectIsInfinite(frame) && frame.size.width > 0 && frame.size.height > 0 &&
        isfinite(frame.origin.x) && isfinite(frame.origin.y) && isfinite(frame.size.width) && isfinite(frame.size.height);
}
+ (BOOL)isCompensatedDetailZoom:(CGAffineTransform)zoom local:(CGRect)local viewport:(CGRect)viewport
                        topLeft:(CGPoint)tl topRight:(CGPoint)tr bottomLeft:(CGPoint)bl bottomRight:(CGPoint)br {
    // 不能比较 a == d：同一次等比缩放的两个分量可能只差一次浮点舍入。
    if (!(zoom.a > 0 && zoom.a < 1 && zoom.d > 0 && zoom.d < 1) ||
        zoom.b != 0 || zoom.c != 0 || !isfinite(zoom.tx) || !isfinite(zoom.ty) ||
        fabs(zoom.a - zoom.d) > 1e-6 * fmax(zoom.a, zoom.d) ||
        ![self isUsablePlayerFrame:local] || ![self isUsablePlayerFrame:viewport]) return NO;
    const CGFloat tolerance = 0.5;
    if (fabs(local.size.width - viewport.size.width) >= tolerance ||
        fabs(local.size.height - viewport.size.height) >= tolerance) return NO;
    // 包围盒相同也可能是镜像或旋转，逐角按原方向核对。NaN 不得通过。
    CGFloat left = CGRectGetMinX(viewport), right = CGRectGetMaxX(viewport);
    CGFloat top = CGRectGetMinY(viewport), bottom = CGRectGetMaxY(viewport);
    return fabs(tl.x - left) <= tolerance && fabs(tl.y - top) <= tolerance &&
           fabs(tr.x - right) <= tolerance && fabs(tr.y - top) <= tolerance &&
           fabs(bl.x - left) <= tolerance && fabs(bl.y - bottom) <= tolerance &&
           fabs(br.x - right) <= tolerance && fabs(br.y - bottom) <= tolerance;
}
+ (BOOL)awaitsNativePlayerFrame:(BOOL)awaiting adjusted:(BOOL)adjusted current:(CGRect)current lastApplied:(CGRect)lastApplied {
    // 清掉缓存资格不会清掉视图上的旧结果；必须一直等到本上下文可信的原生输入。
    return (awaiting || adjusted) && CGRectEqualToRect(current, lastApplied);
}
+ (CGRect)nativePlayerFrameForLayout:(CGRect)current savedNative:(CGRect)native lastApplied:(CGRect)lastApplied adjusted:(BOOL)adjusted {
    return adjusted && CGRectEqualToRect(current, lastApplied) && [self isUsablePlayerFrame:native] ? native : current;
}
+ (CGRect)aspectFit:(CGSize)media inRect:(CGRect)viewport {
    if (!isfinite(media.width) || !isfinite(media.height) || media.width <= 0 || media.height <= 0 ||
        CGRectIsEmpty(viewport) || CGRectIsNull(viewport)) return CGRectNull;
    CGFloat scale = MIN(viewport.size.width / media.width, viewport.size.height / media.height);
    CGSize size = CGSizeMake(media.width * scale, media.height * scale);
    return CGRectMake(CGRectGetMidX(viewport) - size.width / 2, CGRectGetMidY(viewport) - size.height / 2, size.width, size.height);
}
+ (CGAffineTransform)aspectFitTransformForBounds:(CGRect)bounds contentRect:(CGRect)content center:(CGPoint)center inRect:(CGRect)viewport {
    CGRect fit = [self aspectFit:content.size inRect:viewport];
    if (CGRectIsNull(fit)) return CGAffineTransformIdentity;
    CGFloat scale = fit.size.width / content.size.width;
    return CGAffineTransformMake(scale, 0, 0, scale,
                                 CGRectGetMidX(fit) - center.x - (CGRectGetMidX(content) - CGRectGetMidX(bounds)) * scale,
                                 CGRectGetMidY(fit) - center.y - (CGRectGetMidY(content) - CGRectGetMidY(bounds)) * scale);
}
+ (CGRect)unoccludedViewport:(CGRect)viewport top:(CGFloat)top panel:(CGRect)panel gap:(CGFloat)gap {
    CGFloat bottom = CGRectGetMaxY(viewport);
    top = MAX(top, CGRectGetMinY(viewport));
    if (!CGRectIsNull(panel) && CGRectIntersectsRect(viewport, panel)) bottom = MIN(bottom, CGRectGetMinY(panel) - gap);
    if (bottom <= top) return CGRectNull;
    return CGRectMake(viewport.origin.x, top, viewport.size.width, bottom - top);
}

@end

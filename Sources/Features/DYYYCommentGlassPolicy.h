#pragma once
#include <math.h>

// Return an absolute target only for the observed folded body, never a second delta.
static inline double DYYYCommentGlassSectionHeight(double native, double folded, double expanded) {
    if (!isfinite(native) || !isfinite(folded) || !isfinite(expanded) ||
        folded <= 0 || expanded <= folded || fabs(native - folded) > 0.5) return native;
    return expanded;
}

// 根与正文分别由 holder 和列表控制器消费，不能把两者都改为分区高度。
typedef struct {
    double root, rows;
} DYYYListHeights;
typedef struct {
    DYYYListHeights before, applied;
} DYYYListHeightChange;

static inline int DYYYCommentGlassPlanHeights(DYYYListHeights native, double folded, double target,
                                              double rows, DYYYListHeightChange *out) {
    if (!out || !isfinite(native.root) || !isfinite(native.rows) || !isfinite(folded) ||
        !isfinite(target) || !isfinite(rows) || folded <= 0 || rows <= 0 || rows > folded + .5 ||
        native.root <= 0 || native.rows <= 0 || native.rows > native.root + .5 ||
        fabs(native.root - folded) > .1 || fabs(native.rows - rows) > .1) return 0;
    double delta = target - folded;
    DYYYListHeights applied = {native.root + delta, native.rows + delta};
    if (delta <= 1 || !isfinite(applied.root) || !isfinite(applied.rows) ||
        applied.root <= native.root || applied.rows <= native.rows) return 0;
    out->before = native;
    out->applied = applied;
    return 1;
}

// 同一绑定也可能被键盘等原生逻辑重新布局，按字段精确交还，不覆盖新值。
static inline DYYYListHeights DYYYCommentGlassReturnHeights(DYYYListHeightChange change,
                                                           DYYYListHeights current) {
    if (current.root == change.applied.root) current.root = change.before.root;
    if (current.rows == change.applied.rows) current.rows = change.before.rows;
    return current;
}

// 只允许同一展开框顶边精确回到折叠起点的原生回弹；宽高、横向位置和其他变形都拒绝。
typedef enum {
    DYYYGlassPanelFrameReject,
    DYYYGlassPanelFrameTarget,
    DYYYGlassPanelFrameFoldedTop
} DYYYCommentGlassPanelFrameAction;

static inline DYYYCommentGlassPanelFrameAction DYYYCommentGlassPanelFrame(
        double x, double y, double width, double height,
        double foldedX, double foldedY, double targetX, double targetY,
        double targetWidth, double targetHeight) {
    // 只忽略坐标运算的浮点尾差，不把一物理像素的移动当作原位。
    const double tolerance = 1e-5;
    if (!isfinite(x) || !isfinite(y) || !isfinite(width) || !isfinite(height) ||
        !isfinite(foldedX) || !isfinite(foldedY) || !isfinite(targetX) || !isfinite(targetY) ||
        !isfinite(targetWidth) || !isfinite(targetHeight) || targetWidth <= 0 || targetHeight <= 0 ||
        width <= 0 || height <= 0 || foldedY - targetY <= 1 ||
        fabs(foldedX - targetX) > tolerance || fabs(x - targetX) > tolerance ||
        fabs(width - targetWidth) > tolerance || fabs(height - targetHeight) > tolerance)
        return DYYYGlassPanelFrameReject;
    if (fabs(y - targetY) <= tolerance) return DYYYGlassPanelFrameTarget;
    if (fabs(y - foldedY) <= tolerance) return DYYYGlassPanelFrameFoldedTop;
    return DYYYGlassPanelFrameReject;
}

// 原生列表可能保留输入区。要求列表与面板增长量一致，不能把原有底距当作未铺满。
static inline int DYYYCommentGlassRowsFit(double folded, double target, double before, double after,
                                         double oldBottom, double newBottom) {
    return isfinite(folded) && isfinite(target) && isfinite(before) && isfinite(after) &&
        isfinite(oldBottom) && isfinite(newBottom) && before > 0 && after > 0 && target > folded &&
        folded > 0 && before <= folded + 1 && after <= target + 1 && oldBottom >= -1 && newBottom >= -1 &&
        fabs(oldBottom - newBottom) <= 1 && fabs((after - before) - (target - folded)) <= 1;
}

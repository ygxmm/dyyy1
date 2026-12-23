#pragma once
#include <math.h>

// Return an absolute target only for the observed folded body, never a second delta.
static inline double DYYYCommentGlassSectionHeight(double native, double folded, double expanded) {
    if (!isfinite(native) || !isfinite(folded) || !isfinite(expanded) ||
        folded <= 0 || expanded <= folded || fabs(native - folded) > 0.5) return native;
    return expanded;
}

// 父容器须先到达目标。子视图只有处在前一合法高度时才允许补一次同步。
typedef enum {
    DYYYGlassReject, DYYYGlassAlreadyFits, DYYYGlassSyncHeight
} DYYYGlassHeightAction;
static inline DYYYGlassHeightAction DYYYCommentGlassHeightAction(double previous, double target,
                                                                double host, double current) {
    if (!isfinite(previous) || !isfinite(target) || !isfinite(host) || !isfinite(current) ||
        previous <= 0 || target <= 0 || host <= 0 || current <= 0 || fabs(host - target) > 1)
        return DYYYGlassReject;
    if (fabs(current - host) <= 1) return DYYYGlassAlreadyFits;
    return fabs(current - previous) <= 1 ? DYYYGlassSyncHeight : DYYYGlassReject;
}

// 原生列表可能保留输入区。要求列表与面板增长量一致，不能把原有底距当作未铺满。
static inline int DYYYCommentGlassRowsFit(double folded, double target, double before, double after,
                                         double oldBottom, double newBottom) {
    return isfinite(folded) && isfinite(target) && isfinite(before) && isfinite(after) &&
        isfinite(oldBottom) && isfinite(newBottom) && before > 0 && after > 0 && target > folded &&
        folded > 0 && before <= folded + 1 && after <= target + 1 && oldBottom >= -1 && newBottom >= -1 &&
        fabs(oldBottom - newBottom) <= 1 && fabs((after - before) - (target - folded)) <= 1;
}

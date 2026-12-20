#pragma once
#include <math.h>

// Return an absolute target only for the observed folded body, never a second delta.
static inline double DYYYCommentGlassSectionHeight(double native, double folded, double expanded) {
    if (!isfinite(native) || !isfinite(folded) || !isfinite(expanded) ||
        folded <= 0 || expanded <= folded || fabs(native - folded) > 0.5) return native;
    return expanded;
}

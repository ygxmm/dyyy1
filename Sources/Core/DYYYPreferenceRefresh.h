#pragma once
#include <dispatch/dispatch.h>
#include <stdatomic.h>
#include <stdbool.h>

// 每个消费者独占一个静态标记。只合并读取最新偏好的任务，不合并需要逐次交付的事件。
static inline void DYYYQueuePreferenceRefresh(atomic_bool *pending, dispatch_block_t refresh) {
    if (atomic_exchange(pending, true)) return;
    dispatch_async(dispatch_get_main_queue(), ^{
        // 先开放下一次投递；消费时如果发生新写入，仍能读到最后的值。
        atomic_store(pending, false);
        refresh();
    });
}

#!/usr/bin/env python3
"""独立规格模型，不执行生产 UIKit；用于反例与事件顺序，不计作生产测试。"""
from dataclasses import dataclass, field
import math
import unittest


@dataclass
class Leaf:
    hidden: bool = False
    dyyy_whole_item: bool = False
    label_only: bool = False
    owned_hidden: bool = False
    button_binding: object = None
    hidden_token: object = None
    writes: int = 0


@dataclass
class Row:
    binding: object
    known: bool = True
    hidden: bool = False
    height: float = 64.0
    leaves: list = field(default_factory=list)
    # 这是物理约束状态清单，不是 UIKit row.constraints 的 installed 集合。
    constraints: dict = field(default_factory=lambda: {
        'top8': (1000, True), 'bottom12': (1000, True),
        'mute44': (1000, True), 'width44': (1000, True),
        'external': (1000, True), 'optional': (750, True)})
    active_replacements: set = field(default_factory=set)
    owned: object = None  # 逻辑绑定与约束快照；不等于物理 hidden 撤销权。
    hidden_token: object = None
    writes: int = 0


def native_hidden_write(row, hidden):
    # 即使 YES -> YES 也由新写者取得资源；仅比较值不足以证明可恢复。
    row.hidden_token = None
    row.hidden = hidden
    if isinstance(row, Leaf):
        row.button_binding = None
        row.owned_hidden = False


def release_physical_hidden(row):
    if row.hidden_token is not None and row.hidden:
        row.hidden = False
        row.writes += 1
    row.hidden_token = None


def release_owned(row):
    _, saved = row.owned
    row.owned = None
    release_physical_hidden(row)
    # 同物理边界的未变增量可撤销；新 active 替代/快照变化则让权。
    for key, original in saved.items():
        if key not in row.active_replacements and row.constraints.get(key) == (1000, False):
            row.constraints[key] = original
            row.writes += 1


def refresh_tracked_buttons(row):
    # 按钮租约不依附 row.owned；只撤回仍持有的物理 hidden token。
    for leaf in row.leaves:
        if leaf.button_binding is not None and leaf.button_binding is not row.binding:
            leaf.button_binding = None
            leaf.owned_hidden = False
            release_physical_hidden(leaf)


def synchronize(row, current_binding):
    """绑定管提交，物理 token 管撤销；旧回调不能提交当前绑定。"""
    if current_binding is not row.binding:
        return
    refresh_tracked_buttons(row)
    if row.owned and row.owned[0] is not current_binding:
        release_owned(row)  # 撤销物理增量，不回放旧作品 frame/布局结果。
    content = [leaf for leaf in row.leaves if not leaf.label_only]
    collapse = (row.known and any(leaf.dyyy_whole_item and leaf.owned_hidden for leaf in content)
                and bool(content) and all(leaf.hidden for leaf in content))
    if collapse:
        if row.owned or row.hidden:
            return
        saved = {key: row.constraints[key] for key in ('top8', 'bottom12')
                 if row.constraints.get(key) == (1000, True)}
        row.owned = (current_binding, saved)
        row.hidden_token = object()
        row.hidden = True
        row.writes += 1
        for key in saved:
            row.constraints[key] = (1000, False)
            row.writes += 1
    elif row.owned:
        release_owned(row)


def effective_height(rows, spacing=0.0):
    heights = [row.height for row in rows if not row.hidden and
               math.isfinite(row.height) and row.height > 0]
    return sum(heights) + max(len(heights) - 1, 0) * spacing


class RightStackIndependentModelTests(unittest.TestCase):
    def mute(self, **changes):
        row = Row(object(), leaves=[Leaf(hidden=True, dyyy_whole_item=True, owned_hidden=True)])
        for key, value in changes.items():
            setattr(row, key, value)
        return row

    def test_observed_sole_mute_collapses_64pt_wrapper(self):
        row = self.mute()
        self.assertEqual(8 + 44 + 12, row.height)
        synchronize(row, row.binding)
        self.assertTrue(row.hidden)
        self.assertEqual(effective_height([row]), 0)
        self.assertTrue(all(row.constraints[key] == (1000, False)
                            for key in ('top8', 'bottom12')))
        self.assertEqual(row.constraints['mute44'], (1000, True))
        self.assertEqual(row.constraints['width44'], (1000, True))
        self.assertEqual(row.constraints['external'], (1000, True))
        self.assertEqual(row.constraints['optional'], (750, True))

    def test_observed_geometry_arithmetic_not_uikit_execution(self):
        # 2026-12-17 experiment.log 的输入；只是规格算术，不重演 UIKit。
        rows = [Row(object(), height=h) for h in (85, 69, 69, 69, 73)] + [self.mute()]
        before_order = tuple(map(id, rows))
        before_heights = [row.height for row in rows[:5]]
        before = effective_height(rows)
        synchronize(rows[-1], rows[-1].binding)
        after = effective_height(rows)
        self.assertEqual((before, after), (429, 365))
        scale = 0.8
        self.assertAlmostEqual((before - before * scale) / 2, 42.9)
        self.assertAlmostEqual((after - after * scale) / 2, 36.5)
        self.assertAlmostEqual((before - after) * scale, 51.2)
        self.assertEqual(tuple(map(id, rows)), before_order)
        self.assertEqual([row.height for row in rows[:5]], before_heights)
        rows[-1].leaves[0].dyyy_whole_item = False
        synchronize(rows[-1], rows[-1].binding)
        self.assertEqual(effective_height(rows), 429)
        self.assertEqual(rows[-1].constraints['top8'], (1000, True))
        self.assertEqual(rows[-1].constraints['bottom12'], (1000, True))

    def test_unknown_row_is_not_claimed(self):
        row = self.mute(known=False)
        synchronize(row, row.binding)
        self.assertFalse(row.hidden)
        self.assertIsNone(row.owned)
        self.assertEqual(row.writes, 0)

    def test_native_only_hidden_leaf_is_not_enough(self):
        row = self.mute(leaves=[Leaf(hidden=True)])
        synchronize(row, row.binding)
        self.assertFalse(row.hidden)
        self.assertIsNone(row.owned)

    def test_requested_but_native_prehidden_leaf_not_owned(self):
        row = self.mute(leaves=[Leaf(hidden=True, dyyy_whole_item=True)])
        synchronize(row, row.binding)
        self.assertFalse(row.hidden)
        self.assertIsNone(row.owned)
        self.assertEqual(row.writes, 0)

    def test_already_native_hidden_wrapper_is_not_owned_or_restored(self):
        row = self.mute(hidden=True)
        original = dict(row.constraints)
        synchronize(row, row.binding)
        row.leaves[0].dyyy_whole_item = False
        synchronize(row, row.binding)
        self.assertTrue(row.hidden)
        self.assertIsNone(row.owned)
        self.assertEqual(row.constraints, original)
        self.assertEqual(row.writes, 0)

    def test_share_label_only_hide_keeps_icon_row_and_height(self):
        row = self.mute(height=73, leaves=[Leaf(), Leaf(True, True, True)])
        synchronize(row, row.binding)
        self.assertFalse(row.hidden)
        self.assertEqual(effective_height([row]), 73)
        self.assertEqual(row.writes, 0)

    def test_visible_sibling_vetoes_whole_row_collapse(self):
        row = self.mute()
        row.leaves.append(Leaf())
        synchronize(row, row.binding)
        self.assertFalse(row.hidden)
        self.assertEqual(row.writes, 0)

    def test_hidden_unknown_peer_does_not_count_as_explicit_hide(self):
        row = self.mute(leaves=[Leaf(True), Leaf(True)])
        synchronize(row, row.binding)
        self.assertFalse(row.hidden)

    def test_disable_restores_exact_owned_changes_once(self):
        row = self.mute()
        original = dict(row.constraints)
        synchronize(row, row.binding)
        row.leaves[0].dyyy_whole_item = False
        synchronize(row, row.binding)
        self.assertFalse(row.hidden)
        self.assertEqual(row.constraints, original)
        writes = row.writes
        synchronize(row, row.binding)
        self.assertEqual(row.writes, writes)

    def test_layout_repetition_is_idempotent(self):
        row = self.mute()
        synchronize(row, row.binding)
        first = (row.hidden, dict(row.constraints), row.writes)
        for _ in range(20):
            synchronize(row, row.binding)
        self.assertEqual((row.hidden, row.constraints, row.writes), first)

    def test_native_constraint_rewrite_is_not_overwritten_on_disable(self):
        row = self.mute()
        synchronize(row, row.binding)
        row.constraints['top8'] = (751, False)
        row.constraints.pop('bottom12')
        row.hidden = False
        row.leaves[0].dyyy_whole_item = False
        synchronize(row, row.binding)
        self.assertFalse(row.hidden)
        self.assertEqual(row.constraints['top8'], (751, False))
        self.assertNotIn('bottom12', row.constraints)
        self.assertEqual(row.constraints['mute44'], (1000, True))

    def test_active_same_anchor_replacement_vetoes_old_constraint_restore(self):
        row = self.mute()
        synchronize(row, row.binding)
        row.active_replacements.add('top8')
        row.leaves[0].dyyy_whole_item = False
        synchronize(row, row.binding)
        self.assertEqual(row.constraints['top8'], (1000, False))
        self.assertEqual(row.constraints['bottom12'], (1000, True))
        self.assertEqual(row.active_replacements, {'top8'})
        self.assertFalse(row.hidden)

    def test_same_binding_native_same_yes_cancels_hidden_restore_right(self):
        row = self.mute()
        synchronize(row, row.binding)
        native_hidden_write(row, True)
        row.leaves[0].dyyy_whole_item = False
        synchronize(row, row.binding)
        self.assertTrue(row.hidden)
        self.assertIsNone(row.hidden_token)
        self.assertEqual(row.constraints['top8'], (1000, True))

    def test_reuse_without_native_write_releases_only_physical_own_hidden(self):
        row = self.mute()
        synchronize(row, row.binding)
        row.binding = object()
        row.leaves = [Leaf()]
        row.constraints['top8'] = (800, True)
        synchronize(row, row.binding)
        self.assertFalse(row.hidden)  # 不能因 hard sameBinding 门槛留下死行。
        self.assertIsNone(row.hidden_token)
        self.assertIsNone(row.owned)
        self.assertEqual(row.constraints['top8'], (800, True))
        self.assertEqual(row.constraints['bottom12'], (1000, True))

    def test_reuse_drops_old_ownership_without_replaying_snapshot(self):
        row = self.mute()
        old = row.binding
        synchronize(row, old)
        row.binding = object()
        native_hidden_write(row, True)  # B 同值 YES 也撤销 A 的物理 hidden token。
        row.constraints['top8'] = (800, True)
        row.leaves[0].dyyy_whole_item = False
        synchronize(row, row.binding)
        self.assertTrue(row.hidden)
        self.assertEqual(row.constraints['top8'], (800, True))
        self.assertIsNone(row.owned)
        writes = row.writes
        synchronize(row, old)  # A 迟到，不能覆盖 B。
        self.assertEqual(row.writes, writes)

    def test_a_b_a_new_binding_rejects_first_a(self):
        row = self.mute()
        first_a = row.binding
        synchronize(row, first_a)
        row.binding = object()
        row.hidden = False
        row.leaves = [Leaf()]
        synchronize(row, row.binding)
        row.binding = object()  # 同名作品 A 也必须是新绑定。
        snapshot = (row.hidden, dict(row.constraints), row.writes)
        synchronize(row, first_a)
        self.assertEqual((row.hidden, row.constraints, row.writes), snapshot)

    def test_uncollapsed_button_lease_reuse_to_unknown_without_leaf_layout(self):
        for blocker in ('native-hidden-row', 'visible-sibling'):
            for entry in ('stack-reflow', 'defaults'):
                for native_leaf_yes in (False, True):
                    with self.subTest(blocker=blocker, entry=entry, native_leaf_yes=native_leaf_yes):
                        row = Row(object(), hidden=blocker == 'native-hidden-row')
                        leaf = Leaf(hidden=True, dyyy_whole_item=True, owned_hidden=True,
                                    button_binding=row.binding, hidden_token=object())
                        row.leaves = [leaf] + ([Leaf()] if blocker == 'visible-sibling' else [])
                        original = dict(row.constraints)
                        synchronize(row, row.binding)
                        self.assertIsNone(row.owned)  # A 只取得按钮租约，未取得 row 租约。
                        if entry == 'defaults':
                            refresh_tracked_buttons(row)
                        self.assertTrue(leaf.hidden)  # 同绑定刷新不能误撤销。
                        self.assertIs(leaf.button_binding, row.binding)
                        self.assertIsNotNone(leaf.hidden_token)
                        # 原 row/button A -> 未受管 B；只显示 row，不跑 leaf layout。
                        row.binding = object()
                        row.known = False
                        native_hidden_write(row, False)
                        if native_leaf_yes:
                            native_hidden_write(leaf, True)  # 同值 YES 也必须尊重宿主撤权。
                        if entry == 'stack-reflow':
                            synchronize(row, row.binding)
                        else:
                            refresh_tracked_buttons(row)
                        self.assertEqual(leaf.hidden, native_leaf_yes)
                        self.assertEqual(leaf.writes, 0 if native_leaf_yes else 1)
                        self.assertIsNone(leaf.button_binding)
                        self.assertIsNone(leaf.hidden_token)
                        self.assertFalse(leaf.owned_hidden)
                        self.assertFalse(row.hidden)
                        self.assertIsNone(row.owned)
                        self.assertEqual(row.constraints, original)
                        self.assertEqual(row.writes, 0)
                        if entry == 'stack-reflow':
                            synchronize(row, row.binding)
                        else:
                            refresh_tracked_buttons(row)
                        self.assertEqual(leaf.writes, 0 if native_leaf_yes else 1)

    def test_native_order_and_siblings_are_unchanged(self):
        rows = [Row(object(), height=69, leaves=[Leaf()]), self.mute(),
                Row(object(), height=73, leaves=[Leaf()])]
        before = tuple(map(id, rows))
        for row in rows:
            synchronize(row, row.binding)
        self.assertEqual(tuple(map(id, rows)), before)
        self.assertFalse(rows[0].hidden)
        self.assertFalse(rows[2].hidden)
        self.assertEqual(effective_height(rows, spacing=3), 145)

    def test_scale_reads_only_visible_finite_height_and_writes_nothing(self):
        rows = [Row(object(), height=69), self.mute(), Row(object(), height=73),
                Row(object(), height=float('nan')), Row(object(), height=-1)]
        synchronize(rows[1], rows[1].binding)
        before = [(row.hidden, dict(row.constraints), row.writes) for row in rows]
        height = effective_height(rows)
        self.assertEqual(height, 142)
        self.assertAlmostEqual((height - height * 0.8) / 2, 14.2)
        self.assertEqual([(row.hidden, row.constraints, row.writes) for row in rows], before)


if __name__ == '__main__':
    unittest.main(verbosity=2)

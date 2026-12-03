#!/usr/bin/env python3
"""41.3 header compatibility regressions for the active DYYY layout hooks.

The class-dump is an external, user-provided 41.3.0 reference. Point
DYYY_413_CLASSDUMP at its AwemeCore directory (or page/classes) when it is not
at the Minis shared-storage default.
"""
from __future__ import annotations

import os
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UMBRELLA = ROOT / "Sources/Core/AwemeHeaders.h"
HOOKS = ROOT / "DYYY.xm"
CLASS_FILES = {
    "AWEFeedLayoutContainer": "AWEFeedLayoutContainer.h",
    "AWEStoryContainerCollectionView": "AWEStoryContainerCollectionView.h",
    "AWEAwemeDetailTableViewController": "AWEAwemeDetailTableViewController.h",
    "AWEAwemeDetailTableView": "AWEAwemeDetailTableView.h",
}
DEFAULT_DUMP = Path("/var/minis/shared/classdump413/page/classes/AwemeCore")


def interface_block(text: str, name: str) -> str:
    match = re.search(
        rf"(?m)^\s*@interface\s+{re.escape(name)}\s*:[^\n]+", text
    )
    if not match:
        raise AssertionError(f"missing @interface for {name}")
    end = text.find("@end", match.end())
    if end < 0:
        raise AssertionError(f"unterminated @interface for {name}")
    return text[match.start() : end + len("@end")]


def superclass(text: str, name: str) -> str:
    match = re.search(
        rf"(?m)^\s*@interface\s+{re.escape(name)}\s*:\s*([A-Za-z_][A-Za-z_0-9]*)",
        text,
    )
    if not match:
        raise AssertionError(f"missing superclass for {name}")
    return match.group(1)


def property_line(block: str, name: str) -> str:
    matches = re.findall(
        rf"(?m)^\s*@property\b[^\n]*\b{re.escape(name)}\s*;\s*$", block
    )
    if len(matches) != 1:
        raise AssertionError(f"expected one property {name}; found {len(matches)}")
    return re.sub(r"\s+", " ", matches[0].strip())


def method_signature(text: str, selector: str) -> tuple[str, str, tuple[str, ...]]:
    found = []
    for line in text.splitlines():
        match = re.match(
            r"^\s*-\s*\(([^)]+)\)\s*(.+?)(?:\s*\{|;\s*$)", line
        )
        if not match:
            continue
        result = re.sub(r"\s+", "", match.group(1))
        tail = match.group(2).strip()
        if ":" in tail:
            args = re.findall(
                r"([A-Za-z_][A-Za-z_0-9]*):\s*\(([^)]+)\)(?:\s+[A-Za-z_][A-Za-z_0-9]*)?",
                tail,
            )
            if not args:
                continue
            parsed_selector = "".join(name + ":" for name, _ in args)
            types = tuple(re.sub(r"\s+", "", value) for _, value in args)
        else:
            parsed_selector = tail.split()[0]
            types = ()
        if parsed_selector == selector:
            found.append((result, parsed_selector, types))
    if not found:
        raise AssertionError(f"missing instance method ABI for {selector}")
    if len(set(found)) != 1:
        raise AssertionError(f"conflicting method ABIs for {selector}: {found}")
    return found[0]


def hook_block(text: str, class_name: str) -> str:
    match = re.search(rf"(?m)^%hook\s+{re.escape(class_name)}\s*$", text)
    if not match:
        raise AssertionError(f"missing Logos hook for {class_name}")
    end = text.find("%end", match.end())
    if end < 0:
        raise AssertionError(f"unterminated Logos hook for {class_name}")
    return text[match.start() : end]


class HeaderCompatibilityRegressions(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.umbrella = UMBRELLA.read_text(encoding="utf-8")
        cls.hooks = HOOKS.read_text(encoding="utf-8")
        configured = os.environ.get("DYYY_413_CLASSDUMP")
        candidates = [Path(configured).expanduser()] if configured else []
        candidates.extend(
            [
                DEFAULT_DUMP,
                ROOT / "research/headers/41.3.0",
                Path("/var/minis/shared/DYYY/research/headers/41.3.0"),
            ]
        )
        cls.dump_root = None
        for candidate in candidates:
            roots = [candidate]
            if candidate.name != "AwemeCore":
                roots.append(candidate / "AwemeCore")
                roots.append(candidate / "page/classes/AwemeCore")
            for root in roots:
                if all((root / filename).is_file() for filename in CLASS_FILES.values()):
                    cls.dump_root = root
                    break
            if cls.dump_root is not None:
                break
        if cls.dump_root is None:
            raise RuntimeError(
                "41.3 class-dump headers unavailable; set DYYY_413_CLASSDUMP "
                "to the directory containing the four AwemeCore headers"
            )
        cls.dumps = {
            name: (cls.dump_root / filename).read_text(encoding="utf-8")
            for name, filename in CLASS_FILES.items()
        }

    def test_story_collection_view_matches_41_3_superclass(self) -> None:
        name = "AWEStoryContainerCollectionView"
        self.assertEqual(superclass(self.dumps[name], name), "UICollectionView")
        self.assertEqual(superclass(self.umbrella, name), "UICollectionView")

    def test_detail_table_matches_41_3_parent_and_container_property(self) -> None:
        name = "AWEAwemeDetailTableView"
        self.assertEqual(superclass(self.dumps[name], name), "AWEFeedDataSafeTableView")
        self.assertEqual(superclass(self.umbrella, name), "AWEFeedDataSafeTableView")
        dump_property = property_line(interface_block(self.dumps[name], name), "containerVC")
        source_property = property_line(interface_block(self.umbrella, name), "containerVC")
        self.assertEqual(
            dump_property,
            "@property (nonatomic, weak) AWEAwemeDetailTableViewController *containerVC;",
        )
        self.assertEqual(source_property, dump_property)
        declaration = self.umbrella.find("@interface AWEAwemeDetailTableView :")
        forward = self.umbrella.find("@class AWEAwemeDetailTableViewController;")
        self.assertGreaterEqual(forward, 0, "typed containerVC needs a forward declaration")
        self.assertLess(forward, declaration, "forward declaration must precede its property")

    def test_detail_controller_margin_getter_exactly_matches_41_3(self) -> None:
        name = "AWEAwemeDetailTableViewController"
        block = interface_block(self.dumps[name], name)
        source_block = interface_block(self.umbrella, name)
        dump_property = property_line(block, "tableViewBottomMargin")
        source_property = property_line(source_block, "tableViewBottomMargin")
        self.assertEqual(
            dump_property,
            "@property (nonatomic, readonly, assign) double tableViewBottomMargin;",
        )
        self.assertEqual(source_property, dump_property)
        self.assertEqual(
            method_signature(block, "tableViewBottomMargin"),
            ("double", "tableViewBottomMargin", ()),
        )

    def test_unresolved_41_3_superclasses_are_not_fabricated_as_stubs(self) -> None:
        # Both parents are present in the external dump, but not in the compiled
        # umbrella. A forward @class alone cannot safely be used as a superclass.
        self.assertEqual(
            superclass(self.dumps["AWEFeedLayoutContainer"], "AWEFeedLayoutContainer"),
            "AWEFeedBaseContainer",
        )
        self.assertEqual(superclass(self.umbrella, "AWEFeedLayoutContainer"), "NSObject")
        self.assertEqual(
            superclass(
                self.dumps["AWEAwemeDetailTableViewController"],
                "AWEAwemeDetailTableViewController",
            ),
            "AWEShellViewController",
        )
        self.assertEqual(
            superclass(self.umbrella, "AWEAwemeDetailTableViewController"),
            "UIViewController",
        )
        for parent in ("AWEFeedBaseContainer", "AWEShellViewController"):
            self.assertNotRegex(
                self.umbrella,
                rf"(?m)^\s*@interface\s+{parent}\b",
                f"do not invent a superclass stub for {parent}",
            )

    def test_active_hook_selector_abis_match_41_3_class_dump(self) -> None:
        checks = (
            ("AWEFeedLayoutContainer", "tableViewBottomInsetForAllPlatform"),
            ("AWEStoryContainerCollectionView", "layoutSubviews"),
            ("AWEAwemeDetailTableView", "setFrame:"),
            ("AWEAwemeDetailTableView", "setContentInset:"),
            ("AWEAwemeDetailTableViewController", "tableViewBottomMargin"),
            ("AWEAwemeDetailTableViewController", "tableViewBottomInsetForAllPlatform"),
        )
        for class_name, selector in checks:
            with self.subTest(class_name=class_name, selector=selector):
                expected = method_signature(self.dumps[class_name], selector)
                actual = method_signature(hook_block(self.hooks, class_name), selector)
                self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)

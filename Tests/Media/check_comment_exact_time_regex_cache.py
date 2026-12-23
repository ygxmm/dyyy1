#!/usr/bin/env python3
"""检查评论精确时间正则缓存源码合同及代表文本等价性；不代替 Foundation/真机测试。"""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
SOURCE = (ROOT / "DYYY.xm").read_text(encoding="utf-8")
checks = 0


def check(ok, message):
    global checks
    print(("PASS" if ok else "FAIL") + " comment exact time regex: " + message)
    if not ok:
        raise SystemExit(1)
    checks += 1


def hook(name):
    matches = re.findall(r"^%hook " + re.escape(name) + r"\n.*?^%end$", SOURCE, re.M | re.S)
    check(len(matches) == 1, name + " 只有一处 Hook")
    return matches[0]


HELPER = r'''static NSRegularExpression *DYYYCommentExactTimePrefixRegex(void) {
    static NSRegularExpression *regex = nil;
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        regex = [NSRegularExpression regularExpressionWithPattern:@"^(\\d{10,13})" options:0 error:nil];
    });
    return regex;
}'''

FORMATTER = '''%hook AWEDateTimeFormatter

+ (id)formattedDateForTimestamp:(double)timestamp {
    if (!DYYYGetBool(@"DYYYCommentExactTime")) return %orig(timestamp);
    return [NSString stringWithFormat:@"%.0f ", timestamp];
}

%end'''

# 保留改动前完整方法；仅允许以下正则声明/后缀取法替换。
OLD_VIRTUAL = r'''%hook AWERLVirtualLabel

- (void)setText:(NSString *)text {
    if (!DYYYGetBool(@"DYYYCommentExactTime") || !text || text.length == 0) {
        %orig(text);
        return;
    }

    if ([text isEqualToString:@"回复"]) {
        %orig(@"");
        return;
    }

    NSError *error = nil;
    NSRegularExpression *regex = [NSRegularExpression regularExpressionWithPattern:@"^(\\d{10,13})([\\s\\S]*)" options:0 error:&error];

    NSTextCheckingResult *match = [regex firstMatchInString:text options:0 range:NSMakeRange(0, text.length)];

    if (match) {
        NSString *rawTs = [text substringWithRange:[match rangeAtIndex:1]];
        NSString *suffix = [text substringWithRange:[match rangeAtIndex:2]];

        long long ts = [rawTs longLongValue];

        if (ts > 100000000000) {
            ts = ts / 1000;
        }

        NSDate *date = [NSDate dateWithTimeIntervalSince1970:ts];
        NSDateFormatter *formatter = [[NSDateFormatter alloc] init];
        [formatter setDateFormat:@"yyyy-MM-dd HH:mm:ss"];
        NSString *formattedDate = [formatter stringFromDate:date];

        NSString *newText = [NSString stringWithFormat:@"%@%@", formattedDate, suffix];
        %orig(newText);
    } else {
        %orig(text);
    }
}

%end'''

OLD_ATTRIBUTED = r'''%hook YYLabel

- (void)setAttributedText:(NSAttributedString *)attributedText {
    if (!DYYYGetBool(@"DYYYCommentExactTime") || !attributedText || attributedText.length == 0) {
        %orig(attributedText);
        return;
    }

    NSString *plainText = [attributedText string];

    NSError *error = nil;
    NSRegularExpression *regex = [NSRegularExpression regularExpressionWithPattern:@"^(\\d{10,13})" options:0 error:&error];
    NSTextCheckingResult *match = [regex firstMatchInString:plainText options:0 range:NSMakeRange(0, plainText.length)];

    if (match) {
        NSString *rawTs = [plainText substringWithRange:[match rangeAtIndex:1]];
        long long ts = [rawTs longLongValue];

        if (ts > 100000000000) {
            ts = ts / 1000;
        }

        NSDate *date = [NSDate dateWithTimeIntervalSince1970:ts];
        NSDateFormatter *formatter = [[NSDateFormatter alloc] init];
        [formatter setDateFormat:@"yyyy-MM-dd HH:mm:ss"];
        NSString *formattedDate = [formatter stringFromDate:date];

        NSMutableAttributedString *newAttrStr = [attributedText mutableCopy];
        [newAttrStr replaceCharactersInRange:[match rangeAtIndex:1] withString:formattedDate];

        %orig(newAttrStr);
    } else {
        %orig(attributedText);
    }
}

%end'''

helper_matches = re.findall(
    r"^static NSRegularExpression \*DYYYCommentExactTimePrefixRegex\(void\) \{\n.*?^\}",
    SOURCE, re.M | re.S,
)
check(helper_matches == [HELPER] and SOURCE.index(HELPER) < SOURCE.index("%hook AWERLVirtualLabel"),
      "唯一静态 helper 位于 AWERLVirtualLabel 前，原 prefix pattern/options 不变")
check(HELPER.count("dispatch_once(&onceToken, ^{") == 1 and
      HELPER.count("regularExpressionWithPattern:") == 1 and
      SOURCE.count("DYYYCommentExactTimePrefixRegex(") == 3,
      "单一 dispatch_once 持有一次构造，只有两处按需调用，无提前初始化")

formatter = hook("AWEDateTimeFormatter")
virtual = hook("AWERLVirtualLabel")
# 本地注释翻译不影响 Hook；仍逐字检查所有可执行语句。
attributed = re.sub(r"(?m)^[ \t]*//[^\n]*\n", "", hook("YYLabel"))
check(formatter == FORMATTER, "AWEDateTimeFormatter 逐字不变，关态 %orig 和时间戳输出不变")

old_virtual_declaration = r'''    NSError *error = nil;
    NSRegularExpression *regex = [NSRegularExpression regularExpressionWithPattern:@"^(\\d{10,13})([\\s\\S]*)" options:0 error:&error];'''
old_attributed_declaration = r'''    NSError *error = nil;
    NSRegularExpression *regex = [NSRegularExpression regularExpressionWithPattern:@"^(\\d{10,13})" options:0 error:&error];'''
shared_declaration = "    NSRegularExpression *regex = DYYYCommentExactTimePrefixRegex();"
expected_virtual = OLD_VIRTUAL.replace(old_virtual_declaration, shared_declaration).replace(
    "        NSString *suffix = [text substringWithRange:[match rangeAtIndex:2]];",
    "        NSString *suffix = [text substringFromIndex:NSMaxRange([match rangeAtIndex:1])];",
)
check(virtual == expected_virtual,
      "普通文本仅换共享正则/后缀，关态短路、回复、完整检索区间、格式及 %orig 顺序不变")
check(attributed == OLD_ATTRIBUTED.replace(old_attributed_declaration, shared_declaration),
      "富文本仅换共享正则，关态短路、检索/替换区间、属性保留及 %orig 顺序不变")
check((HELPER + virtual + attributed).count("regularExpressionWithPattern:") == 1 and
      virtual.count(shared_declaration) == attributed.count(shared_declaration) == 1,
      "两处逐次构造归并为一处进程期懒构造，两个调用点不再编译")

# 只对本次两个既有 pattern 做文本模型；NSString 下标按 UTF-16 code unit 计算。
old_virtual_regex = re.compile(r"^(\d{10,13})([\s\S]*)")
old_attributed_regex = re.compile(r"^(\d{10,13})")
objc_pattern = re.search(r'regularExpressionWithPattern:@"([^"]+)"', helper_matches[0]).group(1)
shared_regex = re.compile(objc_pattern.replace("\\\\", "\\"))


def utf16_length(text):
    return len(text.encode("utf-16-le")) // 2


def group1_nsrange(text, match):
    start, end = match.span(1)
    return utf16_length(text[:start]), utf16_length(text[start:end])


def suffix_from_group1_end(text, match):
    location, length = group1_nsrange(text, match)
    return text.encode("utf-16-le")[(location + length) * 2:].decode("utf-16-le")


# 前三项是秒、毫秒、超长数字前缀三种代表；其余覆盖边界和 no-match。
samples = (
    ("10 位秒及空格", "1700000000 ", ("1700000000", " ")),
    ("13 位毫秒及中文/换行/emoji", "1700000000123 上海\n🙂", ("1700000000123", " 上海\n🙂")),
    ("超长数字保留第 14 位起后缀", "170000000012345 回复", ("1700000000123", "45 回复")),
    ("11 位及制表符", "17000000000\t来自北京", ("17000000000", "\t来自北京")),
    ("12 位等于换算阈值", "100000000000", ("100000000000", "")),
    ("12 位高于换算阈值", "100000000001\n下一行", ("100000000001", "\n下一行")),
    ("13 位空后缀", "1700000000123", ("1700000000123", "")),
    ("10 位空后缀", "1700000000", ("1700000000", "")),
    ("无空格中文后缀", "1700000000北京", ("1700000000", "北京")),
    ("多种换行完整后缀", "1700000000\r\n上海\u2028下一行\u2029🙂", ("1700000000", "\r\n上海\u2028下一行\u2029🙂")),
    ("NUL 后缀", "1700000000\0继续", ("1700000000", "\0继续")),
    ("不足 10 位不匹配", "170000000", None),
    ("非起始数字不匹配", " 1700000000 北京", None),
    ("回复不匹配", "回复", None),
    ("空串不匹配", "", None),
)
for name, text, expected in samples:
    old_virtual_match = old_virtual_regex.search(text)
    old_attributed_match = old_attributed_regex.search(text)
    new_match = shared_regex.search(text)
    if expected is None:
        equivalent = old_virtual_match is old_attributed_match is new_match is None
    elif all(match is not None for match in (old_virtual_match, old_attributed_match, new_match)):
        old_raw = old_virtual_match.group(1)
        new_raw = new_match.group(1)
        old_suffix = old_virtual_match.group(2)
        new_suffix = suffix_from_group1_end(text, new_match)
        # rawTs 相同且日期格式化源码不变，使用共同占位结果，不假装验证设备时区。
        formatted_date = "[相同的日期格式化结果]"
        old_yy_text = (text[:old_attributed_match.start(1)] + formatted_date +
                       text[old_attributed_match.end(1):])
        new_yy_text = (text[:new_match.start(1)] + formatted_date +
                       suffix_from_group1_end(text, new_match))
        equivalent = (
            (old_raw, old_suffix) == (new_raw, new_suffix) == expected and
            old_attributed_match.group(1) == new_raw and
            group1_nsrange(text, old_virtual_match) ==
            group1_nsrange(text, old_attributed_match) == group1_nsrange(text, new_match) and
            old_virtual_match.end(2) == len(text) and
            formatted_date + old_suffix == formatted_date + new_suffix == old_yy_text == new_yy_text
        )
    else:
        equivalent = False
    check(equivalent, "旧两种正则与共享前缀+group1 结束后缀等价：" + name)

print(f"OK: {checks} checks; {len(samples)} text samples; 2 former compile sites -> 1 dispatch_once initializer / 2 lazy callers")

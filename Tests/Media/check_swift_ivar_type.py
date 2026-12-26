#!/usr/bin/env python3
"""只替换平台 API；编译并执行生产头文件的类型、声明者及偏移校验。"""
from pathlib import Path
import subprocess
import tempfile


CORE = Path(__file__).resolve().parents[2] / 'Sources/Core'
STUBS = r'''
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef double CGFloat;
#define Nil ((Class)0)
#define nil ((id)0)
static char tokens[5];
#define OWNER ((Class)&tokens[0])
#define SUPER ((Class)&tokens[1])
#define OTHER ((Class)&tokens[2])
static const struct { Class class; } UIButton = {(Class)&tokens[3]}, UILabel = {(Class)&tokens[4]};

typedef struct Field { const char *key, *encoding; ptrdiff_t offset; } *Ivar;
static struct Field storage = {"fullScreenBtn", "", 24};
static Ivar field = &storage;
static Ivar *class_copyIvarList(Class cls, unsigned *count) {
    *count = cls == OWNER;
    if (!*count) return NULL;
    Ivar *result = malloc(sizeof(Ivar));
    result[0] = field;
    return result;
}
static const char *ivar_getName(Ivar v) { return v->key; }
static const char *ivar_getTypeEncoding(Ivar v) { return v->encoding; }
static ptrdiff_t ivar_getOffset(Ivar v) { return v->offset; }
static Class class_getSuperclass(Class cls) { return cls == OWNER ? SUPER : Nil; }
static size_t class_getInstanceSize(Class cls) { return cls == OWNER ? 32 : 16; }
#define RTLD_DEFAULT NULL
static void *dlsym(void *, const char *);
'''

CASES = r'''
#include "DYYYSwiftIvarType.h"
#define BUTTON "Swift.Optional<__C.UIButton>"
#define LABEL "Swift.Optional<__C.UILabel>"
#define NAME(s) ((DYYYSwiftReflectedTypeName){s, sizeof(s)-1})
#define MATCH(n) DYYYSwiftTypeNameMatchesObjectClass(n, UIButton.class)
#define OBJECT() DYYYSwiftObjectIvarCompatible(OWNER, field, UIButton.class)
#define SCALAR(s) DYYYSwiftReflectedIvarOffset(OWNER, field->key, s, Nil)
static int failures, checks, released;
#define CHECK(e) do { checks++; if (!(e)) { failures++; fprintf(stderr, "%d: %s\n", __LINE__, #e); } } while(0)

static const char *key, *type = BUTTON;
static bool strong = true, variable = true, missing;
static intptr_t fields = 2, offset = 24;
static void releaseName(const char *name) { CHECK(name == key); released++; }
#define SWIFT __attribute__((swiftcall))
static intptr_t SWIFT count(const void *owner) { return owner == OWNER ? fields : 0; }
static intptr_t SWIFT position(const void *owner, intptr_t i) { return i == 1 ? offset : 8; }
static const void *SWIFT metadata(const void *owner, intptr_t i, DYYYSwiftReflectedFieldInfo *info) {
    *info = (DYYYSwiftReflectedFieldInfo){key, releaseName, strong, variable};
    return type;
}
static DYYYSwiftReflectedTypeName typeName(const void *t, bool qualified) {
    CHECK(qualified && t == type);
    return (DYYYSwiftReflectedTypeName){type, strlen(type)};
}
static void *dlsym(void *handle, const char *symbol) {
    if (missing) return NULL;
    if (!strcmp(symbol, "swift_reflectionMirror_recursiveCount")) return (void *)count;
    if (!strcmp(symbol, "swift_reflectionMirror_recursiveChildOffset")) return (void *)position;
    if (!strcmp(symbol, "swift_reflectionMirror_recursiveChildMetadata")) return (void *)metadata;
    if (!strcmp(symbol, "swift_getTypeName")) return (void *)typeName;
    return NULL;
}

int main(void) {
    CHECK(MATCH(NAME(BUTTON)));
    CHECK(DYYYSwiftTypeNameMatchesObjectClass(NAME(LABEL), UILabel.class));
    CHECK(!MATCH(NAME(LABEL)));
    CHECK(!DYYYSwiftTypeNameMatchesObjectClass(NAME(BUTTON), OTHER));
    CHECK(!DYYYSwiftTypeNameMatchesObjectClass(NAME(BUTTON), Nil));
    CHECK(!MATCH(NAME("Other.UIButton")));
    CHECK(!MATCH(NAME("Swift.Optional<Other.UIButton>")));
    CHECK(!MATCH(NAME("Swift.Optional<" BUTTON ">")));
    CHECK(!MATCH(NAME("Optional<__C.UIButton>")));
    CHECK(!MATCH(NAME("__C.UIButton")));
    CHECK(!MATCH(NAME(BUTTON "\0x")));
    CHECK(!MATCH(((DYYYSwiftReflectedTypeName){NULL, 8})));
    CHECK(!MATCH(((DYYYSwiftReflectedTypeName){BUTTON, SIZE_MAX})));
    char bytes[sizeof(BUTTON)-1] = BUTTON;
    CHECK(MATCH(((DYYYSwiftReflectedTypeName){bytes, sizeof(bytes)})));

    key = field->key;
    CHECK(OBJECT() && released == 1);
    field->key = key = "fullScreenLeaveBtn"; CHECK(OBJECT());
    field->key = key = "$__lazy_storage_$_expandButton"; CHECK(OBJECT());
    field->key = key = "$__lazy_storage_$_emptyLabel"; type = LABEL;
    CHECK(DYYYSwiftObjectIvarCompatible(OWNER, field, UILabel.class));
    CHECK(!OBJECT());
    field->encoding = "@"; CHECK(!OBJECT());
    field->encoding = "@\"UILabel\""; CHECK(!OBJECT());
    field->encoding = "@?"; CHECK(!OBJECT());
    field->key = key = "fullScreenBtn";
    field->encoding = "@\"UIButton\""; CHECK(!OBJECT());
    type = BUTTON; CHECK(OBJECT());
    field->encoding = "@"; CHECK(OBJECT());
    missing = true; CHECK(!OBJECT()); missing = false;
    field->encoding = "@\"UILabel\""; CHECK(!OBJECT());
    field->encoding = "@?"; CHECK(!OBJECT());
    field->encoding = NULL; CHECK(!OBJECT());
    field->encoding = "";
    CHECK(!DYYYSwiftObjectIvarCompatible(OTHER, field, UIButton.class));
    struct Field foreign = *field;
    CHECK(!DYYYSwiftObjectIvarCompatible(OWNER, &foreign, UIButton.class));
    key = "wrong"; CHECK(!OBJECT()); key = field->key;
    strong = false; CHECK(!OBJECT()); strong = true;
    variable = false; CHECK(!OBJECT()); variable = true;
    missing = true; CHECK(!OBJECT()); missing = false;
    fields = 321; CHECK(!OBJECT()); fields = 2;
    offset = 16; CHECK(!OBJECT());
    field->offset = 16; CHECK(OBJECT());
    field->offset = offset = 0; CHECK(!OBJECT());
    field->offset = offset = 8; CHECK(!OBJECT());
    field->offset = offset = 17; CHECK(!OBJECT());
    field->offset = offset = 32; CHECK(!OBJECT());
    field->offset = offset = 24;
    type = "CoreGraphics.CGFloat";
    field->key = key = "viewHeight"; CHECK(SCALAR("CoreGraphics.CGFloat") == offset);
    field->key = key = "collectionViewHeight"; CHECK(SCALAR("CoreGraphics.CGFloat") == offset);
    field->encoding = @encode(CGFloat); CHECK(SCALAR("CoreGraphics.CGFloat") == offset);
    field->encoding = "@"; CHECK(!SCALAR("CoreGraphics.CGFloat"));
    field->encoding = ""; type = "Swift.Double"; CHECK(!SCALAR("CoreGraphics.CGFloat"));
    type = "Swift.Optional<CoreGraphics.CGFloat>"; CHECK(!SCALAR("CoreGraphics.CGFloat"));
    type = BUTTON; CHECK(!SCALAR(BUTTON));
    printf("Swift ivar: %d checks, %d failures\n", checks, failures);
    return failures != 0;
}
'''


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for filename, content in [('UIKit/UIKit.h', STUBS), ('objc/runtime.h', ''), ('dlfcn.h', '')]:
            path = root / filename
            path.parent.mkdir(exist_ok=True)
            path.write_text(content)
        binary = root / 'swift_ivar'
        subprocess.run(['clang', '-std=c11', '-x', 'objective-c', '-I', root, '-I', CORE,
                        '-', '-o', binary], input=CASES, text=True, check=True)
        subprocess.run([binary], check=True)


if __name__ == '__main__':
    main()

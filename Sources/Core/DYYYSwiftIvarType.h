#pragma once

#import <UIKit/UIKit.h>
#import <objc/runtime.h>
#include <dlfcn.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    const char *name;
    void (*freeName)(const char *);
    bool isStrong, isVar;
} DYYYSwiftReflectedFieldInfo;
typedef struct { const char *data; size_t size; } DYYYSwiftReflectedTypeName;
typedef intptr_t (__attribute__((swiftcall)) *DYYYSwiftFieldCount)(const void *);
typedef intptr_t (__attribute__((swiftcall)) *DYYYSwiftFieldOffset)(const void *, intptr_t);
typedef const void *(__attribute__((swiftcall)) *DYYYSwiftFieldType)(const void *, intptr_t, DYYYSwiftReflectedFieldInfo *);
typedef DYYYSwiftReflectedTypeName (*DYYYSwiftGetTypeName)(const void *, bool);

static inline bool DYYYSwiftTypeNameMatchesObjectClass(DYYYSwiftReflectedTypeName name, Class expectedClass) {
    // 只接收已核实的完整限定名和单层 Optional；Swift 返回的是定长字节串。
    const char *expected = expectedClass == UIButton.class ? "Swift.Optional<__C.UIButton>" :
                           expectedClass == UILabel.class ? "Swift.Optional<__C.UILabel>" : NULL;
    return expected && name.data && name.size == strlen(expected) && !memcmp(name.data, expected, name.size);
}

static inline ptrdiff_t DYYYSwiftReflectedIvarOffset(Class cls, const char *key,
                                                   const char *expectedScalarType,
                                                   Class expectedObjectClass) {
    if (!cls || !key || !*key || (!!expectedScalarType == !!expectedObjectClass)) return 0;
    if (expectedScalarType && strcmp(expectedScalarType, "CoreGraphics.CGFloat")) return 0;
    unsigned int count = 0;
    Ivar *ivars = class_copyIvarList(cls, &count);
    Ivar field = NULL;
    for (unsigned int index = 0; index < count; index++) {
        const char *name = ivar_getName(ivars[index]);
        if (name && !strcmp(name, key)) { field = ivars[index]; break; }
    }
    free(ivars);
    if (!field) return 0;

    // 即使 ObjC 主动给出对象编码，也须继续核实 Swift 强引用、可变性及完整类型。
    const char *encoding = ivar_getTypeEncoding(field);
    if (!encoding) return 0;
    if (*encoding && expectedObjectClass) {
        const char *typed = expectedObjectClass == UIButton.class ? "@\"UIButton\"" :
                            expectedObjectClass == UILabel.class ? "@\"UILabel\"" : NULL;
        if (!typed || (strcmp(encoding, "@") && strcmp(encoding, typed))) return 0;
    } else if (*encoding && strcmp(encoding, @encode(CGFloat))) return 0;

    ptrdiff_t offset = ivar_getOffset(field);
    size_t alignment = expectedObjectClass ? _Alignof(void *) : _Alignof(CGFloat);
    size_t size = expectedObjectClass ? sizeof(id) : sizeof(CGFloat);
    Class parent = class_getSuperclass(cls);
    if (!parent || offset <= 0 || offset % alignment || (size_t)offset < class_getInstanceSize(parent) ||
        (size_t)offset + size > class_getInstanceSize(cls)) return 0;

    DYYYSwiftFieldCount fieldCount = (DYYYSwiftFieldCount)dlsym(RTLD_DEFAULT, "swift_reflectionMirror_recursiveCount");
    DYYYSwiftFieldOffset position = (DYYYSwiftFieldOffset)dlsym(RTLD_DEFAULT, "swift_reflectionMirror_recursiveChildOffset");
    DYYYSwiftFieldType metadata = (DYYYSwiftFieldType)dlsym(RTLD_DEFAULT, "swift_reflectionMirror_recursiveChildMetadata");
    DYYYSwiftGetTypeName typeName = (DYYYSwiftGetTypeName)dlsym(RTLD_DEFAULT, "swift_getTypeName");
    if (!fieldCount || !position || !metadata || !typeName) return 0;
    const void *owner = (__bridge const void *)cls;
    intptr_t fields = fieldCount(owner);
    if (fields < 1 || fields > 320) return 0;
    for (intptr_t index = 0; index < fields; index++) {
        if (position(owner, index) != offset) continue;
        DYYYSwiftReflectedFieldInfo info = {0};
        const void *type = metadata(owner, index, &info);
        bool identityMatches = type && info.isStrong && info.isVar && info.name && !strcmp(info.name, key);
        if (info.freeName) info.freeName(info.name);
        if (!identityMatches) return 0;
        DYYYSwiftReflectedTypeName actualType = typeName(type, true);
        if (expectedObjectClass)
            return DYYYSwiftTypeNameMatchesObjectClass(actualType, expectedObjectClass) ? offset : 0;
        size_t expectedLength = strlen(expectedScalarType);
        return actualType.data && actualType.size == expectedLength &&
               !memcmp(actualType.data, expectedScalarType, expectedLength) ? offset : 0;
    }
    return 0;
}

static inline bool DYYYSwiftObjectIvarCompatible(Class cls, Ivar ivar, Class expectedClass) {
    if (!cls || !ivar || !expectedClass) return false;
    unsigned int count = 0;
    Ivar *ivars = class_copyIvarList(cls, &count);
    bool declaredHere = false;
    for (unsigned int index = 0; index < count; index++) {
        if (ivars[index] == ivar) { declaredHere = true; break; }
    }
    free(ivars);
    if (!declaredHere) return false;

    const char *key = ivar_getName(ivar);
    ptrdiff_t offset = ivar_getOffset(ivar);
    return offset > 0 && DYYYSwiftReflectedIvarOffset(cls, key, NULL, expectedClass) == offset;
}

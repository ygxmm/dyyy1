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
    if (!name.data || !name.size || !expectedClass || name.size > 1024) return false;
    char *actual = malloc(name.size + 1);
    if (!actual) return false;
    memcpy(actual, name.data, name.size);
    actual[name.size] = '\0';

    // Swift lazy storage is commonly Optional<SomeReference>; compare the wrapped type.
    const char *wrappers[] = {
        "Swift.Optional<", "Optional<", "Swift.ImplicitlyUnwrappedOptional<",
        "ImplicitlyUnwrappedOptional<"
    };
    bool changed = true;
    while (changed) {
        changed = false;
        for (size_t index = 0; index < sizeof(wrappers) / sizeof(wrappers[0]); index++) {
            size_t prefix = strlen(wrappers[index]);
            size_t length = strlen(actual);
            if (length > prefix && !strncmp(actual, wrappers[index], prefix) && actual[length - 1] == '>') {
                memmove(actual, actual + prefix, length - prefix - 1);
                actual[length - prefix - 1] = '\0';
                changed = true;
                break;
            }
        }
    }

    const char *display = NSStringFromClass(expectedClass).UTF8String;
    const char *runtime = class_getName(expectedClass);
    bool matches = (display && !strcmp(actual, display)) || (runtime && !strcmp(actual, runtime));
    if (!matches && display) {
        const char *simple = strrchr(display, '.');
        simple = simple ? simple + 1 : display;
        size_t actualLength = strlen(actual), simpleLength = strlen(simple);
        matches = simpleLength && actualLength > simpleLength && actual[actualLength - simpleLength - 1] == '.' &&
                  !strcmp(actual + actualLength - simpleLength, simple);
    }
    free(actual);
    return matches;
}

static inline ptrdiff_t DYYYSwiftReflectedIvarOffset(Class cls, const char *key,
                                                       const char *expectedScalarType,
                                                       Class expectedObjectClass) {
    if (!cls || !key || (!!expectedScalarType == !!expectedObjectClass)) return 0;
    unsigned int count = 0;
    Ivar *ivars = class_copyIvarList(cls, &count);
    Ivar field = NULL;
    for (unsigned int index = 0; index < count; index++) {
        const char *name = ivar_getName(ivars[index]);
        if (name && !strcmp(name, key)) { field = ivars[index]; break; }
    }
    free(ivars);
    if (!field) return 0;

    const char *encoding = ivar_getTypeEncoding(field);
    ptrdiff_t offset = ivar_getOffset(field);
    size_t alignment = expectedObjectClass ? _Alignof(void *) : _Alignof(CGFloat);
    size_t size = expectedObjectClass ? sizeof(id) : sizeof(CGFloat);
    if (!encoding || (expectedObjectClass ? (encoding[0] && encoding[0] != '@')
                                          : (encoding[0] && strcmp(encoding, @encode(CGFloat)))) ||
        offset <= 0 || offset % alignment ||
        (size_t)offset < class_getInstanceSize(class_getSuperclass(cls)) ||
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
    const char *key = ivar_getName(ivar);
    const char *encoding = ivar_getTypeEncoding(ivar);
    ptrdiff_t offset = ivar_getOffset(ivar);
    if (!key || !encoding) return false;

    unsigned int count = 0;
    Ivar *ivars = class_copyIvarList(cls, &count);
    bool declaredHere = false;
    for (unsigned int index = 0; index < count; index++) {
        if (ivar_getOffset(ivars[index]) == offset && ivar_getName(ivars[index]) &&
            !strcmp(ivar_getName(ivars[index]), key)) { declaredHere = true; break; }
    }
    free(ivars);
    if (!declaredHere) return false;
    if (encoding[0]) return encoding[0] == '@';
    return DYYYSwiftReflectedIvarOffset(cls, key, NULL, expectedClass) == offset;
}

/* K1's scalar platform interface. VirtualAlloc separates address-space
 * reservation from page commitment even for a large scratch arena. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <errno.h>
#include <fcntl.h>
#include <io.h>
#include <stdint.h>
#include <stdlib.h>

static void __attribute__((constructor)) binary_streams(void) {
    for (int fd = 0; fd < 3; fd++) _setmode(fd, _O_BINARY);
}

void *k1_platform_mem_reserve(int64_t length) {
    return VirtualAlloc(NULL, length, MEM_RESERVE, PAGE_NOACCESS);
}

void k1_platform_mem_commit(void *p, int64_t length) {
    if (length && !VirtualAlloc(p, length, MEM_COMMIT, PAGE_READWRITE))
        ExitProcess(ERROR_OUTOFMEMORY);
}

void k1_platform_mem_release(void *p, int64_t length) {
    (void)length;
    if (p) VirtualFree(p, 0, MEM_RELEASE);
}

void *k1_platform_heap_alloc(int64_t n) {
    return HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, n);
}

void *k1_platform_heap_realloc(void *old, int64_t n) {
    if (!old) return k1_platform_heap_alloc(n);
    return HeapReAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, old, n);
}

void k1_platform_heap_free(void *p) {
    if (p) HeapFree(GetProcessHeap(), 0, p);
}

int64_t k1_platform_io_write(int fd, const void *bytes, int64_t count) {
    int n = _write(fd, bytes, count > INT_MAX ? INT_MAX : (unsigned)count);
    return n < 0 ? -errno : n;
}

int k1_platform_io_is_tty(int fd) {
    return _isatty(fd) != 0;
}

_Noreturn void k1_platform_process_exit(int status) {
    exit(status);
}

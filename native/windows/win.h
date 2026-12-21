#pragma once
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <errno.h>
#include <fcntl.h>
#include <io.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <wchar.h>

#define RK_SHARING (FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE)

struct rk_stamp {
    uint64_t device, inode;
    int64_t size, msec, mnsec, csec, cnsec, readonly;
};

int rk_win_error(DWORD code);
wchar_t *rk_utf16(const char *s);
wchar_t *rk_path(const char *s);
char *rk_utf8(const wchar_t *s);
int rk_local_path(const wchar_t *s, char *out, size_t cap);
int rk_security(SECURITY_ATTRIBUTES *sa);
int rk_owned(HANDLE h);
int rk_descriptor(HANDLE h, int flags);
int rk_open(const char *path, int mode);
int rk_lock(int fd);
int rk_close(int fd);
int rk_fstat(int fd, struct rk_stamp *out);
int rk_watch_stat(const char *name, int64_t out[3], int64_t *details);
int rk_move_new(const char *source, const char *destination);
int rk_copy_new(const char *source, const char *destination);
int rk_remove_entry(const char *name, int directory);
int rk_write_exact(int fd, const char *data, size_t len);
int rk_random(void *dest, size_t len);
int rk_clipboard_set(HWND owner, const void *bytes, size_t n);
char *rk_clipboard_get(HWND owner);

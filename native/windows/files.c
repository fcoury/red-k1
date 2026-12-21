#include "win.h"

int rk_local_minutes(void) {
    SYSTEMTIME now;
    GetLocalTime(&now);
    return now.wHour * 60 + now.wMinute;
}

static HANDLE file_handle(const char *name, DWORD access, DWORD create, DWORD flags,
                          SECURITY_ATTRIBUTES *sa) {
    wchar_t *path = rk_path(name);
    if (!path) { SetLastError(ERROR_INVALID_NAME); return INVALID_HANDLE_VALUE; }
    HANDLE h = CreateFileW(path, access, RK_SHARING, sa, create, flags, NULL);
    DWORD error = GetLastError();
    free(path);
    SetLastError(error);
    return h;
}

static int stamp(HANDLE h, struct rk_stamp *out) {
    BY_HANDLE_FILE_INFORMATION info;
    FILE_BASIC_INFO times;
    if (!GetFileInformationByHandle(h, &info) ||
        !GetFileInformationByHandleEx(h, FileBasicInfo, &times, sizeof times))
        return rk_win_error(GetLastError());
    if (info.dwFileAttributes & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT) ||
        GetFileType(h) != FILE_TYPE_DISK) return -EINVAL;
    const int64_t epoch = 11644473600LL;
    int64_t write = times.LastWriteTime.QuadPart, change = times.ChangeTime.QuadPart;
    *out = (struct rk_stamp){
        info.dwVolumeSerialNumber,
        ((uint64_t)info.nFileIndexHigh << 32) | info.nFileIndexLow,
        ((int64_t)info.nFileSizeHigh << 32) | info.nFileSizeLow,
        write / 10000000 - epoch, (write % 10000000) * 100,
        change / 10000000 - epoch, (change % 10000000) * 100,
        (info.dwFileAttributes & FILE_ATTRIBUTE_READONLY) != 0
    };
    return 0;
}

int rk_directory_identity(const char *name, uint64_t *device, uint64_t *inode) {
    HANDLE h = file_handle(name, FILE_READ_ATTRIBUTES, OPEN_EXISTING,
                           FILE_FLAG_OPEN_REPARSE_POINT | FILE_FLAG_BACKUP_SEMANTICS, NULL);
    if (h == INVALID_HANDLE_VALUE) return rk_win_error(GetLastError());
    BY_HANDLE_FILE_INFORMATION info;
    int rc = GetFileInformationByHandle(h, &info) ? 0 : rk_win_error(GetLastError());
    CloseHandle(h);
    if (rc) return rc;
    if (!(info.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) ||
        (info.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT)) return -EINVAL;
    *device = info.dwVolumeSerialNumber;
    *inode = ((uint64_t)info.nFileIndexHigh << 32) | info.nFileIndexLow;
    return 0;
}

int rk_fstat(int fd, struct rk_stamp *out) {
    return stamp((HANDLE)_get_osfhandle(fd), out);
}

int rk_lstat(const char *name, struct rk_stamp *out) {
    HANDLE h = file_handle(name, FILE_READ_ATTRIBUTES, OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT, NULL);
    if (h == INVALID_HANDLE_VALUE) return rk_win_error(GetLastError());
    int rc = stamp(h, out);
    CloseHandle(h);
    return rc;
}

int rk_watch_stat(const char *name, int64_t out[3], int64_t *details) {
    wchar_t *path = rk_path(name);
    if (!path) return -EINVAL;
    WIN32_FILE_ATTRIBUTE_DATA info;
    BOOL ok = GetFileAttributesExW(path, GetFileExInfoStandard, &info);
    int error = ok ? 0 : rk_win_error(GetLastError());
    free(path);
    if (!ok) return error;
    int64_t write = ((int64_t)info.ftLastWriteTime.dwHighDateTime << 32) |
                    info.ftLastWriteTime.dwLowDateTime;
    out[0] = ((int64_t)info.nFileSizeHigh << 32) | info.nFileSizeLow;
    out[1] = write / 10000000 - 11644473600LL;
    out[2] = (write % 10000000) * 100;
    if (details) {
        int64_t created = ((int64_t)info.ftCreationTime.dwHighDateTime << 32) |
                          info.ftCreationTime.dwLowDateTime;
        details[0] = (info.dwFileAttributes & FILE_ATTRIBUTE_READONLY) ? 0444 : 0666;
        details[1] = created / 10000000 - 11644473600LL;
        details[2] = (created % 10000000) * 100;
    }
    if (info.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) return 2;
    return (info.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) ? 1 : 0;
}

int rk_kind(const char *name) {
    wchar_t *path = rk_path(name);
    if (!path) return -EINVAL;
    DWORD flags = GetFileAttributesW(path);
    int error = rk_win_error(GetLastError());
    free(path);
    if (flags == INVALID_FILE_ATTRIBUTES) return error;
    if (flags & (FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_DEVICE)) return 2;
    return (flags & FILE_ATTRIBUTE_DIRECTORY) ? 1 : 0;
}

int rk_resolve(const char *path, char *dst, size_t cap) {
    HANDLE h = file_handle(path, FILE_READ_ATTRIBUTES, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, NULL);
    if (h == INVALID_HANDLE_VALUE) return rk_win_error(GetLastError());
    wchar_t *buf = calloc(32768, sizeof *buf);
    int rc = -ENOMEM;
    if (buf) {
        DWORD n = GetFinalPathNameByHandleW(h, buf, 32768, FILE_NAME_NORMALIZED | VOLUME_NAME_DOS);
        if (!n) rc = rk_win_error(GetLastError());
        else if (n >= 32768) rc = -ENAMETOOLONG;
        else rc = rk_local_path(buf, dst, cap);
    }
    free(buf);
    CloseHandle(h);
    return rc;
}

int rk_open(const char *path, int mode) {
    // OPEN_EXISTING keeps old bytes until the shared K1 save path has
    // acquired the lock and compared both file identity and content.
    DWORD flags = FILE_ATTRIBUTE_NORMAL | FILE_FLAG_OPEN_REPARSE_POINT;
    DWORD access = mode == 3 ? FILE_APPEND_DATA | FILE_READ_ATTRIBUTES
                             : GENERIC_READ | (mode ? GENERIC_WRITE : 0);
    DWORD disposition = mode == 3 ? OPEN_ALWAYS : mode == 2 ? CREATE_NEW : OPEN_EXISTING;
    HANDLE h = file_handle(path, access, disposition, flags, NULL);
    if (h == INVALID_HANDLE_VALUE) return rk_win_error(GetLastError());
    struct rk_stamp initial;
    int rc = stamp(h, &initial);
    if (rc < 0) { CloseHandle(h); return rc; }
    return rk_descriptor(h, mode == 3 ? (_O_APPEND | _O_WRONLY) : mode ? _O_RDWR : _O_RDONLY);
}

int rk_remove_entry(const char *name, int directory) {
    wchar_t *path = rk_path(name);
    if (!path) return -EINVAL;
    DWORD flags = GetFileAttributesW(path);
    int result = -EINVAL;
    if (flags == INVALID_FILE_ATTRIBUTES) result = rk_win_error(GetLastError());
    else {
        int folder = (flags & FILE_ATTRIBUTE_DIRECTORY) != 0;
        // A link to a directory uses RemoveDirectoryW but is still a leaf.
        if (directory == (folder && !(flags & FILE_ATTRIBUTE_REPARSE_POINT))) {
            BOOL ok = folder ? RemoveDirectoryW(path) : DeleteFileW(path);
            result = ok ? 0 : rk_win_error(GetLastError());
        }
    }
    free(path);
    return result;
}

int rk_copy_new(const char *source, const char *destination) {
    wchar_t *from = rk_path(source), *to = rk_path(destination);
    int result = -EINVAL;
    if (from && to) {
        DWORD flags = COPY_FILE_FAIL_IF_EXISTS | COPY_FILE_COPY_SYMLINK;
        result = CopyFileExW(from, to, NULL, NULL, NULL, flags) ? 0 : rk_win_error(GetLastError());
    }
    free(from);
    free(to);
    return result;
}

int rk_move_new(const char *source, const char *destination) {
    wchar_t *from = rk_path(source), *to = rk_path(destination);
    int result = -EINVAL;
    if (from && to) result = MoveFileExW(from, to, 0) ? 0 : rk_win_error(GetLastError());
    free(from);
    free(to);
    return result;
}

int rk_close(int fd) { return _close(fd) == 0 ? 0 : -errno; }

static int lock_file(int fd, int shared) {
    OVERLAPPED at = {0};
    HANDLE h = (HANDLE)_get_osfhandle(fd);
    if (!LockFileEx(h, (shared ? 0 : LOCKFILE_EXCLUSIVE_LOCK) | LOCKFILE_FAIL_IMMEDIATELY, 0,
                    MAXDWORD, MAXDWORD, &at)) return rk_win_error(GetLastError());
    return 0;
}

int rk_lock(int fd) { return lock_file(fd, 0); }

int rk_read_exact(int fd, char *bytes, size_t len) {
    HANDLE h = (HANDLE)_get_osfhandle(fd);
    if (!SetFilePointerEx(h, (LARGE_INTEGER){0}, NULL, FILE_BEGIN)) return rk_win_error(GetLastError());
    for (size_t offset = 0; offset < len;) {
        DWORD n;
        if (!ReadFile(h, bytes + offset, (DWORD)(len - offset), &n, NULL)) return rk_win_error(GetLastError());
        if (!n) return -EIO;
        offset += n;
    }
    return 0;
}

int rk_write_exact(int fd, const char *bytes, size_t len) {
    HANDLE h = (HANDLE)_get_osfhandle(fd);
    if (!SetFilePointerEx(h, (LARGE_INTEGER){0}, NULL, FILE_BEGIN)) return rk_win_error(GetLastError());
    for (size_t offset = 0; offset < len;) {
        DWORD n;
        if (!WriteFile(h, bytes + offset, (DWORD)(len - offset), &n, NULL)) return rk_win_error(GetLastError());
        if (!n) return -EIO;
        offset += n;
    }
    if (!SetEndOfFile(h) || !FlushFileBuffers(h)) return rk_win_error(GetLastError());
    return 0;
}

static int private_directory(const char *name, int reuse) {
    SECURITY_ATTRIBUTES sa;
    if (rk_security(&sa) < 0) return -EACCES;
    wchar_t *path = rk_path(name);
    int rc = -EINVAL;
    if (path) {
        if (CreateDirectoryW(path, &sa) || (reuse && GetLastError() == ERROR_ALREADY_EXISTS)) rc = 0;
        else rc = rk_win_error(GetLastError());
    }
    LocalFree(sa.lpSecurityDescriptor);
    free(path);
    if (rc < 0) return rc;
    HANDLE h = file_handle(name, READ_CONTROL | FILE_READ_ATTRIBUTES, OPEN_EXISTING,
                           FILE_FLAG_OPEN_REPARSE_POINT | FILE_FLAG_BACKUP_SEMANTICS, NULL);
    if (h == INVALID_HANDLE_VALUE) return rk_win_error(GetLastError());
    BY_HANDLE_FILE_INFORMATION info;
    if (!GetFileInformationByHandle(h, &info) || !(info.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) ||
        info.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT || !rk_owned(h)) rc = -EACCES;
    CloseHandle(h);
    return rc;
}

int rk_private_dir(const char *name) { return private_directory(name, 1); }
int rk_install_stage(const char *name) { return private_directory(name, 0); }

int rk_install_lock(const char *path, int shared) {
    SECURITY_ATTRIBUTES sa;
    if (rk_security(&sa) < 0) return -EACCES;
    HANDLE h = file_handle(path, GENERIC_READ | GENERIC_WRITE | READ_CONTROL, OPEN_ALWAYS,
                           FILE_FLAG_OPEN_REPARSE_POINT, &sa);
    int err = rk_win_error(GetLastError());
    LocalFree(sa.lpSecurityDescriptor);
    if (h == INVALID_HANDLE_VALUE) return err;
    BY_HANDLE_FILE_INFORMATION info;
    struct rk_stamp st;
    if (stamp(h, &st) < 0 || !GetFileInformationByHandle(h, &info) ||
        info.nNumberOfLinks != 1 || !rk_owned(h)) {
        CloseHandle(h);
        return -EPERM;
    }
    int fd = rk_descriptor(h, _O_RDWR);
    if (fd >= 0 && lock_file(fd, shared) < 0) { rk_close(fd); return -EBUSY; }
    return fd;
}

int rk_owner_lock(const char *path) { return rk_install_lock(path, 0); }

/* A loaded PE cannot always be overwritten in place. Keep the original
 * under a unique name until the second move has completed. Never replace
 * an unrelated file that appeared in between the two moves. */
int rk_install_windows(const char *name, const char *staged, const char *backup) {
    wchar_t *path = rk_path(name);
    wchar_t *next = rk_path(staged);
    wchar_t *old = rk_path(backup);
    int result = -EINVAL;
    if (path && next && old) {
        if (!MoveFileExW(path, old, MOVEFILE_WRITE_THROUGH)) {
            result = rk_win_error(GetLastError());
        } else if (!MoveFileExW(next, path, MOVEFILE_WRITE_THROUGH)) {
            result = MoveFileExW(old, path, MOVEFILE_WRITE_THROUGH) ? -EIO : -EEXIST;
        } else {
            result = DeleteFileW(old) ? 0 : 1;
        }
    }
    free(path);
    free(next);
    free(old);
    return result;
}

static int publish(const char *name, const char *data, size_t len, int replace) {
    SECURITY_ATTRIBUTES sa;
    if (rk_security(&sa) < 0) return -EACCES;
    wchar_t *path = rk_path(name);
    wchar_t *temp = path ? calloc(wcslen(path) + 30, sizeof *path) : NULL;
    int rc = -ENOMEM;
    uint64_t salt;
    if (!temp || rk_random(&salt, sizeof salt) != 0) goto done;
    swprintf(temp, wcslen(path) + 30, L"%ls.%016llx", path, (unsigned long long)salt);
    HANDLE h = CreateFileW(temp, GENERIC_READ | GENERIC_WRITE, 0, &sa, CREATE_NEW,
                           FILE_ATTRIBUTE_NORMAL, NULL);
    if (h == INVALID_HANDLE_VALUE) { rc = rk_win_error(GetLastError()); goto done; }
    int fd = rk_descriptor(h, _O_RDWR);
    rc = fd;
    if (fd >= 0) {
        rc = rk_write_exact(fd, data, len);
        int closed = rk_close(fd);
        if (!rc) rc = closed;
    }
    if (!rc && !MoveFileExW(temp, path, MOVEFILE_WRITE_THROUGH | (replace ? MOVEFILE_REPLACE_EXISTING : 0)))
        rc = rk_win_error(GetLastError());
    if (rc < 0) DeleteFileW(temp);
done:
    LocalFree(sa.lpSecurityDescriptor);
    free(temp);
    free(path);
    return rc;
}

int rk_checkpoint(const char *path, const char *data, size_t len) {
    return publish(path, data, len, 1);
}

int rk_grammar_stage(const char *path, const char *bytes, size_t len) {
    int rc = publish(path, bytes, len, 0);
    return rc == -EEXIST ? 0 : rc;
}

void *rk_grammar_open(const char *path, const char *symbol, void **owner) {
    *owner = NULL;
    wchar_t *name = rk_path(path);
    if (!name) return NULL;
    HMODULE library = LoadLibraryExW(name, NULL, LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32);
    free(name);
    if (!library) return NULL;
    typedef const void *(*entry_fn)(void);
    entry_fn entry = (entry_fn)GetProcAddress(library, symbol);
    const void *language = entry ? entry() : NULL;
    if (!language) { FreeLibrary(library); return NULL; }
    *owner = library;
    return (void *)language;
}

void rk_grammar_close(void *owner) { if (owner) FreeLibrary(owner); }

int rk_package_mode(const char *path, int mode) {
    // Windows has no POSIX execute bit. Still require a plain, single-link
    // artifact before the package manager can mark it ready for use.
    (void)mode;
    int fd = rk_open(path, 0);
    if (fd < 0) return fd;
    BY_HANDLE_FILE_INFORMATION info;
    int ok = GetFileInformationByHandle((HANDLE)_get_osfhandle(fd), &info) && info.nNumberOfLinks == 1;
    rk_close(fd);
    return ok ? 0 : -EPERM;
}

/* ReplaceFile preserves the existing file's access control information.
 * Closing the probe handle first also permits non-sharing filesystem drivers. */
int rk_publish_config(const char *name, const char *source, const struct rk_stamp *prior) {
    if (prior) {
        int fd = rk_open(name, 1);
        if (fd < 0) return fd;
        rk_close(fd);
        struct rk_stamp current;
        int rc = rk_lstat(name, &current);
        if (rc) return rc;
        if (memcmp(prior, &current, sizeof current)) return -EAGAIN;
    }
    wchar_t *path = rk_path(name);
    wchar_t *staged = rk_path(source);
    int rc = -EINVAL;
    if (path && staged) {
        BOOL ok = prior ? ReplaceFileW(path, staged, NULL, 0, NULL, NULL)
                        : MoveFileExW(staged, path, MOVEFILE_WRITE_THROUGH);
        rc = ok ? 0 : rk_win_error(GetLastError());
    }
    free(path);
    free(staged);
    return rc;
}

// Windows bindings used by the K1 standard library. Never reinterpret a
// CRT stat, dirent or timespec using a POSIX layout.
#include "win.h"
#include <shellapi.h>
#include <shlwapi.h>

int *__errno_location(void) { return _errno(); }

int getentropy(void *dest, size_t count) {
    if (count > 256 || rk_random(dest, count)) { errno = EIO; return -1; }
    return 0;
}

struct k1_time { uint64_t sec, nanos; };
int k1_win_clock(int clock_id, struct k1_time *time) {
    if (clock_id == 1) {
        LARGE_INTEGER frequency, count;
        if (!QueryPerformanceFrequency(&frequency) || !QueryPerformanceCounter(&count)) return -1;
        time->sec = count.QuadPart / frequency.QuadPart;
        time->nanos = (count.QuadPart % frequency.QuadPart) * 1000000000ULL / frequency.QuadPart;
    } else {
        FILETIME file;
        GetSystemTimePreciseAsFileTime(&file);
        uint64_t stamp = ((uint64_t)file.dwHighDateTime << 32) | file.dwLowDateTime;
        time->sec = stamp / 10000000 - 11644473600ULL;
        time->nanos = (stamp % 10000000) * 100;
    }
    return 0;
}

void k1_win_sleep(uint64_t ms) {
    Sleep(ms >= INFINITE ? INFINITE - 1 : (DWORD)ms);
}

int64_t k1_win_exe(char *dest, size_t cap) {
    wchar_t file[32768];
    DWORD n = GetModuleFileNameW(NULL, file, 32768);
    if (!n || n >= 32768) return -1;
    return rk_local_path(file, dest, cap);
}

static char **environment;
static char **arguments;

char **k1_win_args(int *count) {
    LPWSTR *args = CommandLineToArgvW(GetCommandLineW(), count);
    if (!args) return NULL;
    if (!arguments) {
        arguments = calloc((size_t)*count + 1, sizeof(char *));
        if (!arguments) abort();
        for (int i = 0; i < *count; i++) {
            arguments[i] = rk_utf8(args[i]);
            if (!arguments[i]) abort();
        }
    }
    LocalFree(args);
    return arguments;
}

char **k1_win_environment(void) {
    if (environment) return environment;
    LPWCH vars = GetEnvironmentStringsW();
    if (!vars) return NULL;
    size_t count = 0;
    for (wchar_t *p = vars; *p; p += wcslen(p) + 1) count++;
    environment = calloc(count + 1, sizeof(char *));
    if (!environment) abort();
    size_t i = 0;
    for (wchar_t *p = vars; *p; p += wcslen(p) + 1) {
        if (*p == L'=') continue;
        char *s = rk_utf8(p);
        if (s) environment[i++] = s;
    }
    FreeEnvironmentStringsW(vars);
    return environment;
}

static const char *lookup(const char *key) {
    size_t n = strlen(key);
    for (char **p = k1_win_environment(); p && *p; p++) {
        if (!_strnicmp(*p, key, n) && (*p)[n] == '=') return *p + n + 1;
    }
    return NULL;
}

// Converted strings live for the process, like getenv values. Normalize
// directory roots only. Program arguments and user text remain byte-exact.
const char *k1_win_env(const char *key) {
    static const char *roots[] = {
        "HOME", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME",
        "XDG_DATA_HOME", "TMPDIR", "RED_RUNTIME", NULL
    };
    static char *cached[sizeof roots / sizeof roots[0]];
    const char *raw = lookup(key);
    for (size_t i = 0; roots[i]; i++) {
        if (_stricmp(key, roots[i])) continue;
        if (cached[i]) return cached[i];
        if (!raw && !strcmp(key, "HOME")) raw = lookup("USERPROFILE");
        if (!raw && !strcmp(key, "XDG_CONFIG_HOME")) raw = lookup("APPDATA");
        if (!raw && !strcmp(key, "XDG_STATE_HOME")) raw = lookup("LOCALAPPDATA");
        if (!raw && !strcmp(key, "TMPDIR")) raw = lookup("TEMP");
        if (!raw) return NULL;
        wchar_t *path = rk_path(raw);
        size_t cap = strlen(raw) + 8;
        char *out = malloc(cap);
        int n = path && out ? rk_local_path(path, out, cap) : -1;
        free(path);
        if (n < 0) { free(out); return NULL; }
        while (n > 1 && out[n - 1] == '/') out[--n] = 0;
        cached[i] = out;
        return out;
    }
    return raw;
}

int k1_win_executable(const char *path) {
    wchar_t *s = rk_path(path);
    if (!s) return 0;
    DWORD attr = GetFileAttributesW(s);
    const wchar_t *ext = wcsrchr(s, L'.');
    int ok = attr != INVALID_FILE_ATTRIBUTES && !(attr & FILE_ATTRIBUTE_DIRECTORY) && ext &&
        (!_wcsicmp(ext, L".exe") || !_wcsicmp(ext, L".com"));
    free(s);
    return ok;
}

int k1_win_open(const char *path, int writing) {
    wchar_t *s = rk_path(path);
    if (!s) return -EINVAL;
    int flags = writing ? _O_WRONLY | _O_CREAT | _O_TRUNC : _O_RDONLY;
    int fd = _wopen(s, flags | _O_NOINHERIT | _O_BINARY, 0600);
    int rc = fd < 0 ? -errno : fd;
    free(s);
    return rc;
}

int64_t k1_win_read(int fd, void *dst, int64_t cap) {
    int n = _read(fd, dst, cap > INT_MAX ? INT_MAX : (unsigned)cap);
    return n < 0 ? -errno : n;
}

int64_t k1_win_size(int fd) { return _filelengthi64(fd); }

int k1_win_ready(int fd) {
    HANDLE h = (HANDLE)_get_osfhandle(fd);
    if (GetFileType(h) == FILE_TYPE_PIPE) {
        DWORD bytes = 0;
        return PeekNamedPipe(h, NULL, 0, NULL, &bytes, NULL) && bytes > 0;
    }
    return WaitForSingleObject(h, 0) == WAIT_OBJECT_0;
}

int k1_win_fs(int kind, const char *a, const char *b) {
    wchar_t *from = rk_path(a), *to = b ? rk_path(b) : NULL;
    int rc = -EINVAL;
    if (from && (!b || to)) {
        switch (kind) {
        case 0: rc = _wmkdir(from) ? -errno : 0; break;
        case 1: rc = _wrmdir(from) ? -errno : 0; break;
        case 2: rc = _wunlink(from) ? -errno : 0; break;
        case 3: rc = MoveFileExW(from, to, MOVEFILE_REPLACE_EXISTING) ? 0 : rk_win_error(GetLastError()); break;
        case 4: rc = CreateHardLinkW(to, from, NULL) ? 0 : rk_win_error(GetLastError()); break;
        case 5: rc = _wchdir(from) ? -errno : 0; break;
        }
    }
    free(from);
    free(to);
    return rc;
}

struct directory {
    HANDLE search;
    WIN32_FIND_DATAW data;
    char *name;
    int first;
};

void *k1_win_dir_open(const char *path) {
    wchar_t *dir = rk_path(path);
    if (!dir) { errno = EINVAL; return NULL; }
    size_t length = wcslen(dir);
    wchar_t *query = realloc(dir, (length + 3) * sizeof *query);
    if (!query) { free(dir); return NULL; }
    wcscat(query, L"\\*");
    struct directory *d = calloc(1, sizeof *d);
    if (!d) { free(query); return NULL; }
    d->search = FindFirstFileW(query, &d->data);
    DWORD error = GetLastError();
    free(query);
    if (d->search == INVALID_HANDLE_VALUE) {
        free(d);
        errno = -rk_win_error(error);
        return NULL;
    }
    d->first = 1;
    return d;
}

const char *k1_win_dir_next(struct directory *d) {
    if (!d->first && !FindNextFileW(d->search, &d->data)) return NULL;
    d->first = 0;
    free(d->name);
    d->name = rk_utf8(d->data.cFileName);
    return d->name;
}

void k1_win_dir_close(struct directory *d) {
    FindClose(d->search);
    free(d->name);
    free(d);
}

char *mkdtemp(char *path) {
    static const char digits[] = "abcdefghijklmnopqrstuvwxyz0123456789";
    size_t len = strlen(path);
    if (len < 6 || strcmp(path + len - 6, "XXXXXX")) return NULL;
    for (int i = 0; i < 64; ++i) {
        unsigned char random[6];
        if (rk_random(random, sizeof random)) return NULL;
        for (int j = 0; j < 6; ++j) path[len - 6 + j] = digits[random[j] % 36];
        if (k1_win_fs(0, path, NULL) == 0) return path;
    }
    return NULL;
}

int fnmatch(const char *pattern, const char *path, int options) {
    (void)options;
    wchar_t *p = rk_utf16(pattern), *s = rk_utf16(path);
    int matched = p && s && PathMatchSpecW(s, p);
    free(s);
    free(p);
    return matched ? 0 : 1;
}

int rk_chdir(const char *path) { return k1_win_fs(5, path, NULL); }

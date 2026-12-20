/* Keep parent pipe ends nonblocking. Child processes receive only their
 * three standard streams and are tracked by handles, never by PID alone. */
#include "win.h"

struct tracked {
    HANDLE process, job;
    DWORD pid;
    struct tracked *next;
};
static struct tracked *children;

static HANDLE pair(int output, int *fd) {
    uint64_t nonce;
    if (rk_random(&nonce, sizeof nonce)) return INVALID_HANDLE_VALUE;
    wchar_t name[96];
    swprintf(name, 96, L"\\\\.\\pipe\\red-k1-job-%lu-%016llx",
             GetCurrentProcessId(), (unsigned long long)nonce);
    DWORD type = PIPE_TYPE_BYTE | PIPE_READMODE_BYTE | PIPE_NOWAIT | PIPE_REJECT_REMOTE_CLIENTS;
    DWORD flags = output ? PIPE_ACCESS_OUTBOUND : PIPE_ACCESS_INBOUND;
    HANDLE parent = CreateNamedPipeW(name, flags | FILE_FLAG_FIRST_PIPE_INSTANCE, type, 1,
                                     65536, 65536, 0, NULL);
    if (parent == INVALID_HANDLE_VALUE) return INVALID_HANDLE_VALUE;
    SECURITY_ATTRIBUTES attr = {sizeof attr, NULL, TRUE};
    HANDLE child = CreateFileW(name, output ? GENERIC_READ : GENERIC_WRITE, 0,
                               &attr, OPEN_EXISTING, 0, NULL);
    if (child == INVALID_HANDLE_VALUE) { CloseHandle(parent); return child; }
    *fd = rk_descriptor(parent, output ? _O_WRONLY : _O_RDONLY);
    if (*fd < 0) { CloseHandle(child); return INVALID_HANDLE_VALUE; }
    return child;
}

int rk_pipe_read(int fd, char *data, int cap) {
    HANDLE pipe = (HANDLE)_get_osfhandle(fd);
    DWORD available, bytes;
    if (!PeekNamedPipe(pipe, NULL, 0, NULL, &available, NULL))
        return GetLastError() == ERROR_BROKEN_PIPE ? 0 : -2;
    if (!available) return -1;
    DWORD count = available < (DWORD)cap ? available : (DWORD)cap;
    if (ReadFile(pipe, data, count, &bytes, NULL)) return (int)bytes;
    return GetLastError() == ERROR_NO_DATA ? -1 : -2;
}

int rk_pipe_write(int fd, const char *data, int len) {
    HANDLE pipe = (HANDLE)_get_osfhandle(fd);
    DWORD bytes;
    if (WriteFile(pipe, data, (DWORD)len, &bytes, NULL)) return bytes ? (int)bytes : -1;
    return GetLastError() == ERROR_PIPE_BUSY ? -1 : -2;
}

// Windows gives CreateProcess one string. Escape just the backslashes
// before quotation marks and the closing delimiter in each argument.
wchar_t *rk_command(char *const *argv) {
    size_t capacity = 1;
    for (size_t i = 0; argv[i]; i++) {
        capacity += strlen(argv[i]) * 2 + 3;
        if (capacity > 262144) return NULL;
    }
    wchar_t *line = calloc(capacity, sizeof *line);
    if (!line) return NULL;
    wchar_t *p = line;
    for (int i = 0; argv[i]; i++) {
        wchar_t *arg = i ? rk_utf16(argv[i]) : rk_path(argv[i]);
        if (!arg) { free(line); return NULL; }
        if (i) *p++ = ' ';
        *p++ = '"';
        const wchar_t *s = arg;
        while (*s) {
            size_t slashes = 0;
            while (*s == L'\\') { slashes++; ++s; }
            if (!*s || *s == '"') slashes *= 2;
            while (slashes) { *p++ = L'\\'; slashes--; }
            if (*s == '"') *p++ = L'\\';
            if (*s) *p++ = *s++;
        }
        *p++ = '"';
        free(arg);
    }
    if (p - line >= 32767) { free(line); return NULL; }
    return line;
}

static int by_name(const void *left, const void *right) {
    return _wcsicmp(*(wchar_t *const *)left, *(wchar_t *const *)right);
}

static wchar_t *environment(char *const *vars) {
    int count = 0;
    while (vars[count]) count++;
    wchar_t **items = calloc(count + 1, sizeof *items);
    if (!items) return NULL;
    wchar_t *block = NULL;
    size_t n = 2;
    int system_root = 0;
    for (int i = 0; i < count; i++) {
        if (!_strnicmp(vars[i], "SystemRoot=", 11)) system_root = 1;
        items[i] = rk_utf16(vars[i]);
        if (!items[i]) goto done;
        n += wcslen(items[i]) + 1;
    }
    // Win32 needs SystemRoot even when a worker has a private environment.
    if (!system_root) {
        wchar_t root[32768] = L"SystemRoot=";
        UINT size = GetWindowsDirectoryW(root + 11, 32757);
        if (!size || size >= 32757) goto done;
        items[count] = _wcsdup(root);
        if (!items[count]) goto done;
        count++;
        n += size + 12;
    }
    qsort(items, count, sizeof *items, by_name);
    block = calloc(n, sizeof *block);
    if (!block) goto done;
    size_t offset = 0;
    for (int i = 0; i < count; i++) {
        size_t size = wcslen(items[i]) + 1;
        memcpy(block + offset, items[i], size * sizeof *block);
        offset += size;
    }
done:
    for (int i = 0; i < count; i++) free(items[i]);
    free(items);
    return block;
}

int rk_spawn(char *const *argv, int *fds, const char *dir, char *const *env) {
    int result = -ENOMEM;
    HANDLE streams[3] = {INVALID_HANDLE_VALUE, INVALID_HANDLE_VALUE, INVALID_HANDLE_VALUE};
    for (int i = 0; i < 3; i++) fds[i] = -1;
    wchar_t *line = rk_command(argv);
    wchar_t *cwd = dir ? rk_path(dir) : NULL;
    wchar_t *vars = env ? environment(env) : NULL;
    struct tracked *child = calloc(1, sizeof *child);
    PROCESS_INFORMATION info = {0};
    STARTUPINFOEXW startup = {0};
    startup.StartupInfo.cb = sizeof startup;
    SIZE_T bytes = 0;
    BOOL initialized = FALSE;
    if (!line || (dir && !cwd) || (env && !vars) || !child) goto done;
    for (int i = 0; i < 3; i++) {
        streams[i] = pair(i == 0, &fds[i]);
        if (streams[i] == INVALID_HANDLE_VALUE) { result = -EIO; goto done; }
    }
    startup.StartupInfo.dwFlags = STARTF_USESTDHANDLES;
    startup.StartupInfo.hStdInput = streams[0];
    startup.StartupInfo.hStdOutput = streams[1];
    startup.StartupInfo.hStdError = streams[2];
    InitializeProcThreadAttributeList(NULL, 1, 0, &bytes);
    startup.lpAttributeList = malloc(bytes);
    if (!startup.lpAttributeList) goto done;
    initialized = InitializeProcThreadAttributeList(startup.lpAttributeList, 1, 0, &bytes);
    if (!initialized || !UpdateProcThreadAttribute(startup.lpAttributeList, 0,
        PROC_THREAD_ATTRIBUTE_HANDLE_LIST, streams, sizeof streams, NULL, NULL)) goto done;
    child->job = CreateJobObjectW(NULL, NULL);
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits = {0};
    limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
    if (!child->job || !SetInformationJobObject(child->job, JobObjectExtendedLimitInformation,
                                                 &limits, sizeof limits)) goto done;
    DWORD flags = CREATE_UNICODE_ENVIRONMENT | CREATE_NO_WINDOW | CREATE_SUSPENDED |
                  CREATE_NEW_PROCESS_GROUP | EXTENDED_STARTUPINFO_PRESENT;
    if (!CreateProcessW(NULL, line, NULL, NULL, TRUE, flags, vars, cwd, &startup.StartupInfo, &info)) {
        result = rk_win_error(GetLastError());
        goto done;
    }
    if (!AssignProcessToJobObject(child->job, info.hProcess) ||
        ResumeThread(info.hThread) == (DWORD)-1) {
        result = rk_win_error(GetLastError());
        TerminateProcess(info.hProcess, 1);
        CloseHandle(info.hProcess);
        goto done;
    }
    child->pid = info.dwProcessId;
    child->process = info.hProcess;
    child->next = children;
    children = child;
    result = (int)child->pid;
done:
    if (info.hThread) CloseHandle(info.hThread);
    if (initialized) DeleteProcThreadAttributeList(startup.lpAttributeList);
    free(startup.lpAttributeList);
    free(line);
    free(cwd);
    free(vars);
    for (int i = 0; i < 3; i++) {
        if (streams[i] != INVALID_HANDLE_VALUE) CloseHandle(streams[i]);
        if (result < 0 && fds[i] >= 0) rk_close(fds[i]);
    }
    if (result < 0) {
        if (child && child->job) CloseHandle(child->job);
        free(child);
    }
    return result;
}

int rk_wait(int pid, int block) {
    for (struct tracked **at = &children; *at; at = &(*at)->next) {
        struct tracked *child = *at;
        if (child->pid != (DWORD)pid) continue;
        DWORD status = 255;
        if (WaitForSingleObject(child->process, block ? INFINITE : 0) == WAIT_TIMEOUT) return -1;
        GetExitCodeProcess(child->process, &status);
        CloseHandle(child->process);
        CloseHandle(child->job);
        *at = child->next;
        free(child);
        return status > INT_MAX ? 255 : (int)status;
    }
    return 255;
}

void rk_stop_group(int pid, int force) {
    for (struct tracked *child = children; child; child = child->next) {
        if (child->pid == (DWORD)pid) {
            TerminateJobObject(child->job, force ? 137 : 143);
            break;
        }
    }
}

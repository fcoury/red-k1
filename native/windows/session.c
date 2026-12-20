/* The session protocol and authentication live in K1. Bind the transport
 * to the same private state directory and keep remote clients out. */
#include "win.h"

wchar_t *rk_command(char *const *argv);
static wchar_t listener_name[192];

static int pipe_key(const char *dir, const char *name, wchar_t *out) {
    if (!*name || strlen(name) > 104 || strpbrk(name, "/\\")) return -EINVAL;
    wchar_t *path = rk_path(dir);
    if (!path) return -EINVAL;
    HANDLE h = CreateFileW(path, READ_CONTROL | FILE_READ_ATTRIBUTES, RK_SHARING, NULL,
        OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT | FILE_FLAG_BACKUP_SEMANTICS, NULL);
    free(path);
    if (h == INVALID_HANDLE_VALUE) return -EACCES;
    BY_HANDLE_FILE_INFORMATION info;
    int ok = GetFileInformationByHandle(h, &info) && (info.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) &&
        !(info.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) && rk_owned(h);
    CloseHandle(h);
    if (!ok) return -EACCES;
    wchar_t *suffix = rk_utf16(name);
    if (!suffix) return -EINVAL;
    int n = swprintf(out, 192, L"\\\\.\\pipe\\red-k1-%08lx-%08lx%08lx-%ls",
                     info.dwVolumeSerialNumber, info.nFileIndexHigh, info.nFileIndexLow, suffix);
    free(suffix);
    return n < 0 || n >= 192 ? -EINVAL : 0;
}

static int listen_pipe(int first) {
    SECURITY_ATTRIBUTES sa;
    if (rk_security(&sa) < 0) return -EACCES;
    DWORD open = PIPE_ACCESS_DUPLEX | (first ? FILE_FLAG_FIRST_PIPE_INSTANCE : 0);
    DWORD mode = PIPE_TYPE_BYTE | PIPE_READMODE_BYTE | PIPE_NOWAIT | PIPE_REJECT_REMOTE_CLIENTS;
    HANDLE pipe = CreateNamedPipeW(listener_name, open, mode, 8, 65536, 65536, 0, &sa);
    int error = rk_win_error(GetLastError());
    LocalFree(sa.lpSecurityDescriptor);
    if (pipe == INVALID_HANDLE_VALUE) return error;
    // Start waiting before the owner publishes its PID. In nonblocking
    // mode the first successful call can mean only that listening began.
    ConnectNamedPipe(pipe, NULL);
    return rk_descriptor(pipe, _O_RDWR);
}

int rk_endpoint(const char *dir, const char *name, int listening) {
    wchar_t key[192];
    int rc = pipe_key(dir, name, key);
    if (rc < 0) return rc;
    if (listening) {
        wcscpy(listener_name, key);
        return listen_pipe(1);
    }
    // Identification is sufficient. The owner never needs to impersonate a
    // connecting client, even when client and owner use the same account.
    HANDLE pipe = CreateFileW(key, GENERIC_READ | GENERIC_WRITE, 0, NULL, OPEN_EXISTING,
                             SECURITY_SQOS_PRESENT | SECURITY_IDENTIFICATION, NULL);
    if (pipe == INVALID_HANDLE_VALUE) return rk_win_error(GetLastError());
    DWORD mode = PIPE_READMODE_BYTE | PIPE_NOWAIT;
    if (!SetNamedPipeHandleState(pipe, &mode, NULL, NULL)) {
        CloseHandle(pipe);
        return -EIO;
    }
    return rk_descriptor(pipe, _O_RDWR);
}

int rk_peer_pid(int fd) {
    ULONG pid = 0;
    if (!GetNamedPipeServerProcessId((HANDLE)_get_osfhandle(fd), &pid)) return -1;
    return (int)pid;
}

int rk_private_endpoint_file(const char *name, int socket) {
    if (socket) {
        const char *suffix = strrchr(name, '/');
        if (!suffix) return 0;
        char *dir = _strdup(name);
        if (!dir) return 0;
        dir[suffix - name] = 0;
        wchar_t key[192];
        int ok = pipe_key(dir, suffix + 1, key) == 0;
        free(dir);
        return ok && WaitNamedPipeW(key, 250);
    }
    wchar_t *path = rk_path(name);
    if (!path) return 0;
    HANDLE h = CreateFileW(path, READ_CONTROL | FILE_READ_ATTRIBUTES, RK_SHARING, NULL,
                           OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT, NULL);
    free(path);
    if (h == INVALID_HANDLE_VALUE) return 0;
    BY_HANDLE_FILE_INFORMATION info;
    int ok = GetFileInformationByHandle(h, &info) && info.nNumberOfLinks == 1 &&
        !(info.dwFileAttributes & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT)) &&
        rk_owned(h);
    CloseHandle(h);
    return ok;
}

int rk_accept(int listener) {
    HANDLE h = (HANDLE)_get_osfhandle(listener);
    if (!ConnectNamedPipe(h, NULL)) {
        DWORD error = GetLastError();
        if (error == ERROR_NO_DATA) {
            DisconnectNamedPipe(h);
            return -EAGAIN;
        }
        if (error != ERROR_PIPE_CONNECTED) return -EAGAIN;
    }
    // Swap in another instance at the same listener descriptor. Accepted
    // sessions can keep exchanging frames while a second client connects.
    int next = listen_pipe(0);
    if (next < 0) { DisconnectNamedPipe(h); return next; }
    int accepted = _dup(listener);
    if (accepted < 0 || _dup2(next, listener) != 0) {
        if (accepted >= 0) rk_close(accepted);
        DisconnectNamedPipe(h);
        accepted = -EIO;
    }
    rk_close(next);
    return accepted;
}

void rk_idle(int first, int second, int third, int timeout) {
    const int fds[] = {first, second, third};
    for (int i = 0; i < 3; i++) {
        if (fds[i] < 0) continue;
        HANDLE h = (HANDLE)_get_osfhandle(fds[i]);
        if (GetFileType(h) == FILE_TYPE_CHAR) {
            if (WaitForSingleObject(h, 0) == WAIT_OBJECT_0) return;
        } else {
            DWORD bytes;
            if (PeekNamedPipe(h, NULL, 0, NULL, &bytes, NULL) && bytes) return;
        }
    }
    if (timeout > 0) Sleep((DWORD)(timeout > 10 ? 10 : timeout));
}

int rk_owner_launch(char *const *argv) {
    wchar_t *line = rk_command(argv);
    wchar_t *path = rk_path(argv[0]);
    if (!line || !path) { free(line); free(path); return -ENOMEM; }
    STARTUPINFOW si = {0};
    si.cb = sizeof si;
    PROCESS_INFORMATION child = {0};
    int rc;
    if (!CreateProcessW(path, line, NULL, NULL, FALSE, DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP,
                        NULL, NULL, &si, &child)) rc = rk_win_error(GetLastError());
    else {
        rc = (int)child.dwProcessId;
        CloseHandle(child.hThread);
        CloseHandle(child.hProcess);
    }
    free(line);
    free(path);
    return rc;
}

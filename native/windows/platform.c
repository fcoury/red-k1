// Windows uses UTF-16 at the system boundary. The editor keeps UTF-8 and
// slash-separated absolute paths so byte and component offsets stay valid.
#include "win.h"
#include <aclapi.h>
#include <sddl.h>
#include <bcrypt.h>

int rk_win_error(DWORD code) {
    switch (code) {
    case ERROR_SUCCESS: return 0;
    case ERROR_FILE_NOT_FOUND:
    case ERROR_PATH_NOT_FOUND:
    case ERROR_INVALID_DRIVE: return -ENOENT;
    case ERROR_SHARING_VIOLATION:
    case ERROR_LOCK_VIOLATION: return -EBUSY;
    case ERROR_ACCESS_DENIED:
    case ERROR_WRITE_PROTECT: return -EACCES;
    case ERROR_FILE_EXISTS:
    case ERROR_ALREADY_EXISTS: return -EEXIST;
    case ERROR_DISK_FULL:
    case ERROR_HANDLE_DISK_FULL: return -ENOSPC;
    case ERROR_INVALID_HANDLE: return -EBADF;
    case ERROR_NOT_ENOUGH_MEMORY: return -ENOMEM;
    case ERROR_DIRECTORY: return -ENOTDIR;
    case ERROR_FILENAME_EXCED_RANGE: return -ENAMETOOLONG;
    case ERROR_INVALID_PARAMETER:
    case ERROR_INVALID_NAME: return -EINVAL;
    default: return -EIO;
    }
}

wchar_t *rk_utf16(const char *s) {
    if (!s) return NULL;
    int count = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s, -1, NULL, 0);
    if (count <= 0) return NULL;
    wchar_t *result = calloc((size_t)count + 1, sizeof *result);
    if (!result) return NULL;
    if (!MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s, -1, result, count)) {
        free(result);
        return NULL;
    }
    return result;
}

char *rk_utf8(const wchar_t *s) {
    int n = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, s, -1, NULL, 0, NULL, NULL);
    if (n <= 0) return NULL;
    char *result = malloc((size_t)n);
    if (!result) return NULL;
    if (!WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, s, -1, result, n, NULL, NULL)) {
        free(result);
        return NULL;
    }
    return result;
}

wchar_t *rk_path(const char *s) {
    // A drive is a root component in saved workspaces. /C: denotes C:\.
    if (s[0] == '/' && s[1] && s[2] == ':') ++s;
    wchar_t *result = rk_utf16(s);
    if (!result) return NULL;
    for (wchar_t *p = result; *p; ++p) if (*p == L'/') *p = L'\\';
    if (result[0] && result[1] == L':' && result[2] == 0) result[2] = L'\\';
    return result;
}

int rk_local_path(const wchar_t *s, char *out, size_t cap) {
    const char *start = "";
    if (!wcsncmp(s, L"\\\\?\\UNC\\", 8)) { s += 8; start = "//"; }
    else {
        if (!wcsncmp(s, L"\\\\?\\", 4)) s += 4;
        if (s[0] && s[1] == L':') start = "/";
    }
    char *text = rk_utf8(s);
    if (!text) return -EINVAL;
    size_t n = strlen(text) + strlen(start);
    if (n >= cap) { free(text); return -ENAMETOOLONG; }
    strcpy(out, start);
    strcat(out, text);
    free(text);
    for (size_t i = 0; i < n; i++) if (out[i] == '\\') out[i] = '/';
    if (n == 4 && out[2] == ':' && out[3] == '/') out[--n] = 0;
    return (int)n;
}

int rk_random(void *dest, size_t len) {
    if (len > ULONG_MAX) return -EINVAL;
    return BCryptGenRandom(NULL, dest, (ULONG)len, BCRYPT_USE_SYSTEM_PREFERRED_RNG) == 0 ? 0 : -EIO;
}

static PSID current_user(TOKEN_USER **storage) {
    HANDLE token;
    DWORD bytes = 0;
    *storage = NULL;
    if (!OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &token)) return NULL;
    GetTokenInformation(token, TokenUser, NULL, 0, &bytes);
    TOKEN_USER *data = malloc(bytes);
    if (data && !GetTokenInformation(token, TokenUser, data, bytes, &bytes)) {
        free(data);
        data = NULL;
    }
    CloseHandle(token);
    *storage = data;
    return data ? data->User.Sid : NULL;
}

// Private state and local named pipes may be opened by this account and
// SYSTEM. Use an explicit protected DACL even in a shared parent directory.
int rk_security(SECURITY_ATTRIBUTES *sa) {
    TOKEN_USER *storage = NULL;
    PSID sid = current_user(&storage);
    LPWSTR text = NULL;
    int rc = -EACCES;
    *sa = (SECURITY_ATTRIBUTES){sizeof *sa, NULL, FALSE};
    if (sid && ConvertSidToStringSidW(sid, &text)) {
        wchar_t spec[512];
        int len = swprintf(spec, 512, L"O:%lsD:P(A;OICI;FA;;;%ls)(A;OICI;FA;;;SY)", text, text);
        if (len > 0 && len < 512 && ConvertStringSecurityDescriptorToSecurityDescriptorW(
              spec, SDDL_REVISION_1, &sa->lpSecurityDescriptor, NULL)) rc = 0;
        LocalFree(text);
    }
    free(storage);
    return rc;
}

int rk_owned(HANDLE h) {
    TOKEN_USER *storage = NULL;
    PSID user = current_user(&storage), owner = NULL;
    PSECURITY_DESCRIPTOR descriptor = NULL;
    PACL acl = NULL;
    int ok = user && GetSecurityInfo(h, SE_FILE_OBJECT,
        OWNER_SECURITY_INFORMATION | DACL_SECURITY_INFORMATION,
        &owner, NULL, &acl, NULL, &descriptor) == ERROR_SUCCESS &&
        acl && owner && EqualSid(user, owner);
    for (DWORD i = 0; ok && i < acl->AceCount; i++) {
        ACE_HEADER *ace;
        if (!GetAce(acl, i, (void **)&ace)) { ok = 0; break; }
        if (ace->AceType == ACCESS_DENIED_ACE_TYPE) continue;
        if (ace->AceType != ACCESS_ALLOWED_ACE_TYPE) { ok = 0; break; }
        PSID granted = &((ACCESS_ALLOWED_ACE *)ace)->SidStart;
        if (!EqualSid(granted, user) && !IsWellKnownSid(granted, WinLocalSystemSid) &&
            !IsWellKnownSid(granted, WinCreatorOwnerSid)) ok = 0;
    }
    LocalFree(descriptor);
    free(storage);
    return ok;
}

int rk_descriptor(HANDLE h, int flags) {
    if (h == INVALID_HANDLE_VALUE) return rk_win_error(GetLastError());
    int fd = _open_osfhandle((intptr_t)h, flags | _O_BINARY | _O_NOINHERIT);
    if (fd < 0) { int rc = -errno; CloseHandle(h); return rc; }
    return fd;
}

int rk_pid(void) { return (int)GetCurrentProcessId(); }
int rk_alive(int pid) {
    if (pid <= 0) return 0;
    HANDLE proc = OpenProcess(SYNCHRONIZE, FALSE, (DWORD)pid);
    if (!proc) return GetLastError() == ERROR_ACCESS_DENIED;
    int active = WaitForSingleObject(proc, 0) == WAIT_TIMEOUT;
    CloseHandle(proc);
    return active;
}

#include "win.h"

int rk_clipboard_set(HWND owner, const void *bytes, size_t n) {
    if (n > INT_MAX) return 0;
    int count = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, bytes, (int)n, NULL, 0);
    if (!count && n) return 0;
    HGLOBAL mem = GlobalAlloc(GMEM_MOVEABLE, (size_t)(count + 1) * sizeof(wchar_t));
    if (!mem) return 0;
    wchar_t *text = GlobalLock(mem);
    if (!text) { GlobalFree(mem); return 0; }
    if (count) MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, bytes, (int)n, text, count);
    text[count] = 0;
    GlobalUnlock(mem);
    if (OpenClipboard(owner)) {
        if (EmptyClipboard() && SetClipboardData(CF_UNICODETEXT, mem)) mem = NULL;
        CloseClipboard();
    }
    if (mem) GlobalFree(mem);
    return mem == NULL;
}

char *rk_clipboard_get(HWND owner) {
    char *text = NULL;
    if (OpenClipboard(owner)) {
        HANDLE mem = GetClipboardData(CF_UNICODETEXT);
        const wchar_t *s = mem ? GlobalLock(mem) : NULL;
        if (s) {
            size_t cap = GlobalSize(mem) / sizeof *s;
            if (cap <= 16777217 && wmemchr(s, 0, cap)) text = rk_utf8(s);
            GlobalUnlock(mem);
        }
        CloseClipboard();
    }
    return text;
}

// Terminal transfers run in a short-lived helper. K1 checks the target
// buffer and revision on return just as it does for pbpaste on macOS.
int rk_clipboard_transfer(int reading) {
    HWND window = CreateWindowExW(0, L"STATIC", NULL, 0, 0, 0, 0, 0, HWND_MESSAGE, NULL, NULL, NULL);
    if (!window) return 1;
    int ok = 0;
    if (reading) {
        char *text = rk_clipboard_get(window);
        if (text) {
            size_t n = strlen(text);
            ok = n <= 1048576 && fwrite(text, 1, n, stdout) == n;
            free(text);
        }
    } else {
        char *bytes = malloc(1048577);
        if (bytes) {
            size_t n = fread(bytes, 1, 1048577, stdin);
            if (!ferror(stdin) && n <= 1048576) ok = rk_clipboard_set(window, bytes, n);
            free(bytes);
        }
    }
    DestroyWindow(window);
    return ok ? 0 : 1;
}

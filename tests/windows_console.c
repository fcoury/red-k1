/* A real console with a private input buffer. No focus changes or keystrokes
 * reach the user's current terminal. Run in a new empty test directory. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <string.h>

static int type(HANDLE in, const wchar_t *text) {
    for (size_t i = 0; text[i]; ++i) {
        INPUT_RECORD r = {0};
        r.EventType = KEY_EVENT;
        r.Event.KeyEvent.bKeyDown = TRUE;
        r.Event.KeyEvent.wRepeatCount = 1;
        r.Event.KeyEvent.uChar.UnicodeChar = text[i];
        if (text[i] == 27) r.Event.KeyEvent.wVirtualKeyCode = VK_ESCAPE;
        if (text[i] == 13) r.Event.KeyEvent.wVirtualKeyCode = VK_RETURN;
        DWORD count;
        if (!WriteConsoleInputW(in, &r, 1, &count) || count != 1) return 0;
    }
    return 1;
}

int main(void) {
    FILE *log = fopen("console.log", "w");
    if (!log) return 1;
    setbuf(log, NULL);
    HANDLE seed = CreateFileW(L"console.txt", GENERIC_WRITE, 0, NULL, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, NULL);
    DWORD bytes;
    if (seed == INVALID_HANDLE_VALUE || !WriteFile(seed, "seed\r\n", 6, &bytes, NULL)) return 1;
    CloseHandle(seed);
    STARTUPINFOW si = {0};
    PROCESS_INFORMATION pi = {0};
    si.cb = sizeof si;
    wchar_t line[] = L"red-k1.exe console.txt";
    if (!CreateProcessW(L"red-k1.exe", line, NULL, NULL, FALSE, CREATE_NEW_CONSOLE,
                        NULL, NULL, &si, &pi)) return 1;
    CloseHandle(pi.hThread);
    int rc = 1;
    FreeConsole();
    for (int i = 0; i < 100; i++) {
        if (AttachConsole(pi.dwProcessId)) break;
        Sleep(50);
    }
    HANDLE in = CreateFileW(L"CONIN$", GENERIC_WRITE | GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE,
                            NULL, OPEN_EXISTING, 0, NULL);
    DWORD mode = ENABLE_LINE_INPUT;
    for (int i = 0; i < 220; ++i) {
        if (WaitForSingleObject(pi.hProcess, 0) == WAIT_OBJECT_0) break;
        if (GetConsoleMode(in, &mode) && !(mode & ENABLE_LINE_INPUT)) break;
        Sleep(50);
    }
    fprintf(log, "console mode %lu\n", mode);
    if (mode & ENABLE_LINE_INPUT) goto done;
    Sleep(500);
    if (!type(in, L"i\u03bb\U0001F4A1\x1b")) goto done;
    Sleep(700);
    if (!type(in, L":wq\r")) goto done;
    if (WaitForSingleObject(pi.hProcess, 12000) != WAIT_OBJECT_0) goto done;
    DWORD code;
    if (!GetExitCodeProcess(pi.hProcess, &code)) goto done;
    fprintf(log, "exit code %lu\n", code);
    if (code) goto done;
    FILE *file = fopen("console.txt", "rb");
    if (!file) goto done;
    char buf[64] = {0};
    size_t n = fread(buf, 1, sizeof buf, file);
    fclose(file);
    fprintf(log, "bytes %zu\n", n);
    const char *expected = "\xce\xbb\xf0\x9f\x92\xa1seed\r\n";
    if (n == strlen(expected) && !memcmp(buf, expected, n)) {
        fprintf(log, "Windows console Unicode insert and write passed\n");
        rc = 0;
    }
done:
    if (WaitForSingleObject(pi.hProcess, 0) == WAIT_TIMEOUT) TerminateProcess(pi.hProcess, 1);
    CloseHandle(pi.hProcess);
    CloseHandle(in);
    fclose(log);
    return rc;
}

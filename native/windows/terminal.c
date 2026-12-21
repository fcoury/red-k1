/* Translate console records into the same UTF-8 and CSI stream consumed on
 * POSIX. Never let cooked input or a console handler eat normal Ctrl keys. */
#include "win.h"

struct modes { DWORD input, output, code_in, code_out; };
static volatile LONG stopped, resized;
static WORD repeats;
static KEY_EVENT_RECORD repeated;
static wchar_t high;
static DWORD buttons;

static BOOL WINAPI on_control(DWORD code) {
    (void)code;
    InterlockedExchange(&stopped, 1);
    return TRUE;
}

void rk_signals(void) { SetConsoleCtrlHandler(on_control, TRUE); }

int rk_signal(void) {
    if (stopped) return 1;
    return InterlockedExchange(&resized, 0) ? 3 : 0;
}

int rk_tty_init(struct modes *m) {
    m->code_in = GetConsoleCP();
    m->code_out = GetConsoleOutputCP();
    return GetConsoleMode(GetStdHandle(STD_INPUT_HANDLE), &m->input) &&
           GetConsoleMode(GetStdHandle(STD_OUTPUT_HANDLE), &m->output) ? 0 : -1;
}

void rk_tty_leave(const struct modes *m) {
    SetConsoleMode(GetStdHandle(STD_INPUT_HANDLE), m->input);
    SetConsoleMode(GetStdHandle(STD_OUTPUT_HANDLE), m->output);
    SetConsoleCP(m->code_in);
    SetConsoleOutputCP(m->code_out);
    high = repeats = buttons = 0;
}

int rk_tty_enter(const struct modes *m) {
    DWORD input = ENABLE_EXTENDED_FLAGS | ENABLE_WINDOW_INPUT | ENABLE_MOUSE_INPUT;
    DWORD output = m->output | ENABLE_PROCESSED_OUTPUT | ENABLE_VIRTUAL_TERMINAL_PROCESSING;
    if (!SetConsoleMode(GetStdHandle(STD_INPUT_HANDLE), input) ||
        !SetConsoleMode(GetStdHandle(STD_OUTPUT_HANDLE), output) ||
        !SetConsoleCP(CP_UTF8) || !SetConsoleOutputCP(CP_UTF8)) {
        rk_tty_leave(m);
        return -1;
    }
    return 0;
}

void rk_tty_size(int *cols, int *rows) {
    CONSOLE_SCREEN_BUFFER_INFO info;
    if (GetConsoleScreenBufferInfo(GetStdHandle(STD_OUTPUT_HANDLE), &info)) {
        *cols = info.srWindow.Right - info.srWindow.Left + 1;
        *rows = info.srWindow.Bottom - info.srWindow.Top + 1;
    }
}

static int key(KEY_EVENT_RECORD e, char *out, size_t room) {
    static const int function_keys[] = {11,12,13,14,15,17,18,19,20,21,23,24};
    WORD vk = e.wVirtualKeyCode;
    DWORD flags = e.dwControlKeyState;
    int shift = (flags & SHIFT_PRESSED) != 0;
    int alt = (flags & (LEFT_ALT_PRESSED | RIGHT_ALT_PRESSED)) != 0;
    int ctrl = (flags & (LEFT_CTRL_PRESSED | RIGHT_CTRL_PRESSED)) != 0;
    int mods = 1 + shift + alt * 2 + ctrl * 4;
    int number = 0;
    char final = 0;
    switch (vk) {
    case VK_UP: final = 'A'; break;
    case VK_DOWN: final = 'B'; break;
    case VK_RIGHT: final = 'C'; break;
    case VK_LEFT: final = 'D'; break;
    case VK_END: final = 'F'; break;
    case VK_HOME: final = 'H'; break;
    case VK_INSERT: number = 2; break;
    case VK_DELETE: number = 3; break;
    case VK_PRIOR: number = 5; break;
    case VK_NEXT: number = 6; break;
    case VK_TAB:
        if (shift) final = 'Z';
        break;
    default:
        if (vk >= VK_F1 && vk <= VK_F12) number = function_keys[vk - VK_F1];
    }
    if (final) return snprintf(out, room, "\x1b[1;%d%c", mods, final);
    if (number) return snprintf(out, room, "\x1b[%d;%d~", number, mods);

    wchar_t c = e.uChar.UnicodeChar;
    if (vk == VK_BACK) c = 127;
    if (!c && ctrl && vk >= 'A' && vk <= 'Z') c = (wchar_t)(vk - 'A' + 1);
    if (!c && !(ctrl && vk == VK_SPACE)) return 0;
    if (c >= 0xd800 && c <= 0xdbff) { high = c; return 0; }
    wchar_t pair[2] = {high, c};
    int count = high && c >= 0xdc00 && c <= 0xdfff ? 2 : 1;
    high = 0;
    // Right Alt plus Control is AltGr on many international layouts.
    int prefix = alt && !(ctrl && c >= 32 && c != 127);
    if (prefix) *out = 27;
    return prefix + WideCharToMultiByte(CP_UTF8, 0, pair + 2 - count, count,
                                         out + prefix, (int)room - prefix, NULL, NULL);
}

static int mouse(MOUSE_EVENT_RECORD e, char *out, size_t room) {
    DWORD now = e.dwButtonState & 7;
    int code = 0, released = 0;
    if (e.dwEventFlags & MOUSE_WHEELED) code = (short)HIWORD(e.dwButtonState) > 0 ? 64 : 65;
    else if (e.dwEventFlags & MOUSE_HWHEELED) code = (short)HIWORD(e.dwButtonState) > 0 ? 67 : 66;
    else {
        if (!buttons && !now) return 0;
        DWORD active = now ? now : buttons;
        released = !now;
        code = active & 1 ? 0 : active & 4 ? 1 : 2;
        if (e.dwEventFlags == MOUSE_MOVED) code += 32;
        buttons = now;
    }
    CONSOLE_SCREEN_BUFFER_INFO info;
    if (e.dwControlKeyState & SHIFT_PRESSED) code |= 4;
    if (e.dwControlKeyState & (LEFT_ALT_PRESSED | RIGHT_ALT_PRESSED)) code |= 8;
    if (e.dwControlKeyState & (LEFT_CTRL_PRESSED | RIGHT_CTRL_PRESSED)) code |= 16;
    COORD at = e.dwMousePosition;
    if (GetConsoleScreenBufferInfo(GetStdHandle(STD_OUTPUT_HANDLE), &info)) {
        at.X -= info.srWindow.Left;
        at.Y -= info.srWindow.Top;
    }
    if (at.X < 0 || at.Y < 0) return 0;
    return snprintf(out, room, "\x1b[<%d;%d;%d%c", code, at.X + 1, at.Y + 1, released ? 'm' : 'M');
}

int rk_input(char *dst, size_t cap, int timeout) {
    if (cap < 64) return -1;
    HANDLE in = GetStdHandle(STD_INPUT_HANDLE);
    size_t used = 0;
    while (cap - used >= 64) {
        if (repeats) {
            used += key(repeated, dst + used, cap - used);
            repeats--;
            continue;
        }
        DWORD ready = WaitForSingleObject(in, used || resized ? 0 : (DWORD)timeout);
        if (ready == WAIT_TIMEOUT) break;
        if (ready != WAIT_OBJECT_0) return -1;
        INPUT_RECORD event;
        DWORD n;
        if (!ReadConsoleInputW(in, &event, 1, &n) || n != 1) return -1;
        timeout = 0;
        if (event.EventType == KEY_EVENT && event.Event.KeyEvent.bKeyDown) {
            repeated = event.Event.KeyEvent;
            repeats = repeated.wRepeatCount;
        } else if (event.EventType == MOUSE_EVENT) {
            used += mouse(event.Event.MouseEvent, dst + used, cap - used);
        } else if (event.EventType == WINDOW_BUFFER_SIZE_EVENT) {
            InterlockedExchange(&resized, 1);
        } else if (event.EventType == FOCUS_EVENT) {
            memcpy(dst + used, event.Event.FocusEvent.bSetFocus ? "\x1b[I" : "\x1b[O", 3);
            used += 3;
        }
    }
    return (int)used;
}

void rk_suspend(void) {
    // Win32 has no shell job-control signal. Only minimize a console that
    // belongs to this process, leaving an embedding terminal untouched.
    HWND hwnd = GetConsoleWindow();
    DWORD owner = 0;
    if (hwnd && GetWindowThreadProcessId(hwnd, &owner) && owner == GetCurrentProcessId())
        ShowWindow(hwnd, SW_MINIMIZE);
}

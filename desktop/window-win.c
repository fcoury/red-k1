// A Win32 window owns a retained DIB and a queue of editor input. Painting
// the caret on top keeps it out of the row cache when the cursor moves.
#define COBJMACROS
#define UNICODE
#define _UNICODE
#include "../native/windows/win.h"
#include "window.h"
#include "font-win.h"
#include <commdlg.h>
#include <imm.h>
#include <shellapi.h>
#include <windowsx.h>
#include <wincodec.h>

enum { KEY = 1, TEXT, PASTE, MOUSE, MENU, OPEN, CLOSE, REFRESH };
enum { INSET = 6, MAX_EVENTS = 1024 };
enum { NEW = 101, CHOOSE, FIND, SAVE, SAVE_AS, SAVE_ALL, QUIT, UNDO, REDO, CUT, COPY, PASTE_CMD,
       SELECT_ALL, SEARCH, TREE, COMMANDS, INCREASE, DECREASE, HELP, VERSION };

static struct {
    HWND hwnd;
    HFONT fonts[RK_FACE_COUNT];
    HDC surface;
    HBITMAP image;
    HGDIOBJ previous;
    void *pixels;
    int width, height, line, pitch, size, dpi;
    int cx, cy, bar, visible;
    uint32_t paper, accent;
    RKInput queue[MAX_EVENTS], last;
    unsigned head, count;
    char destination[32768];
    wchar_t high;
    int com;
} gui;

static COLORREF color(uint32_t rgb) {
    return RGB((rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255);
}

static void enqueue(RKInput item) {
    if (item.type == REFRESH && gui.count &&
        gui.queue[(gui.head + gui.count - 1) % MAX_EVENTS].type == REFRESH) return;
    if (gui.count >= MAX_EVENTS || item.length > 16777216) return;
    if (item.text) {
        char *copy = malloc((size_t)item.length + 1);
        if (!copy) return;
        memcpy(copy, item.text, (size_t)item.length);
        copy[item.length] = 0;
        item.text = copy;
    }
    gui.queue[(gui.head + gui.count++) % MAX_EVENTS] = item;
}

static void push(int type, const char *text) {
    enqueue((RKInput){.type = type, .text = text, .length = text ? (int64_t)strlen(text) : 0});
}

static void push_text(int type, const wchar_t *s) {
    char *text = rk_utf8(s);
    if (text && *text) push(type, text);
    free(text);
}

static void push_path(const wchar_t *path) {
    char text[32768];
    if (rk_local_path(path, text, sizeof text) > 0) push(OPEN, text);
}

static void fill(HDC dc, const RECT *area, uint32_t rgb) {
    SetDCBrushColor(dc, color(rgb));
    FillRect(dc, area, (HBRUSH)GetStockObject(DC_BRUSH));
}

static void release_surface(void) {
    if (gui.previous) SelectObject(gui.surface, gui.previous);
    if (gui.image) DeleteObject(gui.image);
    if (gui.surface) DeleteDC(gui.surface);
    gui.surface = NULL;
    gui.image = NULL;
    gui.previous = gui.pixels = NULL;
}

static void release_fonts(void) {
    // DirectWrite fallbacks borrow the window's current primary faces.
    rk_release_fonts();
    for (int face = 0; face < RK_FACE_COUNT; ++face) {
        if (gui.fonts[face]) DeleteObject(gui.fonts[face]);
        gui.fonts[face] = NULL;
    }
}

static void resize_font(int size, int dpi) {
    release_fonts();
    gui.size = size < 9 ? 9 : size > 44 ? 44 : size;
    gui.dpi = dpi;
    LOGFONTW spec = {0};
    spec.lfHeight = -MulDiv(gui.size, dpi, 96);
    spec.lfCharSet = DEFAULT_CHARSET;
    spec.lfQuality = CLEARTYPE_QUALITY;
    spec.lfPitchAndFamily = FIXED_PITCH | FF_MODERN;
    wcscpy(spec.lfFaceName, L"Consolas");
    for (int face = 0; face < RK_FACE_COUNT; ++face) {
        spec.lfWeight = (face & RK_BOLD) ? FW_BOLD : FW_DONTCARE;
        spec.lfItalic = (face & RK_ITALIC) != 0;
        spec.lfUnderline = (face & RK_UNDERLINE) != 0;
        gui.fonts[face] = CreateFontIndirectW(&spec);
    }
    HDC dc = GetDC(gui.hwnd);
    HGDIOBJ old = SelectObject(dc, gui.fonts[0]);
    SIZE bounds = {0};
    GetTextExtentPoint32W(dc, L"M", 1, &bounds);
    SelectObject(dc, old);
    ReleaseDC(gui.hwnd, dc);
    gui.pitch = bounds.cx ? bounds.cx : 9;
    gui.line = (bounds.cy ? bounds.cy : 16) + 2;
    gui.width = 0;
    push(REFRESH, NULL);
}

int rk_gui_icons(void) {
    HDC dc = GetDC(gui.hwnd);
    HGDIOBJ old = SelectObject(dc, gui.fonts[0]);
    WORD glyph;
    int ok = GetGlyphIndicesW(dc, L"\uf15b", 1, &glyph, GGI_MARK_NONEXISTING_GLYPHS) != GDI_ERROR &&
             glyph != 0xffff;
    SelectObject(dc, old);
    ReleaseDC(gui.hwnd, dc);
    return ok;
}

void rk_gui_size(int64_t *cols, int64_t *rows) {
    RECT rect;
    GetClientRect(gui.hwnd, &rect);
    int w = rect.right > 0 ? rect.right : 1;
    int h = rect.bottom > 0 ? rect.bottom : 1;
    if (gui.width != w || gui.height != h) {
        release_surface();
        gui.width = w;
        gui.height = h;
        gui.surface = CreateCompatibleDC(NULL);
        BITMAPINFO info = {0};
        info.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
        info.bmiHeader.biWidth = w;
        info.bmiHeader.biHeight = -h;
        info.bmiHeader.biPlanes = 1;
        info.bmiHeader.biBitCount = 32;
        info.bmiHeader.biCompression = BI_RGB;
        gui.image = CreateDIBSection(gui.surface, &info, DIB_RGB_COLORS, &gui.pixels, NULL, 0);
        if (gui.image) {
            gui.previous = SelectObject(gui.surface, gui.image);
            fill(gui.surface, &rect, gui.paper);
        }
    }
    *cols = w > 2 * INSET + gui.pitch ? (w - 2 * INSET) / gui.pitch : 1;
    *rows = h > 2 * INSET + gui.line ? (h - 2 * INSET) / gui.line : 1;
}

void rk_gui_frame(int64_t rows, uint32_t paper, uint32_t accent, int light, const char *title) {
    (void)rows;
    (void)light;
    if (gui.paper != paper && gui.image) {
        RECT area = {0, 0, gui.width, gui.height};
        fill(gui.surface, &area, paper);
    }
    gui.paper = paper;
    gui.accent = accent;
    wchar_t *name = rk_utf16(title);
    if (name) SetWindowTextW(gui.hwnd, name);
    free(name);
}

void rk_gui_run(int64_t x, int64_t y, int64_t width, uint32_t fg, uint32_t bg,
                int face, const void *data, size_t n) {
    if (!gui.image || n > INT_MAX || (unsigned)face >= RK_FACE_COUNT) return;
    int left = INSET + (int)x * gui.pitch, top = INSET + (int)y * gui.line;
    RECT area = {left, top, left + (int)width * gui.pitch, top + gui.line};
    HDC dc = gui.surface;
    fill(dc, &area, bg);
    int separator = rk_powerline(data, n);
    if (separator) {
        int start = separator < 3 ? left : area.right - 1;
        int tip = separator < 3 ? area.right - 1 : left;
        POINT points[] = {{start, top}, {tip, top + gui.line / 2}, {start, area.bottom - 1}};
        HGDIOBJ pen = SelectObject(dc, GetStockObject(DC_PEN));
        HGDIOBJ brush = SelectObject(dc, GetStockObject(DC_BRUSH));
        SetDCPenColor(dc, color(fg));
        SetDCBrushColor(dc, color(fg));
        if (separator & 1) Polygon(dc, points, 3);
        else Polyline(dc, points, 3);
        SelectObject(dc, brush);
        SelectObject(dc, pen);
        return;
    }
    wchar_t buf[512], *text = buf;
    if (n > sizeof buf / sizeof *buf) text = malloc(n * sizeof *text);
    if (!text) return;
    int length = MultiByteToWideChar(CP_UTF8, 0, data, (int)n, text, (int)n);
    HGDIOBJ old = SelectObject(dc, gui.fonts[face]);
    SetTextColor(dc, color(fg));
    SetBkMode(dc, TRANSPARENT);
    if (!rk_draw_scalar(dc, &area, text, length, face))
        ExtTextOutW(dc, left, top + 1, ETO_CLIPPED, &area, text, length, NULL);
    SelectObject(dc, old);
    if (text != buf) free(text);
}

static void paint(HDC dc) {
    if (!gui.image) return;
    BitBlt(dc, 0, 0, gui.width, gui.height, gui.surface, 0, 0, SRCCOPY);
    if (gui.visible) {
        int x = INSET + gui.cx * gui.pitch;
        int y = INSET + gui.cy * gui.line;
        RECT rect = {x, y, x + (gui.bar ? 2 : gui.pitch), y + gui.line};
        if (gui.bar) fill(dc, &rect, gui.accent);
        else {
            InvertRect(dc, &rect);
            SetDCBrushColor(dc, color(gui.accent));
            FrameRect(dc, &rect, (HBRUSH)GetStockObject(DC_BRUSH));
        }
    }
}

void rk_gui_cursor(int64_t x, int64_t y, int bar, int visible) {
    gui.cx = (int)x;
    gui.cy = (int)y;
    gui.bar = bar;
    gui.visible = visible;
    HIMC im = ImmGetContext(gui.hwnd);
    if (im) {
        COMPOSITIONFORM form = {.dwStyle = CFS_POINT,
            .ptCurrentPos = {INSET + gui.cx * gui.pitch, INSET + gui.cy * gui.line}};
        ImmSetCompositionWindow(im, &form);
        ImmReleaseContext(gui.hwnd, im);
    }
    InvalidateRect(gui.hwnd, NULL, FALSE);
    UpdateWindow(gui.hwnd);
}

int rk_gui_copy(const void *bytes, size_t n, int primary) {
    return !primary && rk_clipboard_set(gui.hwnd, bytes, n);
}

void rk_gui_paste(int64_t request, int primary) {
    char *text = primary ? NULL : rk_clipboard_get(gui.hwnd);
    enqueue((RKInput){.type = PASTE, .x = request, .y = text != NULL, .text = text,
                      .length = text ? (int64_t)strlen(text) : 0});
    free(text);
}

static int choose(int save, const char *suggestion) {
    wchar_t path[32768] = {0};
    if (suggestion) {
        wchar_t *initial = rk_utf16(suggestion);
        if (initial) wcsncpy(path, initial, 32767);
        free(initial);
    }
    OPENFILENAMEW cfg = {0};
    cfg.lStructSize = sizeof cfg;
    cfg.hwndOwner = gui.hwnd;
    cfg.lpstrFile = path;
    cfg.nMaxFile = 32768;
    cfg.lpstrFilter = L"All files\0*.*\0Text files\0*.txt\0";
    cfg.Flags = OFN_EXPLORER | OFN_PATHMUSTEXIST | OFN_NOCHANGEDIR |
        (save ? OFN_OVERWRITEPROMPT : OFN_FILEMUSTEXIST);
    if (!(save ? GetSaveFileNameW(&cfg) : GetOpenFileNameW(&cfg))) return 0;
    return rk_local_path(path, gui.destination, sizeof gui.destination) > 0;
}

const char *rk_gui_destination(const char *suggested) {
    return choose(1, suggested) ? gui.destination : NULL;
}

int rk_gui_close_decision(void) {
    int choice = MessageBoxW(gui.hwnd, L"Save all changed buffers before closing?",
        L"Red K1", MB_YESNOCANCEL | MB_ICONWARNING | MB_DEFBUTTON3);
    if (choice == IDYES) return 1;
    return choice == IDNO ? 2 : 0;
}

static void command(int id) {
    static const char *labels[] = {
        "enew", NULL, "files", "save", "saveas", "wa", "quit", "undo", "redo", "cut",
        "copy", "paste", "select", "search", "tree", "commands", NULL, NULL, "help", "version"
    };
    if (id == CHOOSE) {
        if (choose(0, NULL)) push(OPEN, gui.destination);
    } else if (id == INCREASE || id == DECREASE) {
        resize_font(gui.size + (id == INCREASE ? 1 : -1), gui.dpi);
    } else if (id >= NEW && id <= VERSION && labels[id - NEW]) push(MENU, labels[id - NEW]);
}

static HMENU menu(void) {
    HMENU bar = CreateMenu(), file = CreatePopupMenu(), edit = CreatePopupMenu(), view = CreatePopupMenu();
    AppendMenuW(file, MF_STRING, NEW, L"&New Buffer\tCtrl+Shift+N");
    AppendMenuW(file, MF_STRING, CHOOSE, L"&Open…\tCtrl+Shift+O");
    AppendMenuW(file, MF_STRING, FIND, L"&Find Files…\tCtrl+O");
    AppendMenuW(file, MF_SEPARATOR, 0, NULL);
    AppendMenuW(file, MF_STRING, SAVE, L"&Save\tCtrl+S");
    AppendMenuW(file, MF_STRING, SAVE_AS, L"Save &As…\tCtrl+Shift+S");
    AppendMenuW(file, MF_STRING, SAVE_ALL, L"Save A&ll");
    AppendMenuW(file, MF_SEPARATOR, 0, NULL);
    AppendMenuW(file, MF_STRING, QUIT, L"&Quit\tAlt+F4");
    AppendMenuW(edit, MF_STRING, UNDO, L"&Undo\tCtrl+Z");
    AppendMenuW(edit, MF_STRING, REDO, L"&Redo\tCtrl+Shift+Z");
    AppendMenuW(edit, MF_SEPARATOR, 0, NULL);
    AppendMenuW(edit, MF_STRING, CUT, L"Cu&t\tCtrl+Shift+X");
    AppendMenuW(edit, MF_STRING, COPY, L"&Copy\tCtrl+Shift+C");
    AppendMenuW(edit, MF_STRING, PASTE_CMD, L"&Paste\tCtrl+Shift+V");
    AppendMenuW(edit, MF_STRING, SELECT_ALL, L"Select &All\tCtrl+Shift+A");
    AppendMenuW(edit, MF_STRING, SEARCH, L"&Find…\tCtrl+Shift+F");
    AppendMenuW(view, MF_STRING, TREE, L"Project &Tree\tCtrl+Shift+E");
    AppendMenuW(view, MF_STRING, COMMANDS, L"&Commands…\tCtrl+Shift+P");
    AppendMenuW(view, MF_STRING, INCREASE, L"&Larger Text\tCtrl++");
    AppendMenuW(view, MF_STRING, DECREASE, L"&Smaller Text\tCtrl+-");
    AppendMenuW(view, MF_STRING, HELP, L"&Keys\tF1");
    AppendMenuW(view, MF_STRING, VERSION, L"&About Red K1");
    AppendMenuW(bar, MF_POPUP, (UINT_PTR)file, L"&File");
    AppendMenuW(bar, MF_POPUP, (UINT_PTR)edit, L"&Edit");
    AppendMenuW(bar, MF_POPUP, (UINT_PTR)view, L"&View");
    return bar;
}

static int key_down(WPARAM code, LPARAM message) {
    int ctrl = GetKeyState(VK_CONTROL) < 0;
    int shift = GetKeyState(VK_SHIFT) < 0;
    int alt = GetKeyState(VK_MENU) < 0;
    if (ctrl && alt && GetKeyState(VK_RMENU) < 0) return 0; // AltGr
    if (ctrl && !alt) {
        int action = 0;
        switch (code) {
        case 'O': action = shift ? CHOOSE : FIND; break;
        case 'S': action = shift ? SAVE_AS : SAVE; break;
        case 'Z': action = shift ? REDO : UNDO; break;
        case VK_OEM_PLUS: case VK_ADD: action = INCREASE; break;
        case VK_OEM_MINUS: case VK_SUBTRACT: action = DECREASE; break;
        }
        if (shift) switch (code) {
        case 'C': action = COPY; break;
        case 'X': action = CUT; break;
        case 'V': action = PASTE_CMD; break;
        case 'N': action = NEW; break;
        case 'P': action = COMMANDS; break;
        case 'E': action = TREE; break;
        case 'A': action = SELECT_ALL; break;
        case 'F': action = SEARCH; break;
        case 'Q': case 'W': action = QUIT; break;
        }
        if (action) {
            if (!(message & (1L << 30)) || action == DECREASE || action == INCREASE) command(action);
            return 1;
        }
    }
    const char *key = NULL;
    char name[16] = {0}, out[48];
    int special = 1;
    switch (code) {
    case VK_ESCAPE: key = "Esc"; break;
    case VK_TAB: key = "Tab"; break;
    case VK_RETURN: key = "Enter"; break;
    case VK_BACK: key = "BS"; break;
    case VK_LEFT: key = "Left"; break;
    case VK_RIGHT: key = "Right"; break;
    case VK_UP: key = "Up"; break;
    case VK_DOWN: key = "Down"; break;
    case VK_HOME: key = "Home"; break;
    case VK_END: key = "End"; break;
    case VK_DELETE: key = "Delete"; break;
    case VK_INSERT: key = "Insert"; break;
    case VK_NEXT: key = "PageDown"; break;
    case VK_PRIOR: key = "PageUp"; break;
    default:
        if (code >= VK_F1 && code <= VK_F24) {
            snprintf(name, sizeof name, "F%d", (int)code - VK_F1 + 1);
            key = name;
        } else if ((ctrl || alt) && code >= 'A' && code <= 'Z') {
            special = 0;
            name[0] = (char)(code - 'A' + 'a');
            key = name;
        } else if ((ctrl || alt) && code == VK_SPACE) key = "Space";
    }
    if (!key || (code == VK_F4 && alt)) return 0;
    snprintf(out, sizeof out, "<%s%s%s%s>", ctrl ? "C-" : "", alt ? "A-" : "",
             special && shift ? "S-" : "", key);
    push(KEY, out);
    return 1;
}

static int mouse_modifiers(void) {
    return rk_mouse_modifiers(GetKeyState(VK_SHIFT) < 0, GetKeyState(VK_MENU) < 0,
                              GetKeyState(VK_CONTROL) < 0);
}

static void mouse(int x, int y, int button, int release) {
    if (gui.pitch <= 0 || gui.line <= 0) return;
    enqueue((RKInput){
        .type = MOUSE,
        .x = x > INSET ? (x - INSET) / gui.pitch : 0,
        .y = y > INSET ? (y - INSET) / gui.line : 0,
        .button = button, .release = release
    });
}

static LRESULT CALLBACK window_proc(HWND window, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
    case WM_ERASEBKGND: return 1;
    case WM_PAINT: {
        PAINTSTRUCT area;
        HDC dc = BeginPaint(window, &area);
        paint(dc);
        EndPaint(window, &area);
        return 0;
    }
    case WM_CLOSE: push(CLOSE, NULL); return 0;
    case WM_COMMAND: command(LOWORD(wp)); return 0;
    case WM_SIZE: push(REFRESH, NULL); return 0;
    case WM_DPICHANGED: {
        RECT *r = (RECT *)lp;
        resize_font(gui.size, HIWORD(wp));
        SetWindowPos(window, NULL, r->left, r->top, r->right - r->left, r->bottom - r->top,
                     SWP_NOACTIVATE | SWP_NOZORDER);
        return 0;
    }
    case WM_DROPFILES: {
        HDROP files = (HDROP)wp;
        wchar_t path[32768];
        UINT n = DragQueryFileW(files, 0xffffffff, NULL, 0);
        for (UINT i = 0; i < n && i < 256; i++) {
            if (DragQueryFileW(files, i, path, 32768)) push_path(path);
        }
        DragFinish(files);
        return 0;
    }
    case WM_KEYDOWN: case WM_SYSKEYDOWN:
        if (key_down(wp, lp)) return 0;
        break;
    case WM_IME_COMPOSITION: {
        if (!(lp & GCS_RESULTSTR)) break;
        // Deliver one complete UTF-16 result. Default processing would
        // send the same characters again through WM_CHAR.
        HIMC im = ImmGetContext(window);
        if (!im) break;
        LONG bytes = ImmGetCompositionStringW(im, GCS_RESULTSTR, NULL, 0);
        if (bytes > 0 && bytes <= 16777216 && bytes % sizeof(wchar_t) == 0) {
            wchar_t *result = calloc((size_t)bytes / sizeof(wchar_t) + 1, sizeof(wchar_t));
            if (result && ImmGetCompositionStringW(im, GCS_RESULTSTR, result, (DWORD)bytes) == bytes) {
                gui.high = 0;
                push_text(RK_IME_COMMIT, result);
            }
            free(result);
        }
        ImmReleaseContext(window, im);
        return 0;
    }
    case WM_CHAR: {
        wchar_t c = (wchar_t)wp;
        if (c >= 0xd800 && c <= 0xdbff) { gui.high = c; return 0; }
        if (c >= 32 && c != 127) {
            wchar_t text[3] = {gui.high, c, 0};
            push_text(TEXT, gui.high ? text : text + 1);
        }
        gui.high = 0;
        return 0;
    }
    case WM_LBUTTONDOWN: case WM_LBUTTONUP: case WM_MOUSEMOVE:
        if (msg == WM_MOUSEMOVE && !(wp & MK_LBUTTON)) return 0;
        if (msg == WM_LBUTTONDOWN) SetCapture(window);
        if (msg == WM_LBUTTONUP) ReleaseCapture();
        mouse(GET_X_LPARAM(lp), GET_Y_LPARAM(lp), mouse_modifiers() | (msg == WM_MOUSEMOVE ? 32 : 0),
              msg == WM_LBUTTONUP);
        return 0;
    case WM_MOUSEWHEEL: {
        POINT point = {GET_X_LPARAM(lp), GET_Y_LPARAM(lp)};
        ScreenToClient(window, &point);
        mouse(point.x, point.y, mouse_modifiers() | (GET_WHEEL_DELTA_WPARAM(wp) > 0 ? 64 : 65), 0);
        return 0;
    }
    }
    return DefWindowProcW(window, msg, wp, lp);
}

int rk_gui_start(int hidden, int font) {
    HINSTANCE instance = GetModuleHandleW(NULL);
    WNDCLASSEXW cls = {0};
    cls.cbSize = sizeof cls;
    cls.lpfnWndProc = window_proc;
    cls.hInstance = instance;
    cls.hCursor = LoadCursorW(NULL, IDC_IBEAM);
    cls.hIcon = LoadIconW(instance, MAKEINTRESOURCEW(101));
    cls.lpszClassName = L"RedK1Editor";
    if (!RegisterClassExW(&cls)) return 0;
    gui.com = SUCCEEDED(CoInitializeEx(NULL, COINIT_APARTMENTTHREADED));
    gui.hwnd = CreateWindowExW(WS_EX_ACCEPTFILES, cls.lpszClassName, L"Red K1",
        WS_OVERLAPPEDWINDOW, CW_USEDEFAULT, CW_USEDEFAULT, 1080, 680,
        NULL, menu(), instance, NULL);
    if (!gui.hwnd) return 0;
    HDC dc = GetDC(gui.hwnd);
    int dpi = GetDeviceCaps(dc, LOGPIXELSY);
    ReleaseDC(gui.hwnd, dc);
    resize_font(font, dpi ? dpi : 96);
    if (!hidden) ShowWindow(gui.hwnd, SW_SHOWNORMAL);
    return 1;
}

int rk_gui_event(RKInput *input, int timeout) {
    free((void *)gui.last.text);
    gui.last = (RKInput){0};
    if (!gui.count && timeout > 0)
        MsgWaitForMultipleObjectsEx(0, NULL, timeout, QS_ALLINPUT, MWMO_INPUTAVAILABLE);
    MSG message;
    while (!gui.count && PeekMessageW(&message, NULL, 0, 0, PM_REMOVE)) {
        if (message.message == WM_QUIT) { push(CLOSE, NULL); break; }
        TranslateMessage(&message);
        DispatchMessageW(&message);
    }
    if (!gui.count) return 0;
    gui.last = *input = gui.queue[gui.head];
    gui.head = (gui.head + 1) % MAX_EVENTS;
    gui.count--;
    return 1;
}

int rk_gui_test_commit(const char *text) {
    if (!text) return 1;
    wchar_t *wide = rk_utf16(text);
    if (!wide) return 0;
    unsigned count = gui.count;
    push_text(RK_IME_COMMIT, wide);
    free(wide);
    return gui.count == count + 1;
}

void rk_gui_test_alt_click(int column, int row) {
    int x = INSET + column * gui.pitch, y = INSET + row * gui.line;
    for (int up = 0; up <= 1; up++)
        mouse(x, y, rk_mouse_modifiers(0, 1, 0), up);
}

void rk_gui_test_key(const char *text) {
    wchar_t *s = rk_utf16(text);
    if (!s) return;
    for (int i = 0; s[i]; i++) SendMessageW(gui.hwnd, WM_CHAR, s[i], 1);
    free(s);
}

int rk_gui_capture(const char *destination) {
    if (!gui.image || !gui.pixels || !gui.com) return 0;
    IWICImagingFactory *factory = NULL;
    IWICStream *stream = NULL;
    IWICBitmapEncoder *encoder = NULL;
    IWICBitmapFrameEncode *frame = NULL;
    wchar_t *path = rk_path(destination);
    int ok = 0;
    if (!path) return 0;
    // GDI paints RGB without maintaining alpha. Capture a separate opaque
    // surface so the PNG includes the live caret without burning it into rows.
    HDC copy = CreateCompatibleDC(gui.surface);
    BITMAPINFO info = {0};
    info.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
    info.bmiHeader.biWidth = gui.width;
    info.bmiHeader.biHeight = -gui.height;
    info.bmiHeader.biPlanes = 1;
    info.bmiHeader.biBitCount = 32;
    void *pixels = NULL;
    HBITMAP image = CreateDIBSection(copy, &info, DIB_RGB_COLORS, &pixels, NULL, 0);
    if (!image) { DeleteDC(copy); free(path); return 0; }
    HGDIOBJ previous = SelectObject(copy, image);
    paint(copy);
    GdiFlush();
    for (size_t i = 0; i < (size_t)gui.width * gui.height; ++i)
        ((uint32_t *)pixels)[i] |= 0xff000000;
    WICPixelFormatGUID format = GUID_WICPixelFormat32bppBGRA;
    UINT stride = (UINT)gui.width * 4;
    if (FAILED(CoCreateInstance(&CLSID_WICImagingFactory, NULL, CLSCTX_INPROC_SERVER,
                                &IID_IWICImagingFactory, (void **)&factory)) ||
        FAILED(IWICImagingFactory_CreateStream(factory, &stream)) ||
        FAILED(IWICStream_InitializeFromFilename(stream, path, GENERIC_WRITE)) ||
        FAILED(IWICImagingFactory_CreateEncoder(factory, &GUID_ContainerFormatPng, NULL, &encoder)) ||
        FAILED(IWICBitmapEncoder_Initialize(encoder, (IStream *)stream, WICBitmapEncoderNoCache)) ||
        FAILED(IWICBitmapEncoder_CreateNewFrame(encoder, &frame, NULL)) ||
        FAILED(IWICBitmapFrameEncode_Initialize(frame, NULL)) ||
        FAILED(IWICBitmapFrameEncode_SetSize(frame, gui.width, gui.height)) ||
        FAILED(IWICBitmapFrameEncode_SetPixelFormat(frame, &format)) ||
        !IsEqualGUID(&format, &GUID_WICPixelFormat32bppBGRA) ||
        FAILED(IWICBitmapFrameEncode_WritePixels(frame, gui.height, stride, stride * gui.height, pixels)) ||
        FAILED(IWICBitmapFrameEncode_Commit(frame)) ||
        FAILED(IWICBitmapEncoder_Commit(encoder))) goto done;
    ok = 1;
done:
    SelectObject(copy, previous);
    DeleteObject(image);
    DeleteDC(copy);
    if (frame) IWICBitmapFrameEncode_Release(frame);
    if (encoder) IWICBitmapEncoder_Release(encoder);
    if (stream) IWICStream_Release(stream);
    if (factory) IWICImagingFactory_Release(factory);
    free(path);
    return ok;
}

void rk_gui_end(void) {
    DestroyWindow(gui.hwnd);
    release_surface();
    release_fonts();
    free((void *)gui.last.text);
    while (gui.count) {
        gui.count--;
        free((void *)gui.queue[gui.head].text);
        gui.head = (gui.head + 1) % MAX_EVENTS;
    }
    if (gui.com) CoUninitialize();
    memset(&gui, 0, sizeof gui);
}

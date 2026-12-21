// Platform callbacks share one ABI with desktop/bridge.k1. Event bytes
// remain valid until the next call to rk_gui_event.
#pragma once

#include <stddef.h>
#include <stdint.h>

typedef struct {
    int64_t type, x, y, button, release;
    const void *text;
    int64_t length;
} RKInput;

// Match SGR mouse reports so native and terminal input share one decoder.
static inline int rk_mouse_modifiers(int shift, int alt, int control) {
    return (shift ? 4 : 0) | (alt ? 8 : 0) | (control ? 16 : 0);
}

_Static_assert(sizeof(RKInput) == 56 && offsetof(RKInput, text) == 40, "K1 input layout");

// Powerline separators occupy exactly one cell. Classify U+E0B0 through
// U+E0B3 before font fallback can replace them with a missing-glyph box.
static inline int rk_powerline(const void *data, size_t length) {
    const unsigned char *s = data;
    if (length == 3 && s[0] == 0xee && s[1] == 0x82 && s[2] >= 0xb0 && s[2] <= 0xb3)
        return s[2] - 0xb0 + 1;
    return 0;
}

enum { RK_BOLD = 1, RK_ITALIC = 2, RK_UNDERLINE = 4, RK_FACE_COUNT = 8 };
// A committed composition can contain just one ASCII character. Keep it
// distinct from a direct key even in that case.
enum { RK_IME_COMMIT = 9 };

int rk_gui_start(int hidden, int font);
int rk_gui_icons(void);
void rk_gui_end(void);
int rk_gui_event(RKInput *input, int timeout);
void rk_gui_size(int64_t *cols, int64_t *rows);
void rk_gui_frame(int64_t rows, uint32_t background, uint32_t accent, int light, const char *title);
void rk_gui_run(int64_t x, int64_t y, int64_t width, uint32_t fg, uint32_t bg,
                int face, const void *data, size_t n);
void rk_gui_cursor(int64_t x, int64_t y, int bar, int visible);
#ifdef __APPLE__
// The text and column boundaries borrow a single K1 frame.
void rk_gui_access_row(int64_t y, const void *data, size_t n, const uint32_t *offsets, size_t count);
void rk_gui_access_focus(const char *label, int64_t x, int64_t y, int64_t end_x, int64_t end_y);
int rk_gui_test_access(void);
#endif
int rk_gui_copy(const void *data, size_t n, int primary);
void rk_gui_paste(int64_t request, int primary);
const char *rk_gui_destination(const char *suggested);
int rk_gui_close_decision(void);
int rk_gui_capture(const char *destination);
void rk_gui_test_key(const char *text);
void rk_gui_test_alt_click(int column, int row);
int rk_gui_test_commit(const char *text);

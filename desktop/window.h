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

_Static_assert(sizeof(RKInput) == 56 && offsetof(RKInput, text) == 40, "K1 input layout");

int rk_gui_start(int hidden, int font);
void rk_gui_end(void);
int rk_gui_event(RKInput *input, int timeout);
void rk_gui_size(int64_t *cols, int64_t *rows);
void rk_gui_frame(int64_t rows, uint32_t background, uint32_t accent, int light, const char *title);
void rk_gui_run(int64_t x, int64_t y, int64_t width, uint32_t fg, uint32_t bg,
                int bold, const void *data, size_t n);
void rk_gui_cursor(int64_t x, int64_t y, int bar, int visible);
void rk_gui_copy(const void *data, size_t n);
void rk_gui_paste(int64_t request);
const char *rk_gui_destination(const char *suggested);
int rk_gui_close_decision(void);
int rk_gui_capture(const char *destination);
void rk_gui_test_key(const char *text);

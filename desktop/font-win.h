#pragma once
#include <windows.h>

int rk_draw_scalar(HDC dc, const RECT *area, const WCHAR *text, int length, int bold);
void rk_release_fonts(void);

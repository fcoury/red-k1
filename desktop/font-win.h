#pragma once
#include <windows.h>

int rk_draw_scalar(HDC dc, const RECT *area, const WCHAR *text, int length, int face);
void rk_release_fonts(void);

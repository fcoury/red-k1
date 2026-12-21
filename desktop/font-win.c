// GDI's text path can turn a surrogate pair into two missing characters.
// DirectWrite maps a full Unicode scalar to the selected face's glyph index.
// The editor supplies one cell rectangle per non-ASCII grapheme.
#define COBJMACROS
#define WIN32_LEAN_AND_MEAN
#include "font-win.h"
#include "window.h"
#include <initguid.h>
#include <dwrite.h>

static const WCHAR *const families[] = {
    NULL, L"Segoe UI Emoji", L"Segoe UI Symbol", L"Noto Sans Symbols 2",
    L"Symbols Nerd Font Mono", L"Symbola", L"DejaVu Sans", L"Arial Unicode MS",
    L"Noto Sans CJK SC", L"Yu Gothic", L"Microsoft YaHei", L"Malgun Gothic",
};

typedef struct {
    HFONT font;
    IDWriteFontFace *face;
    int tried;
} Face;

// Each weight and slant borrows its current primary font at index 0.
// All fallback handles and DirectWrite interfaces expire on a DPI or size change.
static struct {
    IDWriteGdiInterop *interop;
    Face fonts[RK_FACE_COUNT][ARRAYSIZE(families)];
} cache;

void rk_release_fonts(void) {
    for (size_t w = 0; w < ARRAYSIZE(cache.fonts); ++w) {
        for (size_t i = 0; i < ARRAYSIZE(families); ++i) {
            Face *item = &cache.fonts[w][i];
            if (item->face) IDWriteFontFace_Release(item->face);
            if (i && item->font) DeleteObject(item->font);
        }
    }
    if (cache.interop) IDWriteGdiInterop_Release(cache.interop);
    ZeroMemory(&cache, sizeof cache);
}

static int init_interop(void) {
    if (cache.interop) return 1;
    IDWriteFactory *factory = NULL;
    HRESULT hr = DWriteCreateFactory(DWRITE_FACTORY_TYPE_SHARED,
                                    &IID_IDWriteFactory, (IUnknown **)&factory);
    if (FAILED(hr)) return 0;
    hr = IDWriteFactory_GetGdiInterop(factory, &cache.interop);
    IDWriteFactory_Release(factory);
    return SUCCEEDED(hr);
}

static void load_face(Face *item, HDC dc, const WCHAR *name) {
    item->tried = 1;
    HFONT primary = GetCurrentObject(dc, OBJ_FONT);
    if (name) {
        LOGFONTW spec;
        if (!GetObjectW(primary, sizeof spec, &spec)) return;
        spec.lfPitchAndFamily = DEFAULT_PITCH;
        lstrcpynW(spec.lfFaceName, name, LF_FACESIZE);
        item->font = CreateFontIndirectW(&spec);
        if (!item->font || !SelectObject(dc, item->font)) return;
        // If GDI silently substituted a default face, skip the unavailable
        // family instead of mapping a glyph from another font.
        WCHAR actual[LF_FACESIZE];
        if (!GetTextFaceW(dc, LF_FACESIZE, actual) || lstrcmpiW(actual, name)) {
            SelectObject(dc, primary);
            DeleteObject(item->font);
            item->font = NULL;
            return;
        }
    } else item->font = primary;
    IDWriteGdiInterop_CreateFontFaceFromHdc(cache.interop, dc, &item->face);
    if (name) SelectObject(dc, primary);
}

int rk_draw_scalar(HDC dc, const RECT *area, const WCHAR *text, int length, int face) {
    if ((unsigned)face >= RK_FACE_COUNT || length < 1 || text[0] < 128) return 0;
    UINT32 scalar = text[0];
    int units = 1;
    if (length >= 2 && IS_SURROGATE_PAIR(text[0], text[1])) {
        scalar = 0x10000u + (((UINT32)text[0] - 0xd800u) << 10) + (text[1] - 0xdc00u);
        units = 2;
    }
    // Leave combining marks and joined sequences together for text shaping.
    if (length != units) return 0;
    if (units == 1) {
        WORD glyph;
        if (GetGlyphIndicesW(dc, text, 1, &glyph, GGI_MARK_NONEXISTING_GLYPHS) != GDI_ERROR &&
            glyph != 0xffff && glyph != 0) return 0;
    }
    if (!init_interop()) return 0;
    for (size_t i = 0; i < ARRAYSIZE(families); ++i) {
        Face *item = &cache.fonts[face][i];
        if (!item->tried) load_face(item, dc, families[i]);
        UINT16 glyph = 0;
        if (!item->face || FAILED(IDWriteFontFace_GetGlyphIndices(item->face, &scalar,
                                                                   1, &glyph)) || !glyph) continue;
        HGDIOBJ old = SelectObject(dc, item->font);
        if (!old) continue;
        SIZE extent = {0};
        int x = area->left, y = area->top + 1;
        if (GetTextExtentPointI(dc, &glyph, 1, &extent)) {
            x += (area->right - area->left - extent.cx) / 2;
            y = area->top + (area->bottom - area->top - extent.cy) / 2;
        }
        BOOL drawn = ExtTextOutW(dc, x, y, ETO_CLIPPED | ETO_GLYPH_INDEX, area, &glyph, 1, NULL);
        SelectObject(dc, old);
        if (drawn) return 1;
    }
    return 0;
}

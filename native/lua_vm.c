/* The Lua interpreter lives in a child of the editor. The hook and
 * allocator protect the worker, and the editor also enforces a deadline. */
#include <stdint.h>
#include <stdlib.h>
#include "lua.h"
#include "lauxlib.h"
#include "lualib.h"
#include "../vendor/utf8proc/utf8proc.h"

static size_t used;

static void *bounded_alloc(void *ud, void *p, size_t old, size_t n) {
    (void)ud;
    if (p == NULL) old = 0;
    size_t base = used - old;
    if (!n) {
        free(p);
        used = base;
        return NULL;
    }
    if (n > 64 * 1024 * 1024 - base) return NULL;
    void *q = realloc(p, n);
    if (q) used = base + n;
    return q;
}
static void stop_loop(lua_State *s, lua_Debug *ar) {
    (void)ar;
    luaL_error(s, "plugin instruction limit exceeded");
}
/* Only the trusted loader needs source locations. Expose neither the debug
 * library nor access to a function's environment to the plugin. */
static int source_location(lua_State *s) {
    luaL_checktype(s, 1, LUA_TFUNCTION);
    lua_Debug info;
    lua_pushvalue(s, 1);
    if (!lua_getinfo(s, ">S", &info)) return 0;
    lua_pushstring(s, info.source[0] == '@' ? info.source + 1 : info.source);
    lua_pushinteger(s, info.linedefined);
    return 2;
}

/* Lua's string case conversion is byte-oriented. Husk strings contain
 * scalars, including when no UTF-8 locale is installed on the host. */
static int scalar_case(lua_State *s) {
    size_t n;
    const char *text = luaL_checklstring(s, 1, &n);
    int upper = lua_toboolean(s, 2);
    luaL_Buffer out;
    luaL_buffinit(s, &out);
    for (size_t i = 0; i < n;) {
        int32_t cp;
        utf8proc_ssize_t length = utf8proc_iterate((const uint8_t *)text + i,
                                                  (utf8proc_ssize_t)(n - i), &cp);
        if (length < 1) return luaL_error(s, "expected UTF-8");
        i += (size_t)length;
        if (upper && cp == 0xdf) {
            luaL_addstring(&out, "SS");
            continue;
        }
        uint8_t encoded[4];
        cp = upper ? utf8proc_toupper(cp) : utf8proc_tolower(cp);
        size_t bytes = (size_t)utf8proc_encode_char(cp, encoded);
        luaL_addlstring(&out, (const char *)encoded, bytes);
    }
    luaL_pushresult(&out);
    return 1;
}

lua_State *rk_lua_worker(void) {
    lua_State *s = lua_newstate(bounded_alloc, NULL, luaL_makeseed(NULL));
    if (!s) return NULL;
    luaL_requiref(s, "_G", luaopen_base, 1);
    luaL_requiref(s, LUA_COLIBNAME, luaopen_coroutine, 1);
    luaL_requiref(s, LUA_TABLIBNAME, luaopen_table, 1);
    luaL_requiref(s, LUA_MATHLIBNAME, luaopen_math, 1);
    luaL_requiref(s, LUA_STRLIBNAME, luaopen_string, 1);
    luaL_requiref(s, LUA_UTF8LIBNAME, luaopen_utf8, 1);
    lua_settop(s, 0);
    lua_pushcfunction(s, source_location);
    lua_setglobal(s, "source_location");
    lua_pushcfunction(s, scalar_case);
    lua_setglobal(s, "scalar_case");
    return s;
}
void rk_lua_source(lua_State *s, const char *src, size_t n, const char *name) {
    lua_pushlstring(s, src, n);
    lua_setglobal(s, name);
}

int rk_lua_load(lua_State *s, const char *src, size_t n, const char *name) {
    if (luaL_loadbufferx(s, src, n, name, "t") || lua_pcall(s, 0, 1, 0)) return 0;
    lua_setglobal(s, name);
    return 1;
}
int rk_lua_call(lua_State *s, const char *name, const char *data, size_t len) {
    lua_settop(s, 0);
    lua_getglobal(s, name);
    lua_pushlstring(s, data, len);
    lua_sethook(s, stop_loop, LUA_MASKCOUNT, 4000000);
    int rc = lua_pcall(s, 1, 1, 0);
    lua_sethook(s, NULL, 0, 0);
    return rc == LUA_OK;
}
const char *rk_lua_result(lua_State *s, size_t *len) { return lua_tolstring(s, -1, len); }
void rk_lua_close(lua_State *s) { lua_close(s); }

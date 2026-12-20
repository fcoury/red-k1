#include "../vendor/tomlc17/src/tomlc17.h"
#include <stdlib.h>
#include <string.h>

/* Borrowed, read-only projections of the TOML library's tagged union. */
toml_result_t *rk_parse(const char *src, int len, char err[200]) {
    toml_result_t *r = malloc(sizeof *r);
    if (!r) { strcpy(err, "out of memory"); return NULL; }
    *r = toml_parse(src, len);
    if (!r->ok) {
        memcpy(err, r->errmsg, 200);
        toml_free(*r);
        free(r);
        return NULL;
    }
    return r;
}
void rk_toml_free(toml_result_t *r) { toml_free(*r); free(r); }
toml_datum_t *rk_toml_root(toml_result_t *r) { return &r->toptab; }
int rk_toml_type(toml_datum_t *d) { return d->type; }
int64_t rk_toml_int(toml_datum_t *d) { return d->u.int64; }
double rk_toml_float(toml_datum_t *d) { return d->u.fp64; }
int rk_toml_bool(toml_datum_t *d) { return d->u.boolean; }
const char *rk_toml_str(toml_datum_t *d) { return d->u.str.ptr; }
int rk_toml_size(toml_datum_t *d) {
    if (d->type == TOML_ARRAY) return d->u.arr.size;
    if (d->type == TOML_TABLE) return d->u.tab.size;
    if (d->type == TOML_STRING) return d->u.str.len;
    return 0;
}
toml_datum_t *rk_toml_child(toml_datum_t *d, int i) {
    return d->type == TOML_ARRAY ? &d->u.arr.elem[i] : &d->u.tab.value[i];
}
const char *rk_toml_key(toml_datum_t *d, int i) { return d->u.tab.key[i]; }

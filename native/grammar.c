/* Only approved, content-addressed grammar images reach the loader.
 * K1 owns path resolution, approval, hashing and parser lifetimes. */
#define _DARWIN_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#include <dlfcn.h>
#include <errno.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>

int rk_write_exact(int fd, const char *data, size_t len);

int rk_grammar_stage(const char *path, const char *bytes, size_t length) {
    char temp[PATH_MAX];
    if (snprintf(temp, sizeof temp, "%s.XXXXXX", path) >= (int)sizeof temp)
        return -ENAMETOOLONG;
    int fd = mkstemp(temp);
    if (fd < 0) return -errno;
    int rc = rk_write_exact(fd, bytes, length);
    if (!rc && fchmod(fd, 0500)) rc = -errno;
    if (close(fd) && !rc) rc = -errno;
    /* Concurrent approvals may race. The caller checks the published
     * bytes in both cases, including a pre-existing cache entry. */
    if (!rc && link(temp, path) && errno != EEXIST) rc = -errno;
    unlink(temp);
    return rc;
}

void *rk_grammar_open(const char *path, const char *symbol, void **owner) {
    *owner = NULL;
    void *library = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    if (!library) return NULL;
    typedef const void *(*entry_fn)(void);
    entry_fn entry = (entry_fn)dlsym(library, symbol);
    const void *language = entry ? entry() : NULL;
    if (!language) {
        dlclose(library);
        return NULL;
    }
    *owner = library;
    return (void *)language;
}

void rk_grammar_close(void *library) {
    if (library) dlclose(library);
}

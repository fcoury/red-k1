/* Only system-specific file and directory primitives live here. */
#ifdef __linux__
#define _GNU_SOURCE
#endif
#define _DEFAULT_SOURCE
#define _DARWIN_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

/* struct tm and the ownership fields on a directory handle have
 * platform-dependent layouts. K1 chooses the trash location and policy. */
int rk_local_date(char out[20]) {
    time_t now = time(NULL);
    struct tm local;
    return localtime_r(&now, &local) && strftime(out, 20, "%Y-%m-%dT%H:%M:%S", &local) == 19;
}

int rk_directory_attributes(int fd, uint32_t *owner, uint32_t *mode) {
    struct stat st;
    if (fstat(fd, &st)) return -errno;
    if (!S_ISDIR(st.st_mode)) return -ENOTDIR;
    *owner = st.st_uid;
    *mode = st.st_mode;
    return 0;
}

int rk_local_minutes(void) {
    const time_t now = time(NULL);
    struct tm local;
    if (!localtime_r(&now, &local)) return -1;
    return local.tm_hour * 60 + local.tm_min;
}

struct rk_stamp {
    uint64_t device, inode;
    int64_t size, msec, mnsec, csec, cnsec, readonly;
};

static int stamp(struct rk_stamp *out, const struct stat *st) {
    if (!S_ISREG(st->st_mode)) return -EINVAL;
#ifdef __APPLE__
    struct timespec m = st->st_mtimespec, c = st->st_ctimespec;
#else
    struct timespec m = st->st_mtim, c = st->st_ctim;
#endif
    *out = (struct rk_stamp){st->st_dev, st->st_ino, st->st_size,
                             m.tv_sec, m.tv_nsec, c.tv_sec, c.tv_nsec,
                             (st->st_mode & 0222) == 0};
    return 0;
}
/* Directory handles and regular files use the host's struct stat layout. */
int rk_handle_identity(int fd, uint64_t *device, uint64_t *inode) {
    struct stat st;
    if (fstat(fd, &st) != 0) return -errno;
    *device = st.st_dev;
    *inode = st.st_ino;
    return st.st_mode & 0777;
}

int rk_fstat(int fd, struct rk_stamp *out) {
    struct stat st;
    return fstat(fd, &st) ? -errno : stamp(out, &st);
}
int rk_lstat(const char *path, struct rk_stamp *out) {
    struct stat st;
    return lstat(path, &st) ? -errno : stamp(out, &st);
}
/* Watchers need directory timestamps too. Keep normal file opens restricted
 * to regular files and never descend through a link in a recursive watch. */
int rk_watch_stat(const char *path, int64_t out[3], int64_t *details) {
    struct stat st;
    if (lstat(path, &st) != 0) return -errno;
#ifdef __APPLE__
    struct timespec m = st.st_mtimespec;
#else
    struct timespec m = st.st_mtim;
#endif
    out[0] = st.st_size;
    out[1] = m.tv_sec;
    out[2] = m.tv_nsec;
    if (details) {
        details[0] = st.st_mode & 0777;
        details[1] = -1;
        details[2] = 0;
#ifdef __APPLE__
        details[1] = st.st_birthtimespec.tv_sec;
        details[2] = st.st_birthtimespec.tv_nsec;
#elif defined(STATX_BTIME)
        struct statx extra;
        if (statx(AT_FDCWD, path, AT_SYMLINK_NOFOLLOW, STATX_BTIME | STATX_INO, &extra) == 0 &&
            (extra.stx_mask & STATX_BTIME) && extra.stx_ino == st.st_ino) {
            details[1] = extra.stx_btime.tv_sec;
            details[2] = extra.stx_btime.tv_nsec;
        }
#endif
    }
    return S_ISDIR(st.st_mode) ? 1 : S_ISLNK(st.st_mode) ? 2 : 0;
}
int rk_resolve(const char *path, char *dst, size_t cap) {
    char resolved[PATH_MAX];
    if (!realpath(path, resolved)) return -errno;
    size_t n = strlen(resolved);
    if (n >= cap) return -ENAMETOOLONG;
    memcpy(dst, resolved, n + 1);
    return (int)n;
}
int rk_kind(const char *path) {
    struct stat st;
    if (lstat(path, &st)) return -errno;
    if (S_ISDIR(st.st_mode)) return 1;
    if (S_ISREG(st.st_mode)) return 0;
    return 2;
}

int rk_open_at(int parent, const char *path, int mode) {
    /* Opening must preserve the old bytes until K1 has locked and compared them. */
    int flags = O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK;
    if (mode == 4) flags |= O_DIRECTORY | O_RDONLY;
    else if (mode == 0) flags |= O_RDONLY;
    else if (mode == 1) flags |= O_RDWR;
    else if (mode == 3) flags |= O_WRONLY | O_APPEND | O_CREAT;
    else flags |= O_RDWR | O_CREAT | O_EXCL;
    int fd = openat(parent == -1 ? AT_FDCWD : parent, path, flags, (mode == 3 || mode == 5) ? 0600 : 0666);
    if (fd < 0) return -errno;
    if (mode == 4) return fd;
    struct rk_stamp info;
    int rc = rk_fstat(fd, &info);
    if (rc < 0) { close(fd); return rc; }
    return fd;
}
int rk_open(const char *path, int mode) { return rk_open_at(AT_FDCWD, path, mode); }
int rk_lock(int fd) {
    return flock(fd, LOCK_EX | LOCK_NB) == 0 ? 0 : -errno;
}
int rk_read_exact(int fd, char *data, size_t len) {
    size_t pos = 0;
    while (pos < len) {
        ssize_t n = pread(fd, data + pos, len - pos, (off_t)pos);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return n ? -errno : -EIO;
        pos += (size_t)n;
    }
    return 0;
}
int rk_write_exact(int fd, const char *data, size_t len) {
    size_t pos = 0;
    while (pos < len) {
        ssize_t n = pwrite(fd, data + pos, len - pos, (off_t)pos);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return n ? -errno : -EIO;
        pos += (size_t)n;
    }
    if (ftruncate(fd, (off_t)len) != 0 || fsync(fd) != 0) return -errno;
    return 0;
}
int rk_close(int fd) { return close(fd) ? -errno : 0; }

/* Create an owner-only leaf directory. Refuse symlinks at the leaf. */
int rk_private_dir(const char *path) {
    if (mkdir(path, 0700) && errno != EEXIST) return -errno;
    struct stat st;
    if (lstat(path, &st)) return -errno;
    if (!S_ISDIR(st.st_mode) || st.st_uid != geteuid() || (st.st_mode & 0077))
        return -EPERM;
    return 0;
}

/* Publish a complete checkpoint without truncating the last good copy. */
int rk_checkpoint(const char *path, const char *data, size_t len) {
    char temp[PATH_MAX];
    if (snprintf(temp, sizeof temp, "%s.XXXXXX", path) >= (int)sizeof temp)
        return -ENAMETOOLONG;
    int fd = mkstemp(temp);
    if (fd < 0) return -errno;
    int rc = rk_write_exact(fd, data, len);
    int closed = rk_close(fd);
    if (!rc) rc = closed;
    if (!rc && rename(temp, path)) rc = -errno;
    if (rc) unlink(temp);
    return rc;
}
int rk_pid(void) { return getpid(); }
int rk_alive(int pid) {
    return pid > 0 && (!kill((pid_t)pid, 0) || errno == EPERM);
}

int rk_package_mode(const char *path, int mode) {
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return -errno;
    struct stat st;
    int rc = 0;
    if (fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_nlink != 1)
        rc = -EPERM;
    else if (fchmod(fd, (mode_t)(mode & 0777))) rc = -errno;
    close(fd);
    return rc;
}

/* The lock belongs to the resolved config target, not its current inode.
 * Keep a fresh file exclusive and preserve permissions on replacements. */
int rk_publish_config(const char *path, const char *staged, const struct rk_stamp *prior) {
    if (!prior) return link(staged, path) == 0 ? 0 : -errno;
    int fd = open(path, O_WRONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return -errno;
    struct stat old;
    int rc = fstat(fd, &old) == 0 ? 0 : -errno;
    close(fd);
    if (rc) return rc;
    if (!S_ISREG(old.st_mode)) return -EINVAL;
    fd = open(staged, O_WRONLY | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0) return -errno;
    rc = fchmod(fd, old.st_mode & 0777) == 0 ? 0 : -errno;
    close(fd);
    if (rc) return rc;
    struct rk_stamp current;
    rc = rk_lstat(path, &current);
    if (rc) return rc;
    if (memcmp(prior, &current, sizeof current)) return -EAGAIN;
    return rename(staged, path) == 0 ? 0 : -errno;
}

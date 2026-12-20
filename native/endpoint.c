/* Local endpoints only. The lock survives fork and is never unlinked. */
#define _GNU_SOURCE
#define _DARWIN_C_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <unistd.h>

int rk_install_stage(const char *path) {
    return mkdir(path, 0700) == 0 ? 0 : -errno;
}

/* A managed session holds a shared lock for its lifetime. Updates and
 * per-session endpoint creation need exclusive ownership of their locks. */
int rk_install_lock(const char *path, int shared) {
    int fd = open(path, O_RDWR | O_CLOEXEC | O_NOFOLLOW | O_CREAT, 0600);
    if (fd < 0) return -errno;
    struct stat st;
    if (fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_uid != geteuid() ||
        st.st_nlink != 1 || (st.st_mode & 0077) ||
        flock(fd, (shared ? LOCK_SH : LOCK_EX) | LOCK_NB)) {
        close(fd);
        return -EPERM;
    }
    return fd;
}

int rk_owner_lock(const char *path) {
    return rk_install_lock(path, 0);
}

static int configure(int fd, int peer) {
    if (peer) {
#ifdef __APPLE__
        uid_t uid;
        gid_t gid;
        if (getpeereid(fd, &uid, &gid) || uid != geteuid()) return -EPERM;
#else
        struct ucred cred;
        socklen_t size = sizeof(cred);
        if (getsockopt(fd, SOL_SOCKET, SO_PEERCRED, &cred, &size) || cred.uid != geteuid())
            return -EPERM;
#endif
    }
    if (fcntl(fd, F_SETFD, FD_CLOEXEC) || fcntl(fd, F_SETFL, O_NONBLOCK)) return -errno;
    return fd;
}

/* Use a short relative socket name even when XDG_STATE_HOME is long.
 * Called only during startup, before the application has started workers. */
int rk_endpoint(const char *dir, const char *name, int listening) {
    struct sockaddr_un addr = {0};
    size_t size = strlen(name);
    if (size >= sizeof addr.sun_path || !size || strchr(name, '/')) return -EINVAL;
    memcpy(addr.sun_path, name, size + 1);
    addr.sun_family = AF_UNIX;
    int fd = socket(AF_UNIX, SOCK_STREAM, 0);
    if (fd < 0) return -errno;
    int cwd = open(".", O_RDONLY | O_DIRECTORY);
    if (cwd < 0) { int err = errno; close(fd); return -err; }
    int base = open(dir, O_RDONLY | O_DIRECTORY | O_NOFOLLOW);
    struct stat st;
    int rc = -EPERM;
    if (base >= 0 && !fstat(base, &st) && st.st_uid == geteuid() &&
        !(st.st_mode & 0077) && !fchdir(base)) {
        if (listening) {
            if (!lstat(name, &st) && S_ISSOCK(st.st_mode) && st.st_uid == geteuid()) unlink(name);
            if (bind(fd, (struct sockaddr *)&addr, sizeof addr) ||
                chmod(name, 0600) || listen(fd, 8)) rc = -errno;
            else rc = configure(fd, 0);
        } else {
            if (connect(fd, (struct sockaddr *)&addr, sizeof addr)) rc = -errno;
            else rc = configure(fd, 1);
        }
        if (fchdir(cwd)) _exit(1);
    }
    if (base >= 0) close(base);
    close(cwd);
    if (rc < 0) close(fd);
    return rc;
}

/* A Red v5 session advertises an owner PID. A token is sent only after
 * the kernel identifies that process at the other end of the socket. */
int rk_peer_pid(int fd) {
#ifdef __APPLE__
    pid_t pid = 0;
    socklen_t size = sizeof(pid);
    if (getsockopt(fd, SOL_LOCAL, LOCAL_PEERPID, &pid, &size) || size != sizeof(pid))
        return -1;
    return (int)pid;
#else
    struct ucred peer;
    socklen_t size = sizeof(peer);
    if (getsockopt(fd, SOL_SOCKET, SO_PEERCRED, &peer, &size) || size != sizeof(peer))
        return -1;
    return (int)peer.pid;
#endif
}

int rk_private_endpoint_file(const char *path, int socket) {
    struct stat st;
    if (lstat(path, &st) || st.st_uid != geteuid() || (st.st_mode & 0077)) return 0;
    if (socket) return S_ISSOCK(st.st_mode);
    return S_ISREG(st.st_mode) && st.st_nlink == 1;
}

int rk_accept(int listener) {
    int fd = accept(listener, NULL, NULL);
    if (fd < 0) return -errno;
    int rc = configure(fd, 1);
    if (rc < 0) close(fd);
    return rc;
}

int rk_owner_fork(void) {
    int pid = fork();
    if (pid < 0) return -errno;
    if (pid) return pid;
    if (setsid() < 0) _exit(1);
    int fd = open("/dev/null", O_RDWR);
    if (fd < 0) _exit(1);
    for (int i = 0; i < 3; ++i) if (dup2(fd, i) < 0) _exit(1);
    if (fd > 2) close(fd);
    return 0;
}

void rk_idle(int first, int second, int third, int timeout) {
    struct pollfd list[] = {{first, POLLIN, 0}, {second, POLLIN, 0}, {third, POLLIN, 0}};
    (void)poll(list, 3, timeout);
}

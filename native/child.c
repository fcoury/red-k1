/* Private pipes and a separate process group. No implicit shell. */
#define _GNU_SOURCE
#define _DEFAULT_SOURCE
#define _DARWIN_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <spawn.h>
#include <sys/wait.h>
#include <unistd.h>
extern char **environ;

/* Endpoints in fds[] are stdin, stdout, stderr from the editor's side. */
int rk_spawn(char *const argv[], int fds[3], const char *cwd, char *const env[]) {
    int pairs[3][2], opened = 0, rc;
    posix_spawn_file_actions_t actions;
    posix_spawnattr_t attr;
    rc = posix_spawn_file_actions_init(&actions);
    if (rc) return -rc;
    rc = posix_spawnattr_init(&attr);
    if (rc) { posix_spawn_file_actions_destroy(&actions); return -rc; }
    pid_t pid = 0;
    if (cwd) {
        rc = posix_spawn_file_actions_addchdir_np(&actions, cwd);
        if (rc) goto done;
    }
    for (int i = 0; i < 3; ++i) {
        if (pipe(pairs[i])) { rc = errno; goto done; }
        ++opened;
        int end = i == 0 ? 0 : 1;
        int from = pairs[i][end];
        fds[i] = pairs[i][1 - end];
        if (fcntl(fds[i], F_SETFD, FD_CLOEXEC) || fcntl(from, F_SETFD, FD_CLOEXEC) ||
            fcntl(fds[i], F_SETFL, O_NONBLOCK)) { rc = errno; goto done; }
        rc = posix_spawn_file_actions_adddup2(&actions, from, i);
        if (rc) goto done;
    }
    /* Don't let a worker keep unrelated launcher or session pipes alive.
     * The three dup2 actions above supply all the descriptors it needs. */
    short flags = POSIX_SPAWN_SETPGROUP | POSIX_SPAWN_SETSIGDEF;
#ifdef POSIX_SPAWN_CLOEXEC_DEFAULT
    flags |= POSIX_SPAWN_CLOEXEC_DEFAULT;
#elif defined(__GLIBC__)
#if __GLIBC_PREREQ(2, 34)
    rc = posix_spawn_file_actions_addclosefrom_np(&actions, 3);
    if (rc) goto done;
#endif
#endif
    sigset_t defaults;
    sigemptyset(&defaults);
    sigaddset(&defaults, SIGPIPE);
    sigaddset(&defaults, SIGXFSZ);
    rc = posix_spawnattr_setsigdefault(&attr, &defaults);
    if (!rc) rc = posix_spawnattr_setpgroup(&attr, 0);
    if (!rc) rc = posix_spawnattr_setflags(&attr, flags);
    if (!rc) rc = posix_spawnp(&pid, argv[0], &actions, &attr, argv, env ? env : environ);
done:
    for (int i = 0; i < opened; ++i) {
        close(pairs[i][i == 0 ? 0 : 1]);
        if (rc) close(pairs[i][i == 0 ? 1 : 0]);
    }
    posix_spawnattr_destroy(&attr);
    posix_spawn_file_actions_destroy(&actions);
    return rc ? -rc : (int)pid;
}
int rk_pipe_read(int fd, char *data, int cap) {
    ssize_t n = read(fd, data, (size_t)cap);
    if (n < 0) return errno == EAGAIN || errno == EINTR ? -1 : -2;
    return (int)n;
}
int rk_pipe_write(int fd, const char *data, int len) {
    /* Headless clients and tests may never install terminal signal handlers.
     * Block SIGPIPE on this writer only. Consume a newly generated signal
     * before restoring the mask, leaving any older pending signal alone. */
    sigset_t blocked, old, pending;
    sigemptyset(&blocked);
    sigaddset(&blocked, SIGPIPE);
    if (pthread_sigmask(SIG_BLOCK, &blocked, &old)) return -2;
    if (sigpending(&pending)) {
        pthread_sigmask(SIG_SETMASK, &old, NULL);
        return -2;
    }
    int had_pipe = sigismember(&pending, SIGPIPE);
    ssize_t n = write(fd, data, (size_t)len);
    int error = errno;
    if (n < 0 && error == EPIPE && !had_pipe &&
        !sigpending(&pending) && sigismember(&pending, SIGPIPE)) {
        int received;
        while (sigwait(&blocked, &received) == EINTR) {}
    }
    pthread_sigmask(SIG_SETMASK, &old, NULL);
    if (n < 0) return error == EAGAIN || error == EINTR ? -1 : -2;
    return (int)n;
}
int rk_wait(int pid, int block) {
    int status;
    pid_t result;
    do result = waitpid(pid, &status, block ? 0 : WNOHANG);
    while (result < 0 && errno == EINTR);
    if (!result) return -1;
    if (result < 0) return 255;
    return WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);
}
void rk_stop_group(int pid, int force) {
    if (pid > 0) kill(-pid, force ? SIGKILL : SIGTERM);
}

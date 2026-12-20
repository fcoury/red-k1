/* POSIX operations whose layout or constants differ across supported systems.
 * Policy and editor state live in K1. Signal handlers only set flags. */
#define _DEFAULT_SOURCE
#define _DARWIN_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>

static volatile sig_atomic_t stop, resize, suspend_editor;

static void note_signal(int sig) {
    if (sig == SIGWINCH || sig == SIGCONT) resize = 1;
    else if (sig == SIGTSTP) suspend_editor = 1;
    else stop = sig;
}

void rk_signals(void) {
    struct sigaction a = {0};
    sigemptyset(&a.sa_mask);
    a.sa_handler = note_signal;
    int signals[] = {SIGWINCH, SIGTSTP, SIGCONT, SIGTERM, SIGHUP, SIGINT};
    for (size_t i = 0; i < sizeof signals / sizeof *signals; i++)
        sigaction(signals[i], &a, NULL);
    signal(SIGPIPE, SIG_IGN);
    signal(SIGXFSZ, SIG_IGN);
}
int rk_signal(void) {
    if (stop) return 1;
    if (suspend_editor) { suspend_editor = 0; return 2; }
    if (resize) { resize = 0; return 3; }
    return 0;
}
void rk_suspend(void) { raise(SIGSTOP); }

/* A timeout also lets the editor check for external file changes. */
int rk_input(void *data, size_t capacity, int timeout) {
    struct pollfd input = {.fd = STDIN_FILENO, .events = POLLIN};
    int ready = poll(&input, 1, timeout);
    if (ready < 0) return errno == EINTR ? 0 : -1;
    if (!ready) return 0;
    ssize_t n = read(input.fd, data, capacity);
    if (n < 0 && (errno == EINTR || errno == EAGAIN)) return 0;
    return n <= 0 ? -1 : (int)n;
}

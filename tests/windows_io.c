/* Run under a private Windows user profile and a new empty directory.
 * Check the actual handles and metadata used by files/disk.k1. */
#include "../native/windows/win.h"
#define CHECK(cond) do { if (!(cond)) { \
    fprintf(stderr, "line %d failed %s (errno %d, Win32 %lu)\n", __LINE__, #cond, errno, GetLastError()); \
    return 1; \
} } while (0)

int rk_private_dir(const char *);
int rk_owner_lock(const char *);
int rk_read_exact(int, char *, size_t);
int rk_checkpoint(const char *, const char *, size_t);
int rk_lstat(const char *, struct rk_stamp *);
int rk_kind(const char *);
int rk_resolve(const char *, char *, size_t);

int main(void) {
    const char *file = "test-λ-💡.txt";
    char absolute[4096], data[128] = {0};
    struct rk_stamp before, current;
    int fd = rk_open(file, 2);
    CHECK(fd >= 0);
    CHECK(rk_lock(fd) == 0);
    CHECK(rk_write_exact(fd, "start\r\n", 7) == 0);
    CHECK(rk_open(file, 2) == -EEXIST);
    CHECK(rk_resolve(file, absolute, sizeof absolute) > 0);
    CHECK(strstr(absolute, file));
    CHECK(rk_lstat(absolute, &before) == 0);
    CHECK(before.size == 7);
    int64_t meta[3], details[3];
    CHECK(rk_watch_stat(absolute, meta, details) == 0);
    CHECK(meta[0] == before.size && meta[1] == before.msec && meta[2] == before.mnsec);
    CHECK((details[0] & 0222) != 0 && details[1] > 0 && details[2] >= 0 && details[2] < 1000000000);
    int peer = rk_open(absolute, 1);
    CHECK(peer >= 0 && rk_lock(peer) < 0);
    CHECK(rk_close(peer) == 0);
    CHECK(rk_write_exact(fd, "ab", 2) == 0);
    CHECK(rk_fstat(fd, &current) == 0 && current.size == 2 && current.inode == before.inode);
    CHECK(rk_write_exact(fd, "start\r\n", 7) == 0);
    CHECK(rk_read_exact(fd, data, 7) == 0 && !memcmp(data, "start\r\n", 7));
    CHECK(rk_close(fd) == 0);
    CHECK(!before.readonly);
    CHECK(rk_copy_new(absolute, "cloned.txt") == 0);
    CHECK(rk_copy_new(absolute, "cloned.txt") != 0);
    CHECK(rk_move_new(absolute, "cloned.txt") != 0);
    CHECK(rk_move_new("cloned.txt", "moved.txt") == 0);
    fd = rk_open("moved.txt", 0);
    CHECK(fd >= 0 && rk_read_exact(fd, data, 7) == 0 && !memcmp(data, "start\r\n", 7));
    CHECK(rk_close(fd) == 0);
    CHECK(rk_remove_entry("moved.txt", 1) != 0);
    CHECK(rk_remove_entry("moved.txt", 0) == 0);
    CHECK(rk_kind("cloned.txt") == -ENOENT && rk_kind("moved.txt") == -ENOENT);
    CHECK(SetFileAttributesW(L"test-λ-💡.txt", FILE_ATTRIBUTE_READONLY));
    CHECK(rk_watch_stat(absolute, meta, details) == 0 && (details[0] & 0222) == 0);
    CHECK(rk_lstat(absolute, &current) == 0 && current.readonly);
    CHECK(SetFileAttributesW(L"test-λ-💡.txt", FILE_ATTRIBUTE_NORMAL));
    CHECK(rk_lstat(absolute, &current) == 0 && !current.readonly);
    puts("Unicode path, lock, exclusive creation, truncation and byte restoration passed");
    int rc = rk_private_dir("state");
    printf("private dir %d\n", rc);
    CHECK(rc == 0 && rk_private_dir("state") == 0 && rk_kind("state") == 1);
    CHECK(rk_watch_stat("state", meta, NULL) == 1);
    CHECK(rk_checkpoint("state/snapshot", "draft", 5) == 0);
    CHECK(rk_checkpoint("state/snapshot", "next", 4) == 0);
    fd = rk_open("state/snapshot", 0);
    CHECK(fd >= 0 && rk_read_exact(fd, data, 4) == 0 && !memcmp(data, "next", 4));
    CHECK(rk_close(fd) == 0);
    fd = rk_owner_lock("state/session.lock");
    CHECK(fd >= 0 && rk_owner_lock("state/session.lock") < 0);
    CHECK(rk_close(fd) == 0);
    puts("Private state, replacement and owner lock passed");
    return 0;
}

/* Shell COM types stay on this side of the boundary. K1 chooses the
 * original paths, the newest matching items and the staging directories. */
#define COBJMACROS
#include "win.h"
#include <initguid.h>
#include <shellapi.h>
#include <shlobj.h>
#include <shobjidl.h>
#include <shlguid.h>

struct rk_bin {
    IFileOperation *batch;
    IEnumShellItems *entries;
    int initialized;
};

void rk_bin_close(struct rk_bin *bin) {
    if (!bin) return;
    if (bin->entries) IEnumShellItems_Release(bin->entries);
    if (bin->batch) IFileOperation_Release(bin->batch);
    if (bin->initialized) CoUninitialize();
    free(bin);
}

struct rk_bin *rk_bin_open(int restore) {
    struct rk_bin *bin = calloc(1, sizeof *bin);
    if (!bin) return NULL;
    HRESULT hr = CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);
    bin->initialized = SUCCEEDED(hr);
    if (FAILED(hr) && hr != RPC_E_CHANGED_MODE) goto fail;
    hr = CoCreateInstance(&CLSID_FileOperation, NULL, CLSCTX_INPROC_SERVER,
                          &IID_IFileOperation, (void **)&bin->batch);
    if (FAILED(hr)) goto fail;
    DWORD flags = FOF_NO_UI | FOFX_EARLYFAILURE;
    if (!restore) flags |= FOF_ALLOWUNDO | FOF_WANTNUKEWARNING | FOFX_RECYCLEONDELETE;
    if (FAILED(IFileOperation_SetOperationFlags(bin->batch, flags))) goto fail;
    if (restore) {
        IShellItem *root = NULL;
        hr = SHGetKnownFolderItem(&FOLDERID_RecycleBinFolder, KF_FLAG_DEFAULT, NULL,
                                  &IID_IShellItem, (void **)&root);
        if (FAILED(hr)) goto fail;
        hr = IShellItem_BindToHandler(root, NULL, &BHID_EnumItems,
                                      &IID_IEnumShellItems, (void **)&bin->entries);
        IShellItem_Release(root);
        if (FAILED(hr)) goto fail;
    }
    return bin;
fail:
    rk_bin_close(bin);
    return NULL;
}

static IShellItem *shell_path(const char *name) {
    wchar_t *path = rk_path(name);
    IShellItem *item = NULL;
    if (path) {
        SHCreateItemFromParsingName(path, NULL, &IID_IShellItem, (void **)&item);
        free(path);
    }
    return item;
}

int rk_bin_trash(struct rk_bin *bin, const char *path) {
    IShellItem *item = shell_path(path);
    if (!item) return 0;
    HRESULT hr = IFileOperation_DeleteItem(bin->batch, item, NULL);
    IShellItem_Release(item);
    return SUCCEEDED(hr);
}

static int original_path(IShellItem *item, char *dst, size_t cap, int64_t *deleted) {
    const PROPERTYKEY location = { FMTID_Displaced, PID_DISPLACED_FROM };
    const PROPERTYKEY date = { FMTID_Displaced, PID_DISPLACED_DATE };
    IShellItem2 *props = NULL;
    if (FAILED(IShellItem_QueryInterface(item, &IID_IShellItem2, (void **)&props))) return 0;
    wchar_t *folder = NULL, *name = NULL;
    FILETIME time;
    int found = 0;
    if (SUCCEEDED(IShellItem2_GetString(props, &location, &folder)) &&
        SUCCEEDED(IShellItem_GetDisplayName(item, SIGDN_PARENTRELATIVE, &name)) &&
        SUCCEEDED(IShellItem2_GetFileTime(props, &date, &time)) && folder && name) {
        size_t n = wcslen(folder) + wcslen(name) + 2;
        wchar_t *path = calloc(n, sizeof *path);
        if (path) {
            size_t len = wcslen(folder);
            const wchar_t *sep = len && folder[len - 1] == L'\\' ? L"" : L"\\";
            swprintf(path, n, L"%ls%ls%ls", folder, sep, name);
            found = rk_local_path(path, dst, cap);
            *deleted = ((int64_t)time.dwHighDateTime << 32) | time.dwLowDateTime;
            free(path);
        }
    }
    CoTaskMemFree(folder);
    CoTaskMemFree(name);
    IShellItem2_Release(props);
    return found > 0 ? found : 0;
}

/* The caller releases each returned shell item before closing the bin. */
int rk_bin_next(struct rk_bin *bin, char *dst, size_t cap, int64_t *deleted, IShellItem **result) {
    IShellItem *item;
    ULONG fetched;
    for (;;) {
        HRESULT hr = IEnumShellItems_Next(bin->entries, 1, &item, &fetched);
        if (FAILED(hr)) return -1;
        if (!fetched) return 0;
        int n = original_path(item, dst, cap, deleted);
        if (n > 0) { *result = item; return n; }
        IShellItem_Release(item);
    }
}

int rk_bin_restore(struct rk_bin *bin, IShellItem *item, const char *directory) {
    IShellItem *target = shell_path(directory);
    if (!target) return 0;
    HRESULT hr = IFileOperation_MoveItem(bin->batch, item, target, L"entry", NULL);
    IShellItem_Release(target);
    return SUCCEEDED(hr);
}

void rk_bin_release(IShellItem *item) { IShellItem_Release(item); }

int rk_bin_finish(struct rk_bin *bin) {
    BOOL aborted = TRUE;
    return SUCCEEDED(IFileOperation_PerformOperations(bin->batch)) &&
           SUCCEEDED(IFileOperation_GetAnyOperationsAborted(bin->batch, &aborted)) && !aborted;
}

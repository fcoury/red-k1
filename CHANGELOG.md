# Red K1 changelog

## [0.1.0](https://github.com/fcoury/red-k1/releases) · Preview

### Features

- Edit UTF-8 files in the terminal or desktop app. Both share the [same editor](https://github.com/fcoury/red-k1/blob/main/docs/architecture.md).
- Keep typing while the completion menu combines words from open files with language server suggestions.
- Try the [guided tour](https://github.com/fcoury/red-k1/blob/main/README.md) in a practice buffer. Use `:tutorial next` to advance.

### Performance

- Reuse search results across split views and release completion candidates when the menu closes.

### Bug Fixes

- Keep wrapped text, mouse clicks and inline diagnostics aligned when a line starts with tabs.
- Preserve unsaved text when a late server reply targets an older revision.

See the [compatibility guide](https://github.com/fcoury/red-k1/blob/main/docs/compatibility.md) for remaining differences and the [port log](https://github.com/fcoury/red-k1/blob/main/docs/port-log.md) for tested builds.

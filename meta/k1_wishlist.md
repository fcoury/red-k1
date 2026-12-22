# K1 wishlist

When a workaround reveals a gap, check the pinned K1 release first. Add one
request below, link the Red code it would replace and give a way to verify it.
Update an existing request if it covers the same need. Revisit the list on
toolchain upgrades and remove requests once Red can use the replacement.

## Language Gaps

- **Add an x86-64 Windows GNU target to the compiler.** Red currently
  [patches K1 v2026.12.02](../packaging/k1-windows.patch) for
  `--target intel64-windows`. Keep setup and compile-time evaluation on
  the Mac while emitting Windows code. The [cross-build](../tools/windows.py)
  should produce AMD64 console and GUI executables that pass its import
  and resource checks with an unmodified compiler.

- **Support dots in module directory names during code generation.**
  The [command registry](../services/commands.k1) decodes a span of named
  records. With K1 v2026.12.02, `k1 check --no-cache` passes in `red-k1`
  and `red-k1-feature`, but the generated decoder fails to parse in
  `red-k1.feature`. To reproduce, put the same two files in each directory
  and run `k1 check DIRECTORY --no-cache`. The compiler reports an error
  in `std/codec.k1` while expanding the list element type.

  `build.k1`

  ```k1
  fn module(build: k1/build-config): k1/module { .0 }
  ```

  `main.k1`

  ```k1
  type entry = { label: string }
  fn main(): i32 {
    let rows = std/json/parse[span[entry]]("[]").!
    rows.len().low[i32]
  }
  ```

- **Compile span comparisons on array parameters.** With K1 v2026.12.02
  on Apple Silicon, `k1 check args.k1 --no-cache` accepts this program.
  `k1 run args.k1 --no-cache` panics at `src/k1/typer/types.rs:1352`
  while generating code. The same panic occurs with `--optimize` and
  `--no-optimize-ir`. It should exit successfully in all three modes.

  ```k1
  fn same(x: array[u64, 3], y: array[u64, 3]): bool {
    x.&.as-span() == y.&.as-span()
  }

  fn main(): i32 {
    assert(same([1, 2, 3], [1, 2, 3]))
    0
  }
  ```

  [Red’s version checks](../services/semver.k1) bind both arrays to
  locals before comparing their spans. In this example, adding
  `let a = x` and `let b = y` and comparing `a` and `b` through
  their spans passes with both `--sanitize` and `--optimize`.

- **Give quoted strings a way to spell an invisible Unicode scalar.**
  The [word-object test](../tests/editor.k1) and [line-break cases](../tests/text.k1)
  construct strings at runtime to distinguish spaces and separators in
  review. On v2026.12.02, `"\u{a0}".len()` is six. A scalar escape for
  U+00A0 should produce the two UTF-8 bytes `c2 a0`. Reject surrogate
  values and code points above U+10FFFF. Keep a way to spell the literal
  sequence for regexes and source text.

- **Track files read at compile time in submodule cache keys.** Let a module
  declare inputs or track reads automatically. With [asset loading](../services/assets.k1)
  in a submodule, check once, then add a missing path to `runtime/assets.txt`.
  A cached check should report the missing file just like `--no-cache`.
  Editing a listed asset should also update the embedded bytes.
- **Allow a type to opt into move-only ownership.** A [lifetime region](../document/lifetime.k1)
  owns an arena. After assigning the region to a new owner, the compiler should
  reject `release()` on the old value. Passing a pointer to a helper should
  still allow the owner to release the region when the helper returns.

## Std Gaps

- **Ship a Win64 runtime with K1.** Replace [Red’s runtime hooks](../native/windows/runtime.c)
  for virtual memory, heap allocation and binary standard streams. Exercise
  arena growth and reset on Windows and preserve CRLF bytes through stdout.
- **Support Unicode arguments and paths on Windows.** The [local bindings](../native/windows/standard.c)
  convert between UTF-16 and UTF-8. Pass `test-λ-💡.txt` as an argument,
  open it through `std/files` and recover the same name in a directory listing.
- **Implement `std/watch` on Windows.** Red’s [plugin watcher](../services/plugin-watch.k1)
  polls directory listings because the directory timestamp can miss changes.
  Watch a directory, create a file and report the change without rescanning
  on a timer. Closing the watcher should release the directory handle.
- **Expose the total bytes reserved by an arena.** [Our memory tests](../document/lifetime.k1)
  walk `extra-chunks` because `used-bytes()` measures only the active chunk.
  Count the first allocation and all chained regions, including headers.
  The `release-chained-regions` test should see the original total after reset.
- **Iterate over extended grapheme clusters in UTF-8.** Return start and end
  byte offsets so [cursor motion](../document/unicode.k1) can reuse the iterator.
  Treat each of `e\u{301}`, `🧑🏽‍💻` and `\r\n` as one cluster. Leave cell width
  and tab expansion to the editor.

## Library Needs

- **Provide reusable Tree-sitter bindings.** Cover parser and tree lifetimes,
  incremental edits and node traversal. [Red's syntax service](../services/syntax.k1)
  should be able to edit and reparse a tree, query a node by byte range and
  release both trees without declaring the C layouts itself.

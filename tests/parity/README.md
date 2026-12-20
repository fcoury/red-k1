# Red comparison inventory

Run from the K1 checkout with Python 3.11+ and an isolated clone of [the reference revision](https://github.com/codersauce/red/tree/705bf1bd203f49d99aeedd9468bad19a1ffa54bd).

```fish
git clone https://github.com/codersauce/red.git .cache/reference
git -C .cache/reference checkout --detach 705bf1bd203f49d99aeedd9468bad19a1ffa54bd
python3 tests/parity/inventory.py .cache/reference --report .cache/parity.csv
```

[The inventory](inventory.py) expands the source catalogs and recorded workflows into one CSV row per item. The compiler and editor do not read this file. The frozen [catalog](catalog.json) records the count and digest for each group. A change requires reviewing the source differences, updating the pin here and in CI and running the inventory with `--write-lock`.

[Evidence](evidence.json) is keyed by the CSV identifier. Unlisted entries stay unverified. Reference test names come from source scanning, so a row can describe a Rust implementation detail. Mark such tests internal only after documenting why they have no public behavior. The count includes overlapping workflows, cases and APIs. It cannot measure the percentage of the product implemented.

For a verified row, record `red`, `k1`, `platforms`, a short `note` and `tests` containing paths with test symbols separated by `#`. Check the cited tests in each release environment. The inventory validates evidence links and revision metadata. It does not run those tests. CI checks for catalog drift and lost evidence. Use `--accept` separately for final acceptance. It fails while any gaps remain.

A shared entry such as `theme/*` can record partial evidence for a check that runs against an entire catalog. A specific entry overrides it. The inventory rejects a shared entry with any status other than `partial`, so group checks can never grant acceptance.

Use `python3 tests/parity/plugins.py path/to/red` to verify the plugin scenarios with the reference binary. Use the same command with `bin/red-k1` for the port. See [testing](../../docs/testing.md#compare-plugin-runs) for the scope of these comparisons.

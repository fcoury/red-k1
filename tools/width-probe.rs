// Offline data exporter only. The editor never loads a Rust library.
// tools/widths.py checks the pinned table source before including it.
include!(env!("RED_WIDTH_TABLES"));

use std::collections::BTreeMap;

fn main() {
    assert_eq!(UNICODE_VERSION, (16, 0, 0));
    // Find every reachable right-hand context and every code point
    // where its transition differs from that of the previous scalar.
    let mut states = vec![WidthInfo::DEFAULT];
    let mut ids = BTreeMap::from([(0u16, 0u16)]);
    let mut boundaries = vec![false; 0x110000];
    let mut cursor = 0;
    while cursor < states.len() {
        let mut previous = None;
        for c in char::MIN..=char::MAX {
            let (delta, info) = width_in_str(c, states[cursor]);
            let scalar = single_char_width(c).unwrap_or(0);
            let signature = (scalar, delta, info);
            if previous == Some(signature) {
                continue;
            }
            boundaries[c as usize] = true;
            previous = Some(signature);
            ids.entry(info.0).or_insert_with(|| {
                states.push(info);
                u16::try_from(states.len() - 1).unwrap()
            });
        }
        cursor += 1;
    }

    // Merge disjoint ranges that behave identically in every context.
    let mut classes = BTreeMap::new();
    let mut rows = Vec::new();
    for (start, boundary) in boundaries.iter().enumerate() {
        if !boundary {
            continue;
        }
        let c = char::from_u32(start as u32).unwrap();
        let width = single_char_width(c).unwrap_or(0);
        let steps = states
            .iter()
            .map(|&state| {
                let (delta, info) = width_in_str(c, state);
                assert!((-1..=3).contains(&delta));
                8 * ids[&info.0] + (delta + 1) as u16
            })
            .collect::<Vec<_>>();
        let class = *classes.entry((width, steps.clone())).or_insert_with(|| {
            rows.push((width, steps));
            rows.len() - 1
        });
        println!("range {start} {class}");
    }
    for (width, steps) in rows {
        print!("class {width}");
        for next in steps {
            print!(" {next}");
        }
        println!();
    }
}

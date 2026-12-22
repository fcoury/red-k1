//! Generate dependency checks with the exact semver library built for Red.
use semver::{Version, VersionReq};

fn main() {
    let mut requests = vec![
        "*",
        "x",
        "X",
        "0",
        "^0",
        "~0.1",
        "=0.1",
        "0.0.1",
        "0.0.x",
        "0.*.*",
        "1.*",
        "1.x",
        "=1.2.*",
        ">= 1, < 2",
        ">=0.4.0, <=0.22.0",
        ">1.0, <2.2.0",
        "1.2.3-alpha",
        "=1.2.3-rc.1",
        ">=1.2.3-alpha.1, <1.2.4",
        "1.2.3+build.42",
        ">=1.0.0-dev, <1.5.0-beta",
        ">=1.0.0-a, <=1.0.0-rc",
        "<=1.2.3-beta",
        "  1.2.3   ",
        "18446744073709551615.0.0",
        "",
        "1.01",
        "*.*",
        "1.*.1",
        "1.2.3.4",
        "0.1.2-",
        "1.2.3+.",
        "1.2.3-a.01",
        "a.b.c",
        "1 < 2",
        ">=1,",
        "1 || 2",
        "~*",
        "1.0-beta",
        "1.0+build",
        "1.*+build",
        "18446744073709551616.0.0",
        "v2",
        "=*",
    ]
    .into_iter()
    .map(str::to_owned)
    .collect::<Vec<_>>();
    let mut versions = vec![
        "0.0.0-alpha",
        "0.1.2+42",
        "0.4.0",
        "0.23.0",
        "1.0.0-dev",
        "1.0.0-rc",
        "1.2.3-alpha",
        "1.2.3-alpha.0",
        "1.2.3-alpha.2",
        "1.2.3-alpha.11",
        "1.2.3-beta",
        "1.2.3-rc.1",
        "1.2.3+ignored",
        "1.5.0-alpha",
        "1.5.0-beta",
        "200.0.0",
        "18446744073709551615.0.0",
        "18446744073709551616.0.0",
        "01.0.0",
        "1.0",
        "1.0.0-01",
        "v1.2.3",
        "1.2.3+",
        "0.0.0+1.x-2",
        "1.0.0-x..y",
        "1.2.3-alpha+00",
        "1.2.3_",
    ]
    .into_iter()
    .map(str::to_owned)
    .collect::<Vec<_>>();
    for op in ["", "=", "<", "<=", ">", ">=", "^", "~"] {
        for digits in [
            "0",
            "0.0",
            "0.0.1",
            "0.1",
            "0.1.2",
            "1",
            "1.2",
            "1.2.3",
            "1.2.3-beta",
            "1.2.*",
        ] {
            requests.push(format!("{op}{digits}"));
        }
    }
    for major in 0..=2 {
        for minor in 0..=3 {
            for patch in 0..=4 {
                versions.push(format!("{major}.{minor}.{patch}"));
            }
        }
    }
    for request in &requests {
        for version in &versions {
            let result = match (VersionReq::parse(request), Version::parse(version)) {
                (Err(_), _) => "bad-request",
                (Ok(_), Err(_)) => "bad-version",
                (Ok(req), Ok(v)) if req.matches(&v) => "match",
                _ => "miss",
            };
            println!("{request}\t{version}\t{result}");
        }
    }
}

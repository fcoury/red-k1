"""Exercise the JSON values a Lua command actually receives in each editor."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY

VALID = [
    'null', '[]', '{}', '[null,{},[],false,0,""]', '{"z":null,"b":{},"a":[]}', 'false',
    '{"foo":null,"foo":3,"n":2}', r'["雪","a\u0000z","\ud83c\udf0a"]',
    '[-9223372036854775808,9007199254740993,9223372036854775807]',
    '[0.5,1.0,1.25,1.2345678912345678,1.0e-5,1.0e12]',
    r'"a/b \u0000\u0001\t"', '{"n":null,"name":[]}', 'true', '["",null,null]',
    '[1e-16,1e-8,1e-7,1e-6,1e-5,1e-4,1e2,1e8,1e14,1e15,1e16,1e17,1e30,1e110]',
    '[9223372036854775808,18446744073709551615,-0.0,-0,0e3,0.0000000,0.10000000000000001,0.3,0.4]',
    '[1.2345678901234567,2e15,2e16,1.1e-5,0.00001996999,0.00000001234567,1.740693939215719e-10,0.3333333333333333]',
    '{"é":1,"z":2,"a":null,"🚀":true,"雪":false,"Z":3,"~":4}',
]

INVALID = [
    '', '   \n', '[', '{', '1x', 'true false', '[2,]', '{"a":1,}', '{"key":}', '{"a":',
    '{hello}', '{"a" 1}', 'nullx', 'bad', '[x]', '[1 2]', '01', '-', '+1', '1.', '1e', '1e+',
    '1e4000', '-1.2e9999999', 'null0', r'"bad\x"', '"unfinished', '"a\x01b"', r'"\udc00"',
    r'"\ud800"', '[null\n,', '[1, \n]', '{"a": 1 "b":false}', 'FALSE', 'NaN', '...', 'n',
    'null extra', 'truq', '[1', '{"a":1', '{"a"', '1\n 2',
]


# Lua table length is not an array tag. Check holes, mixed keys, cycles
# and the two explicit ways plugins can construct empty values.
VALUES = [
    "local t={} t.cyclic=t return red.json.encode(t)",
    "return red.json.encode({[1]=1,[3]=3})",
    "return red.json.encode({[1]=1,[3]=3,[4]=4})",
    "return red.json.encode({[3]=3})",
    "return red.json.encode({[1]=1,a=2})",
    "return red.json.encode(red.array({a=4}))",
    "return red.json.encode(0/0)",
    "return red.json.encode(math.huge)",
    "return red.json.encode(function() end)",
    "return red.json.encode(nil)",
    "return red.json.encode(red.array())",
    "return red.json.encode({[false]=2})",
    "local a={} local t=a for i=1,65 do t[1]={} t=t[1] end return red.json.encode(a)",
    "return red.json.encode(red.json.decode(('['):rep(128)..(']'):rep(128)))",
]


def commands():
    for sample in VALID + INVALID:
        # Long brackets pass escape sequences to the JSON decoder intact.
        yield f'local value = red.json.decode([==[{sample}]==]) return type(value) .. "|" .. red.json.encode(value)'
    yield from VALUES


def run(binary):
    # Lua abbreviates long chunk names in tracebacks.
    with tempfile.TemporaryDirectory(prefix="rk-json-", dir="/tmp") as tmp:
        root = Path(tmp).resolve()
        script = root / "values.lua"
        lines = ['local red = require("red")']
        locations = []
        for i, body in enumerate(commands()):
            lines.append(f'red.command{{name="Sample{i}", result="string", run=function()')
            locations.append(len(lines) + 1)
            lines.extend(body.split("\n"))
            lines.append('end}')
        script.write_text("\n".join(lines))
        for i, sample in enumerate(VALID + INVALID + VALUES):
            result = subprocess.run(
                [binary, "plugin", "try", script, f"Sample{i}", "--json"],
                cwd=tmp, text=True, capture_output=True, timeout=12,
                env={"HOME": tmp, "XDG_CONFIG_HOME": tmp, "PATH": "/usr/bin:/bin"},
            )
            response = json.loads(result.stdout)
            if i < len(VALID) or sample in ("return red.json.encode(nil)", "return red.json.encode(red.array())"):
                assert result.returncode == 0, (sample, result.stderr)
                yield response["data"]["result"]
            else:
                assert result.returncode > 0, (sample, result.stdout)
                # Compare the diagnostic and user source location separately
                # from the host runtime's own stack frames.
                error = response["diagnostic"]
                message = error["message"].splitlines()[0]
                if i < len(VALID + INVALID):
                    assert " at line " in message and " column " in message, (sample, message)
                assert error["path"].strip() == str(script), (sample, error)
                assert error["line"] == locations[i], (sample, locations[i], error)
                yield error["code"], message, error["line"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    for source, rust, k1 in zip(VALID + INVALID + VALUES, run(args.red.resolve()), run(BINARY), strict=True):
        assert rust == k1, (source, rust, k1)
    print(f"{len(VALID)} round trips, {len(INVALID)} decoder errors and {len(VALUES)} Lua value checks matched.")

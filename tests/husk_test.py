"""Exercise the embedded language through Red's public CLI in an isolated home."""

import subprocess
import tempfile
import unittest
from pathlib import Path

from terminal_test import BINARY


class HuskTest(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory(prefix="red-k1-husk-")
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name).resolve()
        self.script = self.root / "script.hk"

    def husk(self, *args, code=0, stdin=""):
        result = subprocess.run(
            [BINARY, "husk", *args],
            cwd=self.root,
            env={"HOME": str(self.root), "PATH": "/usr/bin:/bin"},
            input=stdin,
            text=True,
            capture_output=True,
            timeout=6,
        )
        self.assertEqual(result.returncode, code, result)
        return result

    def test_new_and_install(self):
        self.assertIn("Compile and run Husk scripts", self.husk("--help").stdout)
        self.husk("new", "hello")
        project = self.root / "hello"
        header = 'schema_version = 1\n\n[package]\nname = "hello"\nversion = "0.1.0"\n'
        self.assertEqual(
            (project / "Husk.toml").read_text(), header + 'entry = "src/main.hk"\n'
        )
        lock = project / "Husk.lock"
        self.assertEqual(lock.read_text(), header + "\n[extensions]\n")
        self.assertEqual((project / ".gitignore").read_text(), "/.husk/\n")
        self.assertEqual(
            (project / "src/main.hk").read_text(),
            'fn main() {\n    std::println("Hello from Husk!");\n}\n',
        )
        self.husk("install", "--locked", "--offline", "--package", project)
        self.assertTrue((project / ".husk/extensions").is_dir())
        lock.write_text(lock.read_text().replace("hello", "stale"))
        self.husk("install", "--locked", "--offline", "--package", project, code=1)
        self.assertIn("stale", lock.read_text())

    def test_preserve_existing_files(self):
        ignore = self.root / ".gitignore"
        ignore.write_text("scratch")
        self.husk("new", ".", "--name", "demo")
        self.assertEqual(ignore.read_text(), "scratch\n/.husk/\n")
        source = self.root / "src/main.hk"
        source.write_text("existing")
        self.husk("new", ".", code=1)
        self.assertEqual(source.read_text(), "existing")
        self.husk("new", "bad", "--name", "../bad", code=1)
        self.assertFalse((self.root / "bad").exists())

    def script_run(self, source, *argv, code=0):
        self.script.write_text(source)
        args = ["--", *argv] if argv else []
        return self.husk("run", "script.hk", *args, code=code)

    def test_run_and_entry_contract(self):
        self.husk("new", "demo")
        project = self.root / "demo"
        self.assertEqual(
            self.husk("run", "--locked", project).stdout, "Hello from Husk!\n"
        )
        self.script_run("fn main() -> i32 { return 7; }", code=7)
        self.script_run("fn main() {}", "--ignored", code=1)
        self.script_run("fn main() -> i32 { 256 }", code=1)
        self.script_run("fn main() -> i32 { -1 }", code=1)
        self.script_run("fn other() {}", code=1)
        self.script_run("fn main() -> Result<(), String> { return Ok(()); }")
        err = self.script_run(
            'fn main() -> Result<(), String> { Err("intentional") }', code=1
        )
        self.assertIn("intentional", err.stderr)
        run = self.script_run(
            "#!/usr/bin/env husk\nfn main(args: [String]) -> i32 {\n"
            ' if args[0] == "--example" { std::print(args[1]); return 9; }\n 0\n}',
            "--example",
            "λ💡",
            code=9,
        )
        self.assertEqual(run.stdout, "λ💡")

    def test_compile_and_runtime_errors(self):
        for source, error in [
            ("fn main( {", "HUSK-P0001"),
            ("fn main() { std::println(42); }", "HUSK-T0001"),
            ('fn main() { let n: i32 = "a"; }', "HUSK-T0001"),
            ('fn main() { std::read("file"); }', "HUSK-T0001"),
            ("fn main() { let value = 1 / 0; }", "integer division by zero"),
            ("fn main() { loop {} }", "instruction"),
        ]:
            with self.subTest(source=source):
                result = self.script_run(source, code=1)
                self.assertIn(error, result.stderr)
                self.assertIn("script.hk:1:", result.stderr)
        self.script.write_text("fn main() { loop {} }")
        self.husk("check", "script.hk")
        self.assertFalse((self.root / "Husk.lock").exists())
        self.husk("check", "--locked", "script.hk", code=1)
        self.husk("run", code=2)

    def test_standard_library(self):
        cases = [
            (
                'fn main() -> Result<(), String> { let n = " 42 ".trim().parse::<i32>()?;'
                ' std::println(format("{n:04x}")); Ok(()) }',
                "002a\n",
                0,
            ),
            (
                'fn main()->i32 { let s = "42"; match s.parse::<i32>() '
                "{ Ok(x)=>x, Err(_) => 1 } }",
                "",
                42,
            ),
            (
                'fn main(){ std::println("héllo".to_uppercase());'
                ' std::println("a💡bc"[1..=2]); }',
                "HÉLLO\n💡b\n",
                0,
            ),
            (
                "fn main() -> i32 { let mut v = [3,2,1]; v.push(4); v.sort();"
                ' let x = v.pop().unwrap_or(0); v.reverse(); std::println(v.join(",")); x }',
                "3,2,1\n",
                4,
            ),
            (
                "fn main() -> i32 { let v = [1,2,3,4];"
                ' std::println(v.map(|x|x*2).filter(|x|x>4).join(","));'
                " let n = 0; v.forEach(|x| {n+=x;}); n + v.reduce(|x,y|x+y) }",
                "6,8\n",
                20,
            ),
            (
                "struct Point {x:i32,y:i32} impl Point {"
                " fn sum(&self)->i32 { self.x+self.y }"
                " fn translate(&mut self, d:i32){self.x+=d;self.y+=d;} }"
                " fn main()->i32 {let mut p=Point{x:19,y:21}; p.translate(1); p.sum()}",
                "",
                42,
            ),
            (
                "fn main()->i32 {let n=0; for i in 1..=4 { if i == 2 {continue;} n+=i; }"
                " while n < 20 {n+=1; if n == 10 { break; }} n }",
                "",
                10,
            ),
        ]
        for src, stdout, status in cases:
            with self.subTest(src=src):
                self.assertEqual(self.script_run(src, code=status).stdout, stdout)

    def test_imported_variants_and_bare_pattern_bindings(self):
        source = "enum Msg {Quit, Number(i32)} use Msg::%s; fn main()->i32 {let m=Number(6); match m {%s}}"
        for names in ("*", "{Quit, Number}"):
            self.script_run(source % (names, "Number(n)=>n, _=>0"), code=6)
            self.script_run(source % (names, "Msg::Quit=>0, Msg::Number(n)=>n"), code=6)
            self.script_run(source % (names, "Quit=>0, Number(n)=>n"))

    def test_package_modules_and_lock(self):
        self.husk("new", "demo")
        project = self.root / "demo"
        src = project / "src"
        (src / "util").mkdir()
        (src / "main.hk").write_text(
            "mod util;\nuse crate::util::answer;\nfn main() -> i32 { answer() }"
        )
        (src / "util.hk").write_text(
            "mod nested;\npub fn answer() -> i32 { nested::value() }"
        )
        (src / "util/nested.hk").write_text("pub fn value() -> i32 { 42 }")
        lock = project / "Husk.lock"
        lock.unlink()
        result = self.husk("check", "--locked", project, code=1)
        self.assertIn("Husk.lock", result.stderr)
        self.husk("check", project)
        self.assertTrue(lock.is_file())
        manifest = project / "Husk.toml"
        self.husk("check", "--locked", manifest)
        self.husk("run", project, code=42)
        manifest.write_text(manifest.read_text().replace("0.1.0", "0.2.0"))
        self.assertIn(
            "regenerate the lock file",
            self.husk("check", "--locked", project, code=1).stderr,
        )
        self.husk("check", project)
        (src / "util/mod.hk").write_text("")
        self.husk("check", project, code=1)
        (src / "util/mod.hk").unlink()
        (src / "util.hk").unlink()
        self.script.write_text("pub fn answer() -> i32 { 7 }")
        (src / "util.hk").symlink_to(self.script)
        self.husk("check", project, code=1)

    def test_discovery_filters_and_panics(self):
        self.husk("new", "suite")
        src = self.root / "suite/src"
        (src / "main.hk").write_text("""
            mod nested;
            #[cfg(test)] fn helper() -> i32 { 42 }
            #[test] fn passes() { let answer = helper(); }
            #[test] #[should_panic(expected = "division by zero")]
            fn expected_panic() { let failure = 1 / 0; }
            #[test] #[ignore] fn ignored_failure() { let failure = 1 / 0; }
            """)
        (src / "nested.hk").write_text("#[test] pub fn nested_passes() {}")
        output = self.husk("test", "suite").stdout
        self.assertIn("test expected_panic ... ok", output)
        self.assertIn("test ignored_failure ... ignored", output)
        self.assertIn("test result: ok. 3 passed; 0 failed; 1 ignored", output)
        self.assertEqual(
            self.husk("test", "--list", "suite", "nested").stdout,
            "nested::nested_passes\n",
        )
        output = self.husk(
            "test", "--include-ignored", "suite", "ignored", code=1
        ).stdout
        self.assertIn("integer division by zero", output)
        self.assertIn("test result: FAILED. 0 passed; 1 failed; 0 ignored", output)

    def test_repl_definitions_closures_and_reset(self):
        run = self.husk(
            "repl",
            stdin=(
                "fn double(value: i32) -> i32 {\nvalue * 2\n}\n"
                "let mut answer = 20;\nanswer += 1\nanswer = double(answer)\n"
                "answer\nlet plus = |x: i32| x + answer;\nplus(3)\n"
                ':help\n:reset\n"hello"\n:q\n'
            ),
        )
        self.assertEqual(
            run.stdout,
            "21\n42\n42\n45\n:help   show this help\n"
            ':reset  clear definitions and values\n:quit   exit the REPL\n"hello"\n',
        )
        reset = self.husk("repl", stdin="let a = 42;\n:reset\na\n:quit\n", code=1)
        self.assertIn("unknown identifier", reset.stdout)
        end = self.husk("repl", stdin="fn broken() {\n", code=1)
        self.assertIn("incomplete input", end.stdout)

    def test_repl_failed_statement_restores_values_without_reprinting(self):
        run = self.husk(
            "repl",
            stdin=(
                'std::println("one time")\nlet n = 4;\n'
                "{ n += 1; let z = 4 / 0; }\nn\n:quit\n"
            ),
            code=1,
        )
        self.assertIn("integer division by zero", run.stdout)
        self.assertEqual(run.stdout.count("one time"), 1)
        self.assertTrue(run.stdout.endswith("\n4\n"), run)

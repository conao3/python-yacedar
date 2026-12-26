"""Run the programs in the sample directory."""

import contextlib
import importlib.util
import io
import pathlib
import re
import subprocess
import sys
import unittest
from unittest import mock

SAMPLES = pathlib.Path(__file__).parent.parent / "sample"


class TutorialTests(unittest.TestCase):
    def test_tutorials_print_the_expected_decision(self):
        paths = sorted(SAMPLES.glob("t01_*.py"))
        self.assertTrue(paths)
        for path in paths:
            with self.subTest(path=path.name):
                expected = re.findall(r"^# expected: (.+)$", path.read_text(), re.MULTILINE)
                result = subprocess.run(
                    [sys.executable, str(path)], check=False, capture_output=True, text=True, timeout=60
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.split(), expected)


@unittest.skipUnless(importlib.util.find_spec("yaml"), "PyYAML is not installed")
class TinyTodoTests(unittest.TestCase):
    def run_shell(self, *lines):
        with mock.patch.object(sys, "path", [str(SAMPLES / "tinytodo" / "src"), *sys.path]):
            from tinytodo import main
        output = io.StringIO()
        with (
            mock.patch.object(sys, "argv", ["tinytodo"]),
            mock.patch.object(sys, "stdin", io.StringIO("".join(f"{line}\n" for line in lines))),
            mock.patch("builtins.input", side_effect=[*lines, EOFError]),
            contextlib.redirect_stdout(output),
        ):
            main.main()
        return output.getvalue()

    def test_end_of_input_and_exit_stop_the_shell(self):
        self.assertNotIn("Unknown syntax", self.run_shell())
        self.assertNotIn("Logged in", self.run_shell("exit", "login emina"))

    def test_new_list_accepts_tasks_and_sharing(self):
        output = self.run_shell(
            "login emina", "put_list Trip", "get_list 1", "put_task 1 Pack", "get_list emina/1",
            "share_list 1 kesha reader", "share_list 1 kesha editor", "share_list 1 kesha reader",
        )
        self.assertIn("[ ] Pack", output)
        self.assertIn("List 1 shared with kesha as reader.", output)
        self.assertIn("List 1 shared with kesha as editor.", output)
        self.assertEqual(output.count("ERROR"), 1)
        self.assertIn("kesha is already reader.", output)

    def test_deleting_the_last_list_removes_its_tasks(self):
        output = self.run_shell("delete_list 0", "put_list Fresh", "get_list 0")
        self.assertNotIn("ERROR", output)
        self.assertNotIn("Draft the post", output)

    def test_list_owner_must_match(self):
        self.assertIn("List emina/0 does not exist.", self.run_shell("get_list emina/0"))

    def test_blank_line_does_not_repeat_the_last_command(self):
        self.assertEqual(self.run_shell("put_list A", "").count("created."), 1)

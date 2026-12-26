# Stage 1 | Evidence for independent review

Seven runs each of Cargo and unittest passed (2 Rust and 35 Python tests
per run, no skips or observed flakes). See baseline.json for raw timings.
The first Cargo repetition followed the extension feature build and includes
relink overhead. Other builds ran concurrently in the VM. These times
describe this environment only.

## Four findings

- **T1 | Weak nesting assertion** (tests/test_policies.py:61-64). Both {'x': '(' * 256} and {'x': '(' * 257} raise ValueError. The first reports unexpected token, the second reports the nesting limit. This assertion accepts either cause. Use balanced policy text and check the nesting diagnostic for the mapping path. Keep the child-process test for small stacks.
- **T2 | Deletion test can pass without displaying the replacement** (tests/test_samples.py:60-63). With TinyTodoShell.do_get_list patched to return None, test_deleting_the_last_list_removes_its_tasks still passes. Both checks only inspect absent text. Require List Name: Fresh and List No: 0 before checking for stale tasks.
- **T3 | Incomplete public module check** (tests/test_yacedar.py:140-144). The tuple covers seven classes. src/lib.rs:403-410 registers eight, including Schema. An incorrect Schema.__module__ would escape this check. Add Schema to the explicit list.
- **S1 | Unused sample database wrappers** (sample/tinytodo/src/tinytodo/main.py:113-114,131-132,142-143). git grep -nE 'put_user|disp_user|disp_task' -- '*.py' returns only definitions. Login assigns directly and disp_list calls task.disp directly. Check for downstream sample users before removing these three wrappers or routing callers through them.

To repeat T2 with PyYAML installed, run from the repository root.

```sh
PYTHONPATH=sample/tinytodo/src:tests python - <<'PY'
from unittest.mock import patch
from tinytodo.main import TinyTodoShell
from test_samples import TinyTodoTests
with patch.object(TinyTodoShell, "do_get_list", return_value=None):
    TinyTodoTests().test_deleting_the_last_list_removes_its_tasks()
PY
```

Reviewed src/lib.rs, the public stub, all three test modules and sample
callers. No confirmed library defect or whole-test duplicate. The two
validation entry points and determining_policies alias are public API.
The Rust bracket scanner and Python child-process tests exercise different
layers. No sleeps found. Keep the child and its timeout intact.
No source or test changes proposed for automatic removal.

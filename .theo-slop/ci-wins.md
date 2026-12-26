# Pack 4 | One measured cache opportunity

CI.yml:19-32 runs fmt, Clippy and Cargo tests without a persistent Rust
cache. Trial a target cache scoped to OS, architecture, Rust version,
Python ABI, build flags, Cargo.lock and source revision for exact reruns.
Measure restore overhead on hosted runners before rollout. For dependency
reuse across revisions, exclude project outputs and remeasure.

Local execution proxy, one cold/restored comparison on Linux x86_64,
rustc 1.101.0 and Python 3.12.14. Use an empty CARGO_TARGET_DIR,
CARGO_PROFILE_DEV_DEBUG=0 and a populated registry. Run
`cargo test --locked --offline -q`, archive the target via tar, move it
aside, extract into the same empty path and repeat. Both ran two tests.

| Step | Seconds |
| --- | ---: |
| Cold build and test | 36.870 |
| Save uncompressed 485 MiB tar on miss | 0.243 |
| Extract on hit | 0.511 |
| Restored test | 0.082 |
| Execution saved per local hit | 36.277 |

This measures a full test build in isolation. Clippy already warms part
of the target in CI, and the VM had overlapping builds. Do not add this
delta to a Clippy estimate. Hosted execution savings depend on transfer,
compression, runner speed and cache hits. No queue time included.

## Other checks

- CI.yml and ci-macos.yml already enable sccache for wheels. Their target
  matrices cover different platforms. Weekly macOS runs separately.
- release.yml builds an sdist in check and again in sdist after tagging.
  The first verifies the bumped checkout and the second packages the tag.
  Reuse would need provenance checks. Release wheels lack explicit
  sccache. No savings credited to unmeasured release changes.
- All three workflows have concurrency groups and job timeouts. No
  forced single-job flag found. No workflow or action lock edits.

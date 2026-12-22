# suite.md — invariants of the QHPC suite

**If a value here contradicts a file, the file wins**: verify with `read`, do not trust this document.
It exists to stop reinventing the conventions, not to replace them.

---

## Folder structure

```text
<project>/
├── include/<project>/        # header-only; no CUDA header except where declared
├── src/                       # only if a TU needs nvcc or an API that must not enter the headers
├── tools/                     # CLIs; the logic lives in the .hpp, the .cpp only parse arguments
├── examples/                  # the README example, compiled and run by ctest
├── tests/                     # host-only GoogleTest
│   ├── test_<area>.cpp
│   ├── test_data_<tool>.cpp   # fixtures
│   └── device/                # suite that needs a GPU (exit 77 if none)
├── docs/                      # one file per subsystem + bench/ with raw reports
├── cmake/<project>-config.cmake.in
├── CMakeLists.txt
├── build-host.bat  build-device.bat
├── README.md  CHANGELOG.md  CONTRIBUTING.md  LICENSE
└── .github/workflows/ci.yml
```

The two `.bat` files exist for a practical reason: on Windows the build must run from a Developer
Prompt and nobody remembers it. Copy the form from another repo of the suite, change only the option
names.

The protocol layer is not part of this tree: the local Q files live in the working tree, excluded
through the marked block in `<git-common-dir>/info/exclude`, never tracked and never published.

## CMake

- `cmake_minimum_required(VERSION 3.18)`, `CMAKE_CXX_STANDARD 17`, `CXX_EXTENSIONS OFF`.
- Target `<project>` **INTERFACE** + alias `<project>::<project>`; `cxx_std_17` propagated.
- Options: `<PROJ>_BUILD_TESTS` **OFF**, `<PROJ>_BUILD_TOOLS` **ON**, `<PROJ>_WITH_CUDA` **OFF**.
  The host-only build is the default and the CI uses it to prove that the core does not depend on the
  toolkit.
- If a CUDA TU is needed: separate target `<project>_cuda` STATIC, linked to `CUDA::cudart`.
- Install/export: `GNUInstallDirs` + `CMakePackageConfigHelpers`, `SameMajorVersion`, so that
  `find_package(<project> CONFIG)` works on an installed tree.

## Fatal warnings

- GCC/Clang: `-Wall -Wextra -Wpedantic -Werror`. MSVC: `/W4 /WX`.
- One genex **per flag**, never `$<...:-Wall -Wextra>`: the result of a genex is not split on spaces
  and the string arrives as a malformed option.
- `.cu` through `-Xcompiler`: `-Wall,-Wextra,-Werror` **without `-Wpedantic`**. nvcc generates `#line`
  that GCC reports as an extension, and with `-Werror` every `.cu` fails.
- GoogleTest via FetchContent: include marked `SYSTEM`, otherwise `-Werror` fails for warnings not yours.

## Testing

- GoogleTest FetchContent, URL of tag `v1.15.2` (zip), `DOWNLOAD_EXTRACT_TIMESTAMP OFF`,
  `INSTALL_GTEST OFF`, `BUILD_GMOCK OFF`, `gtest_force_shared_crt ON`.
- `SKIP_RETURN_CODE 77` on every test: 77 = "this environment cannot run it" (no GPU, no device).
  Never a green that hides a test that did not run.
- `ctest --test-dir build --output-on-failure --timeout 600`.
- CLI tests verify **the exit codes**, not only the output (`run_expect.cmake` script).
- One test for every number that ends up in the README or docs, with a committed artifact to compare
  against.

## CI

Three jobs:

1. `host-only` — `<host runner: OS and versions>`, **without** the CUDA toolkit. It is the proof that
   the core is testable on a free runner: if the core grows a dependency on the toolkit, this job must
   turn red.
2. `cuda` — `<CUDA matrix: OS and toolkit versions>`. Compiles everything, runs what does not need a
   device. `-DCMAKE_CUDA_ARCHITECTURES=<arch>`. On Windows
   `NVCC_PREPEND_FLAGS=--allow-unsupported-compiler`.
3. `gpu` — **commented out**, with a note on what is missing to turn it on (exclusive self-hosted
   runner, driver, why the benchmarks are not ctest entries). A commented-out job with the explanation
   is worth more than a missing job.

Conventions: `actions/checkout@v5`, `ilammy/msvc-dev-cmd@v1` only on Windows,
`Jimver/cuda-toolkit@v0.2.36`, `concurrency` with `cancel-in-progress`, `CMAKE_BUILD_TYPE: Release`.

## API and CLI

- Gate exit codes: **0** pass/improvement, **1** regression or violated rule/threshold (including
  the leak guard: a layer path staged or tracked), **2** verdict that cannot be supported or a
  configuration, usage, unsupported-protocol or missing-layer error. The `2` is what separates a
  gate from a grep: when you cannot decide, you say so.
- Same schema in every repo. Whoever learns one tool of the suite has learned them all.
- Configuration errors are exit errors, not warnings.
- Checks live in `qp`, the engine installed once per user/machine and never copied into the
  repository; a project does not carry checker or hook scripts of the protocol.

## Licence, author, language

- MIT. First line: `Copyright (c) <year> <copyright holder>`.
- In README and docs use only the public handle, **never** the legal name.
- **Git identity per repo, never the global one**: set it with `git config user.name "<Name>"` and
  `git config user.email "<id>+<handle>@users.noreply.github.com>"` right after `git init` (the
  GitHub noreply address of the account). A personal email must not appear in any commit: the author
  is public data.
- **Local Q layer, never published**: `QAGENTS.md`, `QPROJECT.json`, `QHANDOFF.md`,
  `QHPChandoff.md`, `QVERSION` when the project has no tracked `VERSION`, `QSTATE.md` from the first
  measured number, plus extension files (`QBUGS.md`, `QMEASURE.json`, `Qbench/…`) live in the
  working tree, excluded by a marked block of root-anchored patterns in
  `<git-common-dir>/info/exclude`. They are never tracked, never committed and never named by the
  project's tracked files; tracked repository ignore and line-ending settings stay project-owned.
  Project files keep their own names (`VERSION`, `docs/bench/*`, code).
- Code, README, docs, commit messages, CHANGELOG and **every tracked document** are in **English**.
  The local Q layer (`QHPChandoff.md` included) is in English too and is never published. Do not
  mix: the file you publish is the one people read.

## README

Mandatory sections, in order:

1. badge (CI, license, release, C++17, CUDA if needed) + one sentence saying what it does;
2. **honesty on the first screen**: if the project loses against something, the table with the defeat
   inside it (the incumbent that beats it, with its number);
3. `What it is` with the table piece → command → question it answers;
4. copyable quickstart;
5. `What it is not` / `When to use it` with the incumbents;
6. `Limits` — what does not work, verified on what, and why;
7. `Quality` — number of tests, green CI jobs, sanitizers;
8. `Repository structure`.

Every number in the README is traceable to a file committed in `docs/bench/` or to a command that
reproduces it. **No number without an artifact.**

## Docs

- One file per subsystem in `docs/`, plus `docs/bench/` with the raw reports.
- `docs/` explains the *why*; the code holds only invariants, platform traps and "why it is not
  obvious". Comment density in the code: **~3% of lines**, no block over 3 lines. Prose goes in the
  docs, not in the sources.

## Process

- **Never PRs.** Never. Projects are published with direct pushes to `main`.
- Publish at the MVP, not at the idea: tag `v1.0.0` + Release with the notes, only when the CI is
  green **on the published commit**. The Release notes contain no unmeasured promises.
- Imperative, specific commits, one per logical unit; no "wip". Fixes and rethinks stay in the
  commits and in the docs: that is what separates the repo from an exercise.
- SemVer + `CHANGELOG.md` in Keep a Changelog format.
- Repository hygiene: ignore build directories (`build*/`) and normalize tracked text to LF. These
  tracked settings are project-owned and never mention the local Q layer.
- A repo of the suite does not depend on another **in the library**. Only tools, bench and demos may
  use it, via FetchContent pinned to a tag. Real integration happens in a separate demo repo, not by
  merging.

## Protocol layer and verification

- **Install once, data local**: `qp` is installed once per user/machine from a Q-PROTOKOL checkout
  (`python install_qp.py`; check with `qp --version`) and never copied into the repository. For a
  new project run `git init -b main` with a local git identity, then `qp init qhpc`; in an existing
  clone run `qp init qhpc` only. It creates the local Q layer (`QAGENTS.md`, `QPROJECT.json`,
  `QHANDOFF.md`, plus `QVERSION` when the project has no tracked `VERSION`; `QSTATE.md` is not
  created by init and appears with the first measured number), the per-worktree mapping in
  `<gitdir>/qprotocol/names.json`, a copy mirror in `<gitdir>/qprotocol/layer/`, the marked
  anchored block in `<git-common-dir>/info/exclude`, and its hook chain in
  `<git-common-dir>/qprotocol/hooks/`, with local `core.hooksPath` set to that absolute normalized
  directory. Default names carry a `Q` prefix; a taken name gets another `Q` and is recorded in the
  mapping; a file at an already-mapped destination that is not protocol-owned is refused (exit 2)
  rather than overwritten. Project files
  are never renamed, and a tracked legacy protocol installation is refused and not migrated. The
  contract prompt sends QHPC to write only `QHPChandoff.md` and stop; after the user's
  explicit go the main session runs `qp verify` (and `qp init qhpc` only if the layer is missing).
  M0 makes no commit of its own: commits are normal project commits, through the pre-commit hook,
  when there is something to commit.
- **Hooks are chained, never disabled**: `qp init` records the effective hooks setup Git would run
  without it (prior `core.hooksPath` value and scope, or the default `<common>/hooks` directory) as
  the delegate, and writes proxy wrappers for every standard client hook. Each wrapper runs the
  delegate hook with the original args and cwd and keeps its exit status. Only `pre-commit` adds the
  QHPC step after the delegate succeeds: `qp hook pre-commit`. If another tool overwrites
  `core.hooksPath` later, `qp verify` reports the failure and `qp init qhpc` re-chains; `qp uninstall`
  restores the previous local `core.hooksPath` value (or unsets it) when the last installed
  worktree leaves.
- **Session entry**: frameworks do not auto-read `QAGENTS.md`. Run `qp verify` and open
  `QAGENTS.md`; read `QHPChandoff.md` in full first when it exists. The contract wins on decisions,
  `QSTATE.md` on numbers, `QAGENTS.md` on routing.
- **Pre-commit gate**: with the layer present in the current worktree, the chained `pre-commit`
  wrapper runs `qp hook pre-commit`, which runs `qp check --staged` after the delegate hook succeeds
  (delegate non-zero: its status is returned and the QHPC step is skipped; absent layer: notice,
  exit 0; missing or broken `qp`: message, exit 1). `qp check --staged` reads local declarations from
  the working tree and project facts from the index, runs the core check and every installed
  extension check, and fails the leak guard (exit 1) if any resolved layer path is staged or
  tracked. Exit codes: 0 pass, 1 rule/threshold violated or leak, 2 configuration, usage,
  unsupported protocol or missing layer. A bypass (`--no-verify`, hook disabled) is a local choice;
  nothing records it.
- **Verification**: `qp verify` checks installation integrity only: mapping coherent and files
  present; every layer path ignored by the marked anchored block and neither tracked nor staged;
  hook active (local `core.hooksPath` resolves to our hooks directory, the wrapper set is present
  and the delegate is recorded; POSIX exec bit, none required on Windows); state consistent with
  `qp check` on the working tree. Exit 0 pass, 1 failure, 2 configuration or usage error. `qp
  status` is read-only (0 present, 2 absent).
- **Clean, restore, uninstall**: `git clean -fdx`/`-fdX` removes ignored files, including the layer;
  `qp restore` restores it from the mirror. `qp uninstall [--force]` removes only the current
  worktree's layer and mapping (confirmation required; `--force` without a TTY); shared exclude
  entries and the hook chain are removed only when no installed worktree remains.
- **Extensions**: `qp add qdebug|qmeasure|qbench` adds extension files and their check to the
  engine: QDebug on all three cores, QMeasure on `QDev-1` and `QHPC-1` only (refused on `QMath-1`,
  exit 2), QBench on all three cores. No extension script is copied into the repository.

## Machine

<to fill in for each project, before the first measurement: the environment every number and every
benchmark belongs to.>

- OS: `<...>`
- GPU and compute capability: `<...>`
- CUDA toolkit and driver: `<...>`
- Compiler and build system: `<...>`
- Other pinned versions: `<...>`

The same number on another environment is another number: write the environment next to the number.

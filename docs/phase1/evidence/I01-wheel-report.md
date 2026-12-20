# P1-I01 — Dependency and wheel report

| Field | Value |
|---|---|
| Increment | P1-I01 (repository bootstrap, toolchain and CI skeleton) |
| Purpose | Evidence for the condition on owner decision P1-D14: Python 3.13 compatibility and wheel availability for **all** locked direct and transitive dependencies on Windows and Linux |
| Lockfile | `uv.lock`, SHA-256 `2e868b7b00593fac694f82770edc4c87ad7a1c966e958495eb5dd228b1bd86a5` (73 entries: the `qeq` project plus 72 packages) |
| Produced | 2026-12-20, by Claude (author), on Linux x86-64 with uv 0.11.32 and CPython 3.13.18. Version 2: audit coverage corrected (§4.1) |
| Status | **Prepared for independent review. Not accepted.** Windows rows below show wheel *availability*, established from Linux; they are **not** evidence that the packages install or work on Windows (see §4) |

## 1. Summary

| Question | Answer | How it was established |
|---|---|---|
| Does every locked package have a CPython 3.13 wheel for Windows x86-64? | **Yes**: 72 of 72 packages that apply to Windows | §3, method A and method B |
| Does every locked package have a CPython 3.13 wheel for Linux x86-64? | **Yes**: 71 of 71 packages that apply to Linux (`colorama` is Windows-only) | §3, methods A, B and C |
| Is any package built from source? | **No**, on either platform. The only source build is the `qeq` project itself, built by Hatchling 1.33.0 | Method B used `--only-binary :all:`; method C installed from wheels only |
| Pure-Python packages | 59 (one `py3-none-any` wheel serves both platforms) | Method A |
| Packages with compiled wheels | 13: ast-serialize, charset-normalizer, coverage, grimp, hypothesis, librt, msgpack, mypy, numpy, pydantic-core, pyyaml, ruff, tomli | Method A |
| Was any dependency substituted or added beyond P1-D14? | **No.** The 16 direct dependencies are exactly the P1-D14 list. Every other package is a transitive dependency of that list, chosen by the resolver | `pyproject.toml`; §2 |
| Build backend | Hatchling 1.33.0, as approved; no compatibility problem found on Linux | `nox -s build` (Linux run, §4) |
| Known vulnerabilities | **Linux x86-64:** none reported by pip-audit 2.10.1 on 2026-12-20 for the 71 locked packages that apply to Linux (all groups). **Windows x86-64: not yet audited**; the Windows CI job audits the Windows set (72 packages) when it runs | `nox -s audit` on Linux in this session; §4.1 |

Platform-specific markers in the lock: `colorama` is installed only on Windows (`sys_platform == 'win32'`, required by `click`, `pytest` and `colorlog`); `librt` is excluded only on PyPy, which QEQ does not use.

## 2. Direct dependencies (P1-D14)

| Package | Version | Role | Windows x86-64 (CPython 3.13) | Linux x86-64 (CPython 3.13) | Source build needed | Licence (from package metadata) |
|---|---|---|---|---|---|---|
| hypothesis | 6.177.1 | dev direct | `hypothesis-6.177.1-cp313-cp313-win_amd64.whl` | `hypothesis-6.177.1-cp313-cp313-manylinux2014_x86_64.manylinux_2_17_x86_64.whl` | No | MPL-2.0 |
| import-linter | 2.18 | dev direct | pure (`py3-none-any`) | pure (`py3-none-any`) | No | BSD License |
| mypy | 2.5.0 | dev direct | `mypy-2.5.0-cp313-cp313-win_amd64.whl` | `mypy-2.5.0-cp313-cp313-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl` | No | MIT |
| nox | 2026.10.20 | dev direct | pure (`py3-none-any`) | pure (`py3-none-any`) | No | Apache-2.0 |
| numpy | 2.5.5 | runtime direct | `numpy-2.5.5-cp313-cp313-win_amd64.whl` | `numpy-2.5.5-cp313-cp313-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl` | No | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| pip-audit | 2.10.1 | dev direct | pure (`py3-none-any`) | pure (`py3-none-any`) | No | Apache Software License |
| pre-commit | 4.7.0 | dev direct | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |
| pydantic | 2.14.4 | runtime direct | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |
| pydantic-settings | 2.16.4 | runtime direct | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |
| pytest | 9.2.0 | dev direct | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |
| pytest-cov | 7.1.0 | dev direct | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |
| pytest-socket | 0.8.1 | dev direct | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |
| ruff | 0.17.8 | dev direct | `ruff-0.17.8-py3-none-win_amd64.whl` | `ruff-0.17.8-py3-none-manylinux2014_x86_64.manylinux_2_17_x86_64.whl` | No | MIT |
| structlog | 26.1.0 | runtime direct | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT OR Apache-2.0 |
| typer | 0.29.5 | runtime direct | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |
| tzdata | 2026.6 | runtime direct | pure (`py3-none-any`) | pure (`py3-none-any`) | No | Apache-2.0 |

"Role" is `runtime` when the package is reachable from `[project.dependencies]`, `dev` when it is reachable only through the `dev` dependency group. Licences are copied from the installed package metadata (`License-Expression`, or the licence classifier when no expression is declared); they have not been legally reviewed.

## 3. Transitive dependencies

| Package | Version | Role | Windows x86-64 (CPython 3.13) | Linux x86-64 (CPython 3.13) | Source build needed | Licence (from package metadata) |
|---|---|---|---|---|---|---|
| annotated-doc | 0.0.7 | runtime transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |
| annotated-types | 0.8.0 | runtime transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |
| argcomplete | 3.9.3 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | Apache Software License |
| ast-serialize | 0.13.1 | dev transitive | `ast_serialize-0.13.1-cp39-abi3-win_amd64.whl` | `ast_serialize-0.13.1-cp39-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64.whl` | No | MIT |
| attrs | 26.1.0 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |
| boolean-py | 5.0 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | BSD-2-Clause |
| cachecontrol | 0.15.0 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | Apache-2.0 |
| certifi | 2026.11.20 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | Mozilla Public License 2.0 (MPL 2.0) |
| cfgv | 3.5.0 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |
| charset-normalizer | 3.5.3 | dev transitive | `charset_normalizer-3.5.3-cp313-cp313-win_amd64.whl` | `charset_normalizer-3.5.3-cp313-cp313-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl` | No | MIT |
| click | 8.5.1 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | BSD-3-Clause |
| colorama | 0.4.6 | runtime transitive | pure (`py3-none-any`) | not installed (Windows-only marker `sys_platform == 'win32'`) | No | BSD License (classifier) |
| colorlog | 6.12.0 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT License |
| coverage | 7.18.0 | dev transitive | `coverage-7.18.0-cp313-cp313-win_amd64.whl` | `coverage-7.18.0-cp313-cp313-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl` | No | Apache-2.0 |
| cyclonedx-python-lib | 11.14.0 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | Apache Software License |
| defusedxml | 0.7.1 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | Python Software Foundation License |
| dependency-groups | 1.3.2 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |
| distlib | 0.4.5 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | Python Software Foundation License |
| filelock | 4.7.0 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |
| grimp | 3.21 | dev transitive | `grimp-3.21-cp313-cp313-win_amd64.whl` | `grimp-3.21-cp313-cp313-manylinux2014_x86_64.manylinux_2_17_x86_64.whl` | No | BSD License |
| humanize | 4.17.0 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |
| identify | 2.6.20 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |
| idna | 3.22 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | BSD-3-Clause |
| iniconfig | 2.3.1 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |
| librt | 0.17.0 | dev transitive | `librt-0.17.0-cp313-cp313-win_amd64.whl` | `librt-0.17.0-cp313-cp313-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl` | No | MIT |
| license-expression | 30.4.4 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | Apache-2.0 |
| markdown-it-py | 4.4.0 | runtime transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT License |
| mdurl | 0.1.2 | runtime transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT License |
| msgpack | 1.2.4 | dev transitive | `msgpack-1.2.4-cp313-cp313-win_amd64.whl` | `msgpack-1.2.4-cp313-cp313-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl` | No | Apache-2.0 |
| mypy-extensions | 1.2.0 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |
| nodeenv | 1.12.0 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | BSD License |
| packageurl-python | 0.17.6 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT License |
| packaging | 26.4 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | Apache-2.0 OR BSD-2-Clause |
| pathspec | 1.1.1 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | Mozilla Public License 2.0 (MPL 2.0) |
| pip | 26.3.1 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |
| pip-api | 0.0.35 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | Apache Software License |
| pip-requirements-parser | 32.0.1 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |
| platformdirs | 4.16.0 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |
| pluggy | 1.7.0 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT License |
| py-serializable | 2.2.0 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | Apache Software License |
| pydantic-core | 2.50.5 | runtime transitive | `pydantic_core-2.50.5-cp313-cp313-win_amd64.whl` | `pydantic_core-2.50.5-cp313-cp313-manylinux2014_x86_64.manylinux_2_17_x86_64.whl` | No | MIT |
| pygments | 2.21.0 | runtime transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | BSD-2-Clause |
| pyparsing | 3.3.4 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |
| python-discovery | 1.9.15 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |
| python-dotenv | 1.2.4 | runtime transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | BSD-3-Clause |
| pyyaml | 6.0.5 | dev transitive | `pyyaml-6.0.5-cp313-cp313-win_amd64.whl` | `pyyaml-6.0.5-cp313-cp313-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl` | No | MIT License |
| requests | 2.34.2 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | Apache Software License |
| rich | 15.0.0 | runtime transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT License |
| shellingham | 1.5.4 | runtime transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | ISC License (ISCL) |
| sortedcontainers | 2.4.0 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | Apache Software License |
| tomli | 2.5.0 | dev transitive | `tomli-2.5.0-cp313-cp313-win_amd64.whl` | `tomli-2.5.0-cp313-cp313-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl` | No | MIT |
| tomli-w | 1.2.0 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT License |
| typing-extensions | 4.16.0 | runtime transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | PSF-2.0 |
| typing-inspection | 0.4.5 | runtime transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |
| urllib3 | 2.8.1 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |
| virtualenv | 21.19.0 | dev transitive | pure (`py3-none-any`) | pure (`py3-none-any`) | No | MIT |

### 3.1 Methods

- **Method A — lockfile inspection.** For each package, every wheel recorded in `uv.lock` was matched against the CPython 3.13 tag set for `win_amd64` and for `manylinux` x86-64 (glibc 2.17 to 2.39) using `packaging.tags`, and the best-ranked compatible wheel is shown in the tables. A cell reading "pure" means the `py3-none-any` wheel is used on both platforms.
- **Method B — cross-platform installer check.** From Linux, every locked package was downloaded and unpacked for each target platform with hashes enforced and source builds forbidden:

  ```bash
  uv export --locked --all-groups --no-emit-project -o req_all.txt
  uv pip install --python-platform x86_64-pc-windows-msvc --python-version 3.13 \
      --only-binary :all: --require-hashes --no-deps --target tgt_windows -r req_all.txt
  uv pip install --python-platform x86_64-manylinux_2_28 --python-version 3.13 \
      --only-binary :all: --require-hashes --no-deps --target tgt_linux -r req_all.txt
  ```

  Result: exit code 0 for both; 72 packages unpacked for Windows (wheel tags: 59 `py3-none-any`, 11 `cp313-cp313-win_amd64`, 1 `py3-none-win_amd64`, 1 `cp39-abi3-win_amd64`) and 71 for Linux.
- **Method C — real install on Linux.** `uv sync --locked` into the project environment on Linux x86-64 (CPython 3.13.18), followed by every nox session (§4).

## 4. What was and was not verified

| Check | Linux x86-64 | Windows x86-64 |
|---|---|---|
| Wheel exists for CPython 3.13 for every package | **Executed — yes** (methods A, B) | **Executed — yes** (methods A, B; from Linux) |
| `uv sync --locked` installs everything | **Executed — passed** | **Not executed.** Requires the owner's run or CI |
| Package imports and tests pass | **Executed — passed** (3 tests) | **Not executed** |
| `uv build` (Hatchling) and wheel import | **Executed — passed** | **Not executed** |
| Dependency audit of the platform's own locked set (`nox -s audit`) | **Executed — passed**: 71 of 71 applicable packages audited, 0 vulnerabilities | **Not executed.** Runs in the Windows CI job; no result exists yet |
| All quality gates (`uv run nox`) | **Executed — passed** | **Not executed** |
| CI (GitHub Actions) on either platform | **Not executed**: the branch could not be pushed from this session | **Not executed** |

### 4.1 Dependency audit coverage

`uv export` writes the universal lock: 72 packages, all dependency groups, both platforms, with environment markers. pip-audit evaluates those markers for the interpreter it runs under and **silently skips** requirements that do not apply. A Linux run therefore never audits `colorama` (`sys_platform == 'win32'`), and it cannot stand for a Windows audit. Version 1 of this report said the Linux run covered "the full lock (all groups, both platforms)". That was wrong and is corrected here.

The `audit` session now makes coverage explicit and per platform:

1. Export the universal lock to `reports/audit-universal-requirements.txt`.
2. Evaluate every marker for the running platform. Write the applicable requirements, with their hashes, to `reports/audit-<platform>-requirements.txt`, and list the packages excluded by marker.
3. Run pip-audit (`--disable-pip --require-hashes --strict`) on that set, writing JSON to `reports/audit-<platform>.json`.
4. **Fail** if any applicable package was not audited, if any was skipped, or if any vulnerability was reported. Write `reports/audit-<platform>-summary.txt`.

The CI workflow runs this session on both `windows-latest` and `ubuntu-latest` and uploads `reports/` as the `reports-<os>` artifact. Each platform is audited by its own job only.

| Platform | Applicable packages | Excluded by marker | Executed | Result |
|---|---|---|---|---|
| Linux x86-64 (`linux-x86_64`) | 71 | `colorama` (Windows-only) | **Yes**, this session, 2026-12-20, CPython 3.13.18 | 71 audited, 0 skipped, 0 vulnerabilities |
| Windows x86-64 (`win32-amd64`) | 72 expected (the universal lock has no Linux-only marker) | none expected | **No.** Pending the Windows CI job and the owner's IG-3 run | **No result** |

Negative checks run in this session: pip-audit in JSON mode exits 1 on a known-vulnerable pin (`requests==2.31.0`, 6 advisories). With marker filtering disabled on purpose, the coverage guard aborts the session with "audit coverage incomplete; not audited: ['colorama']". That is the silent skip the guard exists to catch.

Method B proves that a binary wheel with the locked hash exists for Windows and is accepted by uv's Windows tag rules. It does **not** prove that the packages load, that compiled extensions work, or that the tools behave correctly on Windows. Per the owner's instruction, a successful Linux installation is not treated as evidence of Windows compatibility. That evidence comes only from the Windows CI job and the owner's PowerShell run of `uv sync --locked` and `uv run nox` (IG-3).

## 5. Regenerating this report

After any change to `uv.lock`, re-run method B (commands above) on any machine, and re-run `uv sync --locked` and `uv run nox` on both platforms. Any package without a CPython 3.13 wheel for either platform must be reported to the owner before the lock change is merged (P1-D14: no silent substitution).

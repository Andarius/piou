# Changelog

## 0.38.4 (2026-12-01)

### Fix

  - type `piou.formatter.RichFormatter` as a class so `RichFormatter()` type-checks downstream; the runtime fallback to `None` without rich is unchanged (#114)

## 0.38.3 (2026-11-10)

### Fix

  - non-boolean options given without a value (e.g. --count at the end, or --name --verbose) now fail with a missing value error naming the option instead of being coerced to True or crashing; Optional[bool] options are parsed as flags (#98)
  - raise the typing-extensions floor to >= 4.16.0 (#86)
  - raise the textual floor to >= 8.2.8 for the tui extras (#74)

## 0.38.2 (2026-10-19)

### Fix

- mask wrapped secret defaults and neutralize untrusted help and completion output (#63)

## 0.38.1 (2026-10-19)

### Fix

- **tui**: don't parse streamed text as markup in StreamingMessage (#59)
- **tui**: mask secret option defaults in the command-help panel (#57)

## 0.38.0 (2026-10-02)

### Feat

- dynamic shell completion for bash, zsh and fish (#55)

## 0.37.0 (2026-08-18)

### Feat

- Python 3.15 support with lazy rich imports (#54)

## 0.36.0 (2026-08-18)

### Feat

- **tui**: paste and drag-and-drop attachment hooks (#53)

## 0.35.6 (2026-07-17)

### Fix

- don't consume the next arg as value for boolean global options placed after the command (#52)

## 0.35.5 (2026-07-14)

### Fix

- accumulate repeated list-option flags instead of overwriting (#51)

## 0.35.4 (2026-06-10)

### Fix

- **deps**: bump min rich version

## 0.35.3 (2026-06-10)

### Fix

- reflow multi-line command description prose in help output (#50)

## 0.35.2 (2026-06-04)

### Fix

- show subcommand group help on error for unknown nested command (#49)

## 0.35.1 (2026-06-02)

### Fix

- bump idna, urllib3, pymdown-extensions to patch Dependabot alerts (#48)

## 0.35.0 (2026-06-01)

### Feat

- add show_help_on_error option to Cli (#47)

## 0.34.1 (2026-05-02)

### Fix

- tui quote handling (#44)

## 0.34.0 (2026-03-14)

### Feat

- `--help-json` flag for structured CLI discovery (#43)

## 0.33.1 (2026-02-23)

### Fix

- issue with set_options_processor (#42)

## 0.33.0 (2026-02-16)

### Feat

- tui autoscroll (#41)

## 0.32.0 (2026-02-09)

### Feat

- overload add_command_group, deprecate add_sub_parser (#40)

## 0.31.0 (2026-02-08)

### Feat

- tui option value completion with ValuePicker widget and perf optimizations (#39)

## 0.30.0 (2026-02-06)

### Feat

- tui queue management, main+commands coexistence, fix split_cmd for single value flags (#38)

## 0.29.1 (2026-02-03)

### Fix

- tui fixes + hot reload (#35)

## 0.29.0 (2026-02-03)

### Feat

- adding negative flags (#37)

## 0.28.4 (2026-01-30)

### Fix

- clean deps (#34)

## 0.28.3 (2026-01-30)

### Fix

- adding support for a custom 'status-above' content (#33)

## 0.28.2 (2026-01-30)

### Fix

- adding kwargs to run for tui params (#32)

## 0.28.1 (2026-01-30)

### Fix

- passing css to tui run (#31)

## 0.28.0 (2026-01-30)

### Feat

- tui support (#25)

## 0.27.0 (2026-01-22)

### Feat

- secrets (#30)

## 0.26.0 (2026-01-22)

### Feat

- adding async choices support (#29)

## 0.25.2 (2026-01-14)

### Fix

- rich formatter nested (#28)

## 0.25.1 (2026-01-06)

### Fix

- regex display in help

## 0.25.0 (2026-01-06)

### Feat

- add regex choices support (#27)

## 0.24.0 (2026-01-03)

### Feat

- add raw formatter (#26)

## 0.23.0 (2025-12-28)

### Feat

- add closest match (#24)

## 0.22.1 (2025-12-19)

### Fix

- remove legacy scripts config

## 0.22.0 (2025-12-19)

### Feat

- improvements (#21)

## 0.21.0 (2025-11-09)

### Feat

- bumping min version (#20)

## 0.20.1 (2025-11-09)

### Fix

- properly cancel async tasks + adding support for python 3.14 (#19)

## 0.20.0 (2025-07-13)

### Fix

- program_name base path and supported python versions

## 0.19.0 (2025-07-13)

### Feat

- show module name instead of main (#18)
- show library name instead of __main__.py during module execution
- show library name instead of __main__.py during module execution

### Fix

- program_name base path and supported python versions

## 0.18.0 (2025-07-12)

### Feat

- global args improvement and documentation (#17)

## 0.17.0 (2025-07-11)

### Feat

- migrate to uv (#16)

## 0.16.2 (2025-04-17)

### Fix

- lock / ci (#15)
- bump rich

## 0.16.1 (2025-04-16)

### Fix

- conflicts on param names for multiple derive (#14)
- typing example
- typing example

## 0.16.0 (2025-03-26)

### Feat

- adding main command support (#13)

## 0.15.0 (2025-03-11)

### Feat

- adding support for callable choices (#10)

## 0.14.2 (2023-12-15)

## 0.14.1 (2023-12-15)

### Fix

- updating classifiers
- bump version

## 0.14.0 (2023-10-18)

### Feat

- adding CommandError to display a message in case of an exception

## 0.13.4 (2023-07-09)

## 0.13.3 (2023-07-09)

### Fix

- failed to pass json as string
- rich version

## 0.13.2 (2023-07-09)

### Fix

- test

## 0.13.1 (2022-12-21)

## 0.13.0 (2022-12-14)

### Fix

- missing typing-extensions library
- fix poetry lock

## 0.12.16 (2022-11-27)

### Feat

- adding support for LiteralString
- adding support for LiteralString

## 0.12.15 (2022-11-23)

### Fix

- fix deprecation warning no current event loop

## 0.12.14 (2022-10-19)

### Feat

- better exit code

### Fix

- command is now running on same loop as async derived arguments
- fix ci deployment
- fix ci deployment
- fix ci deployment
- fix ci deployment
- fix ci deployment
- fix ci deployment
- fix ci deployment
- fix ci deployment
- fix ci deployment
- fix ci deployment
- fix ci deployment
- bump version
- bump version
- bump version
- bump version
- bump version
- bump version
- removing loop

## 0.12.1 (2022-10-08)

### Feat

- adding 'choices' option

## 0.12.0 (2022-10-08)

## 0.11.1 (2022-09-27)

### Fix

- fix return type of Derived option

## 0.11.0 (2022-09-02)

### Feat

- adding support for dynamic derived functions

## 0.10.5 (2022-08-03)

## 0.10.4 (2022-08-02)

## 0.10.3 (2022-07-29)

## 0.10.2 (2022-07-27)

## 0.10.1 (2022-07-25)

### Fix

- issue when parsing optional field

## 0.10.0 (2022-06-06)

### Feat

- adding Password type

## 0.9.8 (2022-05-17)

### Fix

- fix positional argument with quotation mark

## 0.9.7 (2022-04-23)

### Fix

- fix event loop

## 0.9.6 (2022-04-23)

### Feat

- adding support for chained derived
- adding support for chained derived

## 0.9.5 (2022-04-19)

### Fix

- fixing typing issues with pyright

## 0.9.4 (2022-01-24)

### Fix

- derived option processor name

## 0.9.3 (2022-01-23)

## 0.9.2 (2022-01-20)

## 0.9.1 (2022-01-20)

## 0.9.0 (2022-01-19)

### Feat

- adding case sensitivity for Literal

## 0.8.2 (2022-01-19)

### Fix

- sub_cmd_run now called correcly

## 0.8.1 (2022-01-15)

 ## 0.28.0 (2026-01-30)

### Features & Improvements

  - add interactive TUI mode powered by [Textual](https://textual.textualize.io/) (#31)
    - enable via `Cli(tui=True)`, `PIOU_TUI=1` environment variable or `--tui`
    - command suggestions with inline completion
    - persistent command history
    - `TuiContext` for commands to interact with the TUI (notifications, widgets)
    - customizable styling via CSS
    - requires `piou[tui]` extra

> [!WARNING]
> The TUI module is in **beta**. APIs may change in future releases.

## 0.27.0 (2026-01-22)

### Features & Improvements

  - add `Secret` and `Password` types for masking sensitive values in help output (#30)
  - add `MaybePath` type that skips file existence checking (#30)

## 0.26.0 (2026-01-22)

### Features & Improvements

  - add async choices support for dynamic option values (#29)

## 0.25.2 (2026-01-21)

### Fix

  - fix rich formatter nested command groups display (#28)

## 0.25.1 (2026-01-20)

### Fix

  - fix regex pattern display in help output

## 0.25.0 (2026-01-19)

### Features & Improvements

  - add regex pattern support in choices via `Regex()` helper (#27)

## 0.24.0 (2026-01-03)

### Features & Improvements

  - add `Formatter` base class for plain text output (#26)
  - add `PIOU_FORMATTER` environment variable to switch formatters

## 0.23.0 (2025-12-28)

### Features & Improvements

  - add "Did you mean?" suggestions when a command is mistyped (#24)

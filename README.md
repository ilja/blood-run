# Blood Run

A vertical shooter written in Blood for macOS (Apple silicon).

## Requirements

- macOS on Apple silicon
- Blood `0.0.24`
- Xcode Command Line Tools (`xcode-select --install`)

## Build & Run

```sh
# Run directly
blood run --release

# Build standalone binary
blood build -o blood-run
./blood-run

# Run tests
blood test --release
```

## Notes

- Keep `assets/recordings.bin` next to the `blood-run` binary if you move it (optional; falls back to synthetic sounds without it).
- Settings and high scores are stored in `~/Library/Application Support/Blood Run/`.
- Sound credits are in `assets/CREDITS.md`.

## Controls

| Input | Action |
|---|---|
| Arrows / WASD | Move |
| Shift (hold) | Slow / precise movement |
| Space / Z (hold) | Fire |
| X / E | Blood nova |
| Tab | Settings |
| Esc / P | Pause |
| Cmd-F | Full screen |

Gamepads are also supported (stick/d-pad to move, A to fire, B for nova, shoulder button for slow movement).

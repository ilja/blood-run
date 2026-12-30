<p align="center">
  <img src="docs/logo.png" alt="Blood Run" width="768">
</p>

<p align="center">
  A vertical shooter written in pure Blood (<a href="https://blood-lang.org">blood-lang.org</a>). All art, music, and sound effects are generated in code.
</p>

<p align="center">
  <strong><a href="https://ilja.github.io/blood-run/">▶ Play in your browser (WebAssembly)</a></strong>
</p>

<p align="center">
  <img src="docs/screenshot.png" alt="Blood Run gameplay screenshot" width="768">
</p>

## Requirements (native macOS build)

- macOS on Apple silicon
- Blood `0.0.24`
- Xcode Command Line Tools (`xcode-select --install`)

## Build & Run

```sh
# Run directly
blood run --release

# Build standalone macOS binary
blood build -o blood-run
./blood-run

# Build WebAssembly bundle (web/blood-run.wasm)
./web/build.sh
python3 -m http.server 8080 --directory web

# Run tests
blood test --release
```

## Notes

- All art, music, and sound effects are generated in code — `blood-run` is a single standalone binary with no external asset files, and the web build is a single `.wasm` + `index.html`.
- On macOS, settings and high scores are stored in `~/Library/Application Support/Blood Run/`. In the browser, they are saved in `localStorage`.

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

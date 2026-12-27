"""Measures and draws the effects that `blood run --release bloodrun.sounds.main` wrote to out/sfx/.
Run: uv run -q --with numpy --with scipy --with pillow python tools/sounds.py [out/sfx] [sheet.png]"""
import glob, sys, numpy as np
from scipy.signal import stft
from PIL import Image, ImageDraw
NAMES = "SHOT BLOOD_SHOT FOE_SHOT FIREBALL TEAR HIT WET_HIT BOOM SPLAT CHEW ORB GROW HURT NOVA NO READY WARN ROAR SCREAM BEAT FALL STOMP LOCK BLAST".split()
d = sys.argv[1] if len(sys.argv) > 1 else "out/sfx"
sheet = sys.argv[2] if len(sys.argv) > 2 else "out/sfx.png"
W, H = 300, 190
im = Image.new("RGB", (W * 6, H * 4), (16, 16, 20)); dr = ImageDraw.Draw(im)
db = lambda x: 20 * np.log10(max(x, 1e-6))
print(f"{'clip':11s} {'sec':>5s} {'peak':>5s} {'rms':>6s} {'crest':>5s} {'attack':>6s} {'end':>5s} | {'<120':>5s} {'-500':>5s} {'-2k':>5s} {'-5k':>5s} {'-10k':>5s} {'>10k':>5s} | {'flat':>4s} {'width':>5s} {'takes':>5s} {'dc':>4s}")
for c, name in enumerate(NAMES):
    takes = [np.fromfile(f, "<i2").reshape(-1, 2) / 32000 for f in sorted(glob.glob(f"{d}/{100+c}_*.s16"))]
    x = takes[0]; m = x.mean(1); n = len(m)
    env = np.sqrt(np.convolve(m**2, np.ones(240) / 240, "same")); pk = np.abs(x).max()
    att = np.argmax(np.abs(m) > .5 * np.abs(m).max()) / 48
    end = db(np.abs(x[-960:-480]).max() / pk)
    F = np.abs(np.fft.rfft(m))**2; fr = np.fft.rfftfreq(n, 1 / 48000); tot = F.sum()
    band = [10 * np.log10(F[(fr >= a) & (fr < b)].sum() / tot + 1e-9) for a, b in ((0, 120), (120, 500), (500, 2000), (2000, 5000), (5000, 10000), (10000, 24000))]
    flat = (np.abs(x) > pk * .98).mean() * 100
    side = (x[:, 0] - x[:, 1]) / 2; width = db(side.std() / (m.std() + 1e-9))
    k = min(len(t) for t in takes); same = np.corrcoef(takes[0][:k].mean(1), takes[1][:k].mean(1))[0, 1] if len(takes) > 1 else 1
    print(f"{name:11s} {n/48000:5.2f} {pk:5.2f} {db(m.std()):6.1f} {db(pk/m.std()):5.1f} {att:5.1f}m {end:5.0f} | " + " ".join(f"{b:5.0f}" for b in band) + f" | {flat:4.1f} {width:5.0f} {same:5.2f} {m.mean():4.2f}")
    f, t, Z = stft(m, 48000, nperseg=1024, noverlap=896)
    S = 20 * np.log10(np.abs(Z) + 1e-7); S = np.clip((S - S.max() + 78) / 78, 0, 1)
    ys = np.geomspace(40, 20000, H - 34); rows = np.searchsorted(f, ys).clip(0, len(f) - 1)
    cols = np.linspace(0, S.shape[1] - 1, W - 8).astype(int); P = S[rows][:, cols][::-1]
    rgb = np.stack([P**.7 * 255, P**1.6 * 230, np.sin(P * 3.14) * 110 + P**4 * 140], -1).clip(0, 255).astype("u1")
    ox, oy = (c % 6) * W + 4, (c // 6) * H + 14
    im.paste(Image.fromarray(rgb), (ox, oy)); dr.text((ox, oy - 13), f"{name} {n/48000:.2f}s", fill=(230, 220, 210))
    w = np.abs(m[np.linspace(0, n - 1, W - 8).astype(int)]) / pk * 16
    for i, v in enumerate(env[np.linspace(0, n - 1, W - 8).astype(int)] / env.max() * 17): dr.line((ox + i, oy + H - 17, ox + i, oy + H - 17 - v), fill=(120, 200, 230))
im.save(sheet)

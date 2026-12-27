"""Mixes real recordings from assets/source into the sounds of the game: explosions, steel, flesh and feet.
Writes assets/recordings.bin: "BRR1", the number of groups, then clip, takes and frames for each group, then the
takes one after another as 48 kHz stereo 16-bit samples.
A firecracker played at a third of its speed is a very large explosion.
Run: uv run -q --with numpy --with scipy python tools/recordings.py"""
import glob, os, subprocess, numpy as np
from scipy.signal import butter, sosfilt
R = 48000; HERE = os.path.dirname(os.path.abspath(__file__)) + "/../assets/"
rng = np.random.default_rng(11)
def load(name):
    f = glob.glob(HERE + f"source/{name}.*")[0]
    x = np.frombuffer(subprocess.run(["ffmpeg", "-loglevel", "error", "-i", f, "-ar", str(R), "-ac", "2", "-f", "f32le", "-"], capture_output=True).stdout, "<f4").reshape(-1, 2).astype(float)
    m = np.abs(x).max(1); start = max(int(np.argmax(m > .2 * m.max())) - 40, 0)
    return x[start:] / m.max()
def speed(x, r):
    t = np.arange(0, len(x) - 2, r); i = t.astype(int); q = (t - i)[:, None]
    return x[i] * (1 - q) + x[i + 1] * q
def filt(x, kind, hz, order=2): return sosfilt(butter(order, hz, kind, fs=R, output="sos"), x, axis=0)
def env(x, w): return np.sqrt(np.convolve((x ** 2).mean(1), np.ones(w) / w, "same"))
def put(out, x, at, gain):
    a = int(at * R); n = min(len(x), len(out) - a)
    if n > 0: out[a:a + n] += x[:n] * gain
def two(name_l, name_r, r):
    # Different recordings left and right: width that no reverb gives
    l, q = speed(load(name_l), r), speed(load(name_r), r * 1.06); n = max(len(l), len(q)); o = np.zeros((n, 2))
    o[:len(l), 0] += l.mean(1); o[:len(l), 1] += .35 * l.mean(1); o[:len(q), 1] += q.mean(1); o[:len(q), 0] += .35 * q.mean(1); return o
def fade(x, s, tail):
    n = round(s * R); x = np.pad(x, ((0, max(n - len(x), 0)), (0, 0)))[:n].copy(); k = int(tail * R); x[-k:] *= (np.cos(np.linspace(0, np.pi, k)) * .5 + .5)[:, None]; return x
def master(x, drive, ceiling=.97):
    x = filt(x, "highpass", 24)
    # Parallel drive: the body thickens, the crack stays
    x = x / np.abs(x).max(); hot = np.tanh(x * drive * 1.8) * .5; x = x * .9 + hot * .22
    low = filt(x, "lowpass", 130, 2); x += (low.mean(1, keepdims=True) - low) * .85   # bass to the middle
    mid = x.mean(1, keepdims=True); x = mid + (x - mid) * .62
    x = x / np.abs(x).max(); return np.tanh(x * 1.1) / np.tanh(1.1) * ceiling
DEBRIS = ["metal_falling_01", "metal_falling_02", "metal_sheet_02", "metal_sheet_03", "wood_falling_01", "wood_falling_02", "wood_falling_03", "wood_breaking_01", "misc_10", "misc_12"]
def rain(out, at, span, count, gain):
    for _ in range(count):
        u = rng.random(); x = filt(speed(load(DEBRIS[rng.integers(len(DEBRIS))]), rng.uniform(.6, 1.15)), "highpass", 260); x = x[:int(.7 * R)]; x = x * np.linspace(1, 0, len(x))[:, None] ** 1.5
        p = rng.uniform(.25, .75); put(out, np.stack([x.mean(1) * (1 - p) * 1.6, x.mean(1) * p * 1.6], 1), at + span * u, gain * (1 - .7 * u) * rng.uniform(.4, 1))
def punch(x, floor, s):
    # Loudest at once, then quickly down to its floor: the difference is the blow
    t = np.arange(len(x)) / R; return x * (floor + (1 - floor) * np.exp(-t / s))[:, None]
def explosion(crack, slow_l, slow_r, body, s, big):
    o = np.zeros((round(s * R), 2)); k = .36 if big else .56
    c = load(crack); put(o, filt(c, "highpass", 200), 0, 1.5)                    # crack, as recorded
    put(o, filt(c, "highpass", 2800), 0, 1.6 if big else 1.2)                    # and its edge
    put(o, punch(filt(load("fw_03"), "highpass", 1800), .25, .1), .004, .55)     # burning air
    put(o, punch(two(slow_l, slow_r, k), .5, .16 if big else .1), .002, 1.7)                                  # the blast: slowed bangs
    put(o, speed(load(body), k * .62), .012, .62)                               # and under it one slower still
    c = speed(load("chunky"), .8 if big else 1.12); put(o, punch(c, .3 if big else .24, .17 if big else .09), .0, 1.15 if big else .85)      # a whole explosion
    sub = filt(speed(load("muffled"), 1.25 if big else 1.9), "lowpass", 105); put(o, punch(sub, .5, .3), .004, 1.5 if big else 1.05)
    f = speed(load("far"), .85 if big else 1.3); f *= np.minimum(np.arange(len(f)) / (.35 * R), 1)[:, None]; put(o, f, .1, .42 if big else .2)
    if big: put(o, filt(speed(load("cannon_02"), .5), "lowpass", 1600), rng.uniform(.34, .46), .3); put(o, filt(speed(load("fw_06"), .4), "lowpass", 900), rng.uniform(.8, 1.0), .2)
    rain(o, .28 if big else .16, 2.6 if big else 1.2, 16 if big else 6, .16 if big else .1)
    return master(fade(o, s, s * .4), 1.5 if big else 1.2)
SMALL_S, LARGE_S = 2.2, 4.6
small = [("bang_02", "bang_01", "bang_07", "cannon_04"), ("cannon_03", "bang_04", "bang_09", "cannon_01"), ("bang_04", "cannon_01", "fw_01", "bang_06"), ("cannon_05", "bang_06", "bang_02", "bang_10"), ("fw_01", "bang_09", "cannon_04", "cannon_02")]
large = [("cannon_01", "bang_06", "cannon_02", "bang_09"), ("bang_04", "cannon_02", "fw_03", "bang_06"), ("cannon_03", "bang_09", "bang_10", "cannon_01"), ("bang_02", "fw_06", "bang_06", "cannon_04"), ("fw_01", "cannon_04", "bang_01", "fw_03")]
allx = [explosion(*q, SMALL_S, False) for q in small] + [explosion(*q, LARGE_S, True) for q in large]
def loud(x): y = filt(x, "highpass", 60); return np.sort(env(y, 4800))[-int(.25 * R):].mean()
for grp in (range(5), range(5, 10)):
    ref = np.median([loud(allx[i]) for i in grp])
    for i in grp: allx[i] = np.clip(allx[i] * min(ref / loud(allx[i]), .97 / np.abs(allx[i]).max()), -1, 1)

# ---- everything that is not an explosion
def lay(s, *parts):
    """parts: (name, speed, at, gain, low cut, high cut)"""
    o = np.zeros((round(s * R), 2))
    for name, r, at, g, lo, hi in parts:
        x = speed(load(name), r); x = filt(x, "highpass", lo) if lo else x; x = filt(x, "lowpass", hi) if hi else x
        put(o, x / np.abs(x).max(), at, g)
    return o
def spread(x, by, amount):
    # The upper part a little later on one side than on the other
    m = x.mean(1); h = filt(m[:, None], "highpass", 700)[:, 0]; d = int(by * R / 1000); late = np.concatenate([np.zeros(d), h[:-d]])
    return np.stack([x[:, 0] + amount * late, x[:, 1] - amount * late], 1)
def seasoned(x, s, tail, drive=1.0, ceiling=.97):
    x = filt(fade(x, s, tail), "highpass", 28); x = x / np.abs(x).max(); n = 24
    x[:n] *= np.linspace(0, 1, n)[:, None]; return np.tanh(x * drive * 1.2) / np.tanh(drive * 1.2) * ceiling
def drops(o, names, frm, to, count, gain, r):
    for _ in range(count):
        u = rng.random(); x = speed(load(names[rng.integers(len(names))]), rng.uniform(*r)); x = x[:int(.35 * R)] * np.linspace(1, 0, min(len(x), int(.35 * R)))[:, None]; p = rng.uniform(.15, .85)
        m = x.mean(1); put(o, np.stack([m * (1 - p) * 1.5, m * p * 1.5], 1), frm + (to - frm) * u, gain * (1 - .6 * u) * rng.uniform(.5, 1))
# Steel struck by steel. The knock gives it weight; the top is softened, because it is heard hundreds of times
hits = []
for a, b, k, q in [("bfh1_metal_hit_04", "hammer_02", "bfh1_hit_08", .92), ("bfh1_metal_hit_02", "metal_hit_01", "bfh1_hit_06", 1.0), ("bfh1_metal_hit_05", "sfx100v2_metal_02", "bfh1_hit_08", .96), ("metal_hit_01", "bfh1_metal_hit_03", "sfx100v2_hit_02", .88), ("sfx100v2_metal_02", "metal_hit_04", "bfh1_hit_06", .8), ("bfh1_metal_hit_03", "hammer_04", "sfx100v2_hit_01", 1.05)]:
    hits.append(seasoned(spread(lay(.24, (a, q, 0, 1.0, 180, 8200), (b, q * .9, .001, .5, 700, 6500), (k, 1.1, 0, .7, 60, 900)), 7, .16), .24, .12, 1.3))
# A bullet going into meat
wets = []
for a, b, k, q in [("mud_05", "squish_05", "sfx100v2_hit_02", 1.0), ("mud_10", "squishsplat_impact", "bfh1_hit_07", 1.1), ("mud_24", "squish_02", "bfh1_hit_08", .95), ("mud_25", "goo_12", "sfx100v2_hit_01", 1.0), ("mud_12", "squish_03", "sfx100v2_hit_02", 1.1)]:
    wets.append(seasoned(spread(lay(.3, (a, q, 0, 1.0, 90, 7000), (b, 1.05, .008, .45, 300, 7000), (k, .9, 0, .8, 40, 420)), 9, .2), .3, .14, 1.3))
# A body bursts: a blow, bones, flesh, what is thrown, what drips
splats = []
for n, (blow, bone, flesh, slime, wash) in enumerate([("bfh1_hit_07", "bfh1_wood_breaking_03", "mud_04", "goo_10", "splash_04"), ("bfh1_hit_07", "bfh1_wood_breaking_04", "mud_03", "goo_10", "splash_14"), ("bfh1_hit_02", "bfh1_wood_breaking_01", "mud_17", "goo_04", "splash_13"), ("bfh1_hit_07", "bfh1_breaking_02", "mud_13", "goo_15", "splash_14"), ("sfx100v2_hit_01", "bfh1_wood_breaking_02", "mud_20", "goo_16", "splash_02")]):
    o = lay(1.15, (blow, .62, 0, 1.25, 0, 700), (bone, .8, .004, .5, 400, 9000), (flesh, .66, .003, 1.05, 70, 7500), (slime, .74, .03, .75, 90, 7000), (wash, .78, .055, .55, 160, 8500), (f"slimy_{n + 1}", .8, .012, .7, 0, 4000), (["squish_04", "squish_06", "squish_01_0", "squish_02", "squish_03"][n], .72, .09, .5, 200, 7000))
    o = punch(o, .6, .09)
    drops(o, ["splash_10", "splash_09", "goo_12", "mud_15", "mud_25", "squish_05"], .22, .95, 9, .24, (.7, 1.3))
    splats.append(seasoned(spread(o, 13, .25), 1.15, .5, 1.25))
# A foot of many tonnes: the ground gives, the leg rings, the street comes loose
stomps = []
for shock, plate, ring, q in [("cannon_02", "metal_slam_01", "sfx100v2_metal_hit_01", .5), ("bang_09", "metal_slam_01", "bfh1_metal_hit_03", .44), ("cannon_01", "metal_slam_01", "sfx100v2_metal_hit_01", .4), ("bang_10", "metal_slam_01", "bfh1_metal_hit_02", .47), ("cannon_04", "metal_slam_01", "bfh1_metal_hit_05", .42)]:
    o = lay(1.5, ("stomp_01", .62, 0, 1.1, 0, 220), ("bfh1_hit_02", .5, 0, 1.0, 0, 600), (shock, .36, .003, .8, 30, 700), (plate, q, 0, 1.5, 110, 5500), (ring, q + .12, .008, .95, 220, 5500), ("bfh1_rock_breaking_01", .6, .003, 1.15, 200, 8000))
    o = punch(o, .55, .16); drops(o, ["bfh1_rock_falling_01", "bfh1_rock_falling_02", "bfh1_rock_falling_03", "bfh1_rock_falling_08", "bfh1_rock_falling_09", "metal_sheet_02"], .09, .95, 13, .4, (.5, .9))
    stomps.append(seasoned(spread(o, 15, .2), 1.5, .7, 1.2))
# A boss: a tiger at half speed is an animal several times its size. A second, slower still, is the chest; a
# third answers beside it; and because the bosses are machines, a sheet of steel groans along underneath
roars = []
for a, chest, b, growl, steel, q in [("tiger_a1", "tiger_b2", "tiger_b3", "growl_8", "metal_sheet_01", .56), ("tiger_a4", "tiger_a6", "tiger_b1", "growl_1", "metal_sheet_02", .72), ("tiger_b1", "tiger_a1", "tiger_a5", "growl_10", "metal_sheet_03", .60), ("tiger_a6", "tiger_b4", "tiger_b6", "growl_8", "metal_sheet_04", .54), ("tiger_a2", "tiger_a4", "tiger_b2", "growl_1", "metal_sheet_01", .76)]:
    o = lay(3.4, (a, q, 0, 1.25, 50, 9000), (chest, q * .62, .02, .7, 28, 420), (a, q, 0, .9, 1100, 10000), (b, q * 1.3, .07, .65, 250, 10000), (growl, .42, .0, .8, 35, 1400), (steel, .3, .1, .16, 120, 2600), ("beast_roar_06", .5, .03, .4, 40, 2500))
    roars.append(seasoned(spread(o, 17, .22), 3.4, 1.3, 1.1))
# Prey: high, torn and short
screams = []
for a, b, under, q in [("beast_scream_01", "shriek_14", "tiger_b5", .92), ("beast_scream_02", "shriek_16", "tiger_b6", .95), ("shriek_15", "beast_die_01", "tiger_a8", .8), ("beast_human_07", "beast_scream_01", "tiger_b5", .86), ("growl_6", "beast_scream_02", "tiger_b6", 1.1)]:
    screams.append(seasoned(spread(lay(.95, (a, q, 0, 1.0, 180, 7000), (b, q * .9, .02, .5, 250, 6500), (under, 1.15, .0, .5, 100, 4000)), 11, .22), .95, .4, 1.6))
# A bite: teeth meet, bone gives, the wet part follows, and once more, smaller
chews = []
for jaw, bone, flesh, wet, eat in [("bfh1_hit_07", "bfh1_wood_breaking_03", "mud_08", "squish_02", "beast_eat_01"), ("sfx100v2_hit_01", "bfh1_wood_breaking_04", "mud_13", "squish_06", "beast_eat_02"), ("bfh1_hit_08", "bfh1_breaking_02", "mud_12", "goo_15", "beast_eat_04"), ("sfx100v2_hit_02", "bfh1_wood_breaking_02", "mud_20", "squish_03", "beast_eat_01"), ("bfh1_hit_07", "bfh1_wood_breaking_01", "mud_04", "goo_16", "beast_eat_02")]:
    o = lay(.62, (jaw, .8, 0, 1.0, 35, 900), (bone, .72, .002, .8, 250, 8000), (flesh, .8, .012, .85, 80, 6500), (wet, .85, .05, .6, 150, 6500), (eat, .8, .03, .4, 100, 7000), (bone, .9, .19, .3, 400, 7000), (flesh, .95, .2, .38, 100, 5500))
    chews.append(seasoned(spread(o, 9, .22), .62, .28, 1.3))
# Clip numbers as in sfx.blood. Each group is made as loud as the synthetic clip it replaces, which the game was balanced with
GROUPS = [(7, allx[:5], None), (23, allx[5:], None), (5, hits, .22), (6, wets, .30), (8, splats, .36), (21, stomps, .42), (17, roars, .40), (18, screams, .24), (9, chews, .37)]
def level(x, w=2400): return np.sort(env(filt(x, "highpass", 40), 960))[-w:].mean()
out = [np.array([0x31525242, len(GROUPS)], "<u4").tobytes()]; body = []
for clip, takes, want in GROUPS:
    if want: takes = [np.clip(np.tanh(x * want / level(x)), -.97, .97) for x in takes]
    out.append(np.array([clip, len(takes), len(takes[0])], "<u4").tobytes()); body += [(x * 32000).astype("<i2").tobytes() for x in takes]
open(HERE + "recordings.bin", "wb").write(b"".join(out + body))
names = {7: "boom", 23: "blast", 5: "hit", 6: "wet hit", 8: "splat", 21: "stomp", 17: "roar", 18: "scream", 9: "chew"}
for clip, takes, want in GROUPS:
    for i, x in enumerate(takes):
        if want: x = np.tanh(x * want / level(x))
        e = 20 * np.log10(env(x, 480) + 1e-6); e -= e.max(); F = np.abs(np.fft.rfft(x.mean(1))) ** 2; fr = np.fft.rfftfreq(len(x), 1 / R)
        b = [10 * np.log10(F[(fr >= a) & (fr < z)].sum() / F.sum() + 1e-9) for a, z in ((0, 120), (120, 500), (500, 2000), (2000, 6000), (6000, 24000))]
        print(f"{names[clip]:8s}{i} peak {np.abs(x).max():.2f} crest {20*np.log10(np.abs(x).max()/x.std()):4.1f} loud {level(x):.3f} bands", *(f"{v:4.0f}" for v in b), "| dB at 30 60 120 250 500 1000 ms:", *(f"{e[int(t*48)]:4.0f}" if t * 48 < len(e) else "  --" for t in (30, 60, 120, 250, 500, 1000)), f"| width {20*np.log10((x[:,0]-x[:,1]).std()/(x.sum(1)).std()):.0f}")

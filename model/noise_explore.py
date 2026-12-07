"""Phase 3 exploration: how should the chip estimate each electrode's noise level σ?

Run inside the container:  make noise
Prints a comparison and writes docs/img/noise_est.png.

The spike threshold will be -k·σ (k ≈ 4), so σ must be right, and it must not be fooled by
the spikes themselves. Compared here, on the bandpass output (counts, 1 count = 0.195 µV):
  - std(y):                 the textbook σ. Spikes inflate it.
  - median(|y|) / 0.6745:   robust σ (Quiroga et al. 2004). Exact, but needs a big window.
  - tracker:                est += δ if |y| > est else est -= δ. Settles at median(|y|).
                            One register + one comparator. δ = 2^-F counts (F fraction bits).
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import signal

from bandpass_fixed import LSB_UV, BandpassFixed
from design_bandpass import FS, sos

SECONDS = 4.0
JUMP_AT = 2.0          # s: the electrode's noise doubles here (e.g. it shifted, or a pump turned on)
SPIKE_RATE = 60        # spikes per second: a busy electrode, so spikes really do pull on std
FRACTION_BITS = [0, 4, 8, 12]
MEDIAN_TO_SIGMA = 0.6745   # for Gaussian noise, median(|noise|) = 0.6745 σ


def make_signal(seed=3):
    """Raw recording with known parts, so the true post-filter noise σ is known exactly."""
    rng = np.random.default_rng(seed)
    n = int(SECONDS * FS)
    t = np.arange(n) / FS
    hiss_uv = np.where(t < JUMP_AT, 10.0, 20.0) * rng.standard_normal(n)
    hum_uv = 120 * np.sin(2 * np.pi * 10 * t) + 80 * np.sin(2 * np.pi * 80 * t)
    st = np.arange(int(0.0015 * FS)) / FS
    template = (-100 * np.exp(-((st - 0.0003) / 0.0001) ** 2)
                + 35 * np.exp(-((st - 0.0007) / 0.0002) ** 2))
    spikes_uv = np.zeros(n)
    idx = np.sort(rng.choice(np.arange(n - len(st)), size=int(SPIKE_RATE * SECONDS), replace=False))
    for i in idx:
        spikes_uv[i:i + len(st)] += template * rng.uniform(0.8, 1.5)
    return t, hum_uv + hiss_uv, hum_uv + hiss_uv + spikes_uv


def tracker(y, frac_bits):
    """Integer median tracker. est is stored with frac_bits fraction bits (est_reg / 2^F counts)."""
    est = 0
    out = np.empty(len(y))
    for i, v in enumerate(np.abs(y)):
        if (v << frac_bits) > est:
            est += 1                       # δ = one LSB of the register = 2^-F counts
        elif est > 0:
            est -= 1
        out[i] = est
    return out / (1 << frac_bits)          # back to counts


def settle_time(est, target, start, tol=0.1):
    """Seconds after `start` until est first gets within ±tol of target (inf if never).
    How much it wobbles afterwards is measured separately (jitter)."""
    ok = np.nonzero(np.abs(est[start:] - target) <= tol * target)[0]
    return ok[0] / FS if len(ok) else np.inf


def main():
    t, background_uv, raw_uv = make_signal()
    x = np.round(raw_uv / LSB_UV).astype(int)
    y = np.array(BandpassFixed(sos, 16, 24).run(x))          # what the RTL bandpass outputs
    # "True σ" = everything in y except the spikes: filtered hiss AND the hum the filter didn't
    # fully remove. That's the background a spike has to stand out from.
    bg = signal.sosfilt(sos, background_uv / LSB_UV)
    j = int(JUMP_AT * FS)
    sig1, sig2 = bg[j // 2:j].std(), bg[j + j // 2:].std()

    print(f"Background σ after the bandpass (no spikes): {sig1:.1f} counts ({sig1 * LSB_UV:.2f} µV), "
          f"{sig2:.1f} counts after the jump at {JUMP_AT:.0f} s")
    print("  (10 µV of raw hiss becomes ~4.4 µV: the filter keeps only 300-3000 Hz of 0-15000 Hz;"
          " the rest is leftover 80 Hz hum)\n")

    seg = slice(j // 2, j)                                     # steady stretch before the jump
    print(f"Estimating σ over 1 s of steady signal with {SPIKE_RATE} spikes/s (true σ = {sig1:.1f}):")
    print(f"  std(y)               = {y[seg].std():5.1f}  ({y[seg].std() / sig1 - 1:+.0%})  <- spikes inflate it")
    med = np.median(np.abs(y[seg])) / MEDIAN_TO_SIGMA
    print(f"  median(|y|)/0.6745   = {med:5.1f}  ({med / sig1 - 1:+.0%})")

    print("\nTracker, δ = 2^-F counts per sample. (σ estimate = est / 0.6745)")
    print("  F   δ (counts)   settle from 0   re-settle after jump   error vs true σ   jitter")
    ests = {}
    for f in FRACTION_BITS:
        e = tracker(y, f) / MEDIAN_TO_SIGMA
        ests[f] = e
        # settling is judged against where the estimate itself ends up (its steady level);
        # how far that level is from the truth is reported separately as the error
        level1 = e[j - int(0.5 * FS):j].mean()
        level2 = e[-int(0.5 * FS):].mean()
        s0 = settle_time(e[:j], level1, 0)
        s1 = settle_time(e, level2, j)
        steady = e[j - int(0.5 * FS):j]
        if np.isfinite(s0) and s0 < JUMP_AT - 0.5:
            print(f"  {f:2d}  {1 / (1 << f):10.5f}   {s0 * 1e3:9.0f} ms   {s1 * 1e3:15.0f} ms   "
                  f"{level1 / sig1 - 1:+13.0%}   {steady.std() / sig1:6.1%}")
        else:
            print(f"  {f:2d}  {1 / (1 << f):10.5f}   (too slow: not settled within {JUMP_AT:.0f} s)")

    plot(t, y, sig1, sig2, ests, j)


def plot(t, y, sig1, sig2, ests, j):
    true = np.where(np.arange(len(t)) < j, sig1, sig2)
    fig, ax = plt.subplots(3, 1, figsize=(10, 11), constrained_layout=True)

    ax[0].plot(t, y * LSB_UV, lw=0.3, color="gray", label="bandpass output")
    ax[0].plot(t, -4 * true * LSB_UV, color="red", lw=1, label="−4σ (a typical spike threshold)")
    ax[0].set(xlabel="time (s)", ylabel="µV",
              title=f"(a) Filtered signal: noise doubles at {JUMP_AT:.0f} s, spikes poke below")
    ax[0].legend(loc="lower left", fontsize=8)

    for f, e in ests.items():
        ax[1].plot(t, e, lw=0.8, label=f"tracker F={f} (δ = 1/{1 << f} count)")
    ax[1].plot(t, true, "k--", lw=1.2, label="true σ")
    ax[1].set(xlabel="time (s)", ylabel="σ estimate (counts)", ylim=(0, 2.2 * sig2),
              title="(b) Tracker estimates: small δ = smooth but slow, large δ = fast but jumpy")
    ax[1].legend(loc="upper left", fontsize=8, ncol=2)

    z = slice(j - int(0.05 * FS), j + int(0.25 * FS))
    for f, e in ests.items():
        ax[2].plot(t[z] * 1e3, e[z], lw=0.8, label=f"F={f}")
    ax[2].plot(t[z] * 1e3, true[z], "k--", lw=1.2, label="true σ")
    ax[2].set(xlabel="time (ms)", ylabel="σ estimate (counts)",
              title="(c) Zoom on the jump: how fast each one follows")
    ax[2].legend(loc="upper left", fontsize=8, ncol=5)

    out = os.path.join(os.path.dirname(__file__), "..", "docs", "img", "noise_est.png")
    fig.savefig(out, dpi=110)
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()

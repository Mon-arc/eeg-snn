"""Design the spike bandpass filter (floating point) and plot what it does.

Run inside the container:  make bandpass
Writes docs/img/bandpass.png and prints the biquad coefficients.
"""
import os

import matplotlib
matplotlib.use("Agg")                      # write PNGs, no display needed
import matplotlib.pyplot as plt
import numpy as np
from scipy import signal

FS = 30_000          # samples per second (typical for intracortical recording)
BAND = (300, 3000)   # Hz: keep this range, where spikes live
ORDER = 2            # Butterworth order per edge -> 2 biquads total

# --- 1. Design -------------------------------------------------------------
# 'sos' = second-order sections: one row per biquad, [b0 b1 b2 a0 a1 a2].
sos = signal.butter(ORDER, BAND, btype="bandpass", fs=FS, output="sos")


def print_coefficients(sos):
    print(f"Butterworth bandpass {BAND[0]}-{BAND[1]} Hz, fs={FS} Hz, {len(sos)} biquads")
    print("biquad      b0          b1          b2          a1          a2")
    for i, (b0, b1, b2, a0, a1, a2) in enumerate(sos):
        assert a0 == 1.0
        print(f"  {i}   {b0:+.6f}   {b1:+.6f}   {b2:+.6f}   {a1:+.6f}   {a2:+.6f}")
    print(f"largest |coefficient|: {np.abs(sos[:, [0, 1, 2, 4, 5]]).max():.4f}")


# --- 2. A fake recording with known contents --------------------------------
def make_test_signal(seconds=0.5, seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * FS)) / FS
    hum = 120 * np.sin(2 * np.pi * 10 * t) + 80 * np.sin(2 * np.pi * 80 * t)   # µV, slow
    hiss = 10 * rng.standard_normal(len(t))                                    # µV, broadband

    # A spike: sharp negative dip, then a smaller slower positive rebound (~1 ms total).
    st = np.arange(int(0.0015 * FS)) / FS
    template = (-100 * np.exp(-((st - 0.0003) / 0.0001) ** 2)
                + 35 * np.exp(-((st - 0.0007) / 0.0002) ** 2))
    spikes = np.zeros(len(t))
    spike_idx = np.sort(rng.choice(np.arange(100, len(t) - len(st)), size=10, replace=False))
    for i in spike_idx:
        spikes[i:i + len(st)] += template
    return t, hum + spikes + hiss, spike_idx


# --- 3. Plots ---------------------------------------------------------------
def plot(sos, out_path):
    t, x, spike_idx = make_test_signal()
    y = signal.sosfilt(sos, x)               # causal: what hardware does (past samples only)

    fig, ax = plt.subplots(3, 1, figsize=(10, 10), constrained_layout=True)

    # (a) frequency response: how much each frequency is kept
    f, h = signal.sosfreqz(sos, worN=8192, fs=FS)
    ax[0].semilogx(f[1:], 20 * np.log10(np.abs(h[1:]) + 1e-12))
    for edge in BAND:
        ax[0].axvline(edge, color="gray", ls="--", lw=0.8)
    ax[0].axhline(-3, color="gray", ls=":", lw=0.8)
    _, h_hum = signal.sosfreqz(sos, worN=[10, 80], fs=FS)
    for freq, hh in zip([10, 80], h_hum):
        g = 20 * np.log10(abs(hh))
        ax[0].plot(freq, g, "o", color="red", ms=4)
        ax[0].annotate(f"hum {freq} Hz: {g:.0f} dB", (freq, g), xytext=(6, -12),
                       textcoords="offset points", fontsize=8)
    ax[0].set(xlim=(5, FS / 2), ylim=(-80, 5), xlabel="frequency (Hz)", ylabel="gain (dB)",
              title="(a) Frequency response: 0 dB = kept, -40 dB = shrunk 100x")
    ax[0].grid(True, which="both", alpha=0.3)

    # (b) before / after, whole recording
    ax[1].plot(t * 1e3, x, lw=0.6, label="raw (hum + spikes + hiss)")
    ax[1].plot(t * 1e3, y, lw=0.6, label="filtered")
    ax[1].plot(spike_idx / FS * 1e3, np.full(len(spike_idx), -250), "v", color="red",
               ms=5, label="true spike times")
    ax[1].set(xlabel="time (ms)", ylabel="µV", title="(b) Before and after: the hum is removed")
    ax[1].legend(loc="upper right", fontsize=8)

    # (c) zoom on one spike
    i0 = spike_idx[3]
    sl = slice(i0 - 60, i0 + 150)
    ax[2].plot(t[sl] * 1e3, x[sl] - x[sl].mean(), lw=1, label="raw (offset removed)")
    ax[2].plot(t[sl] * 1e3, y[sl], lw=1, label="filtered")
    ax[2].axvline(t[i0] * 1e3, color="red", lw=0.8, ls="--", label="true spike start")
    ax[2].set(xlabel="time (ms)", ylabel="µV", title="(c) One spike up close")
    ax[2].legend(loc="upper right", fontsize=8)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    fig.savefig(out_path, dpi=110)
    print(f"wrote {out_path}")


if __name__ == "__main__":
    print_coefficients(sos)
    plot(sos, os.path.join(os.path.dirname(__file__), "..", "docs", "img", "bandpass.png"))

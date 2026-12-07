"""Plot what the RTL bandpass did to the fake recording (data from `make demo-bandpass`).

Writes docs/img/bandpass_rtl.png:
  (a) whole recording: raw input vs the RTL's output
  (b) one spike up close: raw vs ideal (floating point) vs RTL
  (c) RTL minus ideal: the cost of doing it in integers, next to the recording's own hiss
  (d) spectrum before and after: which frequencies survived
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import signal

from design_bandpass import BAND, sos

HERE = os.path.dirname(__file__)
d = np.load(os.path.join(HERE, "..", "sim", "bandpass_demo.npz"))
fs, lsb = float(d["fs"]), float(d["lsb_uv"])
x_uv = d["x"] * lsb                                   # what the ADC delivered, in µV
y_rtl = d["y_rtl"] * lsb                              # what your hardware produced
y_ideal = signal.sosfilt(sos, d["x"].astype(float)) * lsb   # same filter, exact decimal math
spikes = d["spike_idx"]
t_ms = np.arange(len(x_uv)) / fs * 1e3
err = y_rtl - y_ideal

fig, ax = plt.subplots(4, 1, figsize=(10, 13), constrained_layout=True)

ax[0].plot(t_ms, x_uv, lw=0.6, label="raw input (hum + spikes + hiss)")
ax[0].plot(t_ms, y_rtl, lw=0.6, label=f"RTL output ({int(d['state_bits'])}-bit state)")
ax[0].plot(spikes / fs * 1e3, np.full(len(spikes), -260), "v", color="red", ms=5,
           label="true spike times")
ax[0].set(xlabel="time (ms)", ylabel="µV",
          title="(a) Your bandpass.v on the fake recording: hum removed, spikes kept")
ax[0].legend(loc="upper right", fontsize=8)

i0 = spikes[3]
sl = slice(i0 - 60, i0 + 150)
ax[1].plot(t_ms[sl], x_uv[sl] - x_uv[sl].mean(), lw=1, color="gray", label="raw (offset removed)")
ax[1].plot(t_ms[sl], y_ideal[sl], lw=3, alpha=0.5, label="ideal filter (floating point)")
ax[1].plot(t_ms[sl], y_rtl[sl], lw=1, ls="--", color="black", label="RTL (integers)")
ax[1].axvline(t_ms[i0], color="red", lw=0.8, ls="--", label="true spike start")
ax[1].set(xlabel="time (ms)", ylabel="µV",
          title="(b) One spike up close: RTL sits on top of the ideal filter")
ax[1].legend(loc="upper right", fontsize=8)

ax[2].plot(t_ms, err, lw=0.5)
ax[2].axhline(10, color="red", ls=":", lw=0.8)
ax[2].axhline(-10, color="red", ls=":", lw=0.8, label="±10 µV: the recording's own hiss (RMS)")
ax[2].set(xlabel="time (ms)", ylabel="µV", ylim=(-12, 12),
          title=f"(c) RTL minus ideal: RMS {np.sqrt(np.mean(err ** 2)):.3f} µV, "
                f"max {np.abs(err).max():.2f} µV (one ADC step is {lsb} µV)")
ax[2].legend(loc="upper right", fontsize=8)

for sig, name in [(x_uv, "raw input"), (y_rtl, "RTL output")]:
    f, p = signal.welch(sig, fs=fs, nperseg=4096)
    ax[3].semilogx(f[1:], 10 * np.log10(p[1:]), lw=1, label=name)
for edge in BAND:
    ax[3].axvline(edge, color="gray", ls="--", lw=0.8)
_, h_hum = signal.sosfreqz(sos, worN=[10, 80], fs=fs)
g10, g80 = 20 * np.log10(np.abs(h_hum))
ax[3].set(xlim=(5, fs / 2), xlabel="frequency (Hz)", ylabel="power (dB µV²/Hz)",
          title=f"(d) Spectrum: hum cut {-g10:.0f} dB at 10 Hz and {-g80:.0f} dB at 80 Hz, "
                f"300-3000 Hz kept, hiss above 3 kHz cut")
ax[3].grid(True, which="both", alpha=0.3)
ax[3].legend(fontsize=8)

out = os.path.join(HERE, "..", "docs", "img", "bandpass_rtl.png")
fig.savefig(out, dpi=110)
print(f"RTL vs ideal: error RMS {np.sqrt(np.mean(err ** 2)):.3f} µV, max {np.abs(err).max():.3f} µV")
print(f"wrote {out}")

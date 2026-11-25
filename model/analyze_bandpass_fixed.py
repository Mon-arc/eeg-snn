"""How much accuracy does the integer filter lose, and how wide must the feedback be?

Run inside the container:  make fixed
Prints the measurements and writes docs/img/bandpass_fixed.png.
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import signal

from bandpass_fixed import LSB_UV, Q, BandpassFixed, quantize_coeffs
from design_bandpass import BAND, FS, make_test_signal, sos

STATE_WIDTHS = [16, 20, 24, 32]


def quantized_sos_as_float(sos):
    """The integer coefficients converted back to decimals: isolates coefficient rounding."""
    q = np.array(quantize_coeffs(sos), dtype=float) / (1 << Q)
    return np.column_stack([q[:, 0:3], np.ones(len(q)), q[:, 3:5]])


def worst_case_gain(sos_rows, n=20000):
    """Sum of |impulse response|: the largest possible output for a full-scale input."""
    imp = np.zeros(n)
    imp[0] = 1.0
    return np.abs(signal.sosfilt(sos_rows, imp)).sum()


def main():
    # --- 1. coefficients ---------------------------------------------------
    print("1) Coefficients in Q2.14 (integer = round(value * 16384))")
    for i, (row, ints) in enumerate(zip(sos, quantize_coeffs(sos))):
        vals = [row[0], row[1], row[2], row[4], row[5]]
        print(f"   biquad {i}: " + "  ".join(f"{v:+.6f}->{c:+d}" for v, c in zip(vals, ints)))

    # --- 2. coefficient rounding alone (decimal arithmetic, rounded coefficients) ---
    sos_q = quantized_sos_as_float(sos)
    f = np.array([10, 80, 300, 1000, 3000, 10000])
    _, h_ideal = signal.sosfreqz(sos, worN=f, fs=FS)
    _, h_q = signal.sosfreqz(sos_q, worN=f, fs=FS)
    print("\n2) Effect of rounding the coefficients only (gain in dB)")
    print("   freq     ideal   rounded   difference")
    for fi, hi, hq in zip(f, h_ideal, h_q):
        gi, gq = 20 * np.log10(abs(hi)), 20 * np.log10(abs(hq))
        print(f"   {fi:6d} {gi:8.2f} {gq:9.2f} {gq - gi:+10.3f}")

    # --- 3. can anything overflow? -------------------------------------------
    g0 = worst_case_gain(sos[:1])
    g01 = worst_case_gain(sos)
    print("\n3) Worst-case gain (sum of |impulse response|)")
    print(f"   after biquad 0: {g0:.2f}x   after both: {g01:.2f}x")
    print(f"   -> any input below {32767 / max(g0, g01):.0f} counts "
          f"({32767 / max(g0, g01) * LSB_UV / 1000:.1f} mV) can never overflow 16 bits")

    # --- 4. rounding noise vs feedback width ---------------------------------
    t, x_uv, _ = make_test_signal(seconds=1.0, seed=1)
    x = np.round(x_uv / LSB_UV).astype(int)            # what the ADC delivers
    y_ref = signal.sosfilt(sos, x.astype(float))        # ideal: decimal math, exact coefficients
    y_ref_q = signal.sosfilt(sos_q, x.astype(float))    # decimal math, rounded coefficients

    print(f"\n4) Error vs the ideal filter, 1 s test signal "
          f"(input peak {np.abs(x).max()} counts = {np.abs(x).max() * LSB_UV:.0f} uV)")
    print("   For scale: the hiss in the recording itself is 10 uV RMS, spikes are ~100 uV.")
    print("   state bits   acc bits   error RMS (uV)   error max (uV)   saturations")
    print(f"   {'coef only':>10}   {'-':>8}   {np.std(y_ref_q - y_ref) * LSB_UV:14.3f}   "
          f"{np.abs(y_ref_q - y_ref).max() * LSB_UV:14.3f}   {'-':>11}")
    errors = {}
    for sb in STATE_WIDTHS:
        bp = BandpassFixed(sos, io_bits=16, state_bits=sb)
        y = np.array(bp.run(x))
        err = (y - y_ref) * LSB_UV
        errors[sb] = err
        print(f"   {sb:10d}   {bp.sections[0].acc_bits():8d}   {np.sqrt(np.mean(err ** 2)):14.3f}   "
              f"{np.abs(err).max():14.3f}   {bp.sat_events:11d}")

    # --- 5. limit cycles: does the output settle to 0 when the input stops? --
    print("\n5) After the input stops (1000 samples of zeros), does the output reach 0?")
    tails = {}
    for sb in STATE_WIDTHS:
        bp = BandpassFixed(sos, io_bits=16, state_bits=sb)
        bp.run(x[:3000])
        tail = np.array(bp.run(np.zeros(1000, dtype=int)))
        tails[sb] = tail
        last = tail[-200:]
        if not last.any():
            status = "settles to 0"
        elif len(set(last.tolist())) == 1:
            status = f"stuck at a constant {last[0]:+d} counts ({last[0] * LSB_UV:+.1f} uV): deadband"
        else:
            status = f"limit cycle, oscillating +-{np.abs(last).max()} counts"
        print(f"   state {sb:2d} bits: {status}")

    plot(sos, sos_q, t, errors, tails)


def plot(sos, sos_q, t, errors, tails):
    fig, ax = plt.subplots(3, 1, figsize=(10, 10), constrained_layout=True)

    f, h = signal.sosfreqz(sos, worN=8192, fs=FS)
    _, hq = signal.sosfreqz(sos_q, worN=8192, fs=FS)
    ax[0].semilogx(f[1:], 20 * np.log10(np.abs(h[1:])), lw=2.5, label="ideal coefficients")
    ax[0].semilogx(f[1:], 20 * np.log10(np.abs(hq[1:])), "--", lw=1.2, label="Q2.14 coefficients")
    for edge in BAND:
        ax[0].axvline(edge, color="gray", ls="--", lw=0.8)
    ax[0].set(xlim=(5, FS / 2), ylim=(-80, 5), xlabel="frequency (Hz)", ylabel="gain (dB)",
              title="(a) Rounding the coefficients: the two curves overlap")
    ax[0].grid(True, which="both", alpha=0.3)
    ax[0].legend(fontsize=8)

    n = int(0.05 * FS)
    for sb in STATE_WIDTHS:
        ax[1].plot(t[:n] * 1e3, errors[sb][:n], lw=0.8, label=f"{sb}-bit feedback")
    ax[1].set(xlabel="time (ms)", ylabel="error (µV)",
              title="(b) Integer filter minus ideal filter (first 50 ms). Hiss in the signal is 10 µV RMS")
    ax[1].legend(fontsize=8, ncol=4)

    for sb in STATE_WIDTHS:
        ax[2].plot(tails[sb], lw=0.8, label=f"{sb}-bit feedback")
    ax[2].set(xlabel="samples after input stops", ylabel="output (counts)",
              title="(c) Input set to zero: the output should decay to exactly 0")
    ax[2].legend(fontsize=8, ncol=4)

    out = os.path.join(os.path.dirname(__file__), "..", "docs", "img", "bandpass_fixed.png")
    fig.savefig(out, dpi=110)
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()

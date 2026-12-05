"""Envelope ("poosh") of the peak response of a force / load table.

For a load table ``(t_i, p_i)`` the response of one oscillator (period ``T``,
damping ``zeta``) is a whole history ``u(t)``.  The envelope plot keeps only
its **peak** and draws that single number against the period, one curve per
damping ratio.  Doing this for every period gives three envelopes: peak
displacement ``Sd``, peak velocity ``Sv`` and peak acceleration ``Sa``.

Equation solved (``q = p / m``, independent of the mass once ``omega`` is set)::

    u'' + 2 zeta omega u' + omega^2 u = q(t)        (q linear between points)

The load is piecewise linear, so the solution is exact (Nigam-Jennings) and the
internal sub-stepping only decides where the peak is searched.  A table of
*ground acceleration* gives the same peaks (the sign of the load does not
change ``max |.|``): enter it with ``mass = 1``.

Definitions:  ``Sd = max|u|``, ``Sv = max|u'|`` (relative velocity) and
``Sa = max|2 zeta omega u' + omega^2 u| = max|q - u''|`` (this is the absolute
acceleration for a ground-acceleration table).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np

from .engine import exact_spectrum_multi

__all__ = ["EnvelopeResult", "prepare_table", "envelope_spectra"]


def prepare_table(
    time: Sequence[float], load: Sequence[float]
) -> tuple[np.ndarray, np.ndarray, float, str]:
    """Validate a ``(t, p)`` table; return ``(t, p, dt, note)``.

    * times strictly increasing and equally spaced (the envelope solver needs a
      constant step; the step of the professor's table is such a step);
    * a table that starts at ``t0 > 0`` gets the point ``(0, 0)`` in front of it,
      i.e. the load is zero up to one step before ``t0`` and ramps to the first
      value over that last step.  Every method of the app then starts at
      ``t = 0`` from rest and they stay comparable.  ``note`` says so (empty
      if nothing was added).
    """
    t = np.asarray(time, dtype=float).ravel()
    p = np.asarray(load, dtype=float).ravel()
    if t.size != p.size:
        raise ValueError("زمان و نیرو باید هم‌اندازه باشند.")
    if t.size < 2:
        raise ValueError("جدول باید حداقل دو نقطه داشته باشد.")
    if not np.all(np.isfinite(t)) or not np.all(np.isfinite(p)):
        raise ValueError("جدول فقط باید عدد معتبر داشته باشد.")
    steps = np.diff(t)
    if not np.all(steps > 0):
        raise ValueError("زمان‌های جدول باید اکیداً صعودی باشند.")
    if t[0] < 0:
        raise ValueError("زمان نمی‌تواند منفی باشد.")
    dt = float(steps[0])
    if not np.allclose(steps, dt, rtol=1e-6, atol=1e-12):
        raise ValueError("گام زمانی جدول باید ثابت باشد (مثلاً هر ۰٫۰۲ ثانیه).")

    note = ""
    if t[0] > 1e-12:
        lead = int(round(t[0] / dt))
        if lead < 1 or abs(lead * dt - t[0]) > 1e-6 * dt:
            raise ValueError(
                "زمان اولین نقطه باید مضرب صحیحی از گام زمانی جدول باشد "
                "(یا جدول را از t = 0 شروع کنید)."
            )
        t = np.concatenate([np.arange(lead) * dt, t])
        p = np.concatenate([np.zeros(lead), p])
        note = (
            "جدول از t = 0 شروع نمی‌شد؛ نیروی صفر تا یک گام پیش از اولین نقطه "
            "اضافه شد (نیرو از آن‌جا تا اولین مقدار جدول خطی بالا می‌رود) "
            "تا همه‌چیز از حالت سکون در t = 0 شروع شود."
        )
    return t, p, dt, note


@dataclass
class EnvelopeResult:
    periods: np.ndarray      # s, ascending
    dampings: np.ndarray     # ratios (0.05 = 5 %)
    sd: np.ndarray           # (n_periods, n_dampings)  peak |u|
    sv: np.ndarray           # peak |u'|
    sa: np.ndarray           # peak |2 zeta w u' + w^2 u|
    dt: float

    def curve(self, kind: str, damping_index: int) -> np.ndarray:
        return {"disp": self.sd, "vel": self.sv, "acc": self.sa}[kind][:, damping_index]


def envelope_spectra(
    time: Sequence[float],
    load: Sequence[float],
    mass: float,
    dampings: Sequence[float],
    periods: Sequence[float],
    tail: float = 0.0,
) -> EnvelopeResult:
    """Peak displacement / velocity / acceleration against period.

    By default the peak is searched inside the table only (``tail=0``): the
    table says nothing about the load after its last row, so nothing is
    invented.  ``tail`` > 0 appends that many seconds of zero load so the free
    vibration after the record is included.  Use it for a record that ends near
    zero (an earthquake record).  If the last load is not zero it is brought
    to zero linearly over one table step, which adds an impulse of
    ``p_last * dt / 2`` that the table does not contain.
    """
    if not (mass > 0):
        raise ValueError("جرم باید مثبت باشد.")
    z = np.asarray(dampings, dtype=float).ravel()
    if z.size == 0 or np.any(z < 0) or np.any(z >= 1):
        raise ValueError("نسبت‌های میرایی باید در بازهٔ ۰ تا ۱۰۰ درصد باشند.")
    per = np.asarray(periods, dtype=float).ravel()
    if per.size == 0 or np.any(per <= 0):
        raise ValueError("دوره‌ها باید مثبت باشند.")
    t, p, dt, _note = prepare_table(time, load)
    tail_s = float(tail)
    if tail_s < 0:
        raise ValueError("طول ارتعاش آزاد نمی‌تواند منفی باشد.")
    n_tail = int(np.ceil(tail_s / dt - 1e-9))
    if n_tail > 0:
        p = np.concatenate([p, np.zeros(n_tail)])
    # ground-acceleration form of the same equation: ag = -q
    sd, sv, sa = exact_spectrum_multi(-(p / mass), dt, per, z)
    return EnvelopeResult(periods=per, dampings=z, sd=sd, sv=sv, sa=sa, dt=dt)

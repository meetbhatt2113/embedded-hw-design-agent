"""Engineering calculators used by the agents and the CLI."""
import math


def trace_width_ipc2221(current_a, temp_rise_c=10.0, copper_oz=1.0, internal=False):
    """IPC-2221 trace width (mm) for a given current. Returns (width_mm, area_mil2)."""
    k = 0.024 if internal else 0.048
    area = (current_a / (k * temp_rise_c ** 0.44)) ** (1 / 0.725)  # mil^2
    thickness_mil = 1.378 * copper_oz
    return area / thickness_mil * 0.0254, area


def via_current_ipc2221(drill_mm, plating_um=25.0, temp_rise_c=10.0):
    """Approximate via current capacity (A) treating the barrel as an internal conductor."""
    circ_mil = math.pi * drill_mm / 0.0254
    area = circ_mil * plating_um / 25.4
    return 0.024 * temp_rise_c ** 0.44 * area ** 0.725


def led_resistor(v_supply, v_forward, i_ma):
    r = (v_supply - v_forward) / (i_ma / 1000.0)
    return r, (v_supply - v_forward) * i_ma / 1000.0


def divider(v_in, r_top, r_bottom):
    return v_in * r_bottom / (r_top + r_bottom)


def crystal_load_cap(cl_pf, c_stray_pf=4.0):
    """Load capacitor value (each side) for a crystal with load capacitance CL: C = 2*(CL - Cstray)."""
    return 2 * (cl_pf - c_stray_pf)


# ----------------------------------------------------------------- impedance (IPC-2141 closed forms, +/-5-10 %)
def z_microstrip(w, h, er, t=0.035):
    """Surface microstrip Z0 (ohm). w trace width, h dielectric height to the plane, t copper thickness (mm)."""
    return 87.0 / math.sqrt(er + 1.41) * math.log(5.98 * h / (0.8 * w + t))


def z_stripline(w, b, er, t=0.035):
    """Symmetric stripline Z0 (ohm); b = plane-to-plane spacing (mm)."""
    return 60.0 / math.sqrt(er) * math.log(4 * b / (0.67 * math.pi * (0.8 * w + t)))


def z_diff(z0, s, h, kind="microstrip"):
    """Edge-coupled differential impedance from single-ended Z0 and gap s (mm)."""
    if kind == "microstrip":
        return 2 * z0 * (1 - 0.48 * math.exp(-0.96 * s / h))
    return 2 * z0 * (1 - 0.347 * math.exp(-2.9 * s / h))


def solve_width(target, h, er, t=0.035, kind="microstrip", gap=None):
    """Trace width (mm) giving the target impedance (single-ended, or differential when gap is given)."""
    def z(w):
        z0 = z_microstrip(w, h, er, t) if kind == "microstrip" else z_stripline(w, h, er, t)
        return z_diff(z0, gap, h, kind) if gap else z0
    lo, hi = 0.02, 10.0 * h
    for _ in range(80):
        mid = (lo + hi) / 2
        if z(mid) > target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2, z((lo + hi) / 2)

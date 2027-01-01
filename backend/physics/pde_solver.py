"""First-Order Upwind 2D Advection-Diffusion PDE operator with M-matrix guarantees."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla

from backend.config import settings


def wind_met_to_uv(
    speed_ms: float | np.ndarray,
    direction_deg: float | np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Convert meteorological wind (speed m/s, direction FROM North CW deg) to physics (u, v).

    Physics convention (RFC-2026-01 Eq. 2):
        u > 0: West -> East
        v > 0: South -> North
    """
    spd = np.asarray(speed_ms, dtype=np.float64)
    rad = np.deg2rad(np.asarray(direction_deg, dtype=np.float64))
    u = -spd * np.sin(rad)
    v = -spd * np.cos(rad)
    return u, v


def compute_diffusivity(
    u: float,
    v: float,
    dx: float,
    d_min: float = settings.d_min,
    kappa_d: float = settings.kappa_d,
) -> float:
    """Semi-empirical horizontal eddy diffusivity D(t) [m^2/s] (RFC-2026-01 Eq. 3)."""
    speed = math.hypot(u, v)
    return float(d_min + kappa_d * speed * dx)


def compute_decay_rate(
    pblh_m: float,
    precip_mm_h: float = 0.0,
    v_dry_dep: float = settings.v_dry_dep,
    alpha_rain: float = settings.alpha_rain,
    beta_rain: float = settings.beta_rain,
) -> float:
    """First-order dry deposition + wet scavenging rate lambda(t) [s^-1] (RFC-2026-01 Eq. 4)."""
    safe_h = max(float(pblh_m), settings.pblh_min_m)
    safe_r = max(float(precip_mm_h), 0.0)
    wet = alpha_rain * (safe_r**beta_rain) if safe_r > 0.0 else 0.0
    return float(v_dry_dep / safe_h + wet)


def grid_peclet_number(u: float, v: float, dx: float, diffusivity: float) -> float:
    """Compute dimensionless Grid Péclet number Pe_Delta = |v| * dx / D (RFC-2026-01 Eq. 5)."""
    return float(math.hypot(u, v) * dx / max(diffusivity, 1e-12))


# Normalized 24-hour urban Hanoi emission diurnal profile (local ICT = UTC+7, mean = 1.0)
_HANOI_DIURNAL_ICT: np.ndarray = np.array(
    [
        0.52, 0.45, 0.42, 0.44, 0.54, 0.78,  # 00-05 ICT (night trough -> pre-dawn)
        1.08, 1.42, 1.48, 1.24, 1.10, 1.05,  # 06-11 ICT (morning rush peak)
        1.00, 1.02, 1.06, 1.12, 1.28, 1.50,  # 12-17 ICT (afternoon -> evening ramp)
        1.52, 1.36, 1.14, 0.94, 0.84, 0.70,  # 18-23 ICT (evening rush -> wind-down)
    ],
    dtype=np.float64,
)
_HANOI_DIURNAL_ICT /= float(np.mean(_HANOI_DIURNAL_ICT))


def diurnal_factor(hour_utc: int, tz_offset_hours: int = 7) -> float:
    """Return normalized urban emission diurnal factor phi(t) for a UTC hour."""
    local_hour = (int(hour_utc) + tz_offset_hours) % 24
    return float(_HANOI_DIURNAL_ICT[local_hour])


def build_advection_diffusion_matrix(
    nx: int,
    ny: int,
    dx: float,
    dy: float,
    u: float,
    v: float,
    diffusivity: float,
    decay_rate: float,
) -> tuple[sp.csc_matrix, np.ndarray]:
    """Assemble sparse CSC matrix A and inflow boundary vector b_inflow (RFC Listing 1).

    Uses First-Order Upwind differencing for advection and 5-point central differencing
    for diffusion with mixed Dirichlet inflow / homogeneous Neumann outflow boundaries.
    Guarantees a strictly diagonally dominant M-matrix whenever ``decay_rate > 0``.
    """
    n_cells = nx * ny
    ax_w = max(float(u), 0.0) / dx + diffusivity / (dx * dx)
    ax_e = max(-float(u), 0.0) / dx + diffusivity / (dx * dx)
    ay_s = max(float(v), 0.0) / dy + diffusivity / (dy * dy)
    ay_n = max(-float(v), 0.0) / dy + diffusivity / (dy * dy)

    grid_k = np.arange(n_cells, dtype=np.int64)
    ii = grid_k % nx
    jj = grid_k // nx

    diag = np.full(n_cells, float(decay_rate), dtype=np.float64)
    b_inflow = np.zeros(n_cells, dtype=np.float64)

    rows_list: list[np.ndarray] = []
    cols_list: list[np.ndarray] = []
    vals_list: list[np.ndarray] = []

    # West neighbor (i - 1)
    has_w = ii > 0
    rows_list.append(grid_k[has_w])
    cols_list.append(grid_k[has_w] - 1)
    vals_list.append(np.full(int(np.sum(has_w)), -ax_w, dtype=np.float64))
    diag[has_w] += ax_w
    if u > 0.0:
        west_edge = ~has_w
        diag[west_edge] += ax_w
        b_inflow[west_edge] += ax_w

    # East neighbor (i + 1)
    has_e = ii < (nx - 1)
    rows_list.append(grid_k[has_e])
    cols_list.append(grid_k[has_e] + 1)
    vals_list.append(np.full(int(np.sum(has_e)), -ax_e, dtype=np.float64))
    diag[has_e] += ax_e
    if u < 0.0:
        east_edge = ~has_e
        diag[east_edge] += ax_e
        b_inflow[east_edge] += ax_e

    # South neighbor (j - 1)
    has_s = jj > 0
    rows_list.append(grid_k[has_s])
    cols_list.append(grid_k[has_s] - nx)
    vals_list.append(np.full(int(np.sum(has_s)), -ay_s, dtype=np.float64))
    diag[has_s] += ay_s
    if v > 0.0:
        south_edge = ~has_s
        diag[south_edge] += ay_s
        b_inflow[south_edge] += ay_s

    # North neighbor (j + 1)
    has_n = jj < (ny - 1)
    rows_list.append(grid_k[has_n])
    cols_list.append(grid_k[has_n] + nx)
    vals_list.append(np.full(int(np.sum(has_n)), -ay_n, dtype=np.float64))
    diag[has_n] += ay_n
    if v < 0.0:
        north_edge = ~has_n
        diag[north_edge] += ay_n
        b_inflow[north_edge] += ay_n

    # Main diagonal
    rows_list.append(grid_k)
    cols_list.append(grid_k)
    vals_list.append(diag)

    rows = np.concatenate(rows_list)
    cols = np.concatenate(cols_list)
    vals = np.concatenate(vals_list)

    a_csc = sp.csc_matrix((vals, (rows, cols)), shape=(n_cells, n_cells), dtype=np.float64)
    return a_csc, b_inflow


def build_spatial_gradient_operator(nx: int, ny: int) -> sp.csc_matrix:
    """Build 2D first-order spatial difference operator L for Tikhonov smoothness ||Ls||_2^2."""
    n_cells = nx * ny
    rows_list: list[np.ndarray] = []
    cols_list: list[np.ndarray] = []
    vals_list: list[np.ndarray] = []

    # Horizontal differences: s[i+1, j] - s[i, j]
    n_horiz = (nx - 1) * ny
    h_idx = np.arange(n_horiz, dtype=np.int64)
    hj = h_idx // (nx - 1)
    hi = h_idx % (nx - 1)
    k_left = hj * nx + hi
    k_right = k_left + 1
    rows_list.extend([h_idx, h_idx])
    cols_list.extend([k_left, k_right])
    vals_list.extend([np.full(n_horiz, -1.0), np.full(n_horiz, 1.0)])

    # Vertical differences: s[i, j+1] - s[i, j]
    n_vert = nx * (ny - 1)
    v_idx = np.arange(n_vert, dtype=np.int64)
    vj = v_idx // nx
    vi = v_idx % nx
    k_bot = vj * nx + vi
    k_top = k_bot + nx
    rows_list.extend([n_horiz + v_idx, n_horiz + v_idx])
    cols_list.extend([k_bot, k_top])
    vals_list.extend([np.full(n_vert, -1.0), np.full(n_vert, 1.0)])

    return sp.csc_matrix(
        (np.concatenate(vals_list), (np.concatenate(rows_list), np.concatenate(cols_list))),
        shape=(n_horiz + n_vert, n_cells),
        dtype=np.float64,
    )


def verify_m_matrix(a_csc: sp.csc_matrix, tol: float = 1e-12) -> bool:
    """Verify M-matrix sufficient conditions: positive diag, non-positive off-diag, row dominance."""
    diag = a_csc.diagonal()
    if np.any(diag <= 0.0):
        return False

    a_coo = a_csc.tocoo()
    off_mask = a_coo.row != a_coo.col
    if np.any(a_coo.data[off_mask] > tol):
        return False

    row_sums = np.asarray(a_csc.sum(axis=1)).ravel()
    return bool(np.all(row_sums > 0.0))


@dataclass
class HourPDEOperator:
    """Pre-factorized SuperLU sparse PDE operator for one meteorological hour."""

    a_csc: sp.csc_matrix
    b_inflow: np.ndarray
    lu: spla.SuperLU
    pblh_m: float
    diffusivity: float
    decay_rate: float
    peclet: float
    diurnal_phi: float

    @classmethod
    def from_meteorology(
        cls,
        nx: int,
        ny: int,
        dx: float,
        dy: float,
        u: float,
        v: float,
        pblh_m: float,
        precip_mm_h: float = 0.0,
        diurnal_phi: float = 1.0,
        d_min: float = settings.d_min,
        kappa_d: float = settings.kappa_d,
    ) -> HourPDEOperator:
        """Assemble and LU-factorize the sparse operator for a given meteorological state."""
        safe_h = float(np.clip(pblh_m, settings.pblh_min_m, settings.pblh_max_m))
        diff = compute_diffusivity(u, v, dx, d_min=d_min, kappa_d=kappa_d)
        lam = compute_decay_rate(safe_h, precip_mm_h)
        a_csc, b_inflow = build_advection_diffusion_matrix(nx, ny, dx, dy, u, v, diff, lam)
        lu = spla.splu(a_csc, permc_spec="COLAMD")
        return cls(
            a_csc=a_csc,
            b_inflow=b_inflow,
            lu=lu,
            pblh_m=safe_h,
            diffusivity=diff,
            decay_rate=lam,
            peclet=grid_peclet_number(u, v, dx, diff),
            diurnal_phi=float(diurnal_phi),
        )

    def solve_forward(self, emission_s: np.ndarray, c_bg: float) -> np.ndarray:
        """Solve A * c = (phi / H) * s + c_bg * b_inflow for concentration field c [ug/m^3]."""
        rhs = (self.diurnal_phi / self.pblh_m) * emission_s + float(c_bg) * self.b_inflow
        return np.asarray(self.lu.solve(rhs), dtype=np.float64)

    def solve_adjoint(self, rhs: np.ndarray) -> np.ndarray:
        """Solve discrete adjoint equation A^T * psi = rhs using cached SuperLU factors."""
        return np.asarray(self.lu.solve(rhs, trans="T"), dtype=np.float64)

    def solve_transient_step(
        self,
        c_prev: np.ndarray,
        emission_s: np.ndarray,
        c_bg: float,
        dt_seconds: float = 3600.0,
    ) -> np.ndarray:
        """Unconditionally stable Implicit Euler step for calm-wind fallback (FMEA Table 4)."""
        n_cells = self.a_csc.shape[0]
        inv_dt = 1.0 / float(dt_seconds)
        lhs = (inv_dt * sp.eye(n_cells, format="csc")) + self.a_csc
        rhs = inv_dt * c_prev + (self.diurnal_phi / self.pblh_m) * emission_s + float(c_bg) * self.b_inflow
        return np.asarray(spla.spsolve(lhs, rhs), dtype=np.float64)

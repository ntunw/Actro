"""Gate 2 verification suite for Upwind M-matrix PDE, Discrete Adjoint, FIM, and 3-Tier Validation."""

from __future__ import annotations

import time

import numpy as np

from backend.ingestion.fetch_hanoi import load_hanoi_snapshot
from backend.physics.grid import HanoiGrid
from backend.physics.inverse_solver import (
    compute_adjoint_sensitivity_matrices,
    compute_direct_adjoint_objective_and_grad,
    prepare_hourly_slices,
    solve_inverse_emissions,
)
from backend.physics.pde_solver import (
    HourPDEOperator,
    build_advection_diffusion_matrix,
    build_spatial_gradient_operator,
    verify_m_matrix,
    wind_met_to_uv,
)
from backend.physics.sensor_optimizer import optimize_sensor_placement
from backend.physics.validation import (
    extract_residual_diagnostics,
    run_loso_benchmark,
    run_synthetic_twin_test,
)


def test_upwind_operator_m_matrix_and_non_negativity() -> None:
    """Verify M-matrix sign structure, strict non-negativity at high Péclet, and SuperLU speed."""
    grid = HanoiGrid()

    # Test all 4 wind quadrants + strong advection (high Péclet) + rain
    wind_cases = [
        (0.2, 15.0, 150.0, 0.0),
        (3.5, 45.0, 400.0, 0.0),
        (6.0, 135.0, 800.0, 2.5),
        (8.0, 225.0, 1200.0, 0.0),
        (10.0, 315.0, 500.0, 5.0),
    ]
    s_point = np.zeros(grid.n_cells, dtype=np.float64)
    s_point[grid.idx(20, 20)] = 3.0

    for spd, wdir, pblh, rain in wind_cases:
        u, v = wind_met_to_uv(spd, wdir)
        t0 = time.perf_counter()
        op = HourPDEOperator.from_meteorology(
            nx=grid.nx,
            ny=grid.ny,
            dx=grid.dx,
            dy=grid.dy,
            u=float(u),
            v=float(v),
            pblh_m=pblh,
            precip_mm_h=rain,
        )
        factor_ms = (time.perf_counter() - t0) * 1000.0
        assert verify_m_matrix(op.a_csc), f"M-matrix violated for wind=({spd}, {wdir})"
        assert factor_ms < 50.0, f"Sparse LU factorization unexpectedly slow: {factor_ms:.1f} ms"

        # Strictly non-negative concentration field for any s >= 0, c_bg >= 0
        c_bg_only = op.solve_forward(np.zeros(grid.n_cells), c_bg=25.0)
        c_field = op.solve_forward(s_point, c_bg=25.0)
        assert np.all(np.isfinite(c_field))
        assert float(c_field.min()) >= 0.0
        assert np.all(c_field >= c_bg_only - 1e-12)
        assert float((c_field - c_bg_only).max()) > 0.0

        # Zero source + zero background -> identically zero concentration
        c_zero = op.solve_forward(np.zeros(grid.n_cells), c_bg=0.0)
        assert np.allclose(c_zero, 0.0, atol=1e-12)

    # Constant background preservation check under vanishing decay rate
    a_no_decay, b_inflow = build_advection_diffusion_matrix(
        grid.nx, grid.ny, grid.dx, grid.dy, u=3.0, v=-2.0, diffusivity=200.0, decay_rate=1e-12
    )
    c_const = np.full(grid.n_cells, 40.0, dtype=np.float64)
    residual = a_no_decay @ c_const - 40.0 * b_inflow
    assert float(np.max(np.abs(residual))) < 1e-8


def test_bilinear_observation_matrix_invariants() -> None:
    """Verify bilinear H rows sum to 1 and interpolate linear spatial fields accurately."""
    grid = HanoiGrid()
    lats = [20.95, 21.0285, 21.09]
    lons = [105.76, 105.8542, 105.91]
    h_mat = grid.build_observation_matrix(lats, lons)
    assert h_mat.shape == (3, grid.n_cells)
    row_sums = np.asarray(h_mat.sum(axis=1)).ravel()
    assert np.allclose(row_sums, 1.0, atol=1e-12)
    assert float(h_mat.data.min()) >= 0.0

    # Linear function f(x, y) = 2e-4 * x - 1e-4 * y must be interpolated exactly
    linear_field = 2e-4 * (grid.cell_x - grid.x_min) - 1e-4 * (grid.cell_y - grid.y_min) + 10.0
    interp_vals = np.asarray(h_mat @ linear_field, dtype=np.float64)
    expected = []
    for lat, lon in zip(lats, lons, strict=True):
        ux, uy = grid.latlon_to_utm(lat, lon)
        expected.append(2e-4 * (ux - grid.x_min) - 1e-4 * (uy - grid.y_min) + 10.0)
    assert np.allclose(interp_vals, expected, atol=1e-10)


def test_discrete_adjoint_gradient_matches_finite_differences() -> None:
    """Gate 2: Verify discrete adjoint gradient matches finite-difference gradient within 1e-5."""
    grid = HanoiGrid()
    stations_df, meteo_df, obs_df, _ = load_hanoi_snapshot()
    sub_meteo = meteo_df.iloc[10:15].reset_index(drop=True)  # 5 hours
    slices = prepare_hourly_slices(grid, stations_df, sub_meteo, obs_df, use_diurnal_profile=True)

    l_op = build_spatial_gradient_operator(grid.nx, grid.ny)
    laplacian = (l_op.T @ l_op).tocsc()

    rng = np.random.default_rng(123)
    s_test = rng.uniform(0.05, 0.4, size=grid.n_cells)
    bg_test = rng.uniform(15.0, 35.0, size=len(slices))
    x_test = np.concatenate([s_test, bg_test])

    alpha_l1, alpha_smooth, alpha_bg = 0.05, 2.0, 3.0
    _, grad_adjoint = compute_direct_adjoint_objective_and_grad(
        x_test, slices, laplacian, alpha_l1, alpha_smooth, alpha_bg
    )

    # Cross-check against precomputed adjoint sensitivity matrices G_tilde_t
    g_tilde_list, g_bg_list = compute_adjoint_sensitivity_matrices(slices)
    grad_s_sens = np.full(grid.n_cells, alpha_l1, dtype=np.float64) + alpha_smooth * (laplacian @ s_test)
    grad_bg_sens = np.zeros(len(slices), dtype=np.float64)
    for t, sl in enumerate(slices):
        r_t = g_tilde_list[t] @ s_test + bg_test[t] * g_bg_list[t] - sl.y_obs
        grad_s_sens += sl.weight * (g_tilde_list[t].T @ r_t)
        grad_bg_sens[t] = sl.weight * float(np.dot(g_bg_list[t], r_t))
    grad_bg_sens[0] += alpha_bg * (bg_test[0] - bg_test[1])
    grad_bg_sens[-1] += alpha_bg * (bg_test[-1] - bg_test[-2])
    grad_bg_sens[1:-1] += alpha_bg * (2.0 * bg_test[1:-1] - bg_test[:-2] - bg_test[2:])
    grad_sens = np.concatenate([grad_s_sens, grad_bg_sens])
    assert np.allclose(grad_adjoint, grad_sens, rtol=1e-10, atol=1e-10)

    # Verify against central finite differences across both emission cells and background variables
    eps = 1e-5
    probe_indices = [
        0,
        grid.idx(12, 18),
        grid.idx(20, 20),
        grid.idx(31, 25),
        grid.n_cells - 1,
        grid.n_cells,
        grid.n_cells + 2,
        grid.n_cells + len(slices) - 1,
    ]
    for idx in probe_indices:
        xp = x_test.copy()
        xm = x_test.copy()
        xp[idx] += eps
        xm[idx] -= eps
        fp, _ = compute_direct_adjoint_objective_and_grad(
            xp, slices, laplacian, alpha_l1, alpha_smooth, alpha_bg
        )
        fm, _ = compute_direct_adjoint_objective_and_grad(
            xm, slices, laplacian, alpha_l1, alpha_smooth, alpha_bg
        )
        g_fd = (fp - fm) / (2.0 * eps)
        rel_err = abs(grad_adjoint[idx] - g_fd) / max(abs(g_fd), 1e-8)
        assert rel_err < 1e-5, f"Adjoint/FD mismatch at idx={idx}: rel_err={rel_err:.2e}"


def test_48h_inversion_speed_and_tier3_diagnostics() -> None:
    """Verify 48h live inversion converges within SLO (< 2.5s) with valid attribution & diagnostics."""
    grid = HanoiGrid()
    stations_df, meteo_df, obs_df, _ = load_hanoi_snapshot()
    sub_meteo = meteo_df.tail(48).reset_index(drop=True)
    slices = prepare_hourly_slices(grid, stations_df, sub_meteo, obs_df)

    inv = solve_inverse_emissions(grid, slices, alpha_l1=0.05, alpha_smooth=12.0, alpha_bg_smooth=15.0)
    assert inv.converged
    assert inv.solve_time_ms < 2500.0, f"48h inversion exceeded 2.5s SLO: {inv.solve_time_ms:.1f}ms"
    assert float(inv.emission_s.min()) >= 0.0
    assert float(inv.c_bg.min()) >= 0.0
    assert np.isclose(inv.local_share_pct + inv.background_share_pct, 100.0, atol=0.1)
    assert len(inv.hotspots) >= 3

    diag = extract_residual_diagnostics(inv, slices)
    assert len(diag.loss_history) >= 5
    assert diag.loss_history[-1]["total_loss"] < diag.loss_history[0]["total_loss"]
    assert np.isfinite(diag.rmse_ugm3) and diag.rmse_ugm3 < 15.0


def test_tier1_synthetic_twin_and_tier2_loso_benchmark() -> None:
    """Gate 2: Synthetic Twin locates sources <= 2 cells; Inverse PDE beats IDW on wind shifts."""
    grid = HanoiGrid()
    stations_df, meteo_df, obs_df, _ = load_hanoi_snapshot()

    twin = run_synthetic_twin_test(grid, stations_df, meteo_df, noise_level=0.05, window_hours=72)
    assert twin.passed_slo, f"Twin test failed SLO: {twin}"
    assert twin.max_localization_error_cells <= 2.0
    assert twin.mean_localization_error_m <= 1000.0
    assert twin.spatial_correlation >= 0.80
    assert twin.mass_conservation_error_pct <= 15.0
    assert twin.background_mae_ugm3 <= 5.0

    loso = run_loso_benchmark(grid, stations_df, meteo_df, obs_df, window_hours=72, max_stations=8)
    assert loso.pde_rmse < loso.idw_rmse, "Inverse PDE must outperform IDW overall"
    assert loso.wind_shift_pde_rmse < loso.wind_shift_idw_rmse, "Inverse PDE must beat IDW on wind shifts"
    assert loso.wind_shift_improvement_vs_idw_pct >= 12.0
    assert loso.pde_rmse < loso.ridge_rmse


def test_fisher_optimal_sensor_placement() -> None:
    """Verify D-Optimal Fisher placement avoids water, is submodular, and reduces uncertainty."""
    grid = HanoiGrid()
    stations_df, meteo_df, _, _ = load_hanoi_snapshot()
    water = grid.water_mask()

    res = optimize_sensor_placement(grid, stations_df, meteo_df, budget_k=5, exclude_water=True)
    assert len(res.recommendations) == 5
    assert res.total_uncertainty_reduction_pct > 0.0
    assert res.final_trace_uncertainty < res.baseline_trace_uncertainty
    assert len(res.fisher_gain_curve) == 6
    assert res.posterior_std_map.shape == (grid.n_cells,)
    assert np.all(np.isfinite(res.posterior_std_map))

    # Every recommended sensor is strictly on land (never Red River or West Lake)
    gains = [r.marginal_fisher_gain for r in res.recommendations]
    for rec in res.recommendations:
        assert not water[rec.cell_index], f"Sensor #{rec.rank} placed in water cell {rec.cell_index}"
        assert grid.in_bounds(rec.lat, rec.lon)
        assert rec.marginal_fisher_gain > 0.0

    # Monotone submodularity -> diminishing marginal returns
    assert gains[0] >= gains[-1]

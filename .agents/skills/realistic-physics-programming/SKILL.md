---
name: realistic-physics-programming
description: 100% real-world SI physics engineering standard for Godot 4 (Jolt Physics), Unreal Engine 5 (Chaos C++), Web 3D (Rapier3D), and Python (SciPy/MuJoCo). Enforces exact SI units, real gravity (9.80665 m/s^2), density-derived mass (m = rho * V), inertia tensors, static/kinetic friction, restitution, quadratic aerodynamic drag, ballistics, realistic vehicle dynamics, fixed-timestep determinism, and automated kinematics unit tests. Use whenever writing physics, movement, vehicle, projectile, fluid, or simulation code.
---

# Realistic Physics Programming Standard ("100% Hukum Fisika, Rasio Real")

Every moving object, vehicle, projectile, character, and structure in Alterra must obey **real Newtonian mechanics in strict SI units**. Never invent arbitrary "floaty" weights, fake damping, or magic forces without documenting the exact physical equation behind them.

## Core SI Rules

1. **Strict SI Base Units**
   - Length: meter (`m`) — (UE5 internally converts `1 m = 100 uu/cm`; convert cleanly at boundaries)
   - Mass: kilogram (`kg`)
   - Time: second (`s`)
   - Force: newton (`N = kg·m/s²`)
   - Pressure / Stress: pascal (`Pa = N/m²`)
   - Energy / Work: joule (`J = N·m`)
   - Power: watt (`W = J/s`)
   - Angle: radian (`rad`) internally; degrees only for UI/editor readability
   - Gravity: **`g = 9.80665 m/s²`** (Earth standard; override only for documented planetary biomes)

2. **Mass From Real Volume × Material Density**
   - Never guess `mass = 1.0` for everything. Always compute:
     $$m = \rho \cdot V$$
   - Consult [references/physical-constants.md](references/physical-constants.md) for verified densities (e.g., steel `7,850 kg/m³`, concrete `2,400 kg/m³`, oak `750 kg/m³`, pine `500 kg/m³`, aluminum `2,700 kg/m³`, water `998 kg/m³`, glass `2,500 kg/m³`, rubber `1,100 kg/m³`).
   - Example: a `1.0 × 1.0 × 1.0 m` solid steel cube has `m = 7,850 kg`; a hollow 2 mm steel barrel has `m ≈ 18 kg`.
   - Use accurate center of mass (`COM`) and inertia tensors computed from actual collision geometry rather than unit spheres.

3. **Zero Fake Damping — Use Real Aerodynamic Drag**
   - Disable arbitrary engine linear damping (`linear_damp = 0.0`, `DAMP_MODE_REPLACE` in Godot; `LinearDamping = 0.0f` in UE5) for physically simulated airborne/ballistic bodies.
   - Apply **quadratic aerodynamic drag** each fixed physics tick:
     $$\vec{F}_d = -\frac{1}{2}\,\rho_{\text{air}}\,C_d\,A\,\|\vec{v}_{\text{rel}}\|\,\vec{v}_{\text{rel}}$$
     where $\rho_{\text{air}} = 1.225\text{ kg/m}^3$ at sea level (`15 °C`, `101.325 kPa`), $\vec{v}_{\text{rel}} = \vec{v} - \vec{v}_{\text{wind}}$, $A$ is projected cross-sectional area ($\text{m}^2$), and $C_d$ is the dimensionless drag coefficient.
   - For underwater bodies, switch fluid density to $\rho_{\text{water}} = 998\text{ kg/m}^3$ (freshwater) or `1,025 kg/m³` (seawater) and apply Archimedes buoyancy:
     $$F_b = \rho_{\text{fluid}}\,V_{\text{submerged}}\,g$$

4. **Friction & Restitution (Collision Response)**
   - Model real material pairs with static friction $\mu_s$, kinetic friction $\mu_k \le \mu_s$, and coefficient of restitution $e \in [0, 1]$ (see [references/physical-constants.md](references/physical-constants.md)).
   - Examples: rubber tire on dry asphalt ($\mu_s \approx 0.85\text{–}1.0$, wet `0.45–0.65`); steel on steel ($\mu_s \approx 0.74$, $\mu_k \approx 0.57$); wood on concrete ($\mu_s \approx 0.62$, $\mu_k \approx 0.45$); steel ball on steel plate ($e \approx 0.55\text{–}0.85$).

5. **Fixed-Timestep Determinism**
   - Always run physics at a fixed frequency independent of display FPS:
     - Standard: `120 Hz` (`dt = 1/120 = 0.0083333 s`) for high-speed vehicles, projectiles, ragdolls, and stacking stability.
     - Minimum: `60 Hz` (`dt = 1/60 = 0.0166667 s`) for low-speed web prototypes.
   - Always enable **physics interpolation** for rendering so motion stays silky smooth at any monitor refresh rate.
   - Enable Continuous Collision Detection (**CCD**) on fast bodies where `speed * dt > 0.5 * min_dimension`.

6. **Character & Vehicle Mechanics**
   - **Humans**: adult mass `70–85 kg`, leg peak thrust/jump impulse derived from realistic vertical jump height (`h ≈ 0.45–0.60 m` → $v_0 = \sqrt{2gh} \approx 2.97\text{–}3.43\text{ m/s}$), realistic momentum & slope limit (`35°`), foot IK + ground friction.
   - **Vehicles**: real curb mass, real wheelbase/track width, center-of-gravity height (`~0.50–0.65 m` sedan), engine torque curve (Nm vs RPM), gear ratios + final drive + drivetrain efficiency (`~0.85`), spring-damper suspension ($F = -kx - c\dot{x}$, damping ratio $\zeta \approx 0.25\text{–}0.35$ bump / `0.5–0.7` rebound), Pacejka Magic Formula tire lateral/longitudinal slip curves, and weight transfer under acceleration/braking/cornering.

7. **Engine-Specific Physics Defaults**
   - **Godot 4**: `physics/3d/physics_engine = "Jolt Physics"`, `default_gravity = 9.80665`, `physics_ticks_per_second = 120`, `physics_interpolation = true`.
   - **Unreal Engine 5**: Chaos Physics C++, `DefaultGravityZ = -980.665f` (cm/s²), async fixed-step substepping (`1/120 s`), physical materials (`UPhysicalMaterial`).
   - **Web 3D**: `@dimforge/rapier3d-compat` with `gravity = { x: 0, y: -9.80665, z: 0 }`, fixed accumulator `dt = 1/120`, `world.timestep = dt`.

## Mandatory Physics Verification Tests

Whenever implementing or modifying physics systems, write and run an automated verification check confirming:
1. **Free-fall kinematics**: object dropped from $h = \frac{1}{2} g t^2 = 4.903325\text{ m}$ at $v_0 = 0$, zero drag, reaches $y \approx 0.00\text{ m}$ and $v_y \approx -9.80665\text{ m/s}$ at $t = 1.00\text{ s}$ (within numerical tolerance).
2. **Terminal velocity with drag**: skydiver / sphere reaches $v_t = \sqrt{\frac{2mg}{\rho C_d A}}$ asymptotically and never exceeds it.
3. **Energy & momentum conservation**: elastic two-body collision preserves total momentum $p = m_1 v_1 + m_2 v_2$ within `< 0.5%` and kinetic energy within `< 1%`.
4. **Resting stability**: stacked boxes of real mass remain stationary (no jittering/explosion) over `5 s` of simulation.

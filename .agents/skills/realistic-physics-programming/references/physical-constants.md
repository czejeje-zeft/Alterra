# Real-World Physical Constants & Material Properties (SI Units)

## Fundamental Constants

| Constant | Symbol | Exact / Standard Value | Units |
| --- | --- | --- | --- |
| Standard Earth Gravity | $g$ | `9.80665` | `m/s²` |
| Air Density (sea level, 15 °C) | $\rho_{\text{air}}$ | `1.225` | `kg/m³` |
| Atmospheric Pressure (sea level) | $P_0$ | `101,325` | `Pa` |
| Speed of Sound (dry air, 20 °C) | $c_{\text{sound}}$ | `343.2` | `m/s` |
| Freshwater Density (20 °C) | $\rho_{\text{water}}$ | `998.2` | `kg/m³` |
| Seawater Density (15 °C) | $\rho_{\text{seawater}}$ | `1,025.0` | `kg/m³` |
| Dynamic Viscosity of Air (20 °C) | $\mu_{\text{air}}$ | `1.81e-5` | `Pa·s` |
| Dynamic Viscosity of Water (20 °C) | $\mu_{\text{water}}$ | `1.002e-3` | `Pa·s` |
| Gas Constant (dry air) | $R_{\text{air}}$ | `287.05` | `J/(kg·K)` |
| Speed of Light (vacuum) | $c$ | `299,792,458` | `m/s` |

## Material Density, Stiffness & Strength

| Material | Density $\rho$ (`kg/m³`) | Young's Modulus $E$ (`GPa`) | Yield / Tensile Strength (`MPa`) |
| --- | --- | --- | --- |
| Structural Steel (A36) | `7,850` | `200` | `250` yield / `400` UTS |
| Stainless Steel (304) | `8,000` | `193` | `215` yield / `505` UTS |
| Cast Iron | `7,200` | `100` | `200` UTS (brittle) |
| Aluminum (6061-T6) | `2,700` | `69` | `276` yield |
| Copper | `8,960` | `117` | `210` UTS |
| Brass | `8,500` | `105` | `300` UTS |
| Titanium (Ti-6Al-4V) | `4,430` | `114` | `880` yield |
| Concrete (normal) | `2,400` | `30` | `30` comp / `3` tension |
| Granite | `2,700` | `50` | `130` comp |
| Brick (clay) | `1,920` | `14` | `20` comp |
| Asphalt | `2,300` | `5` | — |
| Oak Wood (along grain) | `750` | `11` | `40–50` bending |
| Pine / Softwood | `500` | `9` | `30–40` bending |
| Soda-Lime Glass | `2,500` | `70` | `33–50` tensile (brittle) |
| Rubber (tire tread) | `1,100` | `0.01–0.1` | `15–25` |
| ABS Plastic | `1,040` | `2.3` | `40` |
| Dry Soil / Sand | `1,600` | — | — |
| Ice (0 °C) | `917` | `9` | `1–2` |
| Human Body (average) | `985` | — | — |

## Surface Friction & Restitution Pairs

| Material Pair | Static Friction $\mu_s$ | Kinetic Friction $\mu_k$ | Restitution $e$ |
| --- | --- | --- | --- |
| Rubber Tire — Dry Asphalt | `0.85–1.05` | `0.70–0.85` | `0.20–0.40` |
| Rubber Tire — Wet Asphalt | `0.45–0.65` | `0.35–0.50` | `0.15–0.30` |
| Rubber Tire — Gravel / Dirt | `0.55–0.65` | `0.45–0.55` | `0.10–0.20` |
| Rubber Tire — Ice | `0.10–0.18` | `0.06–0.12` | `0.10` |
| Rubber Shoe — Dry Concrete | `0.80–1.00` | `0.65–0.80` | `0.15` |
| Wood — Wood (dry) | `0.42–0.50` | `0.20–0.35` | `0.25–0.40` |
| Wood — Concrete | `0.62` | `0.45` | `0.15–0.25` |
| Steel — Steel (dry) | `0.74` | `0.57` | `0.55–0.80` |
| Steel — Steel (lubricated) | `0.16` | `0.06–0.10` | `0.55` |
| Steel — Ice | `0.03` | `0.015–0.02` | `0.20` |
| Glass — Glass | `0.90–1.00` | `0.40` | `0.60–0.75` |
| Concrete — Concrete | `0.65–0.85` | `0.55–0.70` | `0.10–0.20` |
| Superball / Tennis Ball — Hard Floor | — | — | `0.70–0.85` |

## Aerodynamic Drag Coefficients ($C_d$)

| Shape / Object | $C_d$ | Typical Frontal Area $A$ (`m²`) |
| --- | --- | --- |
| Smooth Sphere (subcritical) | `0.47` | $\pi r^2$ |
| Cube (face-on) | `1.05` | $s^2$ |
| Flat Plate (perpendicular) | `1.28` | $w \cdot h$ |
| Streamlined Teardrop | `0.04` | $\pi r^2$ |
| Rifle Bullet (spitzer boattail) | `0.20–0.30` | $\pi r^2$ |
| Standing Human | `1.00–1.20` | `0.70` |
| Skydiver (belly-to-earth) | `1.00` | `0.70` |
| Modern Sedan Car | `0.25–0.32` | `2.20` |
| SUV / Pickup Truck | `0.36–0.45` | `2.80–3.20` |
| Box Truck / Bus | `0.65–0.80` | `7.0–8.5` |

## Ballistics & Optics Reference

- **Common muzzle velocities**: 9×19 mm Luger (`360 m/s`, `7.5 g` bullet); 5.56×45 mm NATO (`940 m/s`, `4.0 g`); 7.62×51 mm NATO (`830 m/s`, `9.5 g`).
- **Typical daylight illuminance**: Direct sunlight `100,000 lux`; overcast sky `10,000 lux`; office indoor `500 lux`; moonlight `0.1–0.3 lux`.
- **Color temperature**: Candle `1,900 K`; tungsten `3,200 K`; sunrise/sunset `2,500–3,500 K`; noon sun `5,500 K`; overcast sky `6,500–7,500 K`; blue sky shade `9,000–12,000 K`.

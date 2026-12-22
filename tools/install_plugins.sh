#!/usr/bin/env bash
set -euo pipefail

# Idempotent installer for Alterra's third-party Godot 4.8 addons,
# BlenderGIS addon, Python GIS/solar packages, and Web 3D npm dependencies.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
GODOT_ADDONS="${REPO_ROOT}/godot/addons"
BLENDER_ADDONS="${HOME}/.config/blender/4.0/scripts/addons"
VENV_DIR="${HOME}/.venvs/gamedev"

mkdir -p "${GODOT_ADDONS}" "${BLENDER_ADDONS}"

download_file() {
  local url="$1"
  local out="$2"
  curl -fsSL "$url" -o "$out"
}

download_gh_asset() {
  local repo="$1"
  local tag="$2"
  local asset="$3"
  local dest_dir="$4"
  if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
    gh release download "$tag" -R "$repo" -p "$asset" -D "$dest_dir" --clobber
  else
    download_file "https://github.com/${repo}/releases/download/${tag}/${asset}" "${dest_dir}/${asset}"
  fi
}

install_godot_addon_direct() {
  local name="$1"
  local repo="$2"
  local tag="$3"
  local asset="$4"
  local target="${GODOT_ADDONS}/${name}"
  if [ -d "${target}" ] && [ -n "$(ls -A "${target}" 2>/dev/null || true)" ]; then
    echo "[skip] Godot addon ${name} already installed."
    return 0
  fi
  echo "[install] Godot addon ${name} (${tag})..."
  local tmp_dir
  tmp_dir="$(mktemp -d)"
  download_gh_asset "$repo" "$tag" "$asset" "$tmp_dir"
  unzip -qo "${tmp_dir}/${asset}" -d "${tmp_dir}/extract"
  rm -rf "${target}"
  cp -a "${tmp_dir}/extract/addons/${name}" "${target}"
  rm -rf "${tmp_dir}"
}

# 1. Godot 4.8 addons (pinned versions)
install_godot_addon_direct "terrain_3d" "TokisanGames/Terrain3D" "v1.1.0-stable" "Terrain3D_v1.1.0-stable.zip"
install_godot_addon_direct "sky_3d" "TokisanGames/Sky3D" "v2.1.0" "Sky3D_v2.1.0.zip"
install_godot_addon_direct "limboai" "limbonaut/limboai" "v1.9.0" "limboai+v1.9.0.gdextension-4.8.zip"

if [ ! -f "${GODOT_ADDONS}/gut/gut_cmdln.gd" ]; then
  echo "[install] Godot addon gut (v9.7.1)..."
  TMP_DIR="$(mktemp -d)"
  download_file "https://github.com/bitwes/Gut/archive/refs/tags/v9.7.1.zip" "${TMP_DIR}/gut.zip"
  unzip -qo "${TMP_DIR}/gut.zip" -d "${TMP_DIR}/extract"
  rm -rf "${GODOT_ADDONS}/gut"
  cp -a "${TMP_DIR}/extract/Gut-9.7.1/addons/gut" "${GODOT_ADDONS}/gut"
  rm -rf "${TMP_DIR}"
else
  echo "[skip] Godot addon gut already installed."
fi

# 2. BlenderGIS v2.2.15 (for real satellite imagery, DEM, and OSM import into Blender)
if [ ! -f "${BLENDER_ADDONS}/BlenderGIS/__init__.py" ]; then
  echo "[install] Blender addon BlenderGIS (v2.2.15)..."
  TMP_DIR="$(mktemp -d)"
  download_file "https://github.com/domlysz/BlenderGIS/archive/refs/tags/2215.zip" "${TMP_DIR}/blendergis.zip"
  unzip -qo "${TMP_DIR}/blendergis.zip" -d "${TMP_DIR}/extract"
  rm -rf "${BLENDER_ADDONS}/BlenderGIS"
  cp -a "${TMP_DIR}/extract/BlenderGIS-2215" "${BLENDER_ADDONS}/BlenderGIS"
  rm -rf "${TMP_DIR}"
else
  echo "[skip] Blender addon BlenderGIS already installed."
fi

BLENDER_ADDONS_42="${HOME}/.config/blender/4.2/scripts/addons"
BLENDER_EXT_42="${HOME}/.config/blender/4.2/extensions/user_default"
mkdir -p "${BLENDER_ADDONS_42}" "${BLENDER_EXT_42}"
if [ ! -d "${BLENDER_ADDONS_42}/BlenderGIS" ] && [ -d "${BLENDER_ADDONS}/BlenderGIS" ]; then
  cp -a "${BLENDER_ADDONS}/BlenderGIS" "${BLENDER_ADDONS_42}/BlenderGIS"
fi
if [ ! -f "${BLENDER_EXT_42}/mpfb/__init__.py" ]; then
  echo "[install] Blender 4.2 extension MPFB2 (v2.0.18)..."
  TMP_DIR="$(mktemp -d)"
  download_file "https://github.com/makehumancommunity/mpfb2/archive/refs/tags/v2.0.18.tar.gz" "${TMP_DIR}/mpfb2.tar.gz"
  tar -xzf "${TMP_DIR}/mpfb2.tar.gz" -C "${TMP_DIR}"
  rm -rf "${BLENDER_EXT_42}/mpfb"
  cp -a "${TMP_DIR}/mpfb2-2.0.18/src/mpfb" "${BLENDER_EXT_42}/mpfb"
  rm -rf "${TMP_DIR}"
else
  echo "[skip] Blender 4.2 extension MPFB2 already installed."
fi

# 3. Python GIS & solar ephemeris packages inside ~/.venvs/gamedev
if [ -x "${VENV_DIR}/bin/python" ]; then
  if ! "${VENV_DIR}/bin/python" -c "import rasterio, geopandas, osmnx, overpy, mercantile, astral, pysolar, requests" >/dev/null 2>&1; then
    echo "[install] Python GIS & solar packages..."
    "${VENV_DIR}/bin/pip" install --prefer-binary \
      rasterio geopandas osmnx overpy mercantile astral pysolar requests
  else
    echo "[skip] Python GIS & solar packages already installed."
  fi
fi

# 4. Web 3D npm plugins (three, rapier3d, 3d-tiles-renderer, three-mesh-bvh, suncalc)
if [ -f "${REPO_ROOT}/web/package.json" ]; then
  if [ ! -d "${REPO_ROOT}/web/node_modules/3d-tiles-renderer" ] || [ ! -d "${REPO_ROOT}/web/node_modules/suncalc" ] || [ ! -d "${REPO_ROOT}/web/node_modules/three-mesh-bvh" ]; then
    echo "[install] Web 3D npm packages..."
    npm --prefix "${REPO_ROOT}/web" install --no-audit --no-fund
  else
    echo "[skip] Web 3D npm packages already installed."
  fi
fi

echo "Alterra plugins ready."

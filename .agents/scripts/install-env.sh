#!/usr/bin/env bash
set -euo pipefail

# Idempotent, non-interactive setup script for Alterra's multi-engine
# hyperrealistic 3D modeling, mapping, and SI physics toolchain.

GODOT_VERSION="4.8-stable"
LOCAL_BIN="${HOME}/.local/bin"
VENV_DIR="${HOME}/.venvs/gamedev"
PATH_LINE='export PATH="$HOME/.local/bin:$HOME/.venvs/gamedev/bin:$PATH"'

# 1. Configure shell PATH for non-interactive shells
if [ -f "${HOME}/.bashrc" ]; then
  sed -i '/case \$- in/,/esac/d' "${HOME}/.bashrc" 2>/dev/null || true
else
  touch "${HOME}/.bashrc"
fi
mkdir -p "${LOCAL_BIN}" "${HOME}/.venvs"
grep -qxF "${PATH_LINE}" "${HOME}/.bashrc" || echo "${PATH_LINE}" >> "${HOME}/.bashrc"
export PATH="${LOCAL_BIN}:${VENV_DIR}/bin:${PATH}"

# 2. Install system 3D, graphics, Vulkan, media, and C++ packages
APT_PACKAGES=(
  blender
  python3-numpy
  python3-pil
  python3-pyproj
  ffmpeg
  imagemagick
  xvfb
  mesa-vulkan-drivers
  libgl1-mesa-dri
  libegl1
  libgles2
  vulkan-tools
  libvulkan-dev
  libglfw3-dev
  libglm-dev
  assimp-utils
  libassimp-dev
  clang-format
  ninja-build
  pkg-config
)

MISSING_PKGS=()
for pkg in "${APT_PACKAGES[@]}"; do
  if ! dpkg -s "${pkg}" >/dev/null 2>&1; then
    MISSING_PKGS+=("${pkg}")
  fi
done

if [ "${#MISSING_PKGS[@]}" -gt 0 ]; then
  sudo DEBIAN_FRONTEND=noninteractive apt-get update
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "${MISSING_PKGS[@]}"
fi

# 3. Wrap Blender to use system Python PATH so pyenv never breaks glTF 2.0 export (_ctypes)
cat <<'EOF' > "${LOCAL_BIN}/blender"
#!/usr/bin/env bash
exec env PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin" /usr/bin/blender "$@"
EOF
chmod +x "${LOCAL_BIN}/blender"

# 4. Install Godot 4.8-stable Linux x86_64 binary
EXPECTED_GODOT_PREFIX="${GODOT_VERSION//-/.}"
if ! [ -x "${LOCAL_BIN}/godot4" ] || ! "${LOCAL_BIN}/godot4" --version 2>/dev/null | grep -q "^${EXPECTED_GODOT_PREFIX}"; then
  TMP_DIR="$(mktemp -d)"
  trap 'rm -rf "${TMP_DIR}"' EXIT
  ZIP_NAME="Godot_v${GODOT_VERSION}_linux.x86_64.zip"
  if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
    gh release download "${GODOT_VERSION}" -R godotengine/godot -p "${ZIP_NAME}" -D "${TMP_DIR}" --clobber
  else
    curl -fsSL "https://github.com/godotengine/godot/releases/download/${GODOT_VERSION}/${ZIP_NAME}" -o "${TMP_DIR}/${ZIP_NAME}"
  fi
  unzip -qo "${TMP_DIR}/${ZIP_NAME}" -d "${TMP_DIR}"
  install -m 755 "${TMP_DIR}/Godot_v${GODOT_VERSION}_linux.x86_64" "${LOCAL_BIN}/godot4"
  ln -sfn "${LOCAL_BIN}/godot4" "${LOCAL_BIN}/godot"
  rm -rf "${TMP_DIR}"
  trap - EXIT
else
  ln -sfn "${LOCAL_BIN}/godot4" "${LOCAL_BIN}/godot"
fi

# 5. Install global glTF 2.0 optimization & inspection CLI
if ! command -v gltf-transform >/dev/null 2>&1; then
  npm install -g @gltf-transform/cli
fi

# 6. Set up Python 3D, PBR, mapping, and physics virtualenv
if [ ! -x "${VENV_DIR}/bin/python" ]; then
  if [ -x /opt/pyenv/shims/python3 ]; then
    /opt/pyenv/shims/python3 -m venv "${VENV_DIR}"
  else
    python3 -m venv "${VENV_DIR}"
  fi
fi

if ! "${VENV_DIR}/bin/python" -c "import numpy, scipy, trimesh, pygltflib, shapely, mapbox_earcut, rtree, PIL, cv2, imageio, skimage, matplotlib, pyproj, opensimplex" >/dev/null 2>&1; then
  "${VENV_DIR}/bin/pip" install --upgrade pip
  "${VENV_DIR}/bin/pip" install --prefer-binary \
    numpy scipy trimesh pygltflib shapely mapbox-earcut rtree \
    Pillow opencv-python-headless imageio scikit-image matplotlib \
    pyproj opensimplex
fi

# Optional MuJoCo physics verifier (prebuilt wheel only)
if ! "${VENV_DIR}/bin/python" -c "import mujoco" >/dev/null 2>&1; then
  "${VENV_DIR}/bin/pip" install --only-binary=:all: mujoco || echo "Note: optional mujoco wheel unavailable; skipping."
fi

# 7. Install repo plugins (Godot 4.8 addons, BlenderGIS, Python GIS/solar, Web 3D deps)
if [ -f "tools/install_plugins.sh" ]; then
  bash tools/install_plugins.sh
fi

echo "Alterra game-dev environment ready."

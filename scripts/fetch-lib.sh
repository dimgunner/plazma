#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
mkdir -p lib

VUE_VERSION="3.5.13"
QUASAR_VERSION="2.16.0"
MATERIAL_ICONS_VERSION="1.13.12"

curl -fsSL -o lib/vue.global.prod.js \
  "https://cdn.jsdelivr.net/npm/vue@${VUE_VERSION}/dist/vue.global.prod.js"
curl -fsSL -o lib/quasar.umd.prod.js \
  "https://cdn.jsdelivr.net/npm/quasar@${QUASAR_VERSION}/dist/quasar.umd.prod.js"
curl -fsSL -o lib/quasar.prod.css \
  "https://cdn.jsdelivr.net/npm/quasar@${QUASAR_VERSION}/dist/quasar.prod.css"
curl -fsSL -o lib/ru.umd.prod.js \
  "https://cdn.jsdelivr.net/npm/quasar@${QUASAR_VERSION}/dist/lang/ru.umd.prod.js"
curl -fsSL -o lib/material-icons.woff2 \
  "https://cdn.jsdelivr.net/npm/material-icons@${MATERIAL_ICONS_VERSION}/iconfont/material-icons.woff2"

# Only the base Material Icons face is used; avoid shipping unused @font-face
# declarations and missing font files.
cat > lib/material-icons.css <<'CSS'
@font-face {
  font-family: "Material Icons";
  font-style: normal;
  font-weight: 400;
  font-display: block;
  src: url("./material-icons.woff2") format("woff2");
}
.material-icons {
  font-family: "Material Icons";
  font-weight: normal;
  font-style: normal;
  font-size: 24px;
  line-height: 1;
  letter-spacing: normal;
  text-transform: none;
  display: inline-block;
  white-space: nowrap;
  word-wrap: normal;
  direction: ltr;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  text-rendering: optimizeLegibility;
  font-feature-settings: "liga";
}
CSS

# Optional extension: client-side PDF generation.
if [ "${WITH_PDFMAKE:-0}" = "1" ]; then
  PDFMAKE_VERSION="0.2.12"
  curl -fsSL -o lib/pdfmake.min.js \
    "https://cdn.jsdelivr.net/npm/pdfmake@${PDFMAKE_VERSION}/build/pdfmake.min.js"
  curl -fsSL -o lib/vfs_fonts.js \
    "https://cdn.jsdelivr.net/npm/pdfmake@${PDFMAKE_VERSION}/build/vfs_fonts.js"
fi

cat > lib/LICENSES.md <<'MD'
# Bundled frontend dependencies

- Vue 3.5.13 — MIT — https://github.com/vuejs/core
- Quasar 2.16.0 (UMD runtime, CSS, Russian locale) — MIT — https://github.com/quasarframework/quasar
- Material Icons 1.13.12 (font + minimal CSS) — Apache-2.0 — https://github.com/google/material-design-icons
- pdfmake 0.2.12 (optional extension only) — MIT — https://github.com/bpampuch/pdfmake
MD

echo "lib/ updated"

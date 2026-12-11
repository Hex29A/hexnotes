#!/bin/sh
# Builds static/vendor/codemirror-<version>.<hash>.min.js in a throwaway Node container.
# The name carries a short content hash on purpose: vendor files are cache-first in the
# service worker, so a rebuild under the same name never reaches installed clients
# (1.49, rolled back in 1.51). After a build, point index.html and sw.js at the new name.
# Pinned versions live in package.json next to this script.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
docker run --rm -v "$here":/src -v "$root/static/vendor":/out -w /tmp node:22-alpine sh -c '
  cp /src/package.json /src/entry.js . &&
  npm install --silent --no-audit --no-fund &&
  ver=$(node -p "JSON.parse(require(\"fs\").readFileSync(\"node_modules/@codemirror/view/package.json\")).version") &&
  npx esbuild entry.js --bundle --minify --format=iife --global-name=CM \
    --legal-comments=none --outfile=/out/codemirror-$ver.tmp.js &&
  sum=$(sha256sum /out/codemirror-$ver.tmp.js | cut -c1-8) &&
  mv /out/codemirror-$ver.tmp.js /out/codemirror-$ver.$sum.min.js &&
  chown '"$(id -u):$(id -g)"' /out/codemirror-$ver.$sum.min.js &&
  ls -l /out/codemirror-$ver.$sum.min.js'

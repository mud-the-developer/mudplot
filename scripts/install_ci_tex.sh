#!/usr/bin/env bash
# Matplotlib measures PGF with XeLaTeX; the paper tests use the other engines.
set -euo pipefail
sudo apt-get update
sudo apt-get install -y \
  texlive-latex-base texlive-latex-recommended texlive-latex-extra texlive-pictures \
  texlive-xetex texlive-luatex texlive-bibtex-extra biber ghostscript

version=0.15.0
sha256=875fbbc9ab48560d7776088c608e0beee49197b57ab4a2f6c5385b2c661c842f
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
curl --retry 3 --retry-all-errors -fsSL -o tectonic.tar.gz \
  "https://github.com/tectonic-typesetting/tectonic/releases/download/tectonic%40${version}/tectonic-${version}-x86_64-unknown-linux-gnu.tar.gz"
printf '%s  tectonic.tar.gz\n' "$sha256" | sha256sum --check --strict
tar -xzf tectonic.tar.gz
sudo install -m 0755 tectonic /usr/local/bin/tectonic
tectonic --version

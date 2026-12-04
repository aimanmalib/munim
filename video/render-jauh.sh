#!/usr/bin/env bash
# Render the video OFF the build host (`berat`), then loudness-normalise + pin (JANA.json) with the house video kit.
#   python3 video/tangkap.py && python3 video/susun.py && <kit> video bina <repo> --semak-sahaja && bash video/render-jauh.sh
# Adapted from the author's BrokenSince entry (Apache-2.0, ADR 0009).
set -eu
V="$(cd "$(dirname "$0")" && pwd)"
ST="$(mktemp -d)"
trap 'rm -rf "$ST"' EXIT
mkdir -p "$ST/work/suara"
cp "$V/index.html" "$V/hyperframes.json" "$ST/"
cp -r "$V/assets" "$ST/"
cp "$V"/work/suara/*.mp3 "$ST/work/suara/"
cat > "$ST/render.sh" <<'IN'
(apt-get update -qq && apt-get install -y -qq ffmpeg) > $KELUAR/apt.log 2>&1
export HYPERFRAMES_NO_TELEMETRY=1
npx --yes hyperframes@0.9.52 render --output $KELUAR/mentah.mp4 --crf 18 > $KELUAR/render.log 2>&1
tail -5 $KELUAR/render.log
IN
OUT="$HOME/kolam-hasil/munim-render-$(date +%Y%m%d-%H%M%S)"
berat --resepi playwright --rangkaian --segera --jam 1 --dari "$ST" --ke "$OUT" -- 'bash render.sh'
test -s "$OUT/mentah.mp4"
berat --hanya hos --mem-gb 3 --cpu 2 -- "python3 -P -E $HOME/hackathon/pakej video akhir $(dirname "$V") --masuk $OUT/mentah.mp4 && python3 -P -E $HOME/hackathon/pakej video ukur $(dirname "$V")"
python3 "$V/srt.py"

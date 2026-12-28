#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
SDK="${ANDROID_HOME:-$HOME/android-sdk}"
BT="$SDK/build-tools/36.0.0"
PLATFORM="$SDK/platforms/android-36/android.jar"
BUILD="$DIR/build"
OUT="${1:-$DIR/GolOranAnalizi.apk}"
KS="${KEYSTORE_PATH:-$HOME/.android/gol-oran-analizi.jks}"
if [ -z "${KEYSTORE_PASS:-}" ]; then
  echo "Error: KEYSTORE_PASS environment variable must be set." >&2
  exit 1
fi
KS_PASS="$KEYSTORE_PASS"
KEY_ALIAS="${KEY_ALIAS:-goloran}"

rm -rf "$BUILD"
mkdir -p "$BUILD/res" "$BUILD/gen" "$BUILD/classes" "$BUILD/dex"

# 1. Compile resources
"$BT/aapt2" compile --dir "$DIR/res" -o "$BUILD/res.zip"
"$BT/aapt2" link "$BUILD/res.zip" \
  -I "$PLATFORM" \
  --manifest "$DIR/AndroidManifest.xml" \
  --java "$BUILD/gen" \
  -o "$BUILD/unaligned.apk"

# 2. Compile Java sources
javac --release 11 \
  -classpath "$PLATFORM" \
  -d "$BUILD/classes" \
  "$DIR/src/com/okira59/golorananalizi/MainActivity.java" \
  "$BUILD/gen/com/okira59/golorananalizi/R.java"

# 3. Convert to DEX
CLASS_FILES=()
while IFS= read -r -d '' f; do
  CLASS_FILES+=("$f")
done < <(find "$BUILD/classes" -name '*.class' -print0)
"$BT/d8" --release --min-api 24 \
  --lib "$PLATFORM" \
  --output "$BUILD/dex" \
  "${CLASS_FILES[@]}"

# 4. Pack classes.dex into APK
(cd "$BUILD/dex" && zip -q -u "$BUILD/unaligned.apk" classes.dex)

# 5. Zipalign
"$BT/zipalign" -f -p 4 "$BUILD/unaligned.apk" "$BUILD/aligned.apk"

# 6. Ensure signing keystore exists
mkdir -p "$(dirname "$KS")"
if [ ! -f "$KS" ]; then
  keytool -genkeypair -v -keystore "$KS" \
    -alias "$KEY_ALIAS" \
    -keyalg RSA -keysize 2048 -validity 10000 \
    -storepass "$KS_PASS" -keypass "$KS_PASS" \
    -dname "CN=Gol Oran Analizi, OU=Okira59, O=Okira59, L=Istanbul, C=TR" >/dev/null 2>&1
fi

# 7. Sign APK (v1 + v2 + v3)
"$BT/apksigner" sign \
  --ks "$KS" \
  --ks-key-alias "$KEY_ALIAS" \
  --ks-pass "pass:$KS_PASS" \
  --key-pass "pass:$KS_PASS" \
  --out "$OUT" \
  "$BUILD/aligned.apk"

"$BT/apksigner" verify --verbose "$OUT" | head -n 6
ls -lh "$OUT"

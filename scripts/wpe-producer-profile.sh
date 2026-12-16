#!/bin/sh
# Shared producer selection; profile is independent of CPU/ABI.
set -eu
profile=${CI_WPE_PROFILE-browser-only}
case "$profile" in
  browser-only) media=OFF; gbm=OFF; legacy=0 ;;
  sl101-media) media=ON; gbm=ON; legacy=1 ;;
  *) echo "invalid WPE producer profile: $profile" >&2; exit 2 ;;
esac
# Old flags are accepted only as consistent assertions, never as implicit selectors.
for value in "${CI_WPE_MEDIA-$legacy}" "${CI_WPE_GPU_GBM-$legacy}"; do
  [ "$value" = "$legacy" ] || {
    echo 'legacy media/GBM flag conflicts with CI_WPE_PROFILE' >&2; exit 2;
  }
done
case "${1:-}" in
  plan)
    printf 'producer_profile=%s\ncmake_media=%s\ncmake_gbm=%s\n' "$profile" "$media" "$gbm"
    ;;
  verify-cache)
    for feature in ENABLE_VIDEO ENABLE_WEB_AUDIO USE_GSTREAMER USE_GSTREAMER_GL USE_GBM USE_LIBDRM; do
      # Accept a disabled option which upstream leaves UNINITIALIZED, but
      # never accept a missing option or an enabled feature for browser-only.
      if grep -Fx "$feature:BOOL=$media" "$2" >/dev/null ||
         { [ "$media" = OFF ] && grep -Fx "$feature:UNINITIALIZED=OFF" "$2" >/dev/null; }; then
        printf '%s=%s\n' "$feature" "$media"
      else
        echo "WPE profile $profile: unexpected or missing $feature" >&2
        exit 2
      fi
    done
    ;;
  *) echo 'usage: wpe-producer-profile.sh plan|verify-cache CACHE' >&2; exit 2 ;;
esac

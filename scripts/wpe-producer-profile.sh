#!/bin/sh
# Shared producer selection; media defaults on, GBM remains separately opt-in.
set -eu
case "${CI_WPE_MEDIA-1}" in 0|1) ;; *) echo 'invalid media mode' >&2; exit 2 ;; esac
case "${CI_WPE_GPU_GBM-0}" in 0|1) ;; *) echo 'invalid GPU GBM mode' >&2; exit 2 ;; esac
case "${CI_WPE_ALLOW_NO_VIDEO_DIAGNOSTIC-0}" in 0|1) ;; *) echo 'invalid diagnostic mode' >&2; exit 2 ;; esac
default_profile=sl101-media
[ "${CI_WPE_MEDIA-1}" = 1 ] || default_profile=browser-only
profile=${CI_WPE_PROFILE-$default_profile}
case "$profile" in
  browser-only) media=OFF; expected=0 ;;
  sl101-media) media=ON; expected=1 ;;
  *) echo "invalid WPE producer profile: $profile" >&2; exit 2 ;;
esac
[ "${CI_WPE_MEDIA-$expected}" = "$expected" ] || {
  echo 'media flag conflicts with CI_WPE_PROFILE' >&2; exit 2;
}
gbm=OFF
[ "${CI_WPE_GPU_GBM-0}" = 0 ] || gbm=ON
if [ "$media" = OFF ]; then
  [ "${CI_WPE_ALLOW_NO_VIDEO_DIAGNOSTIC-0}" = 1 ] || {
    echo 'no-video build requires CI_WPE_ALLOW_NO_VIDEO_DIAGNOSTIC=1' >&2; exit 2;
  }
  [ "$gbm" = OFF ] || { echo 'GBM requires media profile' >&2; exit 2; }
fi
case "${1:-}" in
  plan)
    printf 'producer_profile=%s\ncmake_media=%s\ncmake_gbm=%s\n' "$profile" "$media" "$gbm"
    ;;
  verify-cache)
    for feature in ENABLE_VIDEO ENABLE_WEB_AUDIO USE_GSTREAMER USE_GSTREAMER_GL USE_GBM USE_LIBDRM; do
      case "$feature" in USE_GBM|USE_LIBDRM) want=$gbm ;; *) want=$media ;; esac
      if grep -Fx "$feature:BOOL=$want" "$2" >/dev/null ||
         { [ "$want" = OFF ] && grep -Fx "$feature:UNINITIALIZED=OFF" "$2" >/dev/null; }; then
        printf '%s=%s\n' "$feature" "$want"
      else
        echo "WPE profile $profile: unexpected or missing $feature" >&2
        exit 2
      fi
    done
    ;;
  *) echo 'usage: wpe-producer-profile.sh plan|verify-cache CACHE' >&2; exit 2 ;;
esac

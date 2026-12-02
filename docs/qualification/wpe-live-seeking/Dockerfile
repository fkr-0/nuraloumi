# Local pre-existing immutable verifier image, do not pull.
FROM nuraloumi-wpe-verifier-revision:20261202
RUN apt-get -o Acquire::Retries=0 -o Acquire::http::Timeout=30 update \
 && apt-get install -y --no-install-recommends \
 gstreamer1.0-tools=1.26.2-2 \
 gstreamer1.0-plugins-base=1.26.2-1+deb13u2 \
 gstreamer1.0-plugins-good=1.26.2-1+deb13u2 \
 gstreamer1.0-plugins-bad=1.26.2-3+deb13u3 \
 gstreamer1.0-libav=1.26.2-1+deb13u1 \
 ffmpeg=7:7.1.5-0+deb13u1 \
 && dpkg-query -W > /usr/local/share/live-seeking-packages.tsv

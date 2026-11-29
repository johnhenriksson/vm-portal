# ffmpeg (and Python for compose.py) from Ubuntu's own signed archive. Runs with no network.
FROM ubuntu:24.04@sha256:fe81560990fae86dc4743202b2cb4d3df98d0bcf949173cecef15ce1127ef852
# If Ubuntu's main servers can't be reached (an outage once stopped every deploy), use
# Canonical's Azure mirror instead. Only the address changes: apt still checks every index
# against Ubuntu's archive key (Signed-By in ubuntu.sources), so a mirror can't change packages.
# Error-Mode=any: without it, apt-get update only warns when it can't fetch an index.
RUN set -eu; \
    opts="-o APT::Update::Error-Mode=any -o Acquire::http::Timeout=20 -o Acquire::Retries=2"; \
    if ! apt-get update $opts; then \
      echo "Ubuntu's servers unreachable; using azure.archive.ubuntu.com"; \
      sed -i -e 's#http://archive.ubuntu.com/ubuntu/#http://azure.archive.ubuntu.com/ubuntu/#' \
             -e 's#http://security.ubuntu.com/ubuntu/#http://azure.archive.ubuntu.com/ubuntu/#' \
             /etc/apt/sources.list.d/ubuntu.sources; \
      grep -q '^Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg' /etc/apt/sources.list.d/ubuntu.sources; \
      apt-get update $opts; \
    fi; \
    apt-get install -y --no-install-recommends ffmpeg python3; \
    rm -rf /var/lib/apt/lists/*

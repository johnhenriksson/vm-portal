#!/bin/sh
# Check a built portal image: the built-in image definitions validate with the bundled Packer,
# and the OpenTofu modules (vSphere, Proxmox VE) validate with the bundled providers.
# Used by CI and by the release workflow. Usage: build/check-image.sh IMAGE
set -eu
image=${1:?usage: $0 IMAGE}

docker run --rm -e DATA_DIR=/tmp/d -e PYTHONPATH=/app --entrypoint python "$image" -c "
from app import editor, images
for img in images.catalog():
    assert img.usable, (img.id, img.error)
    ok, out = editor.packer_check(img)  # syntax, then with the portal's variables
    print(img.id, out)
    assert ok
"

docker run --rm --entrypoint sh "$image" -ec '
for m in vm proxmox; do
  cp -r /app/terraform/$m /tmp/$m
  tofu -chdir=/tmp/$m init -input=false -backend=false > /dev/null
  tofu -chdir=/tmp/$m validate
done'

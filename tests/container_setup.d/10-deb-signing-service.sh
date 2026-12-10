#!/bin/sh
# Creates the release signing service "squeezer_deb_signing" that the deb_publication test uses:
# an unprotected gpg key in the pulp user's home and a script that signs with it.

set -eu

"${CONTAINER_RUNTIME}" exec -i -u pulp "${PULP_CONTAINER:-pulp-ephemeral}" sh -eu <<'SETUP'
export GNUPGHOME=/var/lib/pulp/.gnupg
if [ -e /var/lib/pulp/deb-sign.sh ]
then
  exit 0
fi
mkdir -p -m 700 "${GNUPGHOME}"
gpg --batch --passphrase '' --quick-gen-key 'squeezer test <squeezer@example.org>' ed25519 sign never 2>/dev/null
cat > /var/lib/pulp/deb-sign.sh <<'SCRIPT'
#!/bin/sh
set -eu
release="$(readlink -f "$1")"
dir="$(dirname "${release}")"
gpg --batch --yes --armor --local-user "${PULP_SIGNING_KEY_FINGERPRINT}" \
  --detach-sign --output "${dir}/Release.gpg" "${release}"
gpg --batch --yes --armor --local-user "${PULP_SIGNING_KEY_FINGERPRINT}" \
  --clearsign --output "${dir}/InRelease" "${release}"
printf '{"signatures": {"inline": "%s", "detached": "%s"}}\n' "${dir}/InRelease" "${dir}/Release.gpg"
SCRIPT
chmod 755 /var/lib/pulp/deb-sign.sh
fingerprint="$(gpg --list-keys --with-colons | awk -F: '/^fpr/ {print $10; exit}')"
pulpcore-manager add-signing-service --class deb:AptReleaseSigningService \
  squeezer_deb_signing /var/lib/pulp/deb-sign.sh "${fingerprint}"
SETUP

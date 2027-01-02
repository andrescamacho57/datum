#!/usr/bin/env bash
# make_refresh_key.sh: make the key that lets the nightly refresh on Railway into Snowflake.
#
#     bash scripts/make_refresh_key.sh
#
# A key has two halves. Snowflake gets the public half, which only recognizes the other one and is no secret. The private
# half is the secret: this script puts it on the clipboard, for you to paste into Railway, and nowhere else. It is never
# printed and never written to a file, and it is not in the list of running programs.
#
# Run it again to change the key. The old one stops working at once, so paste the new one right away.
# A program that keeps a history of the clipboard would keep the key too, so switch such a program off first.
# It needs snowflake/34_refresh_login.sql to have run, and the "datum" connection of the `snow` program.

{ set +x; } 2>/dev/null                 # `bash -x` would print the secret
set -euo pipefail

user="datum_refresh_svc"
unset private secret                     # a variable that the terminal hands on would reach the other programs too

for program in openssl snow pbcopy; do
  command -v "$program" >/dev/null || { echo "$program is not installed here, so no key was made." >&2; exit 1; }
done

private="$(openssl genrsa 2048 2>/dev/null | openssl pkcs8 -topk8 -nocrypt 2>/dev/null)"
one_line() { grep -v -- '-----' | tr -d '\n'; }       # a key file without its first and last line, which is how both programs read it
public="$(printf '%s\n' "$private" | openssl rsa -pubout 2>/dev/null | one_line)"
secret="$(printf '%s\n' "$private" | one_line)"
if [ "${#public}" -lt 300 ] || [ "${#secret}" -lt 1500 ]; then
  echo "openssl made no usable key, so nothing was changed." >&2
  exit 1
fi

echo "1. Giving Snowflake the public half, and asking for the account's name:"
snow sql -c datum -q "USE ROLE USERADMIN; ALTER USER $user SET RSA_PUBLIC_KEY = '$public'; SELECT CURRENT_ORGANIZATION_NAME() || '-' || CURRENT_ACCOUNT_NAME() AS account;"

trap 'printf "" | pbcopy' EXIT          # also when it is stopped with Ctrl+C
printf '%s' "$secret" | pbcopy
echo
echo "2. The private half is on your clipboard. On Railway, open the service called refresh, then Variables, then New Variable:"
echo "       name:   DBT_ENV_SECRET_SNOWFLAKE_KEY"
echo "       value:  paste (Cmd+V)"
echo "   Paste it nowhere else."
printf "3. Press Enter here once Railway has it, and I empty the clipboard: "
read -r _ || true
printf '' | pbcopy
trap - EXIT
echo "The clipboard is empty."

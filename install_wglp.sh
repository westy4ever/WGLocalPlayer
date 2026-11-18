#!/bin/sh
# WG Local Player installer / updater for Enigma2 (OpenATV)
#
#   wglp-update                 the latest version from GitHub (the repo is
#                               private: it uses /etc/wgplayer_github_token)
#   wglp-update --check         only say which version is installed / is latest
#   sh install_wglp.sh /tmp/wglp.tar.gz     from a file copied to the box
#
#   Add --no-restart to skip the Enigma2 restart at the end.
#
# What it does:
#   1. downloads the latest version (or takes the file you give it)
#   2. checks it: the plugin's files are there and every Python file compiles
#      on this box -- if not, NOTHING is changed
#   3. installs over the old copy (its state lives in /etc/enigma2 and is kept),
#      writes installed_commit.txt and wglp-update
#   4. restarts Enigma2

REPO="westy4ever/WGLocalPlayer"
BRANCH="main"
TARGET="${WGLP_TARGET:-/usr/lib/enigma2/python/Plugins/Extensions/WGLocalPlayer}"
BIN="${WGLP_BIN:-/usr/bin/wglp-update}"
WORK="${WGLP_WORK:-/tmp/wglp_install}"

SOURCE=""
RESTART=1
CHECK=0
for arg in "$@"; do
    case "$arg" in
        --no-restart) RESTART=0 ;;
        --check) CHECK=1 ;;
        *) SOURCE="$arg" ;;
    esac
done

say()  { echo "[WGLocalPlayer] $*"; }
fail() { echo "[WGLocalPlayer] ERROR: $*"; rm -rf "$WORK"; exit 1; }

T=""
for F in /etc/wgplayer_github_token /etc/novaplay_github_token; do
    [ -z "$T" ] && [ -s "$F" ] && T=$(tr -d ' \r\n' < "$F")
done

get() {   # get URL OUTFILE [accept] -- retries, so a flaky link rides through
    A="${3:-application/vnd.github+json}"
    i=1
    while [ "$i" -le 3 ]; do
        if command -v curl >/dev/null 2>&1; then
            if [ -n "$T" ]; then
                curl -fsSL --max-time 300 -H "Authorization: Bearer $T" -H "Accept: $A" -H "User-Agent: WGLocalPlayer" -o "$2" "$1" && return 0
            else
                curl -fsSL --max-time 300 -H "Accept: $A" -H "User-Agent: WGLocalPlayer" -o "$2" "$1" && return 0
            fi
        else
            if [ -n "$T" ]; then
                wget -q -T 300 --header="Authorization: Bearer $T" --header="Accept: $A" -O "$2" "$1" && return 0
            else
                wget -q -T 300 --header="Accept: $A" -O "$2" "$1" && return 0
            fi
        fi
        i=$((i + 1)); [ "$i" -le 3 ] && sleep 3
    done
    return 1
}

PY=python3; command -v python3 >/dev/null 2>&1 || PY=python
INSTALLED=$(cat "$TARGET/installed_commit.txt" 2>/dev/null | tr -d ' \r\n')

rm -rf "$WORK"; mkdir -p "$WORK/src" || fail "cannot create $WORK"

# -- 1. the files --------------------------------------------------------
SHA=""
if [ -z "$SOURCE" ]; then
    get "https://api.github.com/repos/$REPO/commits/$BRANCH" "$WORK/head.json" 2>/dev/null
    SHA=$($PY -c 'import json,sys; print(json.load(open(sys.argv[1])).get("sha",""))' "$WORK/head.json" 2>/dev/null)
    if [ -z "$SHA" ]; then
        [ -n "$T" ] || fail "no GitHub token on the box (/etc/wgplayer_github_token)"
        fail "GitHub did not answer: the token may be expired, or not allowed to read WGLocalPlayer"
    fi
    if [ "$CHECK" = 1 ]; then
        say "installed: ${INSTALLED:-unknown}"
        say "latest:    $SHA"
        case "$SHA" in "$INSTALLED"*) [ -n "$INSTALLED" ] && say "up to date" ;; esac
        rm -rf "$WORK"; exit 0
    fi
    say "Downloading WG Local Player ${SHA%${SHA#???????}} ..."
    get "https://api.github.com/repos/$REPO/tarball/$SHA" "$WORK/wglp.tar.gz" 2>/dev/null \
        || fail "the download failed (internet, or the token cannot read WGLocalPlayer)"
    SOURCE="$WORK/wglp.tar.gz"
else
    say "Downloading: no, using $SOURCE"
fi

[ -s "$SOURCE" ] || fail "$SOURCE is empty or missing"
case "$SOURCE" in
    *.zip) unzip -q "$SOURCE" -d "$WORK/src" || fail "cannot unpack $SOURCE" ;;
    *) tar xzf "$SOURCE" -C "$WORK/src" || fail "cannot unpack $SOURCE" ;;
esac
TOP=""
for x in "$WORK/src"/*; do [ -d "$x" ] && TOP="$x" && break; done
[ -n "$TOP" ] || fail "the download is not one folder"
if [ -z "$SHA" ]; then                      # from a file: the folder name ends in the commit
    SHA=$(basename "$TOP" | sed -n 's/.*-\([0-9a-f]\{7,40\}\)$/\1/p')
fi

# -- 2. check it before anything is touched ------------------------------
say "Checking the Python files ..."
for need in plugin.py player/nova/__init__.py ui/wg_browser.py; do
    [ -f "$TOP/$need" ] || fail "the download has no $need -- nothing was changed"
done
BAD=$($PY - "$TOP" "$WORK/check.pyc" <<'PYEOF'
import os, sys, py_compile
top, cfile = sys.argv[1], sys.argv[2]
bad = []
for root, _d, fs in os.walk(top):
    for f in fs:
        if f.endswith(".py"):
            p = os.path.join(root, f)
            try:
                py_compile.compile(p, cfile=cfile, doraise=True)
            except py_compile.PyCompileError:
                bad.append(os.path.relpath(p, top))
print(" ".join(bad[:5]))
PYEOF
) || fail "Python could not check the files"
[ -z "$BAD" ] || fail "these files don't compile on this box: $BAD -- nothing was changed"

# -- 3. install ----------------------------------------------------------
say "Installing to $TARGET ..."
mkdir -p "$TARGET" || fail "cannot create $TARGET"
cp -a "$TOP/." "$TARGET/" || fail "copying the files failed"
[ -n "$SHA" ] && echo "$SHA" > "$TARGET/installed_commit.txt"
if [ -f "$TOP/wglp-update" ]; then
    cp "$TOP/wglp-update" "$BIN" 2>/dev/null && chmod 755 "$BIN" 2>/dev/null
fi
rm -rf "$WORK"
say "Done: WG Local Player ${SHA:-?} installed. Next time just type:  wglp-update"

# -- 4. restart ----------------------------------------------------------
if [ "$RESTART" = 1 ]; then
    say "Restarting Enigma2 ..."
    killall -9 enigma2 2>/dev/null
fi
exit 0

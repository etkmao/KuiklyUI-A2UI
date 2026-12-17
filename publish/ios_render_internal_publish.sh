#!/bin/sh
set -eu

usage() {
    cat <<'EOF'
Usage: sh publish/ios_render_internal_publish.sh [prepare|publish]

Required environment:
  A2UI_VERSION             CocoaPods version, e.g. 1.0.1
  KUIKLY_VERSION           Exact KuiklyIOSRender version, e.g. 2.30.0-beta
  A2UI_POD_SOURCE_GIT       Source Git URL accessible to iOS consumers

Required for publish:
  POD_SPECS_REPO_URL       Writable private Specs Git URL
  GIT_AUTHOR_NAME          CI commit author
  GIT_AUTHOR_EMAIL         CI commit author email

Optional environment:
  A2UI_POD_SOURCE_TAG       Existing source tag (default: A2UI_VERSION)
  POD_SPECS_BRANCH         Specs branch (default: remote default branch)

prepare (default) only generates build/podspec/<version>/KuiklyA2UIIOSRender.podspec.
publish checks the source tag, then commits and pushes the generated spec.
Git credentials must be configured by CI, not embedded in this script or URLs.
The Specs repository must use <pod>/<version>/<pod>.podspec layout and allow
Git publication. iOS lint/build validation belongs on a macOS runner.
EOF
}

fail() {
    printf '%s\n' "$*" >&2
    exit 1
}

[ "$#" -le 1 ] || { usage >&2; exit 1; }
MODE="${1:-prepare}"
case "$MODE" in
    prepare|publish) ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 1 ;;
esac

: "${A2UI_VERSION:?Set A2UI_VERSION to the CocoaPods release version}"
: "${KUIKLY_VERSION:?Set KUIKLY_VERSION to the published KuiklyIOSRender version}"
: "${A2UI_POD_SOURCE_GIT:?Set A2UI_POD_SOURCE_GIT to the source repository URL}"
export A2UI_VERSION KUIKLY_VERSION A2UI_POD_SOURCE_GIT
A2UI_POD_SOURCE_TAG="${A2UI_POD_SOURCE_TAG:-$A2UI_VERSION}"
export A2UI_POD_SOURCE_TAG

command -v python3 >/dev/null 2>&1 || fail 'python3 is required'
SCRIPT_DIR="$(CDPATH= cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(CDPATH= cd "$SCRIPT_DIR/.." && pwd)"
POD_NAME=KuiklyA2UIIOSRender

python3 - "$PROJECT_DIR" <<'PY'
import os
from pathlib import Path
import re
import sys


def fail(message):
    sys.exit(message)


def ruby_string(value):
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


version_pattern = r"[0-9]+(?:\.[0-9]+){2,}(?:-[A-Za-z][A-Za-z0-9]*(?:[.-][A-Za-z0-9]+)*)?"
for key in ("A2UI_VERSION", "KUIKLY_VERSION"):
    value = os.environ[key]
    if not re.fullmatch(version_pattern, value) or value.upper().endswith("-SNAPSHOT"):
        fail(f"{key} must be a CocoaPods release version without a Kotlin suffix or -SNAPSHOT")

for key in ("A2UI_POD_SOURCE_GIT", "A2UI_POD_SOURCE_TAG"):
    value = os.environ[key]
    if value.startswith("-") or any(character.isspace() or ord(character) < 32 for character in value):
        fail(f"Invalid {key}")

root = Path(sys.argv[1])
content = (root / "KuiklyA2UIIOSRender.podspec").read_text()
version = os.environ["A2UI_VERSION"]
kuikly_version = os.environ["KUIKLY_VERSION"]
source = os.environ["A2UI_POD_SOURCE_GIT"]
tag = os.environ["A2UI_POD_SOURCE_TAG"]

replacements = (
    (r"^[ \t]*spec\.version[ \t]*=.*$", f"  spec.version          = {ruby_string(version)}"),
    (r"^[ \t]*spec\.source[ \t]*=.*$",
     f"  spec.source           = {{ :git => {ruby_string(source)}, :tag => {ruby_string(tag)} }}"),
    (r"^[ \t]*_kuikly_version[ \t]*=.*$", f"  _kuikly_version = {ruby_string(kuikly_version)}"),
)
for pattern, replacement in replacements:
    content, count = re.subn(pattern, lambda match: replacement, content, flags=re.MULTILINE)
    if count != 1:
        fail(f"Expected exactly one podspec field matching {pattern}; found {count}")

if re.search(r"\bENV\s*(?:\[|\.)", content):
    fail("The published podspec must not depend on the consumer's environment")
if not re.search(r"spec\.dependency\s+'KuiklyIOSRender',\s*_kuikly_version", content):
    fail("Expected the internal KuiklyIOSRender dependency")

output = root / "build" / "podspec" / version / "KuiklyA2UIIOSRender.podspec"
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(content)
print(f"Generated: {output}")
PY

OUTPUT_DIR="$PROJECT_DIR/build/podspec/$A2UI_VERSION"
OUTPUT_SPEC="$OUTPUT_DIR/$POD_NAME.podspec"
printf 'Pod: %s (%s); dependency: KuiklyIOSRender (= %s)\n' "$POD_NAME" "$A2UI_VERSION" "$KUIKLY_VERSION"
[ "$MODE" = publish ] || exit 0

: "${POD_SPECS_REPO_URL:?Set POD_SPECS_REPO_URL to the private Specs repository URL}"
: "${GIT_AUTHOR_NAME:?Set GIT_AUTHOR_NAME for the CI commit}"
: "${GIT_AUTHOR_EMAIL:?Set GIT_AUTHOR_EMAIL for the CI commit}"
export GIT_AUTHOR_NAME GIT_AUTHOR_EMAIL
GIT_COMMITTER_NAME="${GIT_COMMITTER_NAME:-$GIT_AUTHOR_NAME}"
GIT_COMMITTER_EMAIL="${GIT_COMMITTER_EMAIL:-$GIT_AUTHOR_EMAIL}"
export GIT_COMMITTER_NAME GIT_COMMITTER_EMAIL
export GIT_TERMINAL_PROMPT=0
command -v git >/dev/null 2>&1 || fail 'git is required'
case "$POD_SPECS_REPO_URL" in
    -*) fail 'Invalid POD_SPECS_REPO_URL' ;;
esac
git check-ref-format "refs/tags/$A2UI_POD_SOURCE_TAG" >/dev/null || fail 'Invalid source tag'
git ls-remote --exit-code --refs "$A2UI_POD_SOURCE_GIT" "refs/tags/$A2UI_POD_SOURCE_TAG" >/dev/null || fail 'Source tag is missing or the source repository is inaccessible; publish the source tag first'

WORK_DIR="$(mktemp -d "$OUTPUT_DIR/specs-work.XXXXXX")"
cleanup() {
    rm -rf "$WORK_DIR"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

if [ -n "${POD_SPECS_BRANCH:-}" ]; then
    git check-ref-format "refs/heads/$POD_SPECS_BRANCH" >/dev/null || fail 'Invalid POD_SPECS_BRANCH'
    git clone --depth 1 --single-branch --branch "$POD_SPECS_BRANCH" -- "$POD_SPECS_REPO_URL" "$WORK_DIR/specs"
else
    git clone --depth 1 --single-branch -- "$POD_SPECS_REPO_URL" "$WORK_DIR/specs"
fi

REPO_DIR="$WORK_DIR/specs"
BRANCH="$(git -C "$REPO_DIR" symbolic-ref --short HEAD)"
SPEC_PATH="$POD_NAME/$A2UI_VERSION/$POD_NAME.podspec"
DEST_DIR="$REPO_DIR/$POD_NAME/$A2UI_VERSION"
if [ -e "$DEST_DIR" ]; then
    if [ -f "$DEST_DIR/$POD_NAME.podspec" ] && [ ! -e "$DEST_DIR/$POD_NAME.podspec.json" ] && cmp -s "$OUTPUT_SPEC" "$DEST_DIR/$POD_NAME.podspec"; then
        printf 'Already published: %s (%s); no changes\n' "$POD_NAME" "$A2UI_VERSION"
        exit 0
    fi
    fail "Version $A2UI_VERSION already exists with different content; publish a new version"
fi

mkdir -p "$DEST_DIR"
cp "$OUTPUT_SPEC" "$DEST_DIR/$POD_NAME.podspec"
git -C "$REPO_DIR" add -- "$SPEC_PATH"
git -C "$REPO_DIR" commit -m "[Add] $POD_NAME ($A2UI_VERSION)" -- "$SPEC_PATH"
git -C "$REPO_DIR" push origin "HEAD:refs/heads/$BRANCH"
printf 'Published: %s (%s)\n' "$POD_NAME" "$A2UI_VERSION"

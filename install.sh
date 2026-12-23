#!/usr/bin/env sh
# Install the multi-model-debate Agent Skill into Antigravity, Codex, a workspace, or a custom path.
# Usage:
#   ./install.sh --target antigravity [--dry-run] [--force]
#   ./install.sh --target codex [--force]
#   ./install.sh --target workspace --workspace /path/to/repo [--force]
#   ./install.sh --target custom --dest /path/to/skills/multi-model-debate [--force]

set -eu

TARGET="antigravity"
WORKSPACE=""
CUSTOM_DEST=""
FORCE=0
DRY_RUN=0

while [ "$#" -gt 0 ]; do
  case "$1" in
    --target)
      [ "$#" -ge 2 ] || { printf 'ERROR: --target requires a value.\n' >&2; exit 2; }
      TARGET="$2"
      shift 2
      ;;
    --workspace)
      [ "$#" -ge 2 ] || { printf 'ERROR: --workspace requires a value.\n' >&2; exit 2; }
      WORKSPACE="$2"
      shift 2
      ;;
    --dest)
      [ "$#" -ge 2 ] || { printf 'ERROR: --dest requires a value.\n' >&2; exit 2; }
      CUSTOM_DEST="$2"
      shift 2
      ;;
    --force)
      FORCE=1
      shift
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    -h|--help)
      sed -n '2,8p' "$0"
      exit 0
      ;;
    *)
      printf 'ERROR: Unknown option: %s\n' "$1" >&2
      exit 2
      ;;
  esac
done

SCRIPT_DIR="$(CDPATH= cd -P -- "$(dirname -- "$0")" && pwd -P)"
SOURCE_DIR="$SCRIPT_DIR/skills/multi-model-debate"

if [ ! -f "$SOURCE_DIR/SKILL.md" ]; then
  printf 'ERROR: Skill source not found at %s\n' "$SOURCE_DIR" >&2
  exit 2
fi

case "$TARGET" in
  antigravity)
    if [ -z "${HOME:-}" ]; then
      printf 'ERROR: HOME environment variable is not set.\n' >&2
      exit 2
    fi
    DEST_DIR="$HOME/.gemini/config/skills/multi-model-debate"
    ;;
  codex)
    if [ -z "${HOME:-}" ]; then
      printf 'ERROR: HOME environment variable is not set.\n' >&2
      exit 2
    fi
    DEST_DIR="$HOME/.codex/skills/multi-model-debate"
    ;;
  workspace)
    if [ -z "$(printf '%s' "$WORKSPACE" | tr -d ' \t')" ]; then
      printf 'ERROR: --workspace is required when --target workspace is used.\n' >&2
      exit 2
    fi
    DEST_DIR="$WORKSPACE/.agents/skills/multi-model-debate"
    ;;
  custom)
    if [ -z "$(printf '%s' "$CUSTOM_DEST" | tr -d ' \t')" ]; then
      printf 'ERROR: --dest is required when --target custom is used.\n' >&2
      exit 2
    fi
    DEST_DIR="$CUSTOM_DEST"
    ;;
  *)
    printf 'ERROR: Invalid --target "%s" (expected antigravity|codex|workspace|custom)\n' "$TARGET" >&2
    exit 2
    ;;
esac

# Strip trailing slashes (preserving root "/") so cp -R works portably across GNU/BSD
while [ "$DEST_DIR" != "/" ]; do
  case "$DEST_DIR" in
    */) DEST_DIR="${DEST_DIR%/}" ;;
    *) break ;;
  esac
done

resolve_path() {
  p="$1"
  case "$p" in
    /*) ;;
    *) p="$(pwd -P)/$p" ;;
  esac
  set -f
  IFS=/
  norm=""
  for comp in $p; do
    case "$comp" in
      ""|".") ;;
      "..")
        if [ -n "$norm" ]; then
          norm="${norm%/*}"
        fi
        ;;
      *) norm="$norm/$comp" ;;
    esac
  done
  [ -n "$norm" ] || norm="/"

  cur="$norm"
  tail_parts=""
  while [ ! -d "$cur" ]; do
    base="${cur##*/}"
    parent="${cur%/*}"
    [ -n "$parent" ] || parent="/"
    if [ "$parent" = "$cur" ]; then
      break
    fi
    if [ -z "$tail_parts" ]; then
      tail_parts="$base"
    else
      tail_parts="$base/$tail_parts"
    fi
    cur="$parent"
  done
  phys="$(CDPATH= cd -P -- "$cur" && pwd -P)"
  if [ -z "$tail_parts" ]; then
    printf '%s\n' "$phys"
  elif [ "$phys" = "/" ]; then
    printf '/%s\n' "$tail_parts"
  else
    printf '%s/%s\n' "$phys" "$tail_parts"
  fi
}

RESOLVED_DEST="$(resolve_path "$DEST_DIR")"
if [ "$RESOLVED_DEST" = "$SOURCE_DIR" ]; then
  printf 'ERROR: Destination cannot be the same directory as the skill source: %s\n' "$DEST_DIR" >&2
  exit 2
fi
case "$RESOLVED_DEST" in
  "$SOURCE_DIR"/*)
    printf 'ERROR: Destination cannot be inside the skill source directory: %s\n' "$DEST_DIR" >&2
    exit 2
    ;;
esac
if [ "$RESOLVED_DEST" = "/" ]; then
  printf 'ERROR: Destination cannot be an ancestor of the skill source directory: %s\n' "$DEST_DIR" >&2
  exit 2
fi
case "$SOURCE_DIR" in
  "$RESOLVED_DEST"/*)
    printf 'ERROR: Destination cannot be an ancestor of the skill source directory: %s\n' "$DEST_DIR" >&2
    exit 2
    ;;
esac

printf 'Source: %s\n' "$SOURCE_DIR"
printf 'Target: %s\n' "$DEST_DIR"

if [ "$DRY_RUN" -eq 1 ]; then
  if [ -e "$DEST_DIR" ] || [ -L "$DEST_DIR" ]; then
    printf '[DRY-RUN] Destination exists: true (force=%s). No files modified.\n' "$FORCE"
  else
    printf '[DRY-RUN] Destination exists: false (force=%s). No files modified.\n' "$FORCE"
  fi
  exit 0
fi

if [ -e "$DEST_DIR" ] || [ -L "$DEST_DIR" ]; then
  if [ "$FORCE" -ne 1 ]; then
    printf 'ERROR: Destination already exists: %s. Re-run with --force to replace it.\n' "$DEST_DIR" >&2
    exit 1
  fi
fi

PARENT_DIR="$(dirname -- "$DEST_DIR")"
mkdir -p -- "$PARENT_DIR"
if [ "$PARENT_DIR" = "/" ]; then
  STAGE_TEMPLATE="/.multi-model-debate-stage.XXXXXX"
else
  STAGE_TEMPLATE="${PARENT_DIR}/.multi-model-debate-stage.XXXXXX"
fi
STAGE_PARENT="$(mktemp -d "$STAGE_TEMPLATE")"
trap 'rm -rf -- "$STAGE_PARENT"' EXIT INT TERM

STAGE_PAYLOAD="$STAGE_PARENT/payload"
cp -R -- "$SOURCE_DIR" "$STAGE_PAYLOAD"
find "$STAGE_PAYLOAD" -type d -name '__pycache__' -prune -exec rm -rf -- {} +
find "$STAGE_PAYLOAD" -type f \( -name '*.pyc' -o -name '*.pyo' \) -exec rm -f -- {} +

if [ -e "$DEST_DIR" ] || [ -L "$DEST_DIR" ]; then
  rm -rf -- "$DEST_DIR"
fi
mv -- "$STAGE_PAYLOAD" "$DEST_DIR"
rm -rf -- "$STAGE_PARENT"
trap - EXIT INT TERM

printf 'Installed multi-model-debate skill to: %s\n' "$DEST_DIR"
printf 'Next step: run python3 "%s/scripts/debate_guard.py" preflight\n' "$DEST_DIR"

#!/bin/sh
set -eu

SOURCE_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
INSTALL_DIR="$HOME/.local/opt/loopclip"
APPLICATIONS_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/256x256/apps"
APP_PATH="$INSTALL_DIR/LoopClip"

if [ ! -x "$SOURCE_DIR/LoopClip" ]; then
    echo "LoopClip executable is missing or is not executable." >&2
    exit 1
fi

if [ ! -f "$SOURCE_DIR/loopclip.png" ]; then
    echo "LoopClip icon is missing: $SOURCE_DIR/loopclip.png" >&2
    exit 1
fi

mkdir -p "$INSTALL_DIR" "$APPLICATIONS_DIR" "$ICON_DIR"
install -m 0755 "$SOURCE_DIR/LoopClip" "$APP_PATH"
install -m 0644 "$SOURCE_DIR/loopclip.png" "$ICON_DIR/loopclip.png"

# Desktop Entry files require spaces and backslashes in Exec paths to be
# escaped rather than shell-quoted.
DESKTOP_EXEC=$(printf '%s' "$APP_PATH" | sed 's/\\/\\\\/g; s/ /\\ /g')
cat > "$APPLICATIONS_DIR/loopclip.desktop" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=LoopClip
Comment=Create seamless looping videos from YouTube and local files
Exec=$DESKTOP_EXEC
Icon=loopclip
Terminal=false
Categories=AudioVideo;Video;Utility;
StartupNotify=true
EOF
chmod 0644 "$APPLICATIONS_DIR/loopclip.desktop"

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPLICATIONS_DIR" >/dev/null 2>&1 || true
fi

echo "LoopClip has been installed for this user."
echo "You can launch it from your desktop's application menu."
echo "Application: $APP_PATH"

# LoopClip for Linux

This is the native Linux desktop build of LoopClip. It provides the same
CustomTkinter graphical application and processing features as the Windows
version.

## Supported systems

- Debian 12 or Debian 13, 64-bit (x86_64).
- Other reasonably recent x86_64 Linux distributions may also work.

The executable is built on Ubuntu 22.04 to keep its glibc requirement older
than the Debian 12/13 runtime. Linux executables are not generally portable
to older glibc releases than the system used to build them.

## Install

1. Install FFmpeg and FFprobe:

   ```bash
   sudo apt update
   sudo apt install ffmpeg
   ```

2. Extract the downloaded `LoopClip-Linux-x86_64.tar.gz` archive.

3. Open a terminal in the extracted `LoopClip-Linux` folder and run:

   ```bash
   sh install-linux.sh
   ```

4. Launch **LoopClip** from your desktop's application menu.

The installer copies the application into `~/.local/opt/loopclip` and creates
a desktop-menu entry and icon for the current user. It does not require root
permissions and does not change the Windows installation.

## Clipboard integration

Automatic clipboard detection uses the desktop clipboard. For best
background clipboard support, install the clipboard utility for your session:

- X11: `sudo apt install xclip`
- Wayland: `sudo apt install wl-clipboard`

Normal copy and paste inside the application remains available through the
GUI even when these optional utilities are not installed.

## FFmpeg and encoding

FFmpeg is deliberately not bundled. LoopClip uses the system `ffmpeg` and
`ffprobe` commands for downloads, video inspection, trimming, encoding and
HDR-to-SDR conversion. The About dialog reports the detected FFmpeg version.

An NVIDIA GPU is optional. NVENC is tested at startup when available; CPU
encoding remains the fallback.

## Settings and files

LoopClip stores its Linux settings under `~/.loopclip`. Your output folder,
queue preferences, yt-dlp update preference and other application settings
are kept separately from the Windows installation.

The app does not modify source videos unless you explicitly choose the
existing processing or cleanup options in the interface.

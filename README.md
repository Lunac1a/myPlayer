# My Player

桌面上的「正在播放」。自动跟随音乐或视频，显示封面、标题、歌手和进度，不接管播放。

**[下载 Windows x64 精简版](https://github.com/Lunac1a/myPlayer/releases/latest/download/MyPlayer-Windows-x64.exe)** · [更新记录](https://github.com/Lunac1a/myPlayer/releases) · [English](#english)

<img src="UI/preview.png" width="540" alt="同一首歌在黑胶唱片、浅色玻璃和透明字幕三种样式下的显示效果">

## 使用

双击 `MyPlayer-Windows-x64.exe`，无需安装 Python。先开小窗或先开播放器都可以。播放一首歌，小窗就会自动更新。

精简版是默认发行版，只减少打包时附带的文件，保留全部显示样式和封面格式。更新时先退出旧版，再启动新文件，原有设置会自动沿用。

- **拖动小窗**调整位置，点击右上角的图钉切换置顶。位置、样式和置顶状态会保留到下次启动。
- **点击 ⋯ 或右键**切换黑胶唱片、浅色玻璃和透明字幕，或退出。透明字幕模式下，鼠标移入才显示按钮。
- 动画跟随窗口所在屏幕的刷新率。长标题自动滚动，静止待机时停止动画。浅色玻璃的波形表示播放进度，不是实时音频频谱。

## 播放来源

| 来源 | 显示方式 |
| --- | --- |
| Apple Music（Windows） | 自动读取系统媒体信息，无需 API 密钥。 |
| QQ 音乐、网易云音乐 | 优先使用系统媒体信息；没有可用会话时尝试读取可见窗口标题。 |
| 其他播放器与浏览器 | 取决于应用是否向 Windows 发布媒体信息。 |

优先显示正在播放的内容。多个应用同时播放时，优先跟随 Windows 当前媒体应用。只有暂停的会话时，尽量保留刚才显示的曲目。

窗口标题本身不能提供准确进度或暂停状态。播放器没有提供时间轴时，小窗隐藏进度；没有封面时使用默认插画。仅在 QQ 音乐或网易云音乐缺少封面时，程序可能用歌名和歌手向对应平台查询封面。

## English

My Player is a read-only now-playing widget for Windows. [Download the standalone x64 Slim build](https://github.com/Lunac1a/myPlayer/releases/latest/download/MyPlayer-Windows-x64.exe), launch it and play music or video. It follows Windows media sessions automatically, including Apple Music. Drag to move, click the pin to stay on top, or use **⋯** to switch between Vinyl, Glass and Overlay or exit. Hover to reveal Overlay controls.

Available metadata depends on the player. QQ Music and NetEase Cloud Music also support a window-title fallback. If either lacks artwork, the widget may send the title and artist to that service for a cover lookup.

## Run from source

Tested on Windows 11 with Python 3.12 x64. From the repository root in PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python main.py
.\.venv\Scripts\python -m unittest discover -s tests -v
```

## Build for Windows

Use the checked-in `MyPlayer.spec` for every Windows release. It creates the icon and builds the standalone Slim executable:

```powershell
.\.venv\Scripts\python -m pip install pyinstaller==6.22.3
.\.venv\Scripts\python -m PyInstaller MyPlayer.spec
```

Upload `dist/MyPlayer-Windows-x64.exe` with this exact filename so the download links above follow the latest release. Put the version in the release tag.

The Slim build keeps the original artwork and all Qt image decoders. It skips Python build tools, unused Qt translation catalogs and the software OpenGL library. The widget uses Qt's raster painter; revisit the exclusions if you add OpenGL rendering or load Qt translations.

## macOS

The macOS adapter for Music and QQ Music is experimental and untested. It uses AppleScript and may require Automation or Accessibility permissions.

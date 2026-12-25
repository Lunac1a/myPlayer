import sys

from PyQt6.QtWidgets import QApplication
from UI.playerUI import MusicPlayerUI
from media.monitor import Monitor


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("My Player")
    app.setOrganizationName("Lunac1a")
    window = MusicPlayerUI()
    monitor = Monitor()
    monitor.changed.connect(window.show_track)
    monitor.artwork.connect(window.show_art)
    app.aboutToQuit.connect(monitor.stop)
    window.show()
    monitor.thread.start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

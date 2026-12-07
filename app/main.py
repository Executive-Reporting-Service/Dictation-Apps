"""Entry point:  pythonw -m app.main --profile ers|whiskers"""
from __future__ import annotations

import argparse
import logging
import sys


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="ers", choices=["ers", "whiskers"])
    ap.add_argument("--check", action="store_true", help="print hardware and recommendations, then exit")
    args = ap.parse_args(argv)

    from .core.config import Profile
    profile = Profile.load(args.profile)
    profile.home.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=str(profile.home / "app.log"), level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    if args.check:
        from .core import hardware
        hw = hardware.detect()
        v, dev, why = hardware.recommend_bark(hw, profile.prefer_clean_model)
        print(hw.summary())
        print(f"bark={v} device={dev} llm={hardware.recommend_llm(hw)} :: {why}")
        return 0

    from PySide6.QtWidgets import QApplication
    from .ui.main_window import MainWindow
    app = QApplication(sys.argv)
    app.setApplicationName(profile.app_name)
    w = MainWindow(profile)
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

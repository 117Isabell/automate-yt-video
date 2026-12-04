"""Video maker: turns a lesson file into a narrated lesson video.

Public interface: `make_video(lesson_path, out_dir, voice=None) -> MadeVideo`.
Everything else in this package is internal.
"""
from .maker import MadeVideo, make_video
from .lesson import LessonError

__all__ = ["make_video", "MadeVideo", "LessonError"]

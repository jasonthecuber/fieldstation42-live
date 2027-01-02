"""fs42_live (#159): every clip's video starts with the same header, whatever its file's shape and color, so a
player's decoder isn't set up again (and can't stall) where one clip hands over to the next."""
import os
import shutil
import subprocess
import sys

import pytest

sys.path.append(os.getcwd())
from fs42_live.profile import RETRO

FILES = {  # the picture's size and pixel shape, and the color its file says it has
    "square": ("640x480", "1/1", []),
    "dvd": ("720x480", "8/9", ["-color_primaries", "smpte170m", "-color_trc", "smpte170m", "-colorspace", "smpte170m"]),
    "odd size": ("478x360", "1/1", ["-colorspace", "bt470bg"]),
    "wide hd": ("1278x720", "1/1", ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]),
    "full range": ("640x478", "1/1", ["-color_range", "pc"]),
}


def header(path):
    """The SPS and PPS the clip's encode starts with."""
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-an", "-frames:v", "3", "-vf", RETRO.video_filter(),
                          *RETRO.encode_args(), "-f", "h264", "pipe:1"], capture_output=True, check=True).stdout
    units = [u.rstrip(b"\0") for u in out.split(b"\0\0\1")[1:]]
    return [u for u in units if u[0] & 31 in (7, 8)][:2]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_every_clip_starts_with_the_same_header(tmp_path):
    found = {}
    for name, (size, sar, color) in FILES.items():
        path = str(tmp_path / f"{name}.mkv")
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s={size}:r=24:d=0.3,setsar={sar}",
                        "-pix_fmt", "yuv420p", "-c:v", "libx264", *color, path], check=True)
        found[name] = header(path)
    assert len(found["square"]) == 2
    assert all(h == found["square"] for h in found.values()), found

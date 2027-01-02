import logging
from dataclasses import dataclass

_l = logging.getLogger("FS42LIVE")


# The header (SPS) each clip's video starts with says its pixel shape and kind of color, which ffmpeg
# copies from the file. A player sets its decoder up again when that changes, and a TV stick's or phone's
# can stall doing it: the picture stays on the clip before while the sound goes on. So every clip says the
# same, whatever its file said (video_filter makes it true).
SAME_HEADER = ("h264_metadata=sample_aspect_ratio=1/1:video_full_range_flag=0:colour_primaries=1:"
               "transfer_characteristics=1:matrix_coefficients=1:chroma_sample_loc_type=0")


@dataclass(frozen=True)
class OutputProfile:
    """The normalized format every source encodes to, so a channel is one continuous stream."""

    width: int = 640
    height: int = 480
    fps: str = "30000/1001"
    video_bitrate: str = "1500k"
    video_maxrate: str = "2000k"
    audio_bitrate: str = "128k"
    audio_rate: int = 48000

    def video_filter(self, hw=False, overlay=None, crop_to=None, bars="", logos="", pan=""):
        # Square the pixels first (DVD rips are often anamorphic), then fit inside the
        # frame: widescreen gets letterboxed, 4:3 fills it with no bars. The scaling stays
        # on the CPU either way; with hw the frames are then handed to the GPU encoder.
        # An overlay (captions) is drawn on the finished frame. With crop_to (a station's
        # `live_crop_to`, e.g. "16:9"), a picture wider than that loses its sides down to it
        # first, as TV's pan and scan did: "4:3" fills the screen, "14:9" or "16:9" keep thin bars.
        # `bars` (bars.crop_filter) cuts off black bars made part of the picture before any of that.
        # `logos` (logos.logo_filter) smudges out channel logos, in the file's own pixels, so first of all.
        # `pan` (panscan.pan_filter) moves that crop to follow the action, instead of keeping the middle.
        # fps starts at 0, so a clip whose picture starts after its sound (often right where a show's
        # own commercial was cut out, which is where its breaks go) gets its first picture held from
        # the start, instead of a gap a player can freeze across.
        # Every picture is turned into the same kind of color (bt709) and square pixels again after the
        # fitting, whose rounding leaves them a hair off: encode_args says so in every clip's header.
        w, h = self.width, self.height
        aspect = _aspect(crop_to)
        return (
            logos + bars + "scale=trunc(iw*sar/2)*2:ih,setsar=1,"
            + (f"{pan}crop@pan=w='min(iw,trunc(ih*{aspect:.4f}/2)*2)':h=ih," if aspect else "") +
            f"scale={w}:{h}:force_original_aspect_ratio=decrease:out_color_matrix=bt709:out_range=tv,"
            "format=yuv420p,setsar=1,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,"
            + (f"{overlay}," if overlay else "") +
            f"fps={self.fps}:start_time=0," + ("format=nv12,hwupload" if hw else "format=yuv420p")
        )

    def encode_args(self, hw=False):
        # ~1 s: a new viewer never waits long for a keyframe, and clients that get HLS from
        # Jellyfin (Roku) start sooner, since Jellyfin can only cut its segments at keyframes
        gop = 30
        if hw:
            video = ["-c:v", "h264_vaapi", "-bf", "0"]
        else:
            video = ["-c:v", "libx264", "-preset", "veryfast", "-tune", "zerolatency",
                     "-keyint_min", str(gop), "-sc_threshold", "0"]
        return [
            *video, "-profile:v", "main",
            "-b:v", self.video_bitrate, "-maxrate", self.video_maxrate,
            "-bufsize", self.video_maxrate, "-g", str(gop), "-bsf:v", SAME_HEADER,
            "-c:a", "aac", "-b:a", self.audio_bitrate,
            "-ar", str(self.audio_rate), "-ac", "2",
        ]


def _aspect(value):
    """ "16:9" or 1.85 as a width-to-height ratio; None for none (or one that makes no sense)."""
    if not value:
        return None
    try:
        a, _, b = str(value).partition(":")
        ratio = float(a) / float(b) if b else float(a)
    except (ValueError, ZeroDivisionError):
        ratio = 0
    if not 1 <= ratio <= 3:
        _l.warning(f'live_crop_to {value!r} isn\'t a shape like "16:9"; not cropping')
        return None
    return ratio


RETRO = OutputProfile()

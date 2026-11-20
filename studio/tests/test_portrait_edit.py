import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import av
import numpy as np

import local_engine as studio
import portrait_edit as portrait
from reel_editor import styled_captions


class PortraitEditTests(unittest.TestCase):
    def test_jump_cuts_and_punch_in_keep_audio_in_sync(self):
        with tempfile.TemporaryDirectory(dir=studio.ROOT) as temp:
            folder = Path(temp)
            source = folder / "timeline.mp4"
            studio.ffmpeg(["-f", "lavfi", "-i", "color=red:s=256x256:r=30:d=9",
                           "-f", "lavfi", "-i", "aevalsrc=0.3*sin(2*PI*t*if(lt(t\\,3)\\,330\\,if(lt(t\\,6)\\,550\\,880))):s=48000:d=9",
                           "-vf", "drawbox=c=lime:t=fill:enable='between(t,3,6)',"
                           "drawbox=c=blue:t=fill:enable='gte(t,6)',drawbox=x=96:y=96:w=64:h=64:c=white:t=fill",
                           "-c:v", "libx264", "-c:a", "aac", source], folder)
            opts = studio.settings({"aspectRatio":"1:1", "music":False, "captions":False, "headlines":False})
            opts.update(editSegments=[[.5,1.5],[5.75,7.75]], accentTimes=[1.5])
            clip = studio.render_clip(source, folder, 1, .5, 8.5, True, opts, folder/"absent.srt", "")
            with av.open(str(clip)) as output:
                frames = [f.to_ndarray(format="rgb24") for f in output.decode(video=0)]
                self.assertEqual(len(frames), 90)
                self.assertGreater(frames[0][10,10,0], 220)
                self.assertGreater(frames[30][10,10,2], 220)
                # The central square gets larger on emphasis, then returns to full composition.
                def box_width(idx):
                    return np.all(frames[idx][128] > 200, axis=1).sum()
                self.assertGreater(box_width(52), box_width(40) + 3)
                self.assertLess(box_width(85), box_width(52) - 3)
            with av.open(str(clip)) as output:
                samples = np.concatenate([f.to_ndarray()[0] for f in output.decode(audio=0)])
                rate = output.streams.audio[0].rate
                for offset, frequency in ((.5,330),(1.05,880)):
                    section = samples[int(offset*rate):int((offset+.4)*rate)]
                    self.assertAlmostEqual(np.argmax(abs(np.fft.rfft(section)))*rate/len(section), frequency, delta=3)

    def test_face_follows_a_cut_and_keeps_groups_wide(self):
        frames = np.zeros((8, 90, 160), np.uint8)
        frames[4:] = 115
        def speaker(frame):
            return [(110 if frame[0, 0] else 17, 20, 25, 25)]
        track = portrait.crop_track(frames, .32, 2, speaker)
        self.assertLess(track[0][1], .25)
        self.assertGreater(track[-1][1], .7)
        self.assertEqual(track[-1][::2], (2., True))
        self.assertIn("gte(t,2.000)", portrait.center_expression(track))
        self.assertEqual(portrait.crop_track(frames, .32, 2,
                         lambda _: [(17, 20, 25, 25), (110, 20, 22, 22)]), [])

    def test_anchored_game_hud_is_kept_wide(self):
        frames = np.zeros((8, 90, 160), np.uint8)
        for i, frame in enumerate(frames):
            frame[:14, :24:3] = 255
            frame[-14:, -24::3] = 255
            frame[25:40, i*8+30:i*8+43] = 255
        self.assertEqual(portrait.crop_track(frames, .32, 2, lambda _: []), [])

    def test_render_follows_motion_and_preserves_audio_credits(self):
        with tempfile.TemporaryDirectory(dir=studio.ROOT) as temp:
            folder = Path(temp)
            source = folder / "moving.mp4"
            studio.ffmpeg(["-f", "lavfi", "-i", "color=c=black:s=320x180:r=30",
                           "-f", "lavfi", "-i", "color=c=white:s=22x32:r=30",
                           "-filter_complex", "[0:v][1:v]overlay=x='36+50*t':y=75",
                           "-t", "5", "-c:v", "libx264", "-pix_fmt", "yuv420p", source], folder)
            music = folder / "licensed.m4a"
            studio.ffmpeg(["-f", "lavfi", "-i", "sine=frequency=330:duration=1", "-c:a", "aac", music], folder)
            opts = studio.settings({"quality":"480", "captions":False, "headlines":True, "music":True})
            opts.update(musicFile=music, musicCredit="Track by Example (CC BY)", styledOverlay=True)
            styled_captions(folder / "clip-1.ass", [], 0, 4, "clean", "9:16",
                            captions=False, headlines=True, edit_title="Follow the subject")
            rendered = studio.render_clip(source, folder, 1, .5, 4.5, False, opts, folder/"unused.srt", "unused")
            self.assertFalse((folder/"hook-1.txt").exists())
            with av.open(str(rendered)) as movie:
                self.assertEqual(movie.metadata.get("comment"), opts["musicCredit"])
                self.assertEqual(movie.streams.audio[0].codec_context.name, "aac")
                frames = [f.to_ndarray(format="gray") for f in movie.decode(video=0)]
            self.assertTrue((frames[24][:85] > 180).any(), "Hook appears even with speech captions off")
            self.assertFalse((frames[93][:85] > 180).any(), "Hook leaves at its planned time")
            for frame in (frames[18], frames[60], frames[102]):
                row = np.flatnonzero(frame[len(frame)//2] > 200)
                self.assertGreater(len(row), 20, "Subject remains in a filled portrait crop")
                self.assertLess(abs(row.mean() - frame.shape[1]/2), frame.shape[1]/3)
            edit_opts = studio.settings({"captions":False, "headlines":False, "music":False})
            trimmed = studio.render_clip(rendered, folder, 2, .5, 1.5, True, edit_opts, folder/"unused.srt", "")
            with av.open(str(trimmed)) as movie:
                self.assertEqual(movie.metadata.get("comment"), opts["musicCredit"])

    def test_hardware_failure_falls_back_to_software(self):
        with tempfile.TemporaryDirectory(dir=studio.ROOT) as temp:
            folder = Path(temp)
            src = folder / "tiny.mp4"
            studio.ffmpeg(["-f","lavfi","-i","color=s=1920x1080:r=12:d=1","-c:v","libx264",src],folder)
            opts = studio.settings({"quality":"1080", "framing":"fill", "music":False, "captions":False, "headlines":False})
            with patch.object(portrait, "hardware_encoder", return_value=("-c:v", "unavailable_encoder")):
                output = studio.render_clip(src, folder, 1, 0, 1, False, opts, folder/"empty.srt", "")
            with av.open(str(output)) as movie:
                stream = movie.streams.video[0]
                self.assertEqual((stream.width, stream.height, stream.codec_context.name), (1080,1920,"h264"))


if __name__ == "__main__":
    unittest.main()

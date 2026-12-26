"""Tests for ffmpeg filter/command builders."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _helpers  # noqa: E402, F401
from _helpers import HAS_FFMPEG  # noqa: E402

from shorts_pipeline.audio import (  # noqa: E402
    build_audio_graph,
    build_bgm_filter,
    build_convert_audio_command,
    build_narration_filter,
)
from shorts_pipeline.models import BgmSettings, OutputSettings  # noqa: E402
from shorts_pipeline.video import (  # noqa: E402
    BackgroundSegment,
    RenderError,
    build_compose_command,
    build_default_background_command,
    build_video_filter,
    escape_concat_path,
    escape_filter_value,
    normalize_command,
    run_command,
    write_concat_list,
)


class FilterBuilderTests(unittest.TestCase):
    def test_narration_filter_without_atempo(self):
        chain = build_narration_filter(1.0)
        self.assertIn("[1:a]aresample=48000", chain)
        self.assertNotIn("atempo", chain)
        self.assertTrue(chain.endswith("[nar]"))

    def test_narration_filter_with_atempo(self):
        self.assertIn("atempo=1.08[nar]", build_narration_filter(1.08))
        with self.assertRaises(ValueError):
            build_narration_filter(0)

    def test_bgm_filter_fades_out_last_seconds(self):
        bgm = BgmSettings(volume_db=-18.0, fade_in_seconds=0.8, fade_out_seconds=2.5)
        chain = build_bgm_filter(bgm, total_seconds=22.64)
        self.assertIn("[2:a]", chain)
        self.assertIn("volume=-18.00dB", chain)
        self.assertIn("atrim=0:22.640", chain)
        self.assertIn("afade=t=in:st=0:d=0.800", chain)
        # fade starts 2.5 s before the end and lasts 2.5 s
        self.assertIn("afade=t=out:st=20.140:d=2.500", chain)
        self.assertTrue(chain.endswith("[bgm]"))

    def test_bgm_filter_fade_cannot_exceed_total(self):
        bgm = BgmSettings(fade_out_seconds=5.0, fade_in_seconds=3.0)
        chain = build_bgm_filter(bgm, total_seconds=2.0)
        self.assertIn("afade=t=out:st=0.000:d=2.000", chain)
        self.assertIn("afade=t=in:st=0:d=2.000", chain)

    def test_audio_graph_without_bgm(self):
        graph = build_audio_graph(atempo=1.08, total_seconds=10.0, bgm=None)
        self.assertEqual(len(graph), 2)
        self.assertIn("atempo=1.08[nar]", graph[0])
        self.assertIn("[nar]apad=whole_dur=10.000", graph[1])
        self.assertIn("alimiter=limit=0.95[aout]", graph[1])

    def test_audio_graph_with_bgm(self):
        graph = build_audio_graph(atempo=1.0, total_seconds=10.0, bgm=BgmSettings(fade_out_seconds=2.5))
        self.assertEqual(len(graph), 3)
        self.assertIn("amix=inputs=2:duration=first:dropout_transition=0:normalize=0", graph[2])
        self.assertIn("[aout]", graph[2])

    def test_convert_audio_command(self):
        cmd = build_convert_audio_command("ffmpeg", "a.mp3", "a.wav")
        self.assertEqual(cmd[0], "ffmpeg")
        self.assertIn("pcm_s16le", cmd)
        self.assertEqual(cmd[-1], "a.wav")


class VideoCommandTests(unittest.TestCase):
    def test_escape_values(self):
        self.assertEqual(escape_filter_value("a:b,c[1]'d"), "a\\:b\\,c\\[1\\]\\'d")
        self.assertEqual(escape_concat_path("it's.png"), "it'\\''s.png")

    def test_video_filter(self):
        output = OutputSettings(width=1080, height=1920, fps=30, background_blur=24, background_brightness=-0.06)
        chain = build_video_filter(output)
        self.assertTrue(chain.startswith("[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920"))
        self.assertIn("boxblur=24:2", chain)
        self.assertIn("eq=brightness=-0.06", chain)
        self.assertIn("fps=30,format=yuv420p,setsar=1[v]", chain)

    def test_video_filter_no_blur_and_subtitles_fontsdir(self):
        output = OutputSettings(background_blur=0)
        chain = build_video_filter(output, subtitles_file="subtitles.ass", fonts_dir="/fonts/kr")
        self.assertNotIn("boxblur", chain)
        self.assertIn("subtitles=subtitles.ass:fontsdir=/fonts/kr[v]", chain)

    def test_compose_command_with_bgm(self):
        output = OutputSettings()
        bgm = BgmSettings(fade_out_seconds=2.5, fade_in_seconds=0.8)
        cmd = build_compose_command(
            ffmpeg="ffmpeg",
            bg_concat="backgrounds/concat.txt",
            narration="audio/narration_raw.wav",
            bgm_file="audio/bgm.mp3",
            subtitles_file="subtitles.ass",
            output=output,
            atempo=1.08,
            total_seconds=22.64,
            bgm=bgm,
            fonts_dir="/fonts/kr",
        )
        self.assertEqual(cmd[0], "ffmpeg")
        self.assertEqual(cmd[cmd.index("-i") + 1], "backgrounds/concat.txt")
        self.assertEqual(cmd[cmd.index("-i", cmd.index("-i") + 1) + 1], "audio/narration_raw.wav")
        self.assertIn("-stream_loop", cmd)
        self.assertIn("audio/bgm.mp3", cmd)
        graph = cmd[cmd.index("-filter_complex") + 1]
        self.assertIn("subtitles=subtitles.ass:fontsdir=/fonts/kr[v]", graph)
        self.assertIn("atempo=1.08[nar]", graph)
        self.assertIn("afade=t=out:st=20.140:d=2.500[bgm]", graph)
        self.assertIn("-t", cmd)
        self.assertEqual(cmd[cmd.index("-t") + 1], "22.640")
        self.assertEqual(cmd[cmd.index("-c:v") + 1], "libx264")
        self.assertEqual(cmd[cmd.index("-c:a") + 1], "aac")
        self.assertEqual(cmd[-1], "video.mp4")

    def test_compose_command_without_bgm_or_subtitles(self):
        cmd = build_compose_command(
            ffmpeg="ffmpeg",
            bg_concat="backgrounds/concat.txt",
            narration="audio/narration_raw.wav",
            bgm_file=None,
            subtitles_file=None,
            output=OutputSettings(),
            atempo=1.0,
            total_seconds=5.0,
            bgm=None,
        )
        self.assertNotIn("-stream_loop", cmd)
        graph = cmd[cmd.index("-filter_complex") + 1]
        self.assertNotIn("subtitles", graph)
        self.assertNotIn("amix", graph)
        self.assertNotIn("atempo", graph)
        self.assertEqual(cmd.count("-i"), 2)

    def test_compose_requires_positive_duration(self):
        with self.assertRaises(ValueError):
            build_compose_command(
                ffmpeg="ffmpeg",
                bg_concat="b.txt",
                narration="n.wav",
                bgm_file=None,
                subtitles_file=None,
                output=OutputSettings(),
                atempo=1.0,
                total_seconds=0,
                bgm=None,
            )

    def test_default_background_command(self):
        cmd = build_default_background_command("ffmpeg", "backgrounds/bg_default.png", 1080, 1920)
        self.assertIn("-f", cmd)
        self.assertIn("lavfi", cmd)
        source = cmd[cmd.index("-i") + 1]
        self.assertIn("gradients=s=1080x1920", source)
        self.assertEqual(cmd[-1], "backgrounds/bg_default.png")

    def test_normalize_command(self):
        base = "/tmp/out"
        cmd = ["ffmpeg", "-i", "/tmp/out/audio/a.wav", "/other/x.wav", "plain"]
        self.assertEqual(normalize_command(cmd, base), ["ffmpeg", "-i", "audio/a.wav", "/other/x.wav", "plain"])

    def test_run_command_missing_binary(self):
        with self.assertRaises(RenderError):
            run_command(["definitely-not-a-real-binary-xyz"])
        if HAS_FFMPEG:
            with self.assertRaises(RenderError):
                run_command(["ffmpeg", "-definitely-invalid-option"])


class ConcatListTests(unittest.TestCase):
    def test_write_concat_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "backgrounds").mkdir()
            segs = [
                BackgroundSegment(root / "backgrounds" / "bg_01.png", 3.5),
                BackgroundSegment(root / "backgrounds" / "bg_02.jpg", 2.0),
            ]
            text = write_concat_list(segs, root / "backgrounds" / "concat.txt")
            self.assertTrue(text.startswith("ffconcat version 1.0\n"))
            self.assertIn("file 'bg_01.png'\nduration 3.500\n", text)
            self.assertIn("file 'bg_02.jpg'\nduration 2.000\n", text)
            # last file repeated so the concat demuxer keeps its duration
            self.assertTrue(text.rstrip().endswith("file 'bg_02.jpg'"))

    def test_invalid_segments(self):
        with self.assertRaises(ValueError):
            write_concat_list([], "/tmp/x.txt")
        with self.assertRaises(ValueError):
            write_concat_list([BackgroundSegment(Path("/tmp/a.png"), 0)], "/tmp/x.txt")

    def test_quote_escaping(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            seg = BackgroundSegment(root / "it's.png", 1.0)
            text = write_concat_list([seg], root / "concat.txt")
            self.assertIn("file 'it'\\''s.png'", text)


if __name__ == "__main__":
    unittest.main()

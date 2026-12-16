import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from video_processor import Video, build_ydl_opts, download_video
from yt_dlp import YoutubeDL

# Small, stable, public domain MP4 used as a download smoke test for yt-dlp.
TEST_VIDEO_URL = "https://download.samplelib.com/mp4/sample-5s.mp4"


def test_download_test_video(tmp_path):
    video = Video(url=TEST_VIDEO_URL)
    video.download_folder = str(tmp_path)
    video.download_path = os.path.join(str(tmp_path), video.filename) + "." + video.format

    download_video(video)

    assert os.path.exists(video.download_path), "yt-dlp did not download the test video"
    assert os.path.getsize(video.download_path) > 0, "Downloaded video is empty"


def test_reddit_urls_use_available_impersonation():
    for url in [
        "https://www.reddit.com/r/interestingasfuck/s/Gyf8JeRRq1",
        "https://old.reddit.com/r/videos/comments/abc123/title/",
        "https://v.redd.it/abc123",
    ]:
        opts = build_ydl_opts(Video(url=url))
        assert "impersonate" in opts, url
        opts.pop("cookiefile")
        # Raises if no impersonation backend (curl_cffi) is installed.
        YoutubeDL(opts).close()


def test_non_reddit_urls_do_not_impersonate():
    for url in [
        "https://vt.tiktok.com/ZS9ajHr6yv6aN-CG0yY/",
        "https://www.youtube.com/shorts/abc123",
        "https://notreddit.com/r/x/comments/abc/",
    ]:
        assert "impersonate" not in build_ydl_opts(Video(url=url)), url


def test_reddit_post_without_formats_falls_back_to_vreddit(monkeypatch, tmp_path):
    import video_processor

    downloaded = []

    class FakeYDL:
        def __init__(self, opts):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def extract_info(self, url, download=False):
            # Mod-removed post: Reddit strips media, yt-dlp returns the v.redd.it id without formats
            if "v.redd.it" not in url:
                return {"id": "1rtg5kcwl2yh1", "display_id": "1xh3znx"}
            return {"id": "HLSPlaylist", "formats": [{}], "width": 720, "height": 1280}

        def download(self, url):
            downloaded.append(url)

    monkeypatch.setattr(video_processor, "YoutubeDL", FakeYDL)
    video = Video(url="https://www.reddit.com/r/interestingasfuck/s/Gyf8JeRRq1")
    video.download_path = str(tmp_path / "out.mp4")

    result = download_video(video)

    assert downloaded == ["https://v.redd.it/1rtg5kcwl2yh1/HLSPlaylist.m3u8"]
    assert result == {"status": "success", "width": 720, "height": 1280, "duration": None}

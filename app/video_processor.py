import logging as log
import os
import telebot

from dataclasses import dataclass, field
from urllib.parse import urlparse
from yt_dlp import YoutubeDL
from yt_dlp.networking.impersonate import ImpersonateTarget
from stats import track_url_success, track_url_failed

REDDIT_HOSTS = ("reddit.com", "redd.it")


@dataclass
class Video:
    url: str
    download_folder: str = field(init=False, default="/tmp")
    format: str = field(init=False, default="mp4")
    filename: str = field(init=False)
    download_path: str = field(init=False)

    def __post_init__(self):
        self.filename = urlparse(self.url).path[1:].replace("/", "")
        self.download_path = os.path.join(self.download_folder, self.filename) + "." + self.format


def is_reddit_url(url):
    host = (urlparse(url).hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in REDDIT_HOSTS)


def build_ydl_opts(video):
    ydl_opts = {
        'format': video.format,
        'outtmpl': video.download_path,
        'cookiefile': '/app/cookies.txt',
    }
    if is_reddit_url(video.url):
        # Reddit's network security blocks non-browser TLS fingerprints, even with a
        # logged-in reddit_session cookie, so impersonate Chrome via curl_cffi.
        ydl_opts['impersonate'] = ImpersonateTarget.from_str('chrome')
        # Reddit serves audio as a separate stream; merge it with ffmpeg.
        ydl_opts['format'] = 'bv*+ba/b'
        ydl_opts['merge_output_format'] = video.format
        # Mod-removed posts have no formats; let download_video fall back instead of raising.
        ydl_opts['ignore_no_formats_error'] = True
    return ydl_opts


def reddit_fallback_url(video_info):
    # Removed posts lose their media metadata, but the v.redd.it files stay public.
    # yt-dlp then returns the v.redd.it id as the info "id".
    return f"https://v.redd.it/{video_info['id']}/HLSPlaylist.m3u8"


def download_video(video):
    try:
        ydl_opts = build_ydl_opts(video)

        with YoutubeDL(ydl_opts) as ydl:
            url = video.url
            video_info = ydl.extract_info(url, download=False)
            if (is_reddit_url(url) and video_info.get("_type", "video") == "video"
                    and not video_info.get("formats")):
                url = reddit_fallback_url(video_info)
                log.info(f"No formats for {video.url}, falling back to {url}")
                video_info = ydl.extract_info(url, download=False)
            ydl.download(url)
        return {
            "status": "success",
            "width": video_info["width"],
            "height": video_info["height"],
            # HLS playlists (Reddit fallback) don't report a duration
            "duration": video_info.get("duration"),
        }
    except Exception as e:
        log.error(f"Failed to download video from {video.url}. Error: {e}")
        return {"status": "failed"}


def download_and_send_video(bot_token, chat_id, message_id, status_message_id, url):
    """
    Download video and send it to Telegram chat.
    This function is called by RQ worker.
    """
    bot = telebot.TeleBot(bot_token, parse_mode="Markdown")
    
    video = Video(url=url)
    video_metadata = download_video(video)

    if video_metadata["status"] == "success" and os.path.exists(video.download_path):
        with open(video.download_path, "rb") as file:
            try:
                # Delete the downloading status message before sending video
                if status_message_id:
                    try:
                        bot.delete_message(chat_id, status_message_id)
                    except Exception as e:
                        log.error(f"Failed to delete status message. Error: {e}")
                
                result = bot.send_video(
                    chat_id, file,
                    width=video_metadata["width"],
                    height=video_metadata["height"],
                    duration=video_metadata["duration"],
                    reply_to_message_id=message_id,
                )
                track_url_success()
                log.info(f"Video sent successfully: {result}")
            except Exception as e:
                log.error(f"Failed to send {file} to {chat_id}. Error: {e}")
                track_url_failed()
                if status_message_id:
                    try:
                        bot.edit_message_text(
                            "Failed to upload the file. Probably it's too big",
                            chat_id,
                            status_message_id
                        )
                    except:
                        bot.send_message(chat_id, "Failed to upload the file. Probably it's too big", reply_to_message_id=message_id)
    else:
        log.error(f"Downloading failed. Video: {video.url}")
        track_url_failed()
        if status_message_id:
            try:
                bot.edit_message_text(
                    "Downloading failed. Try again later.",
                    chat_id,
                    status_message_id
                )
            except:
                bot.send_message(chat_id, "Downloading failed. Try again later.", reply_to_message_id=message_id)
        else:
            bot.send_message(chat_id, "Downloading failed. Try again later.", reply_to_message_id=message_id)

    # Cleanup
    try:
        if os.path.exists(video.download_path):
            os.remove(video.download_path)
    except Exception as e:
        log.error(f"Failed to remove {video.download_path}. Error: {e}")


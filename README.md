Telegram bot that downloads video from TikTok and upload back as TG video objects

1. Put TG bot token to `.env`
2. `> docker-compose up -d`

Reddit requires a logged-in session: `cookies.txt` (mounted at `/app/cookies.txt`) must contain a `reddit_session` cookie. Reddit downloads also impersonate Chrome (`curl_cffi`) and use `ffmpeg` to merge the separate audio stream.

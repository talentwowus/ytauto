# Shorts Studio: setup

Website: https://talentwowus.github.io/ytauto/

## 1. Turn on the website
Repository Settings > Pages > Deploy from a branch > `main`, folder `/docs` > Save.

## 2. Connect YouTube
1. At https://console.cloud.google.com create a project and enable **YouTube Data API v3**.
2. Set up the OAuth consent screen (External), then **publish the app** ("In production").
   In "Testing" mode the sign-in expires after 7 days.
3. Create an OAuth client of type **Web application** with redirect URI
   `https://developers.google.com/oauthplayground`.
4. Open https://developers.google.com/oauthplayground, click the gear, tick
   "Use your own OAuth credentials" and paste the client ID and secret.
5. Authorise these scopes with the channel's account:
   `https://www.googleapis.com/auth/youtube.upload` and
   `https://www.googleapis.com/auth/youtube.readonly`.
6. Exchange the code for tokens and copy the **refresh token**.

## 3. Add secrets
Repository Settings > Secrets and variables > Actions:
`YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`, and optionally
`ANTHROPIC_API_KEY` (paid). Never put these in a file or a chat.

## 4. First run
Actions > Daily Shorts > Run workflow, count `1`. The video should appear as private
in YouTube Studio. After checking it, set `auto_publish` to `true` in `config.json`.

The daily run starts around 7:00 AM IST and makes videos only once YouTube is connected.
Set the count to `0` to only refresh view numbers.

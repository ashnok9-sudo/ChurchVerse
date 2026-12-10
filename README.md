# ChurchVerse — setup guide

## Part 1: Make the .exe (once, free, nothing to install)
GitHub's free Windows computers build the app for you.

1. Unzip `ChurchVerse-source.zip` on your Windows PC.
2. Sign up at https://github.com, press **+ → New repository**, name it `churchverse`, choose **Public**, press **Create repository**.
3. Press **uploading an existing file**. Open the unzipped `ChurchVerse` folder, select **everything inside it** (including `.github`), drag it onto the page, press **Commit changes**.
4. Open the **Actions** tab. "Build Windows app" runs by itself (roughly 10–20 minutes).
   - Nothing there? The `.github` folder did not upload. Press **Add file → Create new file**, type the name
     `.github/workflows/build.yml`, paste the contents of that file from your unzipped folder, and commit.
5. Click the finished run (green tick) and download **ChurchVerse-Windows** at the bottom.
6. Unzip it somewhere permanent (e.g. `C:\ChurchVerse`) and double-click **ChurchVerse.exe**.
   Keep the whole folder together. A desktop shortcut is fine.
   - "Windows protected your PC": **More info → Run anyway** (the app is not code-signed).
   - Firewall question: **Allow** on **Private** networks.

A red cross instead of a green tick? Open the run, copy the red error text and send it to Claude.
After the download, the app needs no internet.

## Part 2: FreeShow (Ubuntu PC)
1. **Settings → Connections → API** → switch it on (WebSocket 5505, REST 5506).
2. Only if Ubuntu's firewall is on: `sudo ufw allow 5505:5506/tcp`
3. Stay on the **Show** page with the bottom drawer open on **Scripture**, with your usual Bible and
   scripture template selected. ChurchVerse sends only book, chapter and verse, so your theme is used.

## Part 3: Sunday use (Windows PC)
1. **Audio input:** pick one and watch the green bar. For Sessionwire pick `To SW`; for VB-Cable pick `CABLE Output`.
   Try the `[WASAPI]` entry first. For multi-channel drivers, choose the channel carrying the pastor's mic.
   A driver that only offers ASIO will not be listed: route it from Cubase into VB-Cable.
   Send speech only (no band) to this input for the best accuracy.
2. **FreeShow** should turn green by itself. If not, press **Set manually…** and enter the Ubuntu PC's IP.
3. Press **Activate AI**. Start with `base.en`; if "AI Heard" runs behind, switch to `tiny.en`.

Keys: `/` search · `→` `←` next / previous · `Backspace` blackout · `Esc` leave a text box.

### What goes on screen automatically
- **Auto-References:** a clearly spoken reference with a verse. A chapter alone only fills the queue.
- **Auto-Quotes:** a quote that matches strongly. Weaker matches wait under Suggestions for your click.
- Untick both to approve everything yourself.

### Bible translations
The Primary / Secondary selectors (KJV, BBE, ASV) control this app and its browser views.
**FreeShow shows whichever Bible is selected in FreeShow.** For two translations there, select a two-Bible
collection in FreeShow.

### Optional browser views
| View | Address |
|---|---|
| OBS Browser Source (transparent, 1920×1080) | `http://localhost:8765/obs` |
| Main TV + announcements | `http://churchverse.local:8765/tv` |
| Stage display + alerts | `http://churchverse.local:8765/stage` |

Announcements and stage alerts appear on these views, not inside FreeShow.
If `.local` does not open on a device, use the Windows PC's IP address instead.
Anyone on the same Wi-Fi can open these pages, so keep the Wi-Fi password to the team.

## Limits to know
- Quote detection matches wording. A loose retelling in different words may be missed.
- Strong accents, echo and music lower accuracy. Rehearse with a recording of your pastor first.
- Settings are saved in `%APPDATA%\ChurchVerse\settings.json`.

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
6. (Easier) Download **ChurchVerse-Installer** instead and run `ChurchVerse-Setup.exe`. It installs the app, adds a
   desktop shortcut and opens the firewall for private networks. If that download is missing, use the next line.
   Otherwise unzip **ChurchVerse-Windows** somewhere permanent (e.g. `C:\ChurchVerse`) and double-click **ChurchVerse.exe**.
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
   Send the pastor's mic only (no band) for the best accuracy.
2. **FreeShow** should turn green by itself. If not, press **Set manually…** and enter the Ubuntu PC's IP.
3. Press **Activate AI**. Start with `base.en`; if the pill says "behind", switch to `tiny.en`.

Keys: `/` search · `→` `←` next / previous · `Backspace` blackout · `Esc` leave a text box.

### New in version 2.1
- **Hold (don't go live):** the button under **Activate AI**. With **HOLD ON** the AI still listens and fills
  **Suggestions** (marked 🔒), but nothing goes on screen by itself: no auto-references, no auto-quotes, no
  follow-the-reader, no voice commands. Click a suggestion to show it. Switch it off at any time. Use it for a
  rehearsal, or whenever you want to watch the AI without trusting it yet.
- **Verses are recognised from their first words:** "For God so loved" is enough for John 3:16. The AI no longer waits
  for the sentence to finish. It only acts when those words belong to one verse in the whole Bible. Words from the
  middle of a verse need to be longer before they count, and weaker matches stay under Suggestions.
- **Meaning suggestions appear while he is still speaking**, not only after a pause (still suggestions only).
- **Fast streaming adapts:** on a slower PC it takes fewer live guesses instead of stopping, and its message is now calm
  ("resting for a few seconds"). If speech is really being skipped, the pill says so.
- **Input check:** if the chosen input looks like a built-in or room microphone, a warning appears. For church, use the
  soundboard feed with the pastor's mic only. A room microphone also hears the band and echo.

### New in version 2
- **Fast streaming:** references appear within about 2 seconds, while he is still speaking. If your PC gets busy
  it pauses this for 10 seconds by itself to protect Cubase and OBS. Untick **Fast streaming** to turn it off.
- **Follow the reader:** put a verse on screen, then when he reads the passage aloud the screen moves to the verse
  he is reading. It also works when he reads from a different Bible version (KJV / ASV / BBE words).
- **Voice commands:** he can say **"read the next verse"**, **"previous verse"**, **"go back one verse"** or
  **"take it down"** / **"clear the screen"**. They only work as a short sentence of their own, so
  "in the next verse he says…" does nothing.
- **Meaning search:** suggests verses by *meaning*, even when he quotes a modern version. Suggestions only,
  never put on screen automatically. If it suggests too much, or too little, tell Claude; it can be tuned.
- **Transcript** panel shows what the AI heard, plus every voice command.
- **Teach a word…** If the AI keeps writing a book wrongly (for example "exit us" for Exodus), look in the
  Transcript, press **Teach a word…**, type what it wrote and choose the book. It remembers.
- **Copy report** copies a diagnostic report (settings, recent activity). Paste it to Claude when something is
  wrong. It contains the recent words heard on this PC, so check it before sharing.

### What goes on screen automatically
- **Auto-References:** a clearly spoken reference with a verse. A chapter alone only fills the queue.
- **Auto-Quotes:** a quote that matches strongly. Weaker matches wait under Suggestions for your click.
- While **Follow the reader** is on and a verse is showing, quote matching will not jump elsewhere, but a
  newly spoken reference still works.
- Untick them to approve everything yourself.

### Bible translations
The Primary / Secondary selectors (KJV, BBE, ASV) control this app and its browser views.
**FreeShow shows whichever Bible is selected in FreeShow.**

### Optional browser views
| View | Address |
|---|---|
| OBS Browser Source (transparent, 1920×1080) | `http://localhost:8765/obs` |
| Main TV + announcements | `http://churchverse.local:8765/tv` |
| Stage display + alerts | `http://churchverse.local:8765/stage` |

If `.local` does not open on a device, use the Windows PC's IP address instead.
Anyone on the same Wi-Fi can open these pages, so keep the Wi-Fi password to the team.

## Limits to know
- Quote detection works on wording and meaning, not magic: a loose retelling can still be missed.
- Strong accents, echo and music lower accuracy. Rehearse with a recording of your pastor first.
- Settings and the activity log are saved in `%APPDATA%\ChurchVerse`.

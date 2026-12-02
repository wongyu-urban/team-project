# WEEK 3 Apps Script uploader setup

This app saves selected JPG, PNG, and WebP files directly into the shared WEEK 3 Drive folder. It avoids a Google Cloud API key and OAuth client ID. The user accessing the web app runs it under their own Google account and must already have editor access to the destination folder.

The script uses Apps Script `DriveApp.getFolderById` and therefore requests the broad Google Drive scope. The code writes only into the configured WEEK 3 folder, but Google's authorization screen grants Drive-level access to the script. Use this project only if each uploader is comfortable approving that permission.

## Create the Apps Script project

1. Open `https://script.google.com/home/start` and create a standalone project named `WEEK 3 사진 수집`.
2. Replace the contents of `Code.gs` with `Code.gs` from this folder.
3. Add an HTML file named `Upload` and paste the contents of `Upload.html` into it.
4. In Project Settings, enable the option to show the `appsscript.json` manifest, then replace it with this folder's `appsscript.json`.
5. Save the project.

## Deploy and connect it to the page

1. Choose **Deploy > New deployment > Web app**.
2. Set **Execute as** to **User accessing the web app** and **Who has access** to **Anyone with a Google account**. Users still need editor access to the destination Drive folder.
3. Deploy. When Google asks to authorize Drive access, review the full Drive permission and approve it only if you are comfortable with the scope above.
4. Send the resulting `/exec` URL to the site maintainer. It will be entered into `site/week3/apps-script-config.js`, then committed, pushed, and published.
5. Each teammate opens the uploader while signed into the Google account that has editor access to the shared folder. Each person authorizes the app on first use.

Files use names like `W3_H01_2026-12-03_photo.jpg`. Their Drive descriptions record the site, date, source link, note, and upload time.

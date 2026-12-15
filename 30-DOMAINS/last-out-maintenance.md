# Last Out maintenance handover

**Keep the original browser data.** A flat battery usually just means restarting. If the tablet becomes inaccessible or someone clears site storage, Last Out has no backup to restore.

## Start Last Out

1. On the device running the browser, open a terminal in the `last-out` folder containing `index.html`, `app.mjs` and `jobs.mjs`. You need Python 3.
2. Run `python3 -m http.server 8080 --bind 127.0.0.1` and leave the terminal open.
3. Open [Last Out](http://127.0.0.1:8080/) in the crew’s usual browser profile. Look for **The Lantern / Stage door**. Press Ctrl+C in the terminal to stop serving the files.

This is the README’s local setup. Starting it on a laptop won’t serve a separate tablet. The Lantern’s actual tablet setup is unconfirmed.

## If the list looks empty

- Check the original device, browser, profile and exact address first. Switching to `localhost` or changing the port opens different storage.
- **Done** hides jobs. An empty screen can mean everything is finished. Avoid resetting to investigate.
- If site data was cleared but the page still shows jobs, record them before reloading. Capture the **Every show** labels too. On reload a missing key starts an empty list, losing even recurring jobs. Rebuild from any separate records using the [volunteer guide](last-out-volunteers.md).

## Where the jobs live

In checkout `d151dfd`, `app.mjs` reads browser `localStorage` key `lantern` on load. Each render saves the whole JSON array of jobs with `title`, `repeat` and `done`. The server only serves files. Copying the code won’t preserve the list.

On confirmed reset, `jobs.mjs` keeps repeating jobs, clears their done flags and drops all one-offs.

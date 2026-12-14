# Connect Spotify to the panel

**English** · [Українська](SPOTIFY_SETUP_UA.md) · [Русский](SPOTIFY_SETUP_RU.md)

You do this once, and it takes about five minutes. Your Spotify password
is entered only on the Spotify website. You do not need to rebuild the
firmware.

## What you need

- A **Spotify Premium** account. Without Premium the panel only shows what
  is playing: the playback buttons work only with Premium.
- The panel is connected to your home Wi‑Fi.
- A phone or computer on the same network.

## Why you need your own Spotify app

Since 2025 Spotify gives shared API access only to large companies.
So every panel owner creates their own free "app" in the Spotify developer
dashboard once. It is not a program and installs nothing: it is just a
record with a number called **Client ID**. The Client ID is public, so you
do not have to hide it. **You do not need a Client Secret, and you never
enter one.**

## Step 1. Open the Spotify page of the panel

In the panel's Web UI, find the "Spotify setup" card and press
"Manage sign-in".
You can also go there directly: `http://<panel address>/usp/spotify/auth/`.

The page shows the **return address** and a "Copy" button.
Usually it is:

```
https://isentinel.github.io/ukraine-status-panel/spotify-callback/
```

## Step 2. Create an app in Spotify

1. Open the [Spotify developer dashboard](https://developer.spotify.com/dashboard)
   and sign in with your Spotify account. Accept the terms on first sign-in.
2. Press **Create app**.
3. **App name** and **App description** can be anything, for example "My panel".
4. **Redirect URIs**: paste the return address from step 1 and press **Add**.
   It must match exactly, including the `/` at the end.
5. Under **Which API/SDKs are you planning to use?** tick **Web API**.
6. Accept the terms and press **Save**.

## Step 3. Copy the Client ID

In the app, open **Settings**. Copy the **Client ID** value.

## Step 4. Sign in

1. Paste the Client ID on the panel page.
2. Press "Sign in with Spotify".
3. In the Spotify window press **Agree**.
4. The window returns the result to the panel by itself. The status
   changes to "Connected".

Start music in Spotify on your phone or computer: the panel shows the
track, the cover and the playback buttons.

## Another account or another app

- The panel works with one Spotify account. To connect another person's
  account, add them in the app: **User Management** → the name and e-mail
  of their Spotify account. You can add up to 5 people. Then sign in again
  on the panel page with their account.
- To switch to another app, press "Use another Spotify app" on the panel
  page and enter the new Client ID. This signs the old account out.

## If something does not work

| What you see | What to do |
| --- | --- |
| Spotify says `INVALID_CLIENT: Invalid redirect URI` | The return address in the app does not match. Copy it with the button on the panel page and add it to **Redirect URIs** again. |
| Sign-in worked, but the panel shows an error | The account is not added in **User Management**, or the app owner has no Premium. |
| No track appears | Start playback in Spotify. The panel shows only the active device. |
| Playback buttons do nothing | Playback control works only with Spotify Premium. |
| The Spotify window did not return the result | On the return page press "Return manually", copy the result and paste it on the panel page into "Return a sign-in result". |

## Security

- Your Spotify password is entered only on `accounts.spotify.com`.
- The return page is a simple static page of this project on GitHub Pages.
  It stores nothing and only passes a one-time code back to your panel in
  the same browser.
- Without the secret key that only the panel has (PKCE), this code is
  useless.
- The panel stores the Spotify sign-in encrypted.

## If you build the firmware yourself

- In `secrets.yaml` leave `spotify_client_id: ""`. Then the Client ID is
  entered on the panel page as described above.
- If you put your Client ID there, it is used by default. A Client ID
  entered on the panel page replaces it.
- Your own return page is set with `application_redirect_uri` in the
  `usp_spotify_auth` block. It must be an `https://` address, the same as
  in the app's **Redirect URIs**.

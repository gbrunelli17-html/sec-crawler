# Opening the dashboard on your phone, privately

The dashboard stays private: it's only ever served by your own Mac (`python3 sec_crawler.py --serve`), and the
server only answers this computer. To open it on your phone too, without putting it on the internet, use
**Tailscale**: a private network between your own devices. Its `serve` command passes the page to devices
signed in to *your* Tailscale account and nobody else.

Checked against Tailscale's docs (tailscale.com/kb/1312/serve and /kb/1242/tailscale-serve) on 2026-12-08.

## Never use Funnel

Tailscale also has **Funnel**, which puts a page on the public internet. Never use it for this. `serve` is
private; `funnel` is public. Whichever command touched the port last wins, and `serve` makes it private again.

## One-time setup (your accounts, your devices)

1. **Install Tailscale** on the Mac (tailscale.com/download) and on your phone (App Store / Play Store), and sign
   in to the same account on both. That makes your account; nobody else can join your network unless you invite
   them.
2. **Turn on HTTPS certificates** for your network: in Tailscale's admin page, **DNS → HTTPS Certificates →
   Enable**. (If you skip this, the next step asks you to.)
3. **Share the dashboard with your own devices**, in Terminal on the Mac:

   ```bash
   tailscale serve --bg 8000
   ```

   It prints an address like `https://my-mac.tail1234.ts.net`. `--bg` keeps it on, even after a restart, until
   you turn it off.
4. **Tell the crawler that name.** Add one line to `.env` (only the name, no `https://`):

   ```
   PHONE_HOST=my-mac.tail1234.ts.net
   ```

   The server refuses any address it doesn't know, so without this line the phone gets "Forbidden". Only a
   `.ts.net` name is accepted here.
5. **Restart the dashboard**: stop it (Ctrl+C) and double-click `Crawler.command` again.

## Every day

- Keep the Mac awake with the dashboard running (`Crawler.command`).
- On the phone, with Tailscale switched on, open the `https://….ts.net` address. The Run button and the watchlist
  editor work there too, with the same checks as on the Mac.

## Checking and turning it off

```bash
tailscale serve status        # what's being shared, and to whom
tailscale serve --https=443 off   # stop sharing the dashboard
tailscale serve reset         # stop sharing everything
```

Run `tailscale serve status` after turning it off to make sure it's gone. Removing `PHONE_HOST` from `.env` (and
restarting) makes the server refuse the phone again too.

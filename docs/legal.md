# Legal pages and contact

The site has four policy pages and a Contact page, linked at the bottom of
every page:

| Page | Address | What it covers |
|---|---|---|
| Privacy policy | `/privacy` | What the site collects (the server log, visitor counts, emails people give), the cookies, Google's ad cookies, who gets what, how long things are kept, and readers' rights in Europe, the UK, California and other US states. Says the site is not for children under 13. |
| Terms of use | `/terms` | Headlines belong to their publishers; weather, typhoon, outage and bid information is not an official warning; the rules for paid listings and ads; copyright complaints; the law of Guam. |
| Refund policy | `/refunds` | When buyers get their money back. Shown only while something is sold or the coffee button is on. |
| Accessibility | `/accessibility` | What the site does for keyboards, screen readers and large text, and how to report a problem. |
| Contact | `/contact` | The contact form, and your postal address (`MAILING_ADDRESS`). |

**These pages are drafts written in plain words, not legal advice.** Read them
before the site goes live with them, and have a lawyer look at them when you
can.

The pages describe only the parts of the site that are on. For example, the
privacy policy mentions bid alerts and their cookie only while bid alerts are
on, and Google's ads only while `ADSENSE_CLIENT` is set. When you turn a part on
or off, the pages change by themselves.

The site never shows an email address. Readers reach you through the contact
form, or by post at `MAILING_ADDRESS`.

## The contact form

The form is on while `STATS_PASSWORD` is set, because you read the messages on a
private page:

1. Open `https://<your site>/admin/messages` and sign in with `STATS_PASSWORD`
   (the same box as `/stats`). The Visitor stats page also links to it and says
   how many messages wait for an answer.
2. Answer a message from your own mailbox: click the sender's address. Messages
   without an address can't be answered.
3. Click **Mark as answered**. **Delete** removes a message for good.

With `DISCORD_WEBHOOK_URL` set, Discord tells you about each new message. The
note names only the topic (for example "A copyright complaint"), never the
message or the sender's address.

Messages are deleted a year after they were sent, as the privacy policy says.
A person can send at most 5 messages an hour, and robots that fill in the
hidden field are ignored.

When someone asks to see, change or delete their information, answer within
30 days. To delete it: cancel their bid alerts, or delete the listing or the
message, and remove their address from SendFox if they were on the newsletter.
Payment records may be kept for tax.

## Your to-do list

### 1. Get a PO box and set `MAILING_ADDRESS`

US email law (CAN-SPAM) asks for a postal address in emails, and European
privacy law asks for one in the privacy policy. A PO box is fine.

1. Rent a PO box at a post office (usps.com, search "PO Boxes"). Bring two
   forms of ID, one with a photo and one that shows where you live.
2. In `.env`, put it on one line:

   ```
   MAILING_ADDRESS=Guam Headlines, PO Box 1234, Hagatna, GU 96932
   ```

3. Apply it: `docker compose up -d`
4. Open `/contact` and check that the address shows.

### 2. Turn on Google's consent messages in AdSense

Europe, the UK and Switzerland require a consent banner before personalized
ads, and Google requires a certified one. Google's own message is certified
and free, so the site has no banner of its own.

1. Sign in to [AdSense](https://adsense.google.com/) and open
   **Privacy & messaging**.
2. Under **European regulations**, click **Create** (or **Manage**). Pick
   `guamheadlines.com`, keep the language as English, and set the privacy
   policy address to `https://guamheadlines.com/privacy`. Choose the options
   **Consent** and **Manage options** (and, if you like, **Close (do not
   consent)**). Click **Publish**.
3. Under **US state regulations**, click **Create**, pick the site, and
   **Publish**. It adds a "Do not sell or share my personal information" link
   for visitors in California and other states with privacy laws. If AdSense
   offers to respect Global Privacy Control signals there, turn it on.
4. Visit the site from a phone or browser with no cookies (a private window).
   From the US you won't see the European message; to see it, use AdSense's
   preview on the message's page.

The privacy policy already describes both messages, so do this before the
policy pages go live.

### 3. Check SendFox's mailing address

SendFox puts the address of your SendFox account at the bottom of every
newsletter. In SendFox, open your account settings and set the same PO box.

### 4. Decide about a copyright (DMCA) agent

US law (the DMCA) protects a site from copyright claims about what others post
or what it links to, but only if the site registers an "agent" with the US
Copyright Office **and shows the agent's name, address, phone number and email
address on the site**. That last part clashes with the rule of no email on the
site, so the site does not have one yet. The terms of use still explain how to
send a copyright complaint through the contact form, and the site removes what
infringes when it is told.

If you decide to register:

1. Make a site-only address on your own mail server, such as
   `copyright@guamheadlines.com` (`./scripts/mail.sh add copyright@guamheadlines.com`),
   and decide on a phone number (a Google Voice number works).
2. Go to [copyright.gov/dmca-directory](https://www.copyright.gov/dmca-directory/),
   create an account, and register the site as a service provider.
3. Designate the agent (yourself, with the PO box, the address and the phone),
   and pay the $6 fee. The registration lasts 3 years; the Copyright Office emails
   a reminder before it ends.
4. Ask for the agent's details to be added to the terms of use (the
   "Copyright complaints" part).

### 5. Read the refund choices

The refund policy makes these choices for you. Change any you disagree with:

- Listings, deals and press releases: full refund if turned down at review;
  none once they are on the site, including when taken down for breaking the
  rules; extra days or a refund when a problem on the site's side kept them off.
- Ads: full refund if turned down, or if the business cancels before its first
  day (use **Turn down and refund** on the ad bookings page); none once the ad
  has started.
- Bid alerts: cancel any time; no refund for part of a month.
- Guide packs: refund within 14 days only if the guides don't open or the same
  pack was bought twice.
- Coffee: a gift; a mistaken amount returned within 30 days.

The terms of use cap what the site owes at what a person paid in the last 12
months (or $50), and pick the courts of Guam.

## When something changes

The pages show "Last updated" with the date in `LEGAL_UPDATED`
(`guheadlines/web/app.py`). Change it whenever the text of a policy page
changes. If the site starts collecting something new, add it to the privacy
policy (`guheadlines/web/templates/privacy.html`) in the same change.

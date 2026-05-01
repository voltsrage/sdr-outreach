# AI SDR Outreach — What We Offer

**Reach more prospects with less effort.** This app helps your sales team send personalized cold emails at scale, so you can focus on conversations that matter.

---

## Who this is for

- **Startups and small sales teams** that do outbound email and want to send more personalized messages without writing each one by hand.
- **Marketing or sales leads** who run cold campaigns and want a simple way to generate and send emails from a list of contacts.
- **Anyone** who needs a lightweight, controllable tool for AI-written outreach—without a big platform or long setup.

---

## What the app does

### Writes emails for you

- You provide: **who you’re reaching out to** (name, company) and **what you’re selling** (product or offer).
- The app uses AI to generate a **subject line** and **email body** tailored to that person and your message.
- You can choose the **tone**: professional, concise, or more engaging and conversational—so it fits your brand and audience.

### Keeps your outreach organized

- You work with **leads** (contacts you want to email) and **campaigns** (e.g. “Q1 product launch” or “Enterprise trial”).
- The app tracks who has been contacted and who hasn’t, so you can run **first touch** and **follow-up** steps without losing track.

### Sends the emails

- Once you’re happy with the content (or the flow you’ve set up), the app **sends the emails** for you through a trusted delivery provider (e.g. SendGrid).
- You get a clear picture of what was sent and how leads are updated (e.g. “contacted” or “replied”).

---

## What you get

| Benefit | What it means for you |
|--------|-------------------------|
| **Personalization at scale** | Each email is generated for the specific lead and company, not a single template for everyone. |
| **Consistent outreach** | Campaigns and steps (e.g. initial email, then follow-up) run in a defined way so nothing falls through the cracks. |
| **Time saved** | Less time drafting; more time on calls and closing. |
| **One place for leads and sends** | Your list of leads and the emails you send are managed in the same flow, so you stay in control. |

---

## How it works (in plain terms)

1. **You set up** your product or offer and your list of leads (name, company, email).
2. **You choose** a campaign and, if you like, the tone (e.g. professional or concise).
3. **The app generates** a personalized subject and body for each lead using AI.
4. **The app sends** the emails through your email delivery account and marks those leads as contacted.
5. **You can run follow-up steps** later (e.g. a short “bump” or second touch) for the same campaign.

You stay in control: you define the leads, the campaign, and when to run each step. The app handles writing and sending so you can scale outreach without scaling head count.

---

## What you need to run it

- **An OpenAI API key** — used to generate the email content.
- **An email delivery account** (e.g. SendGrid) — used to send the emails from your own sender address.
- **Your content** — a short description of your product or offer and a list of contacts (name, company, email).

No complex infrastructure: the app is designed to run from a single environment (e.g. a notebook or script) with these credentials and your data.

A **Gradio UI** is available: from the `2_openai` directory run `python sdr_gradio_app.py` to launch the web interface for sender, campaign, leads, preview, and run-step.

---

## Summary

This app is a **focused outbound email assistant**: it generates personalized cold emails from your leads and campaign, sends them for you, and keeps track of who was contacted. It’s built for teams that want more reach and consistency without a heavy sales platform—and without writing every email by hand.

If you’d like to see how it works with your own leads and messaging, we can walk through a short demo or a pilot run.

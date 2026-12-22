# Binday

Shows your next bin collection day, and which bins to put out, on an Amazon Echo Show.

- **Home screen widget:** the next collection day with a picture of each bin. It turns bright yellow the day before and on collection day.
- **Voice and full screen:** say "Alexa, open bin day", or tap the widget.
- **Terminal:** run `uv run binday`.

It runs as a private Alexa skill on your own Amazon account, so nothing needs publishing to the Alexa store.

## How it works

1. An AWS Lambda function looks up your address on the council's website three times a day.
2. It saves the dates and sends them to the widget through Alexa's Data Store API.
3. The widget works out "today" and "tomorrow" itself, so it stays right even if an update is missed. Bin day stays on screen until midnight.

The council lookup is undocumented and could change without notice. If it does, the widget keeps showing the next collection until that day has passed, then "Waiting for new dates from the council".

## Setup

You need [uv](https://docs.astral.sh/uv/) and [Node.js](https://nodejs.org/).

### 1. Add your address

Copy `.env.example` to `.env` and fill in the first section. Your UPRN is the unique number for your property, which you can look up at [findmyaddress.co.uk](https://www.findmyaddress.co.uk/). Then check it works:

```bash
uv run binday
```

### 2. Put the widget on your Echo Show

This step doesn't need AWS. The widget shows a placeholder until step 3.

1. Create a free account at [developer.amazon.com](https://developer.amazon.com/alexa/console/ask), using the same Amazon login as your Echo Show.
2. Check that the Echo Show's language is set to English (United Kingdom).
3. Sign in to the Alexa command line tool. Answer no when it offers to link an AWS account.

   ```bash
   npx ask-cli configure
   ```

4. Build and upload the skill:

   ```bash
   uv run binday package
   ```

   ```bash
   npx ask-cli deploy
   ```

   This also turns on testing for your own Amazon account. The skill stays private unless you submit it to the store.

5. In the developer console, open Bin Day, go to **Build > Multimodal Responses > Widget**, click **Edit** next to BinDayWidget, then click **Install** at the bottom of the page, choose your Echo Show and click **Send to Device**.
6. If the widget doesn't appear, add it from the Widget Gallery on the Echo Show.

### 3. Connect it to your bin dates

1. Create an [AWS account](https://aws.amazon.com/) and upgrade it to the **Paid plan**. Accounts left on the Free plan close after 6 months. This project should fit within the monthly allowances that stay free on the Paid plan.
2. Install the [AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) and [SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html). Then sign in to your new account under a profile called `binday`. If it asks for a region, use the one your AWS project was given, such as `eu-west-2` (London). This project only uses that profile, so it can't touch any other AWS accounts on your computer.

   ```bash
   aws login --profile binday
   ```

3. In the developer console, copy the skill ID into `ALEXA_SKILL_ID` in `.env`. Then copy the client ID and secret from **Tools > Permissions** into `ALEXA_CLIENT_ID` and `ALEXA_CLIENT_SECRET`.
4. Save your settings to AWS, where they are stored encrypted:

   ```bash
   uv run binday sync-config
   ```

5. Deploy the function, using your own skill ID:

   ```bash
   sam build && sam deploy --parameter-overrides SkillId=amzn1.ask.skill.your-id
   ```

6. Copy the `FunctionArn` it prints into `LAMBDA_ARN` in `.env`, then run `uv run binday package` and `npx ask-cli deploy` again.
7. Say "Alexa, open bin day". This links your Echo and fills in the widget.

After changing `.env`, run `uv run binday sync-config` again. After changing the widget, increase `version` in its `manifest.json`, upload the skill and install the widget again.

## Privacy

Your address, council settings and Alexa credentials live only in `.env`, which Git ignores, and in encrypted storage in your own AWS account.

## Development

```bash
uv run pytest
```

```bash
uv run ruff check . && uv run ruff format --check .
```

| Path | What it is |
|---|---|
| `src/binday/council.py` | Looks up collections on the council's website |
| `src/binday/schedule.py` | Groups bins by day and words the spoken answer |
| `src/binday/skill.py` | Handles Alexa requests and scheduled updates |
| `src/binday/widget.py` | Sends dates to the widget |
| `src/binday/fullscreen.json` | Full-screen design |
| `skill-package/` | Alexa skill settings, phrases and widget design |
| `template.yaml` | AWS resources |

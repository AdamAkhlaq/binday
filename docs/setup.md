# Setting up binday

You need [uv](https://docs.astral.sh/uv/) and [Node.js](https://nodejs.org/).

## 1. Add your address

Copy `.env.example` to `.env` and fill in the first section. Your UPRN is the unique number for your property, which you can look up at [findmyaddress.co.uk](https://www.findmyaddress.co.uk/). `FORM_URL` is the address of the page that shows your council's bin collection form. If the page first asks you to log in, carry on without an account and use the address you end up at. The other values come from the requests the form makes, which you can see in your browser's developer tools. Then check it works:

```bash
uv run binday
```

### Add the council's calendar (optional)

If your council also publishes a calendar for the year, binday can use it when the council's website is down, or still gives the usual date of a collection that has moved. It suits a council that collects on the same weekday every week, with some bins going every week and two bins taking turns. The bins and dates here are made up:

```bash
CALENDAR_WEEKDAY=Thursday
CALENDAR_EVERY_WEEK='["Garden bin (Green)", "Rubbish bin (Grey)"]'
CALENDAR_ALTERNATE_WEEKS='{"Recycling bin (Blue)": "2027-03-04", "Paper bin (Red)": "2027-03-11"}'
CALENDAR_MOVED='{
  "2027-12-23": "2027-12-22",
  "2027-12-30": "2028-01-04"
}'
CALENDAR_UNTIL=2028-01-20
```

| Setting | What to put |
|---|---|
| `CALENDAR_WEEKDAY` | The usual collection day |
| `CALENDAR_EVERY_WEEK` | The bins that go every week |
| `CALENDAR_ALTERNATE_WEEKS` | The two bins that take turns, each with any one of its usual collection dates. Don't use a date that was moved |
| `CALENDAR_MOVED` | Collections that move, such as at Christmas, as `"usual date": "new date"`. Include any from the last few weeks. Leave it out if there are none |
| `CALENDAR_UNTIL` | The last collection date you're sure of. The calendar isn't used after this |

- Write dates as year-month-day, such as `2027-03-04`.
- Use the council's own bin names, spelt exactly as they are in `BIN_NAMES`. Both must have the same bins, so that one you've missed or misspelt is noticed.
- Every setting except `CALENDAR_MOVED` is needed, or none at all.
- **Choose `CALENDAR_UNTIL` with care.** If the council hasn't said what happens next Christmas, use the last collection before it. When the new dates are published, add them to `CALENDAR_MOVED` and choose a later date.
- The calendar has to match the last dates binday got from the website, or it isn't used. The function's log on AWS says which bins differ. If `CALENDAR_MOVED` moves a collection, the website can have either its usual date or its new one, and binday uses the new one. If the council changes its mind about a move, change it here too.

After changing or removing it, run `uv run binday sync-config`. Once binday is on your Echo, `uv run binday sample off` updates the widget straight away. If you've removed the calendar while the website is down, the widget needs this to clear a date that came from it.

To check it, compare a few dates with the calendar. If it doesn't match the website's dates, you'll see a warning that the two differ:

```bash
uv run binday show --on 2027-12-24
```

## 2. Put the widget on your Echo Show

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

5. In the developer console, open binday and go to **Build > Multimodal Responses > Widget**. Click **Edit** next to the binday widget, then click **Install** at the bottom of the page, choose your Echo Show and click **Send to Device**.
6. If the widget doesn't appear, add it from the Widget Gallery on the Echo Show.

## 3. Connect it to your bin dates

You need an [AWS account](https://aws.amazon.com/), the [AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) and the [SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html). AWS closes accounts left on the Free plan after 6 months, so upgrade to the Paid plan before then.

### Set up access

There are two AWS profiles. `binday-admin` is your own sign-in, used only to set up permissions. `binday` can update this app and nothing else, and is what every other command uses. Neither touches any other AWS accounts on your computer.

1. Sign in as yourself. If it asks for a region, use the one your AWS project was given, such as `eu-west-2` (London).

   ```bash
   aws login --profile binday-admin
   ```

2. Create the permissions:

   ```bash
   aws cloudformation deploy --profile binday-admin --stack-name binday-access --template-file access.yaml --capabilities CAPABILITY_NAMED_IAM
   ```

3. Find the address of the limited role:

   ```bash
   aws cloudformation describe-stacks --profile binday-admin --stack-name binday-access --query "Stacks[0].Outputs[0].OutputValue" --output text
   ```

4. Add the limited profile to `~/.aws/config`, using that address and your own region:

   ```ini
   [profile binday]
   role_arn = arn:aws:iam::123456789012:role/binday-deploy
   source_profile = binday-admin
   region = eu-west-2
   ```

### Deploy

1. In the developer console, copy the skill ID into `ALEXA_SKILL_ID` in `.env`. Then copy the client ID and secret from **Tools > Permissions** into `ALEXA_CLIENT_ID` and `ALEXA_CLIENT_SECRET`.
2. Save your settings to AWS, where they are stored encrypted:

   ```bash
   uv run binday sync-config
   ```

3. Deploy the function, using your own skill ID. The first time needs your own sign-in, because it also creates a private bucket for uploads.

   ```bash
   sam build && sam deploy --profile binday-admin --parameter-overrides SkillId=amzn1.ask.skill.your-id
   ```

4. Connect the skill to the function. This is also the command for every later update:

   ```bash
   uv run binday deploy
   ```

5. Say "Alexa, open bin day". This links your Echo, fills in the widget and shows the next collection on the full screen. To see every bin with its next date, ask about one bin: "Alexa, ask bin day when the red bin goes out".

## Trying things out

These work when the council's website is down.

Show made-up bins on the real widget, to see how a day will look. The day can be `today`, `tomorrow`, `passed` or a number of days:

```bash
uv run binday sample tomorrow green red black
```

Put the real dates back:

```bash
uv run binday sample off
```

Sample data is never saved, but it can stay on the widget until you turn it off. A successful daily update, tapping the widget or saying "Alexa, open bin day" can also replace it. If the Echo was switched off when you ran either command, run it again.

Read a saved council response instead of the website. This one is made up, with its own settings. Leave out `--settings` for a response saved from your own council, and `--on` to use today's date, which only works until the first of its dates has passed:

```bash
uv run binday show --response tests/fixtures/council-response.json --settings tests/fixtures/council.env --on 2027-01-01
```

## Making changes

| After changing | Do this |
|---|---|
| `.env`, the code or `template.yaml` | `uv run binday deploy` |
| `access.yaml` | Repeat step 2 of "Set up access" |
| The widget or full-screen designs, in `documents.py` | `uv run binday documents`, then `uv run binday deploy`. If the widget changed, follow the next row instead of deploying straight away |
| The bin picture or the widget's look | Redraw the images, as below, then follow the next row |
| The widget | Increase `version` in its `manifest.json`, run `uv run binday deploy` and install the widget again |

`uv run binday deploy` does these steps in order, and stops if one fails:

1. Builds the function, like `sam build`.
2. Saves your settings to AWS, like `uv run binday sync-config`.
3. Deploys the function, like `sam deploy`.
4. Looks up the function's address on AWS.
5. Builds the skill with that address and uploads it, like `uv run binday package` and `npx ask-cli deploy`.

It's safe to run again after fixing a problem. If you ever run `uv run binday package` yourself, first copy the function's address into `LAMBDA_ARN` in `.env`. Without it, uploading the skill disconnects it from the function. `sam deploy` prints the address as `FunctionArn`.

The Widget Gallery's icon and preview, and the picture at the top of the README, are drawn from the widget design with made-up bins and dates. To redraw all three, download Chromium once:

```bash
uvx playwright@1.63.0 install chromium
```

```bash
uv run --with playwright==1.63.0 --with font-source-sans-pro==0.0.1 python scripts/widget_images.py
```

Amazon loads the icon and preview from the `main` branch on GitHub, so push them there before you deploy.

Your sign-in lasts up to 12 hours. When it expires, sign in again:

```bash
aws login --profile binday-admin
```

The widget keeps updating after your sign-in expires, or if you sign out:

```bash
aws logout --profile binday-admin
```

### Using a new copy

The Alexa command line tool remembers which skill is yours in `.ask/ask-states.json`, which isn't in Git. Without that file it would create a second skill, so `uv run binday deploy` stops first. If you've made a new copy of this project, copy `.env` and the `.ask` folder from the old one.

If you no longer have the `.ask` folder, create `.ask/ask-states.json` with your own skill ID:

```json
{
  "askcliStatesVersion": "2020-03-31",
  "profiles": {
    "default": {
      "skillId": "amzn1.ask.skill.your-id"
    }
  }
}
```

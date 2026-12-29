# binday

A home screen widget for the Amazon Echo Show that tells you when your next bin collection is, and which bins to put out.

![The widget in three different weeks. A pale card reads "Monday 4 January, in 4 days" and shows a green, a blue and a black bin. A yellow card reads "Tomorrow, Monday 11 January, put out tonight" and shows a green, a red and a black bin. Another yellow card reads "Today, Monday 18 January, collection day" and shows a green, a blue and a black bin.](docs/widget.png)

My council publishes collection dates, but only behind a form on its website. An Echo Show is already on all day, so binday puts the answer there.

- **At a glance:** the widget shows the next collection with a picture of each bin. It turns yellow the day before, and stays up until the end of collection day.
- **By voice:** say "Alexa, open bin day" and Alexa tells you which bins are going out and when, with a full-screen view of just that collection.
- **One bin at a time:** say "Alexa, ask bin day when the red bin goes out" to hear about just that bin. The screen lists every bin with its own next date.
- **In the terminal:** `uv run binday` prints the next collection.

It's a private Alexa skill that runs on my own Amazon and AWS accounts. It isn't in the Alexa store.

## How it works

[![Diagram of how binday works. A daily timer starts a Lambda function in my AWS account, which reads its saved settings, asks the council's website for dates, saves them, and sends the next collection through Alexa's Data Store API to the widget on the Echo Show. Asking Alexa runs the same function.](docs/architecture.png)](docs/architecture.png)

**Every day**

1. Just after midnight, a timer starts a small Python function on AWS Lambda.
2. The function loads its settings and the dates it saved last time.
3. It asks the council's website for the collection dates for my address.
4. It saves the new dates.
5. It sends the next collection to Alexa's Data Store.
6. The Echo Show keeps its own copy, and the widget works out "today", "tomorrow" and "in 4 days" from the Echo's clock.

**When I ask "Alexa, open bin day"**

- **A:** The Echo Show passes the question to Alexa.
- **B:** Alexa asks the same function, which answers with speech and a full-screen view of the next collection.

The [full system design](docs/system-design.png) also covers what happens when something breaks, and how it's deployed. Both drawings can be edited by opening their `.excalidraw` files from [docs](docs) in [Excalidraw](https://excalidraw.com).

There's no server and no database, and it should fit within AWS's free monthly allowances.

## Design decisions

**The widget does its own counting.** The function sends a date, never the word "tomorrow". If the internet, AWS or the council's website is down, the countdown carries on and the widget still turns yellow on the right day.

**It never shows half an answer.** The council only gives each bin's last and next dates. If a bin's latest date has passed, the following collection could be missing that bin, so the widget says it's waiting for new dates instead of guessing. A bin that had already gone more than two weeks without a collection when the council was last asked, like a garden bin over winter, is treated as suspended and left out.

**It checks the council's published calendar.** My council also publishes a calendar for the year, which I can copy into `.env`. The website's lookup can keep giving a collection's usual date after the council has moved it for Christmas, so binday uses the calendar's date as long as the two match. The calendar also fills in when the website is down. It's still the council's information, not a guess, and three rules keep it honest:

- The calendar has to match the last dates from the website. If the calendar says a collection has moved, the website can give either its usual date or its new one. Any other difference is logged and the website's dates win, and once those have passed, binday waits for new ones.
- A calendar with settings or bins missing is refused, because it would give half an answer.
- The calendar has a last date, and isn't used after it. Christmas collections move, and the usual pattern would be wrong until the council publishes the next set of changes.

**It can ride out a council outage.** On collection day the council moves each bin on to its next date, so binday saves those as soon as they appear. If the council's website then goes down, the widget and Alexa carry on from the saved dates until that next collection has passed. With a calendar that matches, they can carry on after that too.

**It asks the council once a day.** Two later runs only ask again if the first one failed, if the council hadn't published a bin's next date yet, or if it's collection day and the dates after it aren't saved yet. Dates can move around bank holidays, so asking less often could miss a change.

**Alexa always gets an answer in time.** Alexa gives up on a skill after 8 seconds, so binday allows itself 5. Reading the saved dates comes first, then asking the council if today's dates aren't saved yet, then updating the widget. Opening the skill or tapping the widget always updates it, so that's how to put a wrong or empty widget right. Other questions only update it if it isn't already up to date. Anything that takes too long is dropped, and Alexa answers from the saved dates.

**Deploying code can't change permissions.** All the access rules are in [`access.yaml`](access.yaml), which only an administrator can deploy. Everyday deployments use a role that can update this one app and nothing else.

## Security and privacy

- Your address, council details and credentials are kept out of Git, in `.env`, and encrypted in your own AWS account.
- The function has no public web address. Only your own Alexa skill and the timer can start it.
- The function can read its settings, update its saved dates and write its own logs. It can't do anything else in the account.
- Nothing is shared with anyone except the council, which gets your property number, and Amazon, which gets the dates to display.

## Limitations

- The council lookup isn't an official API, and it could change without notice. It's configured through `.env`, but it will only suit councils whose websites use the same kind of form. [Could anyone else use binday?](docs/other-councils.md) covers what wider support would take.
- Alexa widgets need an Echo Show, and this one has only been used on an Echo Show 8 (3rd generation) set to English (United Kingdom).

## Run it yourself

See the [setup guide](docs/setup.md).

## Development

```bash
uv run pytest
```

```bash
uv run ruff check . && uv run ruff format --check .
```

```bash
uv run mypy && uv run cfn-lint template.yaml access.yaml
```

To update AWS and Alexa after a change, see [Making changes](docs/setup.md#making-changes).

| Path | What it is |
|---|---|
| `src/binday/cli.py` | The `binday` commands |
| `src/binday/deployment.py` | Runs the AWS, SAM and Alexa tools for `binday deploy` |
| `src/binday/council.py` | Looks up collections on the council's website |
| `src/binday/council_calendar.py` | Works out collections from the council's published calendar |
| `src/binday/answer.py` | Decides what the next collection is, from the saved dates or the calendar |
| `src/binday/schedule.py` | Groups bins by day and words the spoken answer |
| `src/binday/skill.py` | Handles Alexa requests and scheduled updates |
| `src/binday/budget.py` | Keeps spoken answers inside Alexa's time limit |
| `src/binday/state.py` | The saved dates, and whether they give a whole answer |
| `src/binday/storage.py` | Saves the dates and reads the settings |
| `src/binday/widget.py` | Sends dates to the widget |
| `src/binday/documents.py` | The widget and full-screen designs. `uv run binday documents` builds their JSON files |
| `src/binday/sample.py` | Shows made-up bins on the widget |
| `scripts/widget_images.py` | Draws the icon and preview for the Widget Gallery, and the picture at the top of this page |
| `skill-package/` | Alexa skill settings, phrases and the built widget design |
| `template.yaml` | The app on AWS: function, timer and logs |
| `access.yaml` | Permissions on AWS |

## Licence

[MIT](LICENCE)

# Could anyone else use binday?

**Not without editing the code.** Someone in the same council area could reuse the lookup with their own property number, but they would also need an Echo Show, an Amazon developer account, an AWS account and a working copy of the council settings. For almost everyone else, `.env` alone isn't enough.

**The lookup may also have stopped working for its owner.** On 23 December 2026 the form platform began refusing lookups that don't carry a new token. binday doesn't send one. Run `uv run binday` to check: `HTTP Error 403: Forbidden` means this is the cause.

This is research from 28 December 2026. Nothing in the code has changed.

**How claims are marked.** A link, or the name of a file in this repository, means the source was read. *Search only* means a search result said so, but the page couldn't be opened from the research session. *Unverified* means from memory.

## Who could use it as it is?

The two requests in `council.py` match **AchieveForms**, a form builder that used to be called Firmstep and now belongs to Granicus ([the same steps, described by another project][wcs-forms]).

- Firmstep was used by over a third of UK local authorities in 2019, according to Granicus. *Search only.* No current figure was found.
- Using the platform doesn't mean the bin lookup runs on it. One project that covers 353 UK councils uses AchieveForms for [32 of them][ukbcd-councils].

Those 32 lookups vary more than `.env` allows for. binday needs one lookup, a form section called `Section 1`, nothing but a property number, and one row per bin with dates like `2027-01-04`. Only 17 of the 32 use `Section 1`. The rest of the pattern rules those out too: some need a postcode or a second lookup, and others write dates differently, put every bin in one row or return a web page. Apart from the council binday was built for, **none of the 32 looked usable through `.env` alone**. This comes from reading that project's code, not from trying the councils' websites.

### The December change

- Two projects record that lookups without a token now get a `403` error ([one][ukbcd-token], [two][bindays-token]). A third [made the same fix][wcs-token].
- To get a token, you load the form's page, take a ticket from it and exchange that for the token ([example][ukbcd-forms]).
- Given that `403` from a local test server, binday's own code stops with `The council lookup failed: HTTP Error 403: Forbidden`.
- The widget would keep showing dates it already has, then say it's waiting for new ones, so the fault could go unnoticed for days.
- The token may not be enough everywhere. One project [lists councils that still fail][ukbcd-failing] after its fix.

No council website could be reached from the research session, so none of this was tested live.

## What else stands in the way?

| Hurdle | Detail |
|---|---|
| Accounts | An Amazon developer account and an AWS account, which has to move to the Paid plan within 6 months (`docs/setup.md`) |
| Tools | uv, Node.js, the Alexa tool, the AWS CLI and the SAM CLI, then about 15 setup steps (`docs/setup.md`) |
| Device | An Echo Show. binday has only been used on an Echo Show 8 (README). Amazon's help page lists widgets on the Echo Show 5, 8, 10, 11, 15 and 21, but an older developer page leaves out the 5. *Search only.* |
| Language | English (United Kingdom) only (`skill.json`) |
| One home each | The saved data holds one Alexa user and one property (`storage.py`), so every household needs its own copy |

For most people the Amazon and AWS setup is a bigger hurdle than the council lookup. Publishing one shared skill would remove it, but the owner would then be running a service that holds other people's addresses, and Amazon would have to review it. *Unverified.*

## Options

| Option | Effort | Main risk |
|---|---|---|
| 1. Presets for AchieveForms councils | Small for one council, medium for several | Reveals where the owner lives; each preset can break |
| 2. A provider interface | Medium, then small to medium per council | Ongoing repairs for councils the owner can't test |
| 3. Reuse another project | Medium to large | A large dependency for one lookup |
| 4. Keep it personal and say so | Very small | None |

**1. Presets.** A neighbour would only set their property number. The settings themselves aren't secret, because other projects already publish them. What a preset gives away is the link between this repository's owner and one council, and Git history keeps it. Shipping several councils together would blur that. The token step has to come first, and most other councils would also need the section name, date format and row layout to become settings.

**2. A provider interface.** Each council style would be a small class that returns the same list of dates. The rest of binday only uses that list, so the change stays inside `council.py` and `config.py`. It's tidy, but not worth building until there's a second council to support.

**3. Reuse another project.** All three below exist, are active, and cover the council binday was built for.

| Project | Licence | UK coverage | Inside a small Lambda function? |
|---|---|---|---|
| [UKBinCollectionData][ukbcd] | [MIT][ukbcd-licence] | 353 councils | Only just. Version 0.176.0 and its dependencies came to 241 MB unzipped for binday's setup (Python 3.14, arm64). AWS allows 250 MB (*search only*). It always loads pandas and Selenium, and 63 council scripts can use a web browser, which wouldn't be there. |
| [Waste Collection Schedule][wcs] | [MIT][wcs-licence] | About 300 `gov.uk` sources, plus other countries | Possibly. It's made for Home Assistant, but the unreleased version 3 is [set up to work without it][wcs-package] and needs neither pandas nor Selenium. Its size wasn't measured. |
| [BinDays-API][bindays] | [AGPL-3.0][bindays-licence] | 184 councils | No. It's a separate C# service, and its licence is much stricter than binday's MIT. |

The better use of the two MIT projects is to **copy the approach for one council**, keeping their copyright notice, instead of installing the whole package. binday's function currently needs only `tzdata`.

BinDays also sends requests from the user's own connection, partly to [avoid councils blocking servers][bindays]. binday asks from AWS, so some councils might block it.

**4. Keep it personal.** The README already says it's a private skill, but "Run it yourself" suggests that anyone can. A sentence there would set expectations.

## Recommendation

Keep binday as a personal project, and say so more plainly in the README. Point people who want bin dates for another council to Waste Collection Schedule or UKBinCollectionData, which already do that job and have people repairing them.

**Smallest first step:** run `uv run binday`. If it fails with a `403`, add the token step to `council.py`. binday needs that fix whether or not anyone else ever uses it. It turns two requests into four, so check that a live lookup still fits Alexa's 8-second limit.

**If the owner wants to go further after that:** make the section name a setting, then add a preset for one council that a real neighbour or friend can test. Add a provider interface only when a second council needs one.

[ukbcd]: https://github.com/robbrad/UKBinCollectionData
[ukbcd-licence]: https://github.com/robbrad/UKBinCollectionData/blob/16631d5a15aa810de6b23773b45ffbdcb24973f7/LICENSE
[ukbcd-councils]: https://github.com/robbrad/UKBinCollectionData/tree/16631d5a15aa810de6b23773b45ffbdcb24973f7/uk_bin_collection/uk_bin_collection/councils
[ukbcd-forms]: https://github.com/robbrad/UKBinCollectionData/blob/16631d5a15aa810de6b23773b45ffbdcb24973f7/uk_bin_collection/uk_bin_collection/achieve_forms.py
[ukbcd-token]: https://github.com/robbrad/UKBinCollectionData/commit/d2fa02245019ad18cf3c0a8fccc76eb9f06683db
[ukbcd-failing]: https://github.com/robbrad/UKBinCollectionData/blob/16631d5a15aa810de6b23773b45ffbdcb24973f7/ISSUE_RESOLUTION_PROGRESS.md
[wcs]: https://github.com/mampfes/hacs_waste_collection_schedule
[wcs-licence]: https://github.com/mampfes/hacs_waste_collection_schedule/blob/84a9b937f62640a26bd675a3436a29110810bd38/LICENSE
[wcs-forms]: https://github.com/mampfes/hacs_waste_collection_schedule/blob/59960fc1310b82812aa7643dbbd4c7529d88cf89/custom_components/waste_collection_schedule/waste_collection_schedule/service/AchieveForms.py
[wcs-token]: https://github.com/mampfes/hacs_waste_collection_schedule/commit/5b87dfed5e0f8c0674d215616814172a92491484
[wcs-package]: https://github.com/mampfes/hacs_waste_collection_schedule/blob/59960fc1310b82812aa7643dbbd4c7529d88cf89/pyproject.toml
[bindays]: https://github.com/BadgerHobbs/BinDays-API/blob/4580434ccc440289437cd3eccdc45c6e88c7a1ca/README.md
[bindays-licence]: https://github.com/BadgerHobbs/BinDays-API/blob/4580434ccc440289437cd3eccdc45c6e88c7a1ca/LICENSE
[bindays-token]: https://github.com/BadgerHobbs/BinDays-API/commit/1a44a0c98db33a211d23dd4056aa9d3eb2505a8a

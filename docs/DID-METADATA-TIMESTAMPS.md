# The rest of DID document metadata: three timestamps, one boolean, two version strings

Round 89 judged `equivalentId` / `canonicalId` and left the other 7.1.3 properties
unread — which meant `document_metadata_problem()` answered `None` (no problem) for:

```python
{"created": "2026-12-13"}        # no time, no zone
{"deactivated": "true"}         # the string
{"versionId": ""}               # nothing at all
{"updated": 123}                # not a string
```

Source: W3C DID Core, retrieved 2026-12-13, §7.1.3.

## The rules, verbatim

> `created` … The value of the property MUST be a string formatted as an XML Datetime
> normalized to UTC 00:00:00 and without sub-second decimal precision. For example:
> `2020-12-20T19:17:47Z`.

> `updated` … The value of the property MUST follow the same formatting rules as the
> `created` property.
> `nextUpdate` … The value of the property MUST follow the same formatting rules as the
> `created` property.

> `deactivated` … DID document metadata MUST include this property with the boolean
> value `true`. If a DID has not been deactivated, this property is OPTIONAL, but if
> included, MUST have the boolean value `false`.

> `versionId` / `nextVersionId` … The value of the property MUST be an ASCII string.

## What is judged

| Value | Verdict |
|---|---|
| `created`/`updated`/`nextUpdate` = `"2020-12-20T19:17:47Z"` | accepted |
| a date without a time, e.g. `"2026-12-13"` | refused: not an XML Datetime |
| sub-second precision `".123"` | refused |
| numeric offset `"+00:00"` | refused — same instant, not the same string, and 7.1.3 fixes the string |
| `"2026-13-01T00:00:00Z"` | refused: month 13 is not a date |
| `"2020-12-20T24:00:00Z"` | accepted — `xs:dateTime` allows 24:00:00 as the end of a day |
| a number, `null`, or a list as the timestamp | refused |
| `deactivated: true` / `false` | accepted |
| `deactivated: "true"` / `1` / `0` / `null` | refused: 7.1.3 says the boolean, and Python's truthiness is not the spec's |
| `versionId` / `nextVersionId` a plain ASCII string | accepted |
| an empty version string | refused: it says nothing |
| a non-ASCII version string, a number | refused |

## One rule, one check

The three metadata timestamps go through the **same** `_check_xsd_datetime_utc()` that
`versionTime` already used, now with a `what=` word so the message reads "the created
metadata property … is not a UTC XML datetime". A second copy of the format rule would
be a second thing to drift; that is why the checker was extended instead of duplicated.

## What is still not judged — and why

- **Ordering.** `created` after `updated` is not refused. 7.1.3 fixes the *format*, and
  what the two stamps mean is the method's clock; refusing an inversion would be this
  build's rule, not the spec's. (7.1.3 does allow `updated` to equal `created` when the
  two operations are less than a second apart, and that stays accepted.)
- **Presence.** `created` and `versionId` are SHOULD, not MUST: absence is not a fault,
  and a resolver that has no log for `did:web` should not invent one.
- `nextUpdate` / `nextVersionId` are only meaningful when the resolved version is not
  the latest one; this build has no notion of "latest" for `did:web`, so it judges their
  shape and stops there.

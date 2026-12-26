# Privacy

The public notice is `frontend/privacy.html`. If it changes, change `NOTICE_VERSION` in
`frontend/js/government-helplines.js` too; a test compares them. This page is not legal advice.

## What is kept

| Data | Why | Until |
|---|---|---|
| Name, blood group, contacts, helplines | Shown to whoever scans the QR | The owner deletes it |
| Version of the notice that was accepted | Proof of consent | Deleted with the profile |
| Accident photo (Cloudinary) | Shown to the contacts | The QR is deleted. The link of a protected photo ends after 7 days, the photo stays |
| Accident location | Help find the place | The QR is deleted, or `manage.py forget-locations --days N --apply` |
| Audit record: action and time | Trace misuse | Not limited. No personal details |
| Database backups | Recovery | You must set a limit |

Vercel, Neon and Cloudinary process the data. With Neon in Singapore it is stored outside India.

## Indian law

Digital Personal Data Protection Act, 2023 and Rules, 2025. **The official text could not be opened during this work.**
The points below come from search summaries, mostly of dpdpa.com, and must be checked against the
[Gazette text at MeitY](https://www.meity.gov.in/).

| Topic | What the sources say | In JeevanQR |
|---|---|---|
| Start | [Notified in November 2025, with 18 months to adapt](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2190014&reg=3&lang=2); most duties from about 13 May 2027. A shorter period was proposed | Plan for an earlier date |
| Notice and consent | Clear notice, free consent, easy withdrawal | Notice in English and Hindi, unticked box, delete code |
| Contact person | [Must be published](https://www.dpdpa.com/dpdparules.html) (Rule 9) | **EMPTY** in `config.js` |
| Children | [A parent's verifiable consent](https://www.dpdpa.com/dpdpa2023/chapter-2/section9.html) (section 9) | Adults only, by their own statement |
| Medical emergency | [Use without consent is allowed](https://www.dpdpa.com/dpdpa2023/chapter-2/section7.html) for a threat to life (section 7) | May cover the rescue, hardly the registration |
| Security and breaches | Safeguards; tell the Board and the people without delay, details within [72 hours](https://www.dpdpa.com/dpdparules/rule7.html) (Rules 6, 7) | [PILOT_READINESS.md](PILOT_READINESS.md) |
| Retention | [Data and logs kept at least one year](https://www.dpdpa.com/dpdparules/rule8.html) for certain purposes (Rule 8) | **Conflict to clear up**: the app deletes at once |
| Complaints | [Answer within 90 days](https://www.dpdpa.com/dpdparules/rule14.html) (Rule 14) | Needs a contact person |
| Storage abroad | [Allowed unless the government restricts a country](https://www.dpdpa.com/dpdpa2023/chapter-4/section16.html) (section 16) | No restriction on Singapore found; not confirmed |

## Questions for an Indian lawyer

1. Does Rule 8 require one year of retention even after an owner asks for deletion?
2. Contacts never agree on this site themselves. Is the owner's statement enough?
3. Does section 7 cover the accident photo and location of an unconscious person?
4. Is "I am 18 or older" enough, for example for young riders?
5. Are Singapore and the United States acceptable, and which contracts with Vercel, Neon and Cloudinary are needed?
6. How long may backups and locations be kept?

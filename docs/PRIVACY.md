# Privacy

The public notice is `frontend/privacy.html`. If it changes, change `NOTICE_VERSION` in
`frontend/js/government-helplines.js` too; a test compares them. This page is not legal advice.

## What is kept

| Data | Why | Until |
|---|---|---|
| Name, blood group, contacts, helplines | Shown to whoever scans the QR | The owner deletes it |
| Version of the notice that was accepted | Proof of consent | Deleted with the profile |
| Accident photo (Cloudinary) | Shown to the contacts | The QR is deleted. The link of a protected photo ends after 7 days, the photo stays |
| Random name of a protected photo, after the deletion | Delete an upload that arrives late | Two hours, then the next daily clean-up. The person's details are already gone |
| Accident location | Help find the place | The QR is deleted, or `manage.py forget-locations --days N --apply` |
| Audit record: action and time | Trace misuse | Not limited. No personal details |
| Database backups | Recovery | 30 days proposed, see [BACKUP_AND_RECOVERY.md](BACKUP_AND_RECOVERY.md) |

Vercel, Neon and Cloudinary process the data. With Neon in Singapore it is stored outside India.

## Indian law

Digital Personal Data Protection Act, 2023 and Rules, 2025. Read for this page on 27 December 2026:
the government's [explanation of the Rules](https://static.pib.gov.in/WriteReadData/specificdocs/documents/2025/nov/doc20251117695301.pdf),
a [copy of the Act](https://www.dpdpa.com/DPDPA_2023_official.pdf), and Rules 1, 3, 6 to 10, 12, 14 and 15 as printed on dpdpa.com, which is
**not a government site**. The Gazette text of the Rules could not be opened. This is a summary, not legal advice.

| Topic | What the sources say | In JeevanQR |
|---|---|---|
| Start | Government: 18 months to adapt after November 2025. dpdpa.com: most duties from 13 May 2027 | Plan for an earlier date |
| Notice and consent | Clear notice, free consent, easy withdrawal | Notice in English and Hindi, unticked box, delete code |
| Contact person | [Must be published](https://www.dpdpa.com/dpdparules.html) (Rule 9) | **EMPTY** in `config.js` |
| Children | A parent's verifiable consent (section 9, Rule 10). Exceptions exist for health care, education and real-time safety; whether this app fits is unclear | Adults only, by their own statement |
| Medical emergency | Use without consent for "a medical emergency involving a threat to the life" (section 7(f)) | May cover the rescue, hardly the registration |
| Security and breaches | Safeguards; [logs kept one year](https://www.dpdpa.com/dpdparules/rule6.html); tell the Board and the people without delay, details within [72 hours](https://www.dpdpa.com/dpdparules/rule7.html) | [INCIDENT_RESPONSE.md](INCIDENT_RESPONSE.md). Vercel's logs are kept for a much shorter time |
| Retention | [Rule 8(3)](https://www.dpdpa.com/dpdparules/rule8.html): data and logs kept at least one year. Its example keeps them "even if X deletes her account" | **Conflict**: the app deletes at once, and the notice promises that |
| Requests and complaints | Answer within 90 days at most (Rule 14) | Needs a contact person |
| Storage abroad | Allowed, unless the government restricts it (section 16, Rule 15) | Singapore: no restriction found; not confirmed |

## Questions for an Indian lawyer

1. Rule 8(3) seems to require one year of retention even after an owner asks for deletion. Does it apply here, and what has to change?
2. Contacts never agree on this site themselves. Is the owner's statement enough?
3. Does section 7 cover the accident photo and location of an unconscious person?
4. Is "I am 18 or older" enough, for example for young riders?
5. Are Singapore and the United States acceptable, and which contracts with Vercel, Neon and Cloudinary are needed?
6. How long may backups and locations be kept?
7. Is the public photo link, which only the helper agrees to, acceptable?

**The notice is incomplete** until `SITE_OPERATOR` and `PRIVACY_CONTACT` are filled in. Do not ask real people for their details before that.

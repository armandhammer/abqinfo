# ABQInfo rulebook

ABQInfo is a curated library of Albuquerque transportation, development, public works, map and city data records. It helps residents find useful official information that is hard to find elsewhere. A smaller, better collection beats a complete one.

These rules apply to any assistant working here (ChatGPT, Codex or Claude). When Ben's current request differs from them, follow the request.

## Adding a document or link

Work only on the item you were asked about. Do not survey the rest of the source, build new scripts or write reports.

**1. Look for duplicates.** Run `python scripts/abqinfo.py find "<file or URL>"`. It compares the exact file, the link and the title with everything already reviewed, and shows earlier decisions.

- Same file or link already on the site: stop and tell Ben where it is.
- Same file already archived but not on the site: reuse the archived copy and its record `id`. Do not upload it again.
- Similar titles: open the likely ones. Watch for another edition, a draft of a final, a chapter of a complete report, or a City Council (Legistar) copy that only adds cover pages. Keep the best complete version. Keep an older edition only if it is useful as history, and label it.
- Skipped before: tell Ben the earlier reason.

**2. Decide whether it is useful.** Open the document and read enough to describe it accurately. Look at the pages when there is little text. It needs a yes to both questions:

- Is it specifically about Albuquerque? A state or regional document needs a substantial Albuquerque part. A passing mention is not enough.
- Would a resident learn something worth knowing about a project, plan, rule, cost, condition or decision?

Usually skip: routine agendas and notices, blank forms and templates, procurement paperwork, press releases, navigation pages, single amendment sheets, cover letters, generic guidance, fragments that make no sense alone, and PDFs that only say "Please wait". Short documents are fine when they carry real substance, such as a map, a signed decision or a data table.

If it is useful, continue. If it is a clear duplicate, record it and tell Ben. If Ben asked for it and it looks unhelpful, explain why in a sentence or two and ask before skipping it. When you are finding documents yourself, skip the unhelpful ones and record the reason.

**3. Choose the section.** Use [the section guide](project-state/section-guide.md). Put it under an existing heading beside related records. List it on a second page only when readers of that page would clearly look for it there.

**4. Archive it.** Upload the unchanged original, then link both the archived copy and the official source:

`./scripts/upload-r2-document.ps1 -SourcePath "<file>" -ObjectKey "<section>/<page>/<agency>-<short-title>-<year>.pdf"`

Name the file for a reader: `neighborhood-traffic-management-program-2020.pdf`, not `source-8331f1d0-neighborhood-traffic-management-program-program-document.pdf`. Leave out codes, database numbers, filler such as "program-document" or "undated", and words cut off mid-name. The upload script and the check reject codes. Many files that are archived but not on the site still have names like this, so give each one a clear name before adding it: upload it again under the new name with `-Renaming`, then run `python scripts/abqinfo.py rename <json>` with a `{"old path": "new path"}` list. The old copy stays, so existing links keep working.

A request to add a specific document covers this one upload. The script refuses to overwrite a file, upload an exact duplicate or pass the storage limit. Never delete or replace archived files without asking. Files over 100 MB need Ben's approval. Live maps, dashboards and web pages are linked, not archived.

**5. Write the entry.** Follow the format of the entries around it:

```markdown
- [Title in Title Case (2024 Archived PDF)](https://files.abqinfo.com/...)

  One or two plain sentences, 20 to 50 words, saying what the document contains and why it helps.

  [Official City PDF](https://www.cabq.gov/...)
```

Name the date. Label drafts, superseded editions and proposals as such. Describe only what the document shows. If Ben supplied the file and no public source exists, say who provided it.

**6. Record the decision.** Write a small JSON file in `tmp/` and run `python scripts/abqinfo.py record tmp/<name>.json`. Do this for skips too, so nothing is reviewed twice. Never edit or read `master-inventory.json` by hand; it is 24 MB.

```json
{
  "decision": "add, skip, duplicate, superseded or ask",
  "id": "only when find showed an existing record",
  "title": "...", "agency": "...", "date": "2024-05", "file": "path to the original", "file_type": "PDF",
  "r2_url": "https://files.abqinfo.com/...", "direct_file_url": "https://www.cabq.gov/...",
  "page": "content/transportation/safety-crash-data.md",
  "description": "the same sentences used on the page",
  "about_albuquerque": "the specific Albuquerque connection",
  "useful_because": "what a resident learns from it",
  "reason": "why, in one sentence", "duplicate_of": "id of the kept copy, for duplicates"
}
```

**7. Check it.** Run `python scripts/abqinfo.py check`. It checks only what changed since the live version and builds the site. Fix what it reports and run it again. Do not add new validation scripts.

**8. Open a pull request.** Start each task on a new branch from the latest `origin/main`. Commit only the page, the inventory files and nothing unrelated. In the description, say what was added and where, and link the changed page on the preview site. Use `scripts/project/Test-PullRequestDescription.ps1` to check the format.

## Approval

- Ben approves every change visitors can see. Leave the pull request open and never merge it yourself.
- Ask before deleting anything from the site or the archive, changing credentials, or spending money.
- After Ben merges, no follow-up paperwork is needed.

## Other content rules

- Projects from the current year and the five before it are recent. Older ones are past.
- Prefer approved minutes. Use an agenda only when no approved minutes can be found, and label it "Agenda (approved minutes not located)". Never use agendas for cancelled meetings.
- For TIP and STIP programs, keep every formally adopted document. Keep other snapshots only when the data really changed.
- Group short records that only make sense together under one entry.
- Include a contact only when the source names that person or address for that specific, current project.
- Put a page's contents ahead of its paperwork: no notes to visitors about internal reviews or checks.

## Batches and searching for new documents

Use the same steps for each item, with up to about 20 items per pull request. When asked to search a source, agree on the source first, skip what `find` already knows, and record every skip.

## Files

- `content/`: the site pages.
- `project-state/`: see [its README](project-state/README.md). `CURRENT.md` lists open work.
- `tmp/`, `research/`, `backups/`: local working files, not committed.
- The process used before December 24, 2026 is in Git history at commit `5edcd2f8`. Do not load it or bring it back unless Ben asks.

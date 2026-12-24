# Project records

- `master-inventory.json`: every document or link reviewed, with its status and reason. Use `scripts/abqinfo.py` to search and update it.
- `settled-decisions.json`: decisions about particular documents or groups. `find` shows them when they apply.
- `r2-inventory.json`: files in the archive. `r2-storage-policy.json`: the 13 GB storage limit.
- `section-guide.md`: where each kind of document belongs.
- `source-priorities.json`: notes on secondary places to search.
- `quality-exclusions.json`: links Ben has already rejected.
- `internet-archive-recovery-queue.json`: valuable documents whose official links are broken.
- `CURRENT.md`: open work.

Statuses: `implemented` and `validated` are on the site, and both mean the same thing for new work. `placement assigned` means archived but not on the site. `pending review` has not been judged. `excluded`, `duplicate` and `superseded` are settled and carry a reason. `requires human review` is waiting for Ben.

Some older inventory records name evidence files that are no longer in the folder. They are in Git history at commit `5edcd2f8`, for example `git show 5edcd2f8:project-state/governance-registry.json`.
